"""Predictive radar: silent areas, subsidy gaps, missing registers, review."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.complaint import Complaint
from tests.conftest import auth_header


def test_silent_area_detection(client: TestClient, core: dict, db: Session) -> None:
    """A village that normally reports and then goes quiet raises a soft alert."""
    client.post(
        "/api/v1/complaints",
        json={
            "title": "Ripoti ya kawaida",
            "description": "Ripoti ya kawaida ya kijiji kwa ajili ya majaribio.",
            "category": "WATER",
            "area_id": core["village_id"],
        },
    )
    # Make the village's last complaint activity 30 days ago.
    complaint = db.query(Complaint).order_by(Complaint.id.desc()).first()
    complaint.updated_at = datetime.now(UTC) - timedelta(days=30)
    db.commit()

    council = auth_header(client, core["users"]["council"].phone)
    result = client.post("/api/v1/alerts/run-detection", headers=council)
    assert result.status_code == 200
    assert result.json()["silent_areas"] >= 1

    alerts = client.get(
        "/api/v1/alerts", headers=council, params={"alert_type": "SILENT_AREA"}
    )
    assert len(alerts.json()) >= 1
    assert alerts.json()[0]["severity"] == "SOFT"


def test_subsidy_gap_alert(client: TestClient, core: dict) -> None:
    """Gap between 'distributed' and 'confirmed received' → review alert."""
    council = auth_header(client, core["users"]["council"].phone)
    distribution = client.post(
        "/api/v1/subsidies/distributions",
        headers=council,
        json={
            "program": "Mbolea 2026",
            "subsidy_type": "FERTILIZER",
            "item": "Urea 50kg",
            "recipients_reported": 100,
            "area_id": core["village_id"],
        },
    )
    assert distribution.status_code == 201, distribution.text
    dist_id = distribution.json()["id"]

    # 10 of 100 confirm → 90% gap ≥ 20% threshold (alert fires on the first
    # confirmation and is not duplicated afterwards).
    raised = False
    for _ in range(10):
        response = client.post(
            f"/api/v1/subsidies/distributions/{dist_id}/confirmations",
            json={"confirmed": True},
        )
        assert response.status_code == 201
        raised = raised or response.json()["review_alert_raised"]
    assert raised

    detail = client.get(f"/api/v1/subsidies/distributions/{dist_id}", headers=council)
    assert detail.json()["confirmed_pct"] == 10.0
    assert detail.json()["gap_pct"] == 90.0

    # Exactly one gap alert exists (no duplicates from repeated runs).
    alerts = client.get(
        "/api/v1/alerts", headers=council, params={"alert_type": "SUBSIDY_GAP"}
    )
    assert len(alerts.json()) == 1


def test_missing_register_detection(client: TestClient, core: dict) -> None:
    """Establishment that did not submit the daily photo → soft alert to ward."""
    weo = auth_header(client, core["users"]["weo"].phone)
    establishment = client.post(
        "/api/v1/guest-registers/establishments",
        headers=auth_header(client, core["users"]["police"].phone),
        json={
            "name": "Guest House Amani",
            "phone": "+255720000001",
            "ward_id": core["ward_id"],
        },
    )
    assert establishment.status_code == 201

    result = client.post("/api/v1/alerts/run-detection", headers=weo)
    assert result.status_code == 200
    assert result.json()["missing_registers"] == 1

    alerts = client.get(
        "/api/v1/alerts", headers=weo, params={"alert_type": "MISSING_REGISTER"}
    )
    assert len(alerts.json()) == 1


def test_guest_register_submission_confirmed(client: TestClient, core: dict) -> None:
    police = auth_header(client, core["users"]["police"].phone)
    client.post(
        "/api/v1/guest-registers/establishments",
        headers=police,
        json={
            "name": "Lodge ya Utulivu",
            "phone": "+255720000002",
            "ward_id": core["ward_id"],
        },
    )
    submission = client.post(
        "/api/v1/guest-registers/submissions",
        json={
            "establishment_phone": "+255720000002",
            "image_base64": "cGhvdG8ta2l0YWJ1LWNoYS1XYWdlbmk=",
        },
    )
    assert submission.status_code == 201, submission.text
    assert "imepokelewa" in submission.json()["message"]

    # Unregistered number is rejected (anti-spam safeguard).
    spam = client.post(
        "/api/v1/guest-registers/submissions",
        json={"establishment_phone": "+255799000099", "image_base64": "eA=="},
    )
    assert spam.status_code == 422


def test_alert_review_requires_written_decision(client: TestClient, core: dict) -> None:
    council = auth_header(client, core["users"]["council"].phone)
    # Give the radar something to find: an establishment with no daily register.
    client.post(
        "/api/v1/guest-registers/establishments",
        headers=auth_header(client, core["users"]["police"].phone),
        json={
            "name": "Lodge ya Ukaguzi",
            "phone": "+255720000003",
            "ward_id": core["ward_id"],
        },
    )
    client.post("/api/v1/alerts/run-detection", headers=council)
    alerts = client.get("/api/v1/alerts", headers=council)
    assert alerts.json(), "expected at least one alert from detection"

    alert_id = alerts.json()[0]["id"]
    reviewed = client.post(
        f"/api/v1/alerts/{alert_id}/review",
        headers=council,
        json={
            "status": "RESOLVED",
            "note": "Tumeuhakiki taarifa na tatizo limetatuliwa kwa kutoa mafunzo.",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "RESOLVED"
    assert reviewed.json()["review_note"].startswith("Tumeuhakiki")

    # The status OPEN is not a decision.
    bad = client.post(
        f"/api/v1/alerts/{alert_id}/review",
        headers=council,
        json={"status": "OPEN", "note": "Jaribio la kubakia OPEN"},
    )
    assert bad.status_code == 422

    # Citizens cannot review alerts (AI alerts; humans with authority decide).
    citizen = client.post(
        f"/api/v1/alerts/{alert_id}/review",
        headers=auth_header(client, core["users"]["citizen"].phone),
        json={"status": "DISMISSED", "note": "Siamini alert hii kabisa."},
    )
    assert citizen.status_code == 403
