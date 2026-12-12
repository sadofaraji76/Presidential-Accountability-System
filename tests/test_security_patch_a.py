"""Security regression tests for PAS v2.2 Patch Set A.

Covers the authorization fixes introduced by
docs/security/PAS_v2_2_SECURITY_REMEDIATION_PATCH_A.md:

1. Anonymous users cannot perform staff complaint verification.
2. Citizens cannot perform staff complaint verification.
3. An unauthorized user cannot retrieve a complaint from another area.
4. An unauthorized user cannot access complaint timelines.
5. An unauthorized user cannot retrieve KPI data for another area.
6. An unauthorized user cannot retrieve freshness data for another area.
7. A forged verifier name is ignored (identity comes from the token).
8. A forged supervisor ID cannot authorize an SLA pause.
9. Invalid or unauthorized complaint assignment is rejected.
10. Legitimate authorized users retain their intended functionality.

The tests exercise the real FastAPI application with the real database
session (see conftest) — the security logic itself is never mocked away.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.core.types import AreaLevel, UserRole
from app.models.area import Area
from app.models.complaint import Complaint, ComplaintVerification, SLAPause
from app.models.user import User
from tests.conftest import TEST_PASSWORD, auth_header

from tests.test_complaints import file_complaint


def _lifecycle_to_pending(client: TestClient, core: dict) -> dict:
    """File → assign → outcome so the complaint is PENDING_VERIFICATION."""
    complaint = file_complaint(client, core)
    weo = auth_header(client, core["users"]["weo"].phone)
    assigned = client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    assert assigned.status_code == 200, assigned.text
    outcome = client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Kazi imekamilika na maji yamerudi."},
    )
    assert outcome.status_code == 200, outcome.text
    return complaint


# ---------------------------------------------------------------------------
# 1 & 2. Verification is authenticated staff-only
# ---------------------------------------------------------------------------


def test_anonymous_cannot_verify(client: TestClient, core: dict) -> None:
    complaint = _lifecycle_to_pending(client, core)
    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        json={"method": "CITIZEN", "confirmed": True, "verifier_name": "Mfumo"},
    )
    assert response.status_code == 401


def test_citizen_cannot_verify(client: TestClient, core: dict) -> None:
    complaint = _lifecycle_to_pending(client, core)
    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=auth_header(client, core["users"]["citizen"].phone),
        json={"method": "CITIZEN", "confirmed": True, "verifier_name": "Juma Mwananchi"},
    )
    assert response.status_code == 403
    # The complaint must still be open.
    track = client.get(
        "/api/v1/complaints/track",
        params={"reference": complaint["reference"], "phone": "+255710000001"},
    )
    assert track.json()["status"] == "PENDING_VERIFICATION"


# ---------------------------------------------------------------------------
# 3 & 4. Cross-area complaint detail / timeline access is denied
# ---------------------------------------------------------------------------


def test_out_of_area_user_cannot_get_complaint(client: TestClient, core: dict, db: Session) -> None:
    """A police officer of another ward cannot read a complaint from this ward."""
    complaint = _lifecycle_to_pending(client, core)
    # Create a second ward + its own WEO outside the complaint's subtree.
    other_ward = Area(level=AreaLevel.WARD, code="WRD-2", name="Kikuyu Kusini",
                      parent_id=core["council_id"])
    db.add(other_ward)
    db.flush()
    foreign_weo = User(full_name="Walter Weo", phone="+255700000009",
                       role=UserRole.WEO, area_id=other_ward.id,
                       hashed_password=hash_password(TEST_PASSWORD))
    db.add(foreign_weo)
    db.commit()

    response = client.get(
        f"/api/v1/complaints/{complaint['reference']}",
        headers=auth_header(client, foreign_weo.phone),
    )
    assert response.status_code == 403


def test_out_of_area_user_cannot_access_timeline(client: TestClient, core: dict, db: Session) -> None:
    complaint = _lifecycle_to_pending(client, core)
    other_ward = Area(level=AreaLevel.WARD, code="WRD-2", name="Kikuyu Kusini",
                      parent_id=core["council_id"])
    db.add(other_ward)
    db.flush()
    foreign_weo = User(full_name="Walter Weo", phone="+255700000009",
                       role=UserRole.WEO, area_id=other_ward.id,
                       hashed_password=hash_password(TEST_PASSWORD))
    db.add(foreign_weo)
    db.commit()

    response = client.get(
        f"/api/v1/complaints/{complaint['reference']}/timeline",
        headers=auth_header(client, foreign_weo.phone),
    )
    assert response.status_code == 403


def test_staff_cannot_verify_out_of_area_complaint(client: TestClient, core: dict, db: Session) -> None:
    """Cross-area staff cannot close a complaint by verification either."""
    complaint = _lifecycle_to_pending(client, core)
    other_ward = Area(level=AreaLevel.WARD, code="WRD-2", name="Kikuyu Kusini",
                      parent_id=core["council_id"])
    db.add(other_ward)
    db.flush()
    foreign_weo = User(full_name="Walter Weo", phone="+255700000009",
                       role=UserRole.WEO, area_id=other_ward.id,
                       hashed_password=hash_password(TEST_PASSWORD))
    db.add(foreign_weo)
    db.commit()

    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=auth_header(client, foreign_weo.phone),
        json={"method": "VILLAGE_TRUTH_NETWORK", "confirmed": True},
    )
    assert response.status_code == 403
    track = client.get(
        "/api/v1/complaints/track",
        params={"reference": complaint["reference"], "phone": "+255710000001"},
    )
    assert track.json()["status"] == "PENDING_VERIFICATION"


# ---------------------------------------------------------------------------
# 5 & 6. Cross-area KPI / freshness is denied
# ---------------------------------------------------------------------------


def test_kpi_denied_for_out_of_scope_area(client: TestClient, core: dict, db: Session) -> None:
    # Second region under national, far outside the VEO's village subtree.
    region2 = Area(level=AreaLevel.REGION, code="REG-2", name="Mkoa wa Arusha",
                   parent_id=core["national_id"])
    council2 = Area(level=AreaLevel.COUNCIL, code="CC-2", name="Halmashauri ya Arusha",
                    parent_id=region2.id)
    db.add_all([region2, council2])
    db.commit()

    veo = auth_header(client, core["users"]["veo"].phone)
    denied = client.get(
        "/api/v1/reports/kpi", params={"area_id": council2.id}, headers=veo
    )
    assert denied.status_code == 403
    # Within scope it still works.
    allowed = client.get(
        "/api/v1/reports/kpi", params={"area_id": core["village_id"]}, headers=veo
    )
    assert allowed.status_code == 200

    # Nonexistent area is 404, not an empty 200.
    missing = client.get("/api/v1/reports/kpi", params={"area_id": 99999}, headers=veo)
    assert missing.status_code == 404


def test_freshness_denied_for_out_of_scope_area(client: TestClient, core: dict, db: Session) -> None:
    region2 = Area(level=AreaLevel.REGION, code="REG-2", name="Mkoa wa Arusha",
                   parent_id=core["national_id"])
    council2 = Area(level=AreaLevel.COUNCIL, code="CC-2", name="Halmashauri ya Arusha",
                    parent_id=region2.id)
    db.add_all([region2, council2])
    db.commit()

    veo = auth_header(client, core["users"]["veo"].phone)
    denied = client.get(
        "/api/v1/reports/freshness", params={"area_id": council2.id}, headers=veo
    )
    assert denied.status_code == 403
    allowed = client.get(
        "/api/v1/reports/freshness", params={"area_id": core["village_id"]}, headers=veo
    )
    assert allowed.status_code == 200
    missing = client.get(
        "/api/v1/reports/freshness", params={"area_id": 99999}, headers=veo
    )
    assert missing.status_code == 404


def test_kpi_denied_for_citizen_and_anonymous(client: TestClient, core: dict) -> None:
    citizen = auth_header(client, core["users"]["citizen"].phone)
    response = client.get(
        "/api/v1/reports/kpi", params={"area_id": core["council_id"]}, headers=citizen
    )
    assert response.status_code == 403

    anon = client.get("/api/v1/reports/kpi", params={"area_id": core["council_id"]})
    assert anon.status_code == 401


def test_national_and_auditor_retain_report_access(client: TestClient, core: dict, db: Session) -> None:
    """National-level roles keep unrestricted aggregate access (no bypass)."""
    region2 = Area(level=AreaLevel.REGION, code="REG-2", name="Mkoa wa Arusha",
                   parent_id=core["national_id"])
    db.add(region2)
    db.commit()

    national = auth_header(client, core["users"]["national"].phone)
    ok = client.get("/api/v1/reports/kpi", params={"area_id": region2.id}, headers=national)
    assert ok.status_code == 200

    auditor = auth_header(client, core["users"]["auditor"].phone)
    ok2 = client.get("/api/v1/reports/kpi", params={"area_id": region2.id}, headers=auditor)
    assert ok2.status_code == 200


# ---------------------------------------------------------------------------
# 7. Forged verifier names are ignored
# ---------------------------------------------------------------------------


def test_forged_verifier_name_is_ignored(client: TestClient, core: dict, db: Session) -> None:
    complaint = _lifecycle_to_pending(client, core)
    forged = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={
            "method": "VILLAGE_TRUTH_NETWORK",
            "confirmed": True,
            "verifier_name": "Amina Auditor (National Commander)",
        },
    )
    assert forged.status_code == 200
    # The stored verification must carry the authenticated identity.
    complaint_id = _complaint_id(db, complaint["reference"])
    stored = db.query(ComplaintVerification).filter(
        ComplaintVerification.complaint_id == complaint_id
    ).one()
    assert stored.verified_by_name == "WEO:William Weo"
    assert "Amina" not in stored.verified_by_name


def _complaint_id(db: Session, reference: str) -> int:
    row = db.query(Complaint).filter(Complaint.reference == reference).one()
    return row.id


# ---------------------------------------------------------------------------
# 8. Forged supervisor IDs cannot authorize pauses
# ---------------------------------------------------------------------------


def test_forged_supervisor_id_cannot_authorize_pause(client: TestClient, core: dict, db: Session) -> None:
    complaint = _lifecycle_to_pending(client, core)
    reference = complaint["reference"]
    # The requester is the ticket owner (VEO) and supplies a *forged*
    # supervisor ID (the national officer) — must be denied.
    forged = client.post(
        f"/api/v1/complaints/{reference}/pause-clock",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={
            "reason": "Tunahitaji muda zaidi wa kusubiri vifaa.",
            "supervisor_user_id": core["users"]["national"].id,
        },
    )
    assert forged.status_code == 409
    complaint_row = db.query(Complaint).filter(Complaint.reference == reference).one()
    assert complaint_row.clock_paused is False

    # Pause by the WEO (different manager) is allowed; the recorded approver
    # is the WEO, never the client-supplied ID.
    pause = client.post(
        f"/api/v1/complaints/{reference}/pause-clock",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={
            "reason": "Tunangojea vifaa vya bomba kutoka mjini.",
            "supervisor_user_id": core["users"]["national"].id,
        },
    )
    assert pause.status_code == 200
    sla_pause = db.query(SLAPause).filter(SLAPause.complaint_id == complaint_row.id).one()
    assert sla_pause.approved_by_id == core["users"]["weo"].id
    assert sla_pause.approved_by_id != core["users"]["national"].id


def test_owner_cannot_pause_with_any_supervisor_id(client: TestClient, core: dict) -> None:
    """Owner-forge combos all fail: even naming the ADMIN as supervisor."""
    complaint = _lifecycle_to_pending(client, core)
    for supervisor in ("veo", "weo", "council", "region", "national", "admin"):
        response = client.post(
            f"/api/v1/complaints/{complaint['reference']}/pause-clock",
            headers=auth_header(client, core["users"]["veo"].phone),
            json={
                "reason": "Sababu ya kutosubiri vifaa vya maji.",
                "supervisor_user_id": core["users"][supervisor].id,
            },
        )
        assert response.status_code == 409, supervisor


# ---------------------------------------------------------------------------
# 9. Invalid / unauthorized assignment is rejected
# ---------------------------------------------------------------------------


def test_assignment_to_unknown_user_rejected(client: TestClient, core: dict) -> None:
    complaint = file_complaint(client, core)
    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"owner_user_id": 99999},
    )
    assert response.status_code == 422


def test_assignment_to_citizen_rejected(client: TestClient, core: dict) -> None:
    complaint = file_complaint(client, core)
    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"owner_user_id": core["users"]["citizen"].id},
    )
    assert response.status_code == 422


def test_assignment_to_auditor_rejected(client: TestClient, core: dict) -> None:
    complaint = file_complaint(client, core)
    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"owner_user_id": core["users"]["auditor"].id},
    )
    assert response.status_code == 422


def test_assignment_to_inactive_user_rejected(client: TestClient, core: dict, db: Session) -> None:
    complaint = file_complaint(client, core)
    veo = core["users"]["veo"]
    veo.is_active = False
    db.commit()
    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"owner_user_id": veo.id},
    )
    assert response.status_code == 422


def test_assignment_to_out_of_area_staff_rejected(client: TestClient, core: dict, db: Session) -> None:
    """A WEO from another ward cannot be assigned a complaint of this ward."""
    complaint = file_complaint(client, core)
    other_ward = Area(level=AreaLevel.WARD, code="WRD-2", name="Kikuyu Kusini",
                      parent_id=core["council_id"])
    db.add(other_ward)
    db.flush()
    foreign_weo = User(full_name="Walter Weo", phone="+255700000009",
                       role=UserRole.WEO, area_id=other_ward.id,
                       hashed_password=hash_password(TEST_PASSWORD))
    db.add(foreign_weo)
    db.commit()

    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"owner_user_id": foreign_weo.id},
    )
    assert response.status_code == 422
    # The complaint must remain unowned.
    complaint_row = db.query(Complaint).filter(
        Complaint.reference == complaint["reference"]
    ).one()
    assert complaint_row.assigned_to_id is None


def test_out_of_area_manager_cannot_assign(client: TestClient, core: dict, db: Session) -> None:
    """A manager whose scope does not cover the complaint cannot assign it."""
    complaint = file_complaint(client, core)
    other_ward = Area(level=AreaLevel.WARD, code="WRD-2", name="Kikuyu Kusini",
                      parent_id=core["council_id"])
    db.add(other_ward)
    db.flush()
    foreign_weo = User(full_name="Walter Weo", phone="+255700000009",
                       role=UserRole.WEO, area_id=other_ward.id,
                       hashed_password=hash_password(TEST_PASSWORD))
    db.add(foreign_weo)
    db.commit()

    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=auth_header(client, foreign_weo.phone),
        json={"owner_user_id": core["users"]["veo"].id},
    )
    assert response.status_code == 403
    complaint_row = db.query(Complaint).filter(
        Complaint.reference == complaint["reference"]
    ).one()
    assert complaint_row.assigned_to_id is None


# ---------------------------------------------------------------------------
# 10. Legitimate users keep working (regression guard)
# ---------------------------------------------------------------------------


def test_authorized_lifecycle_still_works(client: TestClient, core: dict) -> None:
    """The full verified-closure lifecycle for in-scope staff is intact."""
    complaint = _lifecycle_to_pending(client, core)
    reference = complaint["reference"]

    weo = auth_header(client, core["users"]["weo"].phone)
    detail = client.get(f"/api/v1/complaints/{reference}", headers=weo)
    assert detail.status_code == 200

    timeline = client.get(f"/api/v1/complaints/{reference}/timeline", headers=weo)
    assert timeline.status_code == 200
    assert timeline.json()["complaint"]["reference"] == reference

    verified = client.post(
        f"/api/v1/complaints/{reference}/verify",
        headers=weo,
        json={"method": "VILLAGE_TRUTH_NETWORK", "confirmed": True},
    )
    assert verified.status_code == 200
    assert verified.json()["status"] == "CLOSED_VERIFIED"

    reopened = client.post(
        f"/api/v1/complaints/{reference}/reopen",
        headers=weo,
        json={"reason": "Tatizo limerudi tena baada ya siku mbili."},
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "REOPENED"


def test_public_tracking_projection_is_safe(client: TestClient, core: dict) -> None:
    """/track works publicly but exposes no internal fields."""
    complaint = _lifecycle_to_pending(client, core)
    assigned_actions = client.get(
        "/api/v1/complaints/track",
        params={"reference": complaint["reference"], "phone": "+255710000001"},
    )
    assert assigned_actions.status_code == 200
    body = assigned_actions.json()
    assert body["status"] == "PENDING_VERIFICATION"
    for action in body["actions"]:
        # No staff actor names, internal notes or pause reasons leak.
        assert action["note"] == ""
        assert action["reason"] is None
        assert action["actor_name"] == "Mfumo"
        assert action["action"] in ("ASSIGN", "SUBMIT_OUTCOME")


def test_admin_and_national_retain_full_access(client: TestClient, core: dict) -> None:
    """National-level roles keep cross-area complaint access (no bypass)."""
    complaint = _lifecycle_to_pending(client, core)
    for phone_key in ("national", "admin", "auditor"):
        headers = auth_header(client, core["users"][phone_key].phone)
        detail = client.get(f"/api/v1/complaints/{complaint['reference']}", headers=headers)
        assert detail.status_code == 200, phone_key
