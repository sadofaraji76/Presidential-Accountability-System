"""Project transparency: evidence rules + money vs work (Sections 7.1–7.5)."""

from __future__ import annotations

import base64
import hashlib

from fastapi.testclient import TestClient

from tests.conftest import auth_header


def make_project(client: TestClient, core: dict) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=auth_header(client, core["users"]["council"].phone),
        json={
            "code": "PRJ-2026-001",
            "name": "Mradi wa maji safi Mtumba",
            "area_id": core["village_id"],
            "status": "ONGOING",
            "budget": 400_000_000,
            "expenditure": 320_000_000,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def submit_evidence(client: TestClient, core: dict, project_id: int, **overrides) -> dict:
    counter = submit_evidence.counter = getattr(submit_evidence, "counter", 0) + 1
    payload = {
        "kind": "PHOTO",
        # Different bytes per call — identical photos are treated as reuse.
        "data_base64": base64.b64encode(f"photo-mtumba-{counter}".encode()).decode(),
        "lat": -6.1630,
        "lon": 35.7516,
        "context": "Picha ya maendeleo ya mradi",
        "project_id": project_id,
    }
    payload.update(overrides)
    response = client.post(
        "/api/v1/evidence",
        headers=auth_header(client, core["users"]["veo"].phone),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_progress_requires_geo_tagged_evidence(client: TestClient, core: dict) -> None:
    project = make_project(client, core)
    council = auth_header(client, core["users"]["council"].phone)

    # No evidence → rejected.
    no_evidence = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=council,
        json={"physical_progress": 30.0},
    )
    assert no_evidence.status_code == 422

    # Evidence without GPS → rejected.
    evidence = submit_evidence(client, core, project["id"], lat=None, lon=None)
    no_gps = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=council,
        json={"physical_progress": 30.0, "evidence_id": evidence["id"]},
    )
    assert no_gps.status_code == 422

    # Geo-tagged photo → accepted.
    geo_evidence = submit_evidence(client, core, project["id"])
    ok = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=council,
        json={"physical_progress": 30.0, "evidence_id": geo_evidence["id"]},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["physical_progress"] == 30.0


def test_money_work_red_flag(client: TestClient, core: dict) -> None:
    """80% spent but 30% verified progress → red-flag review (Section 7.2)."""
    project = make_project(client, core)  # budget 400M, expenditure 320M = 80%
    council = auth_header(client, core["users"]["council"].phone)
    evidence = submit_evidence(client, core, project["id"])

    update = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=council,
        json={"physical_progress": 30.0, "evidence_id": evidence["id"]},
    )
    assert update.status_code == 200
    assert update.json()["spend_pct"] == 80.0
    assert update.json()["money_work_gap"] == 50.0

    alerts = client.get(
        "/api/v1/alerts",
        headers=council,
        params={"alert_type": "MONEY_WORK_MISMATCH"},
    )
    assert alerts.status_code == 200
    assert len(alerts.json()) == 1
    assert "sio shtaka" in alerts.json()[0]["message"]  # invitation, not accusation


def test_feedback_and_proof_of_life(client: TestClient, core: dict) -> None:
    project = make_project(client, core)
    council = auth_header(client, core["users"]["council"].phone)

    feedback = client.post(
        f"/api/v1/projects/{project['id']}/feedbacks",
        json={"rating": 4, "comment": "Kazi inaendelea vizuri."},
    )
    assert feedback.status_code == 201

    # Proof-of-Life only after completion/handover (Section 7.3).
    early = client.post(
        f"/api/v1/projects/{project['id']}/proof-of-life",
        headers=council,
        json={"still_working": True, "respondents": 5},
    )
    assert early.status_code == 409

    client.patch(
        f"/api/v1/projects/{project['id']}", headers=council, json={"status": "HANDOVER"}
    )
    pol = client.post(
        f"/api/v1/projects/{project['id']}/proof-of-life",
        headers=council,
        json={"still_working": True, "respondents": 5},
    )
    assert pol.status_code == 201
    assert pol.json()["still_working_pct"] == 100.0


def test_evidence_anti_reuse(client: TestClient, core: dict) -> None:
    """A previously used document is rejected and a red alert is raised."""
    project = make_project(client, core)
    veo = auth_header(client, core["users"]["veo"].phone)
    auditor = auth_header(client, core["users"]["auditor"].phone)
    payload = {
        "kind": "RECEIPT",
        "file_hash": hashlib.sha256(b"receipt-001").hexdigest(),
        "doc_type": "receipt",
        "doc_number": "RCP-2026-001",
        "context": "Risiti ya malipo",
        "project_id": project["id"],
    }
    first = client.post("/api/v1/evidence", headers=veo, json=payload)
    assert first.status_code == 201

    reused = client.post(
        "/api/v1/evidence",
        headers=veo,
        json={**payload, "file_hash": hashlib.sha256(b"other").hexdigest()},
    )
    assert reused.status_code == 409

    # Doc-reuse alerts carry no single area (they span the record) — auditors
    # and the national command centre see them.
    alerts = client.get(
        "/api/v1/alerts", headers=auditor, params={"alert_type": "DOC_REUSE"}
    )
    assert len(alerts.json()) == 1
    assert alerts.json()[0]["severity"] == "RED"
