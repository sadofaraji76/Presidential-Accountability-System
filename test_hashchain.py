"""Hash-chain audit log integrity (Section 10 / Gate G1)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.conftest import auth_header


def seed_some_activity(client: TestClient, core: dict) -> None:
    client.post(
        "/api/v1/complaints",
        json={
            "title": "Tatizo la umeme kijijini",
            "description": "Umeme umekatika kwa siku mbili.",
            "category": "ELECTRICITY",
            "area_id": core["village_id"],
        },
    )


def test_chain_valid_by_default(client: TestClient, core: dict) -> None:
    seed_some_activity(client, core)
    response = client.get(
        "/api/v1/audit/verify",
        headers=auth_header(client, core["users"]["auditor"].phone),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["entries"] >= 1


def test_chain_detects_tampering(client: TestClient, core: dict, db: Session) -> None:
    seed_some_activity(client, core)
    # Tamper directly with a stored payload (simulates a DB edit outside the API).
    db.execute(text("UPDATE audit_log SET actor = 'mtu-wa-siri' WHERE id = 1"))
    db.commit()

    response = client.get(
        "/api/v1/audit/verify",
        headers=auth_header(client, core["users"]["admin"].phone),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert body["broken_at_id"] is not None


def test_audit_access_restricted(client: TestClient, core: dict) -> None:
    seed_some_activity(client, core)
    denied = client.get(
        "/api/v1/audit/verify",
        headers=auth_header(client, core["users"]["veo"].phone),
    )
    assert denied.status_code == 403
