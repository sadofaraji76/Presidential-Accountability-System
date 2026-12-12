"""Government System endpoints — the complete institutional report lifecycle.

Security rules (deny by default, following Patch A conventions):

* Every read/write first checks the caller's area scope covers the report's
  area (subtree visibility); national-level roles (ADMIN) retain unrestricted
  access. Specialized institutions (POLICE, AUDITOR) access reports through
  referrals/escalations recorded against them, not the reporting chain.
* Workflow authority is validated server-side: the current receiving
  authority is derived from the report's state and hierarchy, never from
  client input. The acting user is the authenticated token subject.
* Status transitions are validated by the service layer; generic update
  endpoints only work on DRAFT reports, never on live workflow state.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.hashchain import record_audit
from app.core.types import (
    CorrectiveActionStatus,
    GovEscalationStatus,
    GovReportStatus,
    UserRole,
)
from app.db.session import get_db
from app.models.institutional import (
    GovCorrectiveAction,
    GovEscalation,
    GovReport,
    GovReportEvent,
    GovResponse,
    GovReview,
)
from app.models.user import User
from app.schemas.gov import (
    GovActionCreateIn,
    GovActionEvidenceIn,
    GovActionOut,
    GovActionProgressIn,
    GovActionVerifyIn,
    GovCloseIn,
    GovEscalateIn,
    GovEscalationDecisionIn,
    GovEscalationOut,
    GovEventOut,
    GovReportCreate,
    GovReportOut,
    GovReportUpdate,
    GovRespondIn,
    GovResponseOut,
    GovReviewIn,
    GovReviewOut,
)
from app.services import gov as svc
from app.services.areas import subtree_ids, visible_area_ids

router = APIRouter(prefix="/gov", tags=["government"])

# Roles that may operate the government workflow at all.
GOV_STAFF = (
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.POLICE,
    UserRole.AUDITOR,
    UserRole.ADMIN,
)

# Roles that may read reports within their area scope (all gov staff).
GOV_READERS = GOV_STAFF


def _actor_label(user: User) -> str:
    return f"{getattr(user.role, 'value', user.role)}:{user.full_name}"


def _get_report(db: Session, report_id: int) -> GovReport:
    report = db.get(GovReport, report_id)
    if report is None:
        raise HTTPException(404, "Ripoti haipo.")
    return report


def _get_authorized_report(
    db: Session, current: User, report_id: int, *, action: str
) -> GovReport:
    """Fetch a report and enforce area-based authorization (deny by default).

    POLICE/AUDITOR access is legitimate when a referral or escalation names
    them; it is granted read access within its own area scope like other
    staff. The chain itself (submit/review) stays with the chain roles.
    """
    if current.role not in GOV_STAFF:
        raise HTTPException(403, f"Huna ruhusa ya {action} ripoti za taasisi.")
    report = _get_report(db, report_id)
    scope = visible_area_ids(db, current)
    if scope is not None and report.area_id not in scope:
        raise HTTPException(403, "Ripoti iko nje ya eneo lako la mamlaka.")
    return report


def _require_workflow_role(current: User) -> None:
    if current.role not in (svc.GOV_MANAGERS):
        raise HTTPException(403, "Huenda hii ni kazi ya msimamizi wa serikali.")


def _get_action(db: Session, action_id: int) -> GovCorrectiveAction:
    action = db.get(GovCorrectiveAction, action_id)
    if action is None:
        raise HTTPException(404, "Hatua haipo.")
    return action


# ---------------------------------------------------------------------------
# Stage A/B — prepare and submit
# ---------------------------------------------------------------------------


@router.post("/reports", response_model=GovReportOut, status_code=201)
def prepare_report(
    payload: GovReportCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovReport:
    _require_workflow_role(current)
    try:
        return svc.create_report(
            db,
            actor=current,
            title=payload.title,
            summary=payload.summary,
            category=payload.category,
            area_id=payload.area_id,
            period_start=payload.period_start,
            period_end=payload.period_end,
            review_deadline_days=payload.review_deadline_days,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None


@router.get("/reports", response_model=list[GovReportOut])
def list_reports(
    status: GovReportStatus | None = None,
    area_id: int | None = None,
    prepared_by: int | None = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[GovReport]:
    if current.role not in GOV_READERS:
        raise HTTPException(403, "Hakuna ruhusa ya kusoma ripoti.")
    q = select(GovReport)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(GovReport.area_id.in_(scope))
    if status is not None:
        q = q.where(GovReport.status == status)
    if area_id is not None:
        q = q.where(GovReport.area_id == area_id)
    if prepared_by is not None:
        q = q.where(GovReport.prepared_by_id == prepared_by)
    return list(db.scalars(q.order_by(GovReport.id.desc()).offset(offset).limit(limit)))


@router.get("/reports/inbox")
def report_inbox(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[dict]:
    """Reports awaiting action by the current receiving authority (me)."""
    if current.role not in GOV_READERS:
        raise HTTPException(403, "Hakuna ruhusa ya kusoma inbox.")
    q = select(GovReport)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(GovReport.area_id.in_(scope))
    q = q.where(
        GovReport.status.in_((GovReportStatus.SUBMITTED, GovReportStatus.RECEIVED)),
        GovReport.current_recipient_role == getattr(current.role, "value", current.role),
    )
    if current.role not in (UserRole.ADMIN, UserRole.NATIONAL_OFFICER, UserRole.AUDITOR):
        # Chain roles see only the reports addressed to their own area.
        if current.area_id is not None:
            q = q.where(GovReport.current_recipient_area_id == current.area_id)
    reports = list(db.scalars(q.order_by(GovReport.id.desc())
                              .offset(0).limit(200)))
    return [
        {
            "id": r.id,
            "reference": r.reference,
            "title": r.title,
            "status": r.status.value,
            "area_id": r.area_id,
            "submitted_at": r.submitted_at,
            "review_deadline_at": r.review_deadline_at,
            "awaiting": "RECEIPT" if r.status == GovReportStatus.SUBMITTED else "REVIEW",
        }
        for r in reports
    ]


@router.get("/reports/{report_id}", response_model=GovReportOut)
def get_report(
    report_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovReport:
    return _get_authorized_report(db, current, report_id, action="kuona")


@router.patch("/reports/{report_id}", response_model=GovReportOut)
def edit_draft(
    report_id: int,
    payload: GovReportUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovReport:
    report = _get_authorized_report(db, current, report_id, action="kuboresha")
    try:
        return svc.update_draft(
            db, actor=current, report=report,
            title=payload.title, summary=payload.summary,
            review_deadline_days=payload.review_deadline_days,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/reports/{report_id}/submit", response_model=GovReportOut)
def submit_report(
    report_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovReport:
    report = _get_authorized_report(db, current, report_id, action="kuwasilisha")
    try:
        return svc.submit_report(db, actor=current, report=report)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


# ---------------------------------------------------------------------------
# Stage D/E — receipt and review
# ---------------------------------------------------------------------------


@router.post("/reports/{report_id}/acknowledge", response_model=GovReportOut)
def acknowledge_report(
    report_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovReport:
    report = _get_authorized_report(db, current, report_id, action="kupokea")
    try:
        return svc.acknowledge_receipt(db, actor=current, report=report)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/reports/{report_id}/review", response_model=GovReportOut)
def review_report(
    report_id: int,
    payload: GovReviewIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovReport:
    report = _get_authorized_report(db, current, report_id, action="kukagua")
    try:
        return svc.submit_review(
            db, actor=current, report=report,
            decision=payload.decision, observations=payload.observations,
            instructions=payload.instructions, referral_target=payload.referral_target,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


# ---------------------------------------------------------------------------
# Stage F — response to correction; corrective actions
# ---------------------------------------------------------------------------


@router.post("/reports/{report_id}/respond", response_model=GovReportOut)
def respond_report(
    report_id: int,
    payload: GovRespondIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovReport:
    report = _get_authorized_report(db, current, report_id, action="kujibu")
    try:
        return svc.respond_to_correction(
            db, actor=current, report=report,
            response_type=payload.response_type, body=payload.body,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/reports/{report_id}/actions", response_model=GovActionOut, status_code=201)
def add_action(
    report_id: int,
    payload: GovActionCreateIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovCorrectiveAction:
    report = _get_authorized_report(db, current, report_id, action="kuongeza hatua")
    try:
        return svc.create_action(
            db, actor=current, report=report,
            issue=payload.issue, instruction=payload.instruction,
            responsible_office=payload.responsible_office,
            owner_user_id=payload.owner_user_id, due_days=payload.due_days,
            evidence_required=payload.evidence_required,
            requires_independent_verification=payload.requires_independent_verification,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.get("/reports/{report_id}/actions", response_model=list[GovActionOut])
def list_actions(
    report_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[GovCorrectiveAction]:
    report = _get_authorized_report(db, current, report_id, action="kuona hatua")
    return list(db.scalars(
        select(GovCorrectiveAction).where(GovCorrectiveAction.report_id == report.id)
        .order_by(GovCorrectiveAction.id)
    ))


@router.post("/actions/{action_id}/assign", response_model=GovActionOut)
def assign_action(
    action_id: int,
    owner_user_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovCorrectiveAction:
    action = _get_action(db, action_id)
    report = _get_authorized_report(db, current, action.report_id, action="kugawa hatua")
    owner = db.get(User, owner_user_id)
    if owner is None:
        raise HTTPException(404, "Mmiliki hayupo.")
    try:
        return svc.assign_action(db, actor=current, action=action, owner=owner)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/actions/{action_id}/progress", response_model=GovActionOut)
def record_progress(
    action_id: int,
    payload: GovActionProgressIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovCorrectiveAction:
    action = _get_action(db, action_id)
    _get_authorized_report(db, current, action.report_id, action="kusasisha hatua")
    try:
        return svc.update_progress(db, actor=current, action=action, note=payload.note)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/actions/{action_id}/evidence", response_model=GovActionOut)
def submit_evidence(
    action_id: int,
    payload: GovActionEvidenceIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovCorrectiveAction:
    action = _get_action(db, action_id)
    _get_authorized_report(db, current, action.report_id, action="kutuma ushahidi")
    try:
        return svc.submit_evidence(db, actor=current, action=action, note=payload.note)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/actions/{action_id}/verify", response_model=GovActionOut)
def verify_action(
    action_id: int,
    payload: GovActionVerifyIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovCorrectiveAction:
    action = _get_action(db, action_id)
    _get_authorized_report(db, current, action.report_id, action="kuthibitisha hatua")
    try:
        return svc.verify_action(
            db, actor=current, action=action,
            confirmed=payload.confirmed, note=payload.note,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


# ---------------------------------------------------------------------------
# Stage H — escalation
# ---------------------------------------------------------------------------


@router.post("/reports/{report_id}/escalate", response_model=GovEscalationOut, status_code=201)
def escalate_report(
    report_id: int,
    payload: GovEscalateIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovEscalation:
    report = _get_authorized_report(db, current, report_id, action="kurufusha")
    try:
        return svc.escalate(
            db, actor=current, report=report,
            escalation_type=payload.escalation_type, reason=payload.reason,
            evidence_hash=payload.evidence_hash,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.get("/reports/{report_id}/escalations", response_model=list[GovEscalationOut])
def list_escalations(
    report_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[GovEscalation]:
    report = _get_authorized_report(db, current, report_id, action="kuona kurufushwa")
    return list(db.scalars(
        select(GovEscalation).where(GovEscalation.report_id == report.id)
        .order_by(GovEscalation.id)
    ))


@router.post("/escalations/{escalation_id}/decide", response_model=GovReportOut)
def decide_escalation(
    escalation_id: int,
    payload: GovEscalationDecisionIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovReport:
    escalation = db.get(GovEscalation, escalation_id)
    if escalation is None:
        raise HTTPException(404, "Kurufushwa haipo.")
    report = _get_authorized_report(db, current, escalation.report_id, action="kuamua")
    try:
        return svc.decide_escalation(
            db, actor=current, escalation=escalation,
            decision=payload.decision.value, note=payload.note,
        )
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


# ---------------------------------------------------------------------------
# Stage I — closure; full history
# ---------------------------------------------------------------------------


@router.post("/reports/{report_id}/close", response_model=GovReportOut)
def close_report(
    report_id: int,
    payload: GovCloseIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> GovReport:
    report = _get_authorized_report(db, current, report_id, action="kufunga")
    try:
        return svc.close_report(db, actor=current, report=report, note=payload.note)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.get("/reports/{report_id}/history")
def report_history(
    report_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Complete lifecycle history: events, reviews, responses, actions, escalations."""
    report = _get_authorized_report(db, current, report_id, action="kuona historia")
    events = list(db.scalars(
        select(GovReportEvent).where(GovReportEvent.report_id == report.id)
        .order_by(GovReportEvent.id)
    ))
    reviews = list(db.scalars(
        select(GovReview).where(GovReview.report_id == report.id).order_by(GovReview.id)
    ))
    responses = list(db.scalars(
        select(GovResponse).where(GovResponse.report_id == report.id)
        .order_by(GovResponse.id)
    ))
    actions = list(db.scalars(
        select(GovCorrectiveAction).where(GovCorrectiveAction.report_id == report.id)
        .order_by(GovCorrectiveAction.id)
    ))
    escalations = list(db.scalars(
        select(GovEscalation).where(GovEscalation.report_id == report.id)
        .order_by(GovEscalation.id)
    ))
    return {
        "report": GovReportOut.model_validate(report).model_dump(mode="json"),
        "events": [GovEventOut.model_validate(e).model_dump(mode="json") for e in events],
        "reviews": [GovReviewOut.model_validate(r).model_dump(mode="json") for r in reviews],
        "responses": [
            GovResponseOut.model_validate(r).model_dump(mode="json") for r in responses
        ],
        "corrective_actions": [
            GovActionOut.model_validate(a).model_dump(mode="json") for a in actions
        ],
        "escalations": [
            GovEscalationOut.model_validate(e).model_dump(mode="json")
            for e in escalations
        ],
    }


# ---------------------------------------------------------------------------
# Dashboards — real record counts, scope-filtered (never decorative)
# ---------------------------------------------------------------------------


@router.get("/dashboard")
def gov_dashboard(
    area_id: int | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Workflow status counts for the caller's authorized scope.

    Every figure is computed from the actual gov_reports /
    gov_corrective_actions / gov_escalations rows inside the caller's
    subtree — there is no cached or invented number. Lower-level officers
    see only their subtree; national-level roles see everything.
    """
    if current.role not in GOV_STAFF:
        raise HTTPException(403, "Dashboard ni ya watumishi wa serikali.")
    scope = visible_area_ids(db, current)
    reports_q = select(GovReport)
    if scope is not None:
        reports_q = reports_q.where(GovReport.area_id.in_(scope))
    if area_id is not None:
        if scope is not None and area_id not in scope:
            raise HTTPException(403, "Eneo liko nje ya mamlaka yako.")
        reports_q = reports_q.where(GovReport.area_id == area_id)
    reports = list(db.scalars(reports_q))
    report_ids = [r.id for r in reports]
    actions_q = select(GovCorrectiveAction)
    if report_ids:
        actions_q = actions_q.where(GovCorrectiveAction.report_id.in_(report_ids))
    else:
        actions_q = actions_q.where(GovCorrectiveAction.id < 0)
    actions = list(db.scalars(actions_q))
    escalations_q = select(GovEscalation)
    if report_ids:
        escalations_q = escalations_q.where(GovEscalation.report_id.in_(report_ids))
    else:
        escalations_q = escalations_q.where(GovEscalation.id < 0)
    escalations = list(db.scalars(escalations_q))

    def by_status(rs: list) -> dict[str, int]:
        counts: dict[str, int] = {s.value: 0 for s in GovReportStatus}
        for r in rs:
            counts[r.status.value] = counts.get(r.status.value, 0) + 1
        return counts

    actions_by_status: dict[str, int] = {s.value: 0 for s in CorrectiveActionStatus}
    for a in actions:
        actions_by_status[a.status.value] = actions_by_status.get(a.status.value, 0) + 1

    return {
        "generated_at": datetime.now(UTC),
        "scope_area_id": area_id,
        "officer": _actor_label(current),
        "reports": {
            "total": len(reports),
            "by_status": by_status(reports),
            "awaiting_receipt": by_status(reports).get("SUBMITTED", 0),
            "awaiting_review": by_status(reports).get("RECEIVED", 0),
            "returned_for_correction": by_status(reports).get("RETURNED_FOR_CORRECTION", 0),
            "escalated": by_status(reports).get("ESCALATED", 0),
            "closed": by_status(reports).get("CLOSED", 0),
        },
        "corrective_actions": {
            "total": len(actions),
            "by_status": actions_by_status,
            "overdue": sum(
                1 for a in actions
                if a.due_date is not None
                and a.status != CorrectiveActionStatus.VERIFIED
                and a.due_date < datetime.now(UTC)
            ),
        },
        "escalations": {
            "total": len(escalations),
            "pending": sum(1 for e in escalations if e.status == GovEscalationStatus.PENDING),
        },
        "notification_counts": _alert_notification_counts(db, scope, area_id),
    }


def _alert_notification_counts(
    db: Session, scope: set[int] | None, area_id: int | None
) -> dict[str, int]:
    from app.models.alert import Alert

    q = select(Alert).where(Alert.entity == "gov_report")
    if scope is not None:
        q = q.where(Alert.area_id.in_(scope))
    if area_id is not None:
        q = q.where(Alert.area_id == area_id)
    alerts = list(db.scalars(q))
    return {"total": len(alerts)}


# ---------------------------------------------------------------------------
# Staff directory — officers visible to the caller within their area scope
# ---------------------------------------------------------------------------


@router.get("/staff-directory")
def staff_directory(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[dict]:
    """Active government staff the caller may legitimately address.

    The reporting console needs this to offer action owners and review
    actors, and the backend has no general user-listing endpoint (users
    are otherwise reachable only one-by-one through seeded logins).
    Returned fields are the minimum required for workflow UI decisions —
    no phone numbers or credentials. Visibility follows the same subtree
    rule as reports: chain roles see their subtree; national-level roles
    see everyone.
    """
    if current.role not in GOV_STAFF:
        raise HTTPException(403, "Hakuna ruhusa ya kuona orodha ya watumishi.")
    scope = visible_area_ids(db, current)
    users = list(db.scalars(select(User).where(User.is_active).order_by(User.id)))
    directory: list[dict] = []
    for user in users:
        role_value = getattr(user.role, "value", user.role)
        if role_value not in {r.value for r in GOV_STAFF}:
            continue  # citizens never appear in the government directory
        if scope is not None and user.area_id not in scope:
            continue
        directory.append(
            {
                "id": user.id,
                "full_name": user.full_name,
                "role": role_value,
                "area_id": user.area_id,
                "can_own_actions": role_value in {r.value for r in svc.GOV_MANAGERS},
            }
        )
    return directory


# ---------------------------------------------------------------------------
# Stage G — follow-up sweep (scheduler entry point)
# ---------------------------------------------------------------------------


@router.post("/sweep")
def run_sweep(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    if current.role not in (UserRole.NATIONAL_OFFICER, UserRole.ADMIN):
        raise HTTPException(403, "Uendeshaji wa sweep unahitaji msimamizi.")
    return svc.sweep_overdue(db)
