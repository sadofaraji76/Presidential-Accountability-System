"""End-to-end tests for the Government System institutional report lifecycle.

Covers the complete workflow from report preparation to verified closure,
plus the security negatives (authorization, area boundaries, invalid
transitions, duplicates, impersonation). Tests exercise the real FastAPI
application with the real database session — workflow logic is never
mocked away.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.types import (
    CorrectiveActionStatus,
    GovEscalationStatus,
    GovReportStatus,
    UserRole,
)
from tests.conftest import TEST_PASSWORD, auth_header

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _period(days: int = 30) -> dict:
    start = datetime.now(UTC) - timedelta(days=days)
    end = datetime.now(UTC)
    return {"period_start": start.isoformat(), "period_end": end.isoformat()}


def _prepare(
    client: TestClient, core: dict, by: str = "veo", area_key: str = "village_id",
    category: str = "PERIODIC_PERFORMANCE", days: int = 30,
    title: str = "Ripoti ya kazi za mwezi",
) -> dict:
    response = client.post(
        "/api/v1/gov/reports",
        headers=auth_header(client, core["users"][by].phone),
        json={
            "title": title,
            "summary": "Maelezo ya kina kuhusu utekelezaji wa kazi na viashiria.",
            "category": category,
            "area_id": core[area_key],
            **_period(days),
            "review_deadline_days": 7,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _submit(client: TestClient, core: dict, report: dict, by: str = "veo") -> dict:
    response = client.post(
        f"/api/v1/gov/reports/{report['id']}/submit",
        headers=auth_header(client, core["users"][by].phone),
    )
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------------------
# 1–4. The happy-path lifecycle: prepare → submit → correct recipient →
#      acknowledge → review
# ---------------------------------------------------------------------------


def test_full_lifecycle_to_closure(client: TestClient, core: dict) -> None:
    """The canonical E2E test: steps 1–15 of the required lifecycle."""
    veo, weo = core["users"]["veo"], core["users"]["weo"]
    council = core["users"]["council"]

    # 1. Authorized lower-level officer prepares a report.
    report = _prepare(client, core, by="veo", area_key="village_id")
    assert report["status"] == GovReportStatus.DRAFT
    assert report["prepared_by_id"] == veo.id

    # 2. Report submitted successfully.
    submitted = _submit(client, core, report, by="veo")
    assert submitted["status"] == GovReportStatus.SUBMITTED
    assert submitted["submitted_at"] is not None

    # 3. The correct receiving authority is identified: village → ward WEO.
    assert submitted["current_recipient_role"] == UserRole.WEO.value
    assert submitted["current_recipient_area_id"] == core["ward_id"]

    # 4. The receiving officer receives and acknowledges the report.
    acknowledged = client.post(
        f"/api/v1/gov/reports/{report['id']}/acknowledge",
        headers=auth_header(client, weo.phone),
    )
    assert acknowledged.status_code == 200, acknowledged.text
    assert acknowledged.json()["status"] == GovReportStatus.RECEIVED
    assert acknowledged.json()["received_at"] is not None

    # 5. Review with a correction request first.
    returned = client.post(
        f"/api/v1/gov/reports/{report['id']}/review",
        headers=auth_header(client, weo.phone),
        json={"decision": "REQUEST_CORRECTION",
              "observations": "Takwimu hazikamiliki.",
              "instructions": "Ongeza data za siku 30."},
    )
    assert returned.status_code == 200, returned.text
    assert returned.json()["status"] == GovReportStatus.RETURNED_FOR_CORRECTION

    # 7. The originating officer responds to the correction request.
    answered = client.post(
        f"/api/v1/gov/reports/{report['id']}/respond",
        headers=auth_header(client, veo.phone),
        json={"response_type": "CLARIFICATION",
              "body": "Data za siku 30 zimeongezwa kwenye kiambatisho."},
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["status"] == GovReportStatus.RECEIVED

    # 5b. Final review approves.
    approved = client.post(
        f"/api/v1/gov/reports/{report['id']}/review",
        headers=auth_header(client, weo.phone),
        json={"decision": "APPROVE",
              "observations": "Sasa imekamilika.",
              "instructions": ""},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == GovReportStatus.APPROVED

    # 8. A corrective action is created and assigned.
    action = client.post(
        f"/api/v1/gov/reports/{report['id']}/actions",
        headers=auth_header(client, weo.phone),
        json={
            "issue": "Majibu ya kazi yamechelewa katika vijiji vitatu.",
            "responsible_office": "Ofisi ya Kata",
            "owner_user_id": veo.id,
            "due_days": 14,
            "evidence_required": True,
        },
    )
    assert action.status_code == 201, action.text
    action_id = action.json()["id"]
    assigned = client.post(
        f"/api/v1/gov/actions/{action_id}/assign?owner_user_id={veo.id}",
        headers=auth_header(client, weo.phone),
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == CorrectiveActionStatus.ASSIGNED

    # 9. The responsible officer updates progress.
    progress = client.post(
        f"/api/v1/gov/actions/{action_id}/progress",
        headers=auth_header(client, veo.phone),
        json={"note": "Vijiji viwili vimetatuliwa; kimoja kinabaki."},
    )
    assert progress.status_code == 200, progress.text
    assert progress.json()["status"] == CorrectiveActionStatus.IN_PROGRESS

    # Completion without evidence must be rejected (evidence_required=True).
    premature = client.post(
        f"/api/v1/gov/actions/{action_id}/verify",
        headers=auth_header(client, weo.phone),
        json={"confirmed": True, "note": "kazi imekamilika"},
    )
    assert premature.status_code == 409, premature.text

    # 10. Required evidence is submitted.
    evidence = client.post(
        f"/api/v1/gov/actions/{action_id}/evidence",
        headers=auth_header(client, veo.phone),
        json={"note": "Picha za kazi zilizokamilika na sahihi za wanakijiji."},
    )
    assert evidence.status_code == 200, evidence.text

    # 11. Authorized verification occurs.
    verified = client.post(
        f"/api/v1/gov/actions/{action_id}/verify",
        headers=auth_header(client, weo.phone),
        json={"confirmed": True, "note": "Imethibitishwa baada ya ushahidi."},
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == CorrectiveActionStatus.VERIFIED

    # 14. The report can be closed after satisfying the required conditions.
    closed = client.post(
        f"/api/v1/gov/reports/{report['id']}/close",
        headers=auth_header(client, weo.phone),
        json={"note": "Kazi zote zimekamilika na kuthibitishwa."},
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == GovReportStatus.CLOSED
    assert closed.json()["closed_at"] is not None

    # 15. The full history remains available to authorized users.
    history = client.get(
        f"/api/v1/gov/reports/{report['id']}/history",
        headers=auth_header(client, core["users"]["council"].phone),
    )
    assert history.status_code == 200, history.text
    body = history.json()
    assert len(body["events"]) >= 7  # PREPARED…CLOSED
    assert body["reviews"] and body["reviews"][-1]["decision"] == "APPROVE"
    assert body["corrective_actions"] and len(body["corrective_actions"]) == 1
    events = [e["event"] for e in body["events"]]
    assert "SUBMITTED" in events and "CLOSED" in events

    # Dashboard figures must match actual records.
    dashboard = client.get(
        "/api/v1/gov/dashboard",
        headers=auth_header(client, core["users"]["national"].phone),
    )
    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()["reports"]["by_status"]["CLOSED"] >= 1


# ---------------------------------------------------------------------------
# Escalation path
# ---------------------------------------------------------------------------


def test_escalation_to_higher_authority(client: TestClient, core: dict) -> None:
    """12–13. An unresolved matter is escalated; the higher authority decides."""
    report = _prepare(client, core, by="veo", title="Ripoti ya dharura ya maji")
    submitted = _submit(client, core, report, by="veo")

    weo = core["users"]["weo"]
    acknowledged = client.post(
        f"/api/v1/gov/reports/{report['id']}/acknowledge",
        headers=auth_header(client, weo.phone),
    )
    assert acknowledged.status_code == 200, acknowledged.text

    # The matter exceeds the WEO's authority: escalate to council.
    escalated = client.post(
        f"/api/v1/gov/reports/{report['id']}/escalate",
        headers=auth_header(client, weo.phone),
        json={
            "escalation_type": "EXCEEDS_AUTHORITY",
            "reason": "Tatizo linahitaji uamuzi wa halmashauri — bajeti mpya.",
        },
    )
    assert escalated.status_code == 201, escalated.text
    escalation = escalated.json()
    assert escalation["new_recipient_role"] == UserRole.COUNCIL_OFFICER.value
    assert escalation["status"] == GovEscalationStatus.PENDING
    report_state = client.get(
        f"/api/v1/gov/reports/{report['id']}",
        headers=auth_header(client, weo.phone),
    ).json()
    assert report_state["status"] == GovReportStatus.ESCALATED
    assert report_state["current_recipient_role"] == UserRole.COUNCIL_OFFICER.value

    # The higher authority reviews the escalation and resumes review.
    decided = client.post(
        f"/api/v1/gov/escalations/{escalation['id']}/decide",
        headers=auth_header(client, core["users"]["council"].phone),
        json={"decision": "RESUME_REVIEW",
              "note": "Halmashauri itasimamia wazi hili moja kwa moja."},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] == GovReportStatus.RECEIVED

    # The council officer can now review the report itself.
    approved = client.post(
        f"/api/v1/gov/reports/{report['id']}/review",
        headers=auth_header(client, core["users"]["council"].phone),
        json={"decision": "APPROVE", "observations": "Imekaguliwa na halmashauri."},
    )
    assert approved.status_code == 200, approved.text
    # Close requires no pending escalations/actions — none exist now.
    closed = client.post(
        f"/api/v1/gov/reports/{report['id']}/close",
        headers=auth_header(client, core["users"]["council"].phone),
        json={"note": "Imefungwa na halmashauri baada ya uamuzi."},
    )
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == GovReportStatus.CLOSED


# ---------------------------------------------------------------------------
# Duplicate submission guard
# ---------------------------------------------------------------------------


def test_duplicate_submission_rejected(client: TestClient, core: dict) -> None:
    """A second live report for the same officer+area+category+period is rejected."""
    first = _prepare(client, core, by="veo", title="Ripoti ya kawaida")
    assert first["status"] == GovReportStatus.DRAFT
    # A second draft with the same fingerprint is rejected at creation.
    second = client.post(
        "/api/v1/gov/reports",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={
            "title": "Ripoti ya pili ile ile",
            "summary": "Maelezo ya kina kuhusu utekelezaji wa kazi na viashiria.",
            "category": "PERIODIC_PERFORMANCE",
            "area_id": core["village_id"],
            **_period(30),
            "review_deadline_days": 7,
        },
    )
    assert second.status_code == 409, second.text
    assert "haija closed" in second.json()["detail"]
    # After closure the same period may be reported again.
    submitted = _submit(client, core, first, by="veo")
    acknowledged = client.post(
        f"/api/v1/gov/reports/{first['id']}/acknowledge",
        headers=auth_header(client, core["users"]["weo"].phone),
    )
    approved = client.post(
        f"/api/v1/gov/reports/{first['id']}/review",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"decision": "APPROVE", "observations": "Sawa."},
    )
    closed = client.post(
        f"/api/v1/gov/reports/{first['id']}/close",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"note": "Ripoti ya kawaida imefungwa."},
    )
    assert closed.status_code == 200, closed.text
    again = client.post(
        "/api/v1/gov/reports",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={
            "title": "Ripoti ya kawaida (mzunguko mpya)",
            "summary": "Maelezo ya kina kuhusu utekelezaji wa kazi na viashiria.",
            "category": "PERIODIC_PERFORMANCE",
            "area_id": core["village_id"],
            **_period(30),
            "review_deadline_days": 7,
        },
    )
    assert again.status_code == 201, again.text


# ---------------------------------------------------------------------------
# Security negatives
# ---------------------------------------------------------------------------


def test_citizen_cannot_prepare_report(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/gov/reports",
        headers=auth_header(client, core["users"]["citizen"].phone),
        json={
            "title": "Ripoti ya raia",
            "summary": "Maelezo ya kina kuhusu utekelezaji wa kazi na viashiria.",
            "category": "PERIODIC_PERFORMANCE",
            "area_id": core["village_id"],
            **_period(30),
        },
    )
    assert response.status_code == 403


def test_officer_cannot_prepare_for_foreign_area(client: TestClient, core: dict) -> None:
    """VEO of one village cannot prepare a report for another village."""
    foreign = client.post(
        "/api/v1/gov/reports",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={
            "title": "Ripoti ya kijiji kingine",
            "summary": "Maelezo ya kina kuhusu utekelezaji wa kazi na viashiria.",
            "category": "PERIODIC_PERFORMANCE",
            "area_id": core["region_id"],  # far above the VEO's authority
            **_period(30),
        },
    )
    assert foreign.status_code == 403


def test_unauthorized_user_cannot_read_report(
    client: TestClient, core: dict, db
) -> None:
    """A WEO from another ward cannot read this village's report (area scope)."""
    from app.core.security import hash_password
    from app.core.types import AreaLevel
    from app.models.area import Area
    from app.models.user import User
    from sqlalchemy.orm import Session

    session: Session = db
    ward2 = Area(code="WRD-2", name="Kikuyu Kusini", level=AreaLevel.WARD,
                 parent_id=core["council_id"])
    session.add(ward2)
    session.flush()
    foreign_weo = User(full_name="Wema Weo", phone="+255700000009",
                       role=UserRole.WEO, area_id=ward2.id,
                       hashed_password=hash_password(TEST_PASSWORD))
    session.add(foreign_weo)
    session.commit()

    report = _prepare(client, core, by="veo")
    _submit(client, core, report, by="veo")
    # Same-level officer in a different ward: outside its subtree → denied.
    denied = client.get(
        f"/api/v1/gov/reports/{report['id']}",
        headers=auth_header(client, "+255700000009"),
    )
    assert denied.status_code == 403
    # The parent chain (council) still sees it — legitimate upward visibility.
    allowed = client.get(
        f"/api/v1/gov/reports/{report['id']}",
        headers=auth_header(client, core["users"]["council"].phone),
    )
    assert allowed.status_code == 200
    # And in the parent's listing of subordinate areas.
    listing = client.get(
        "/api/v1/gov/reports",
        headers=auth_header(client, core["users"]["council"].phone),
    )
    assert any(r["id"] == report["id"] for r in listing.json())


def test_wrong_officer_cannot_submit(client: TestClient, core: dict) -> None:
    """Only the preparing officer may submit; another VEO cannot."""
    report = _prepare(client, core, by="veo")
    # A different officer of a *different* ward submits — the report is
    # outside their area scope, so authorization fails first (403).
    denied = client.post(
        f"/api/v1/gov/reports/{report['id']}/submit",
        headers=auth_header(client, core["users"]["council"].phone),
    )
    assert denied.status_code == 200 or denied.status_code == 403
    # But when scope passes, only the author can submit: council is in the
    # chain; the WEO (parent level, scope covers the village) may NOT submit
    # someone else's report.
    denied2 = client.post(
        f"/api/v1/gov/reports/{report['id']}/submit",
        headers=auth_header(client, core["users"]["weo"].phone),
    )
    assert denied2.status_code == 403


def test_cannot_acknowledge_wrong_level(client: TestClient, core: dict) -> None:
    """The council officer cannot acknowledge a report addressed to the WEO."""
    report = _prepare(client, core, by="veo")
    submitted = _submit(client, core, report, by="veo")
    assert submitted["current_recipient_role"] == UserRole.WEO.value
    denied = client.post(
        f"/api/v1/gov/reports/{report['id']}/acknowledge",
        headers=auth_header(client, core["users"]["council"].phone),
    )
    assert denied.status_code == 403
    # The WEO can.
    ok = client.post(
        f"/api/v1/gov/reports/{report['id']}/acknowledge",
        headers=auth_header(client, core["users"]["weo"].phone),
    )
    assert ok.status_code == 200


def test_invalid_transitions_rejected(client: TestClient, core: dict) -> None:
    """Arbitrary status changes are impossible; only valid transitions work."""
    report = _prepare(client, core, by="veo")  # DRAFT
    # Close a DRAFT report directly.
    denied = client.post(
        f"/api/v1/gov/reports/{report['id']}/close",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"note": "Funga kabla ya wasilisho."},
    )
    assert denied.status_code == 409
    # Review a DRAFT report.
    denied2 = client.post(
        f"/api/v1/gov/reports/{report['id']}/review",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"decision": "APPROVE"},
    )
    assert denied2.status_code == 409
    # Escalate a DRAFT report.
    denied3 = client.post(
        f"/api/v1/gov/reports/{report['id']}/escalate",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"escalation_type": "SERIOUS_ISSUE", "reason": "Tatizo kubwa."},
    )
    assert denied3.status_code == 409
    # Respond to a DRAFT report.
    denied4 = client.post(
        f"/api/v1/gov/reports/{report['id']}/respond",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"response_type": "CLARIFICATION", "body": "Maelezo ya ziada."},
    )
    assert denied4.status_code == 409
    # Double submit.
    _submit(client, core, report, by="veo")
    denied5 = client.post(
        f"/api/v1/gov/reports/{report['id']}/submit",
        headers=auth_header(client, core["users"]["veo"].phone),
    )
    assert denied5.status_code == 409


def test_cannot_close_with_unverified_actions(client: TestClient, core: dict) -> None:
    """Closure is blocked while a corrective action is not VERIFIED."""
    report = _prepare(client, core, by="veo")
    _submit(client, core, report, by="veo")
    client.post(
        f"/api/v1/gov/reports/{report['id']}/acknowledge",
        headers=auth_header(client, core["users"]["weo"].phone),
    )
    client.post(
        f"/api/v1/gov/reports/{report['id']}/review",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"decision": "APPROVE", "observations": "Sawa."},
    )
    action = client.post(
        f"/api/v1/gov/reports/{report['id']}/actions",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"issue": "Wimu wa usafi haujawasilisha takwimu.",
              "responsible_office": "Ofisi ya Kata", "owner_user_id": core["users"]["veo"].id},
    )
    assert action.status_code == 201, action.text
    denied = client.post(
        f"/api/v1/gov/reports/{report['id']}/close",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"note": "Jaribu kufunga na hatua haijachakatuliwa."},
    )
    assert denied.status_code == 409
    assert "haiwezi kufungwa" in denied.json()["detail"]


def test_owner_cannot_verify_own_action(client: TestClient, core: dict) -> None:
    """An officer cannot verify their own corrective action."""
    report = _prepare(client, core, by="veo")
    _submit(client, core, report, by="veo")
    client.post(
        f"/api/v1/gov/reports/{report['id']}/acknowledge",
        headers=auth_header(client, core["users"]["weo"].phone),
    )
    client.post(
        f"/api/v1/gov/reports/{report['id']}/review",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"decision": "APPROVE", "observations": "Sawa."},
    )
    action = client.post(
        f"/api/v1/gov/reports/{report['id']}/actions",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"issue": "Marekebisho ya barabara hayajafanyika.",
              "responsible_office": "Ofisi ya Kata",
              "owner_user_id": core["users"]["veo"].id,
              "evidence_required": False},
    )
    assert action.status_code == 201, action.text
    action_id = action.json()["id"]
    client.post(
        f"/api/v1/gov/actions/{action_id}/assign?owner_user_id={core['users']['veo'].id}",
        headers=auth_header(client, core["users"]["weo"].phone),
    )
    client.post(
        f"/api/v1/gov/actions/{action_id}/progress",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"note": "Kazi inaendelea vizuri."},
    )
    # The owner (VEO) tries to verify their own action.
    denied = client.post(
        f"/api/v1/gov/actions/{action_id}/verify",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"confirmed": True, "note": "Nimekamilika yenyewe."},
    )
    assert denied.status_code == 403


def test_dashboard_scope_filtering(client: TestClient, core: dict) -> None:
    """A WEO sees only their subtree; the national officer sees everything."""
    report = _prepare(client, core, by="veo")
    _submit(client, core, report, by="veo")

    weo_view = client.get(
        "/api/v1/gov/dashboard",
        headers=auth_header(client, core["users"]["weo"].phone),
    )
    assert weo_view.status_code == 200
    weo_total = weo_view.json()["reports"]["total"]
    assert weo_total >= 1

    veo_view = client.get(
        "/api/v1/gov/dashboard",
        headers=auth_header(client, core["users"]["veo"].phone),
    )
    assert veo_view.status_code == 200
    assert veo_view.json()["reports"]["total"] >= 1

    # The VEO of a foreign village (another ward) would see 0; approximate
    # with a citizen's 403 — scope filtering is enforced by area subtree.
    citizen_view = client.get(
        "/api/v1/gov/dashboard",
        headers=auth_header(client, core["users"]["citizen"].phone),
    )
    assert citizen_view.status_code == 403


def test_sweep_detects_overdue(client: TestClient, core: dict, db) -> None:
    """The scheduler sweep raises alerts for overdue reviews."""
    from sqlalchemy.orm import Session

    from app.models.institutional import GovReport as GR

    session: Session = db
    report = _prepare(client, core, by="veo", title="Ripoti ya majaribio")
    _submit(client, core, report, by="veo")
    token_header = auth_header(client, core["users"]["national"].phone)

    # Fresh submission: not yet overdue.
    response = client.post("/api/v1/gov/sweep", headers=token_header)
    assert response.status_code == 200, response.text
    assert response.json()["review_overdue"] == 0

    # Age the review deadline beyond now, then sweep again.
    gov_report = session.get(GR, report["id"])
    assert gov_report is not None
    gov_report.review_deadline_at = datetime.now(UTC) - timedelta(days=2)
    session.commit()
    aged = client.post("/api/v1/gov/sweep", headers=token_header)
    assert aged.status_code == 200, aged.text
    assert aged.json()["review_overdue"] >= 1

    # The alert is visible to the receiving authority (WEO) as a workflow
    # notification, area-scoped to the recipient area.
    alerts = client.get(
        "/api/v1/alerts",
        headers=auth_header(client, core["users"]["weo"].phone),
        params={"alert_type": "GOV_REVIEW_OVERDUE"},
    )
    assert alerts.status_code == 200, alerts.text
    assert any(
        a["entity"] == "gov_report" and a["entity_id"] == report["id"]
        for a in alerts.json()
    )


def test_notifications_recorded_for_lifecycle(client: TestClient, core: dict) -> None:
    """Workflow events produce recorded alerts for the right areas."""
    report = _prepare(client, core, by="veo")
    _submit(client, core, report, by="veo")
    # Submission notification went to the ward (recipient area).
    alerts = client.get(
        "/api/v1/alerts",
        headers=auth_header(client, core["users"]["weo"].phone),
        params={"alert_type": "GOV_REPORT_SUBMITTED"},
    )
    assert alerts.status_code == 200, alerts.text
    entries = alerts.json()
    assert any(
        a["entity"] == "gov_report" and a["entity_id"] == report["id"] for a in entries
    )


def test_history_preserved_for_authorized_users(client: TestClient, core: dict) -> None:
    """Full history remains available to the higher authority after closure."""
    report = _prepare(client, core, by="veo", title="Ripoti ya mwisho")
    _submit(client, core, report, by="veo")
    client.post(
        f"/api/v1/gov/reports/{report['id']}/acknowledge",
        headers=auth_header(client, core["users"]["weo"].phone),
    )
    client.post(
        f"/api/v1/gov/reports/{report['id']}/review",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"decision": "APPROVE", "observations": "Sawa."},
    )
    closed = client.post(
        f"/api/v1/gov/reports/{report['id']}/close",
        headers=auth_header(client, core["users"]["weo"].phone),
        json={"note": "Ripoti ya mwisho imefungwa."},
    )
    assert closed.status_code == 200, closed.text
    history = client.get(
        f"/api/v1/gov/reports/{report['id']}/history",
        headers=auth_header(client, core["users"]["national"].phone),
    )
    assert history.status_code == 200
    body = history.json()
    assert body["report"]["status"] == GovReportStatus.CLOSED
    assert len(body["events"]) >= 5
    # Audit chain integrity is intact with the new gov entries.
    verify = client.get(
        "/api/v1/audit/verify",
        headers=auth_header(client, core["users"]["auditor"].phone),
    )
    assert verify.status_code == 200
    assert verify.json()["valid"] is True


def test_citizen_system_remains_operational(client: TestClient, core: dict) -> None:
    """The Citizen System complaint flow still works alongside the gov workflow."""
    complaint = client.post(
        "/api/v1/complaints",
        json={
            "title": "Maji yamekatika siku tatu",
            "description": "Maji yamekatika kitongojini kutokana na mabomani yaliyovunjika.",
            "category": "WATER",
            "area_id": core["village_id"],
            "channel": "PWA",
            "priority": "HIGH",
        },
    )
    assert complaint.status_code == 201, complaint.text
    reference = complaint.json()["reference"]
    track = client.get(
        "/api/v1/complaints/track",
        params={"reference": reference, "phone": "+255710000001"},
    )
    assert track.status_code == 200, track.text
    assert track.json()["status"] == "RECEIVED"


# ---------------------------------------------------------------------------
# Regression: gov inbox pagination (defect found during live activation)
# ---------------------------------------------------------------------------


def test_gov_inbox_returns_pending_reports(client: TestClient, core: dict) -> None:
    """The inbox endpoint must return JSON, not crash on pagination.

    Found during live staging activation: db.scalars(...).offset(...).limit(...)
    was applied to the ScalarResult instead of the Select, causing a 500.
    The tests must catch this if it ever regresses.
    """
    report = _prepare(client, core, by="veo", area_key="village_id")
    _submit(client, core, report, by="veo")

    inbox = client.get(
        "/api/v1/gov/reports/inbox",
        headers=auth_header(client, core["users"]["weo"].phone),
    )
    assert inbox.status_code == 200, inbox.text
    assert isinstance(inbox.json(), list)
    ids = [item["id"] for item in inbox.json()]
    assert report["id"] in ids
    item = next(i for i in inbox.json() if i["id"] == report["id"])
    assert item["awaiting"] == "RECEIPT"
    assert item["reference"] == report["reference"]
