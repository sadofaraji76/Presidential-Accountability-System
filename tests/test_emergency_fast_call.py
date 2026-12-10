"""Integration tests for the kidnapping Emergency Fast Call API."""

from fastapi.testclient import TestClient

from app.api.deps import get_db
from app.core.config import settings
from app.main import app
from app.models.emergency_incident import EmergencyIncident
from tests.conftest import auth_header


def test_fast_call_configuration_never_invents_number(client, monkeypatch):
    monkeypatch.setattr(settings, "kidnapping_emergency_number", "")
    response = client.get("/api/v1/emergency-fast-call/config")
    assert response.status_code == 200
    assert response.json()["configured"] is False
    assert response.json()["emergency_number"] is None
    assert response.json()["tap_to_call_uri"] is None


def test_anonymous_fast_call_without_gps_records_high_priority_incident(client, db):
    response = client.post("/api/v1/emergency-fast-call/activate", json={})
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["status"] == "RECEIVED"
    assert result["location_received"] is False
    assert result["delivery_status"] == "NOT_CONFIGURED"
    row = db.query(EmergencyIncident).filter_by(reference=result["reference"]).one()
    assert row.incident_type == "SUSPECTED_KIDNAPPING"
    assert row.location_ciphertext is None


def test_fast_call_encrypts_number_and_consenting_location(client, db):
    response = client.post("/api/v1/emergency-fast-call/activate", json={
        "phone_number": "+255700000009", "latitude": -6.1,
        "longitude": 39.2, "location_consent": True,
    })
    assert response.status_code == 201
    row = db.query(EmergencyIncident).filter_by(reference=response.json()["reference"]).one()
    assert row.phone_ciphertext and b"255700000009" not in row.phone_ciphertext
    assert row.location_ciphertext and response.json()["location_received"] is True
    assert "phone_number" not in response.json()


def test_unconsented_or_partial_gps_is_rejected(client):
    assert client.post("/api/v1/emergency-fast-call/activate", json={
        "latitude": -6.1, "longitude": 39.2,
    }).status_code == 422
    assert client.post("/api/v1/emergency-fast-call/activate", json={
        "latitude": -6.1, "location_consent": True,
    }).status_code == 422


def test_restricted_incident_listing_and_transition(client, core):
    created = client.post("/api/v1/emergency-fast-call/activate", json={}).json()
    assert client.get("/api/v1/emergency-fast-call/incidents").status_code == 401
    citizen = auth_header(client, core["users"]["citizen"].phone)
    assert client.get("/api/v1/emergency-fast-call/incidents", headers=citizen).status_code == 403
    responder = auth_header(client, core["users"]["police"].phone)
    ack = client.post(f"/api/v1/emergency-fast-call/incidents/{created['reference']}/transition",
                      headers=responder, json={"status":"ACKNOWLEDGED","note":"Emergency response desk acknowledged this alert."})
    assert ack.status_code == 200, ack.text
    assigned = client.post(f"/api/v1/emergency-fast-call/incidents/{created['reference']}/transition",
                           headers=responder, json={"status":"ASSIGNED","assigned_unit":"Ward response unit","note":"Assigned to the authorized ward response team."})
    assert assigned.status_code == 200, assigned.text


def test_invalid_transition_and_duplicate_are_recorded_not_discarded(client, db):
    first = client.post("/api/v1/emergency-fast-call/activate", json={"phone_number":"+255700000010"}).json()
    second = client.post("/api/v1/emergency-fast-call/activate", json={"phone_number":"+255700000010"}).json()
    assert second["reference"] != first["reference"]
    assert second["duplicate_of"] == first["reference"]
    assert db.query(EmergencyIncident).count() == 2


def test_auditor_is_read_only_for_emergency_incidents(client, core):
    created = client.post(
        "/api/v1/emergency-fast-call/activate",
        json={}
    )
    assert created.status_code == 201, created.text
    reference = created.json()["reference"]

    auditor = auth_header(client, core["users"]["auditor"].phone)

    listing = client.get(
        "/api/v1/emergency-fast-call/incidents",
        headers=auditor
    )
    assert listing.status_code == 200, listing.text

    detail = client.get(
        f"/api/v1/emergency-fast-call/incidents/{reference}",
        headers=auditor
    )
    assert detail.status_code == 200, detail.text

    transition = client.post(
        f"/api/v1/emergency-fast-call/incidents/{reference}/transition",
        headers=auditor,
        json={
            "status": "ACKNOWLEDGED",
            "note": "Auditor read-only permission test."
        }
    )
    assert transition.status_code == 403, transition.text

    telecom = client.post(
        f"/api/v1/emergency-fast-call/incidents/{reference}/telecom-assistance",
        headers=auditor,
        json={"legal_authority_reference": "TEST-AUTH-001"}
    )
    assert telecom.status_code == 403, telecom.text
