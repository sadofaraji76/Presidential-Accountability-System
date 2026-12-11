"""Complaint lifecycle: four states + verification (Section 5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.complaint import Complaint
from tests.conftest import auth_header


def file_complaint(client: TestClient, core: dict, **overrides) -> dict:
    payload = {
        "title": "Hakuna maji ya kunywa kijijini",
        "description": "Tatizo limekuwepo kwa siku nne bila maji.",
        "category": "WATER",
        "area_id": core["village_id"],
        "channel": "PWA",
        "citizen_name": "Juma Mwananchi",
        "citizen_phone": "+255710000001",
    }
    payload.update(overrides)
    response = client.post("/api/v1/complaints", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_full_verified_closure(client: TestClient, core: dict) -> None:
    """RECEIVED → IN_PROGRESS → PENDING_VERIFICATION → CLOSED_VERIFIED."""
    complaint = file_complaint(client, core)
    assert complaint["status"] == "RECEIVED"
    assert complaint["reference"].startswith("PAS-")
    assert complaint["routed_to"] == "Water Utility (AUWSA/ruvuna za maji)"

    weo = auth_header(client, core["users"]["weo"].phone)
    veo_id = core["users"]["veo"].id

    # First response is distinct from resolution (first_response_at set).
    assigned = client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": veo_id},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == "IN_PROGRESS"

    outcome = client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Mabomba yamerekebishwa na maji yamerudi."},
    )
    assert outcome.status_code == 200
    assert outcome.json()["status"] == "PENDING_VERIFICATION"
    assert outcome.json()["verification_deadline_at"] is not None

    # Patch A: verifier_name is no longer accepted from the client; the
    # identity is derived from the authenticated user.
    verified = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={
            "method": "VILLAGE_TRUTH_NETWORK",
            "confirmed": True,
            "verifier_name": "VTN Mtumba (wanakijiji 5)",
        },
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "CLOSED_VERIFIED"
    assert verified.json()["gross_seconds"] is not None
    assert verified.json()["net_seconds"] is not None


def test_verification_rejection_returns_to_in_progress(client: TestClient, core: dict) -> None:
    complaint = file_complaint(client, core)
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Tumedhani tumeisha tatua tatizo."},
    )
    rejected = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={"method": "CITIZEN", "confirmed": False, "verifier_name": "Juma"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "IN_PROGRESS"


def test_high_priority_needs_village_truth_network(client: TestClient, core: dict) -> None:
    """High-value cases: citizen confirmation alone cannot close."""
    complaint = file_complaint(client, core, priority="HIGH")
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Tatizo limeitatuliwa kikamilifu."},
    )
    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={"method": "CITIZEN", "confirmed": True, "verifier_name": "Juma"},
    )
    assert response.status_code == 409


def test_reopen_for_cause(client: TestClient, core: dict) -> None:
    complaint = file_complaint(client, core)
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Kazi imekamilika."},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={"method": "CITIZEN", "confirmed": True, "verifier_name": "Juma"},
    )
    reopened = client.post(
        f"/api/v1/complaints/{complaint['reference']}/reopen",
        headers=weo,
        json={"reason": "Tatizo limerudi tena baada ya siku mbili."},
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "REOPENED"
    assert reopened.json()["reopen_count"] == 1


def test_pause_requires_different_supervisor(client: TestClient, core: dict) -> None:
    """The owner cannot pause their own clock; a different manager can."""
    complaint = file_complaint(client, core)
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    # The owner cannot approve their own pause — Patch A keeps this rule, and
    # the supervisor_user_id supplied by the client is ignored entirely.
    self_pause = client.post(
        f"/api/v1/complaints/{complaint['reference']}/pause-clock",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"reason": "Tunahitaji muda zaidi.", "supervisor_user_id": core["users"]["weo"].id},
    )
    assert self_pause.status_code == 409

    # A different manager records the pause; the approver on record is the
    # authenticated requester (the WEO), not a client-supplied ID.
    pause = client.post(
        f"/api/v1/complaints/{complaint['reference']}/pause-clock",
        headers=weo,
        json={
            "reason": "Tunangojea vifaa vya bomba kutoka mjini.",
            "supervisor_user_id": core["users"]["veo"].id,
        },
    )
    assert pause.status_code == 200

    resumed = client.post(
        f"/api/v1/complaints/{complaint['reference']}/resume-clock",
        headers=weo,
    )
    assert resumed.status_code == 200


def test_verification_timeout_moves_to_reviewer(
    client: TestClient, core: dict, db: Session
) -> None:
    """14 days without verification → independent reviewer; never auto-closed."""
    complaint = file_complaint(client, core)
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Majija yanarekebishwa."},
    )
    # Push the verification deadline into the past.
    row = db.query(Complaint).filter(Complaint.reference == complaint["reference"]).one()
    row.verification_deadline_at = datetime.now(UTC) - timedelta(days=20)
    db.commit()

    processed = client.post(
        "/api/v1/complaints/process-timeouts", headers=weo
    )
    assert processed.status_code == 200
    assert processed.json()["processed"] == 1

    # Citizen confirmation is no longer enough — independent reviewer only.
    blocked = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={"method": "CITIZEN", "confirmed": True, "verifier_name": "Juma"},
    )
    assert blocked.status_code == 409

    closed = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=auth_header(client, core["users"]["auditor"].phone),
        json={
            "method": "INDEPENDENT_REVIEWER",
            "confirmed": True,
            "verifier_name": "Amina Auditor",
        },
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED_VERIFIED"


def test_citizen_tracking_with_phone(client: TestClient, core: dict) -> None:
    """Citizens see the clock — reference + their own phone."""
    complaint = file_complaint(client, core)
    track = client.get(
        "/api/v1/complaints/track",
        params={"reference": complaint["reference"], "phone": "+255710000001"},
    )
    assert track.status_code == 200
    body = track.json()
    assert body["status"] == "RECEIVED"
    assert "PAS-" in body["message"]

    wrong_phone = client.get(
        "/api/v1/complaints/track",
        params={"reference": complaint["reference"], "phone": "+255799999999"},
    )
    assert wrong_phone.status_code == 403


def test_citizen_cannot_list_complaints(client: TestClient, core: dict) -> None:
    file_complaint(client, core)
    response = client.get(
        "/api/v1/complaints",
        headers=auth_header(client, core["users"]["citizen"].phone),
    )
    assert response.status_code == 403
