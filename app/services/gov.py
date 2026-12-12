"""Government System: institutional report workflow services (Stages A–I).

Design rules (mirroring the complaint core in services/complaints.py):

* ``actor`` objects are the authenticated server-side users; names/ids
  recorded on events, reviews and verifications are derived from them,
  never from client input.
* Reports move upward through the receiving authority derived from the
  five-level area hierarchy. Routing is computed from the report's area:
  VILLAGE→WARD (WEO), WARD→COUNCIL (COUNCIL_OFFICER), COUNCIL→REGION
  (REGION_OFFICER), REGION→NATIONAL (NATIONAL_OFFICER). A report prepared
  at a level goes to the authority at the *parent* area level. National
  level reports terminate at NATIONAL (no higher level exists).
* Receipt is distinct from review: acknowledging receipt never approves.
* A report is never closed by a status change alone. Closure requires:
  a review decision (APPROVE), a correction response when the report was
  returned, and verified corrective actions (every action VERIFIED).
* Escalation moves the report to the higher authority and records the
  previous responsible level; it never invents disciplinary powers.
* Every transition writes a GovReportEvent and a hash-chained audit entry.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hashchain import record_audit
from app.core.types import (
    AREA_LEVEL_NUMBER,
    AlertSeverity,
    AlertType,
    AreaLevel,
    CorrectiveActionStatus,
    GovEscalationStatus,
    GovEscalationType,
    GovReferralTarget,
    GovReportCategory,
    GovReportStatus,
    GovResponseType,
    GovReviewDecision,
    UserRole,
)
from app.models.alert import Alert
from app.models.area import Area
from app.models.institutional import (
    GovCorrectiveAction,
    GovEscalation,
    GovReport,
    GovReportEvent,
    GovResponse,
    GovReview,
)
from app.models.user import User
from app.services.areas import subtree_ids

# The administrative chain for institutional reporting (step3/api.py
# supervisors + complaints managers minus specialized institutions).
GOV_MANAGERS = (
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.ADMIN,
)

# Roles that may *receive* institutional reports at the parent level.
RECIPIENT_ROLE_BY_AREA_LEVEL = {
    AreaLevel.WARD: UserRole.WEO,
    AreaLevel.COUNCIL: UserRole.COUNCIL_OFFICER,
    AreaLevel.REGION: UserRole.REGION_OFFICER,
    AreaLevel.NATIONAL: UserRole.NATIONAL_OFFICER,
}

# Referral targets keep their specialized oversight role; they review
# escalation decisions referred to them but do not sit in the chain.
REFERRAL_ROLE = {
    GovReferralTarget.POLICE: UserRole.POLICE,
    GovReferralTarget.AUDITOR: UserRole.AUDITOR,
}


def utcnow() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------------------
# Routing (Stage C): derive the receiving authority from the hierarchy
# ---------------------------------------------------------------------------


def next_recipient(db: Session, report: GovReport) -> tuple[str, int] | None:
    """Compute (role, area_id) of the receiving authority for upward movement.

    A report at area X goes to the authority of X's parent area. The mapping
    is derived from the actual five-level hierarchy in the database — it is
    never a client-supplied value. Returns None when the report already sits
    at national level (there is no higher administrative authority).
    """
    area = db.get(Area, report.area_id)
    if area is None or area.parent_id is None:
        return None
    parent = db.get(Area, area.parent_id)
    if parent is None:
        return None
    role = RECIPIENT_ROLE_BY_AREA_LEVEL.get(parent.level)
    if role is None:
        return None
    return (role.value, parent.id)


def next_recipient_area_id(db: Session, report: GovReport) -> int | None:
    """Area id of the authority the report was originally transmitted to."""
    recipient = next_recipient(db, report)
    return recipient[1] if recipient else report.area_id


def actor_label(user: User) -> str:
    return f"{role_value(user.role)}:{user.full_name}"


def role_value(role) -> str:
    """Users.role is a plain string column; accept both enum and str."""
    return getattr(role, "value", role)


def _next_reference(db: Session) -> str:
    year = utcnow().year
    count = db.scalar(select(GovReport.id).order_by(GovReport.id.desc()).limit(1)) or 0
    return f"GOV-{year}-{count + 1:06d}"


def source_fingerprint(
    category: GovReportCategory, area_id: int, prepared_by_id: int,
    period_start: datetime, period_end: datetime,
) -> str:
    """Duplicate-submission guard: one live report per officer+area+category+period."""
    material = "|".join((
        category.value,
        str(area_id),
        str(prepared_by_id),
        period_start.date().isoformat(),
        period_end.date().isoformat(),
    ))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:40]


def _live_duplicate(db: Session, report: GovReport, fingerprint: str) -> GovReport | None:
    """A fingerprint may only have one live (not closed/rejected) report."""
    return db.scalars(
        select(GovReport).where(
            GovReport.source_fingerprint == fingerprint,
            GovReport.id != report.id,
            GovReport.status.in_((GovReportStatus.DRAFT, GovReportStatus.SUBMITTED,
                                  GovReportStatus.RECEIVED,
                                  GovReportStatus.RETURNED_FOR_CORRECTION)),
        )
    ).first()


def _log_event(
    db: Session, report: GovReport, *, event: str, actor: User,
    from_status: GovReportStatus | None = None, to_status: GovReportStatus | None = None,
    recipient_role: str | None = None, recipient_area_id: int | None = None,
    note: str = "",
) -> None:
    db.add(
        GovReportEvent(
            report_id=report.id,
            event=event,
            from_status=from_status.value if from_status else None,
            to_status=to_status.value if to_status else None,
            actor_id=actor.id,
            actor_name=actor_label(actor),
            recipient_role=recipient_role,
            recipient_area_id=recipient_area_id,
            note=note,
            occurred_at=utcnow(),
        )
    )


def _audit(db: Session, user: User, action: str, report: GovReport, payload: dict) -> None:
    record_audit(
        db,
        actor=actor_label(user),
        action=action,
        entity="gov_report",
        entity_id=report.id,
        payload=payload,
    )


def _notify(
    db: Session, *, alert_type: AlertType, title: str, message: str,
    area_id: int | None, entity_id: int, severity: AlertSeverity = AlertSeverity.SOFT,
) -> None:
    """Recorded notification events (the existing PAS notification mechanism).

    Alerts are area-scoped: recipients are determined by the area hierarchy
    on the receiving side, not by a client-supplied recipient list. Alert
    bodies never contain restricted report content beyond the reference and
    the workflow fact.
    """
    db.add(
        Alert(
            alert_type=alert_type,
            severity=severity,
            title=title,
            message=message,
            entity="gov_report",
            entity_id=entity_id,
            area_id=area_id,
            detected_at=utcnow(),
        )
    )


def _get_report(db: Session, report_id: int) -> GovReport:
    report = db.get(GovReport, report_id)
    if report is None:
        raise LookupError("Ripoti haipo.")
    return report


# ---------------------------------------------------------------------------
# Stage A — prepare draft; Stage B — submit
# ---------------------------------------------------------------------------


def create_report(
    db: Session, *, actor: User, title: str, summary: str,
    category: GovReportCategory, area_id: int,
    period_start: datetime, period_end: datetime, review_deadline_days: int,
) -> GovReport:
    """Stage A: an authorized officer prepares a report at their level.

    The officer must be able to administer the report's area (their subtree
    covers it), which prevents submitting on behalf of another unit.
    """
    if actor.role not in GOV_MANAGERS:
        raise PermissionError("Uratibu wa ripoti za taasisi ni wa makamu wa serikali.")
    area = db.get(Area, area_id)
    if area is None:
        raise LookupError("Eneo haipo.")
    scope = subtree_ids(db, actor.area_id) if actor.area_id else None
    unrestricted = actor.role in (UserRole.ADMIN, UserRole.NATIONAL_OFFICER)
    if not unrestricted and (scope is None or area_id not in scope):
        raise PermissionError("Ripoti inaweza kuandaliwa kwa eneo lako la mamlaka pekee.")

    if period_start >= period_end:
        raise ValueError("Kipindi cha ripoti si sahihi (mwanzo kabla ya mwisho).")

    report = GovReport(
        reference=_next_reference(db),
        title=title,
        summary=summary,
        category=category,
        status=GovReportStatus.DRAFT,
        area_id=area_id,
        prepared_by_id=actor.id,
        period_start=period_start,
        period_end=period_end,
        review_deadline_at=utcnow() + timedelta(days=review_deadline_days),
        source_fingerprint=source_fingerprint(
            category, area_id, actor.id, period_start, period_end
        ),
    )
    db.add(report)
    db.flush()
    duplicate = _live_duplicate(db, report, report.source_fingerprint)
    if duplicate is not None:
        db.rollback()  # discard the rejected insert; it must not linger in the session
        raise ValueError(
            f"Ripoti haija closed (namba {duplicate.reference}) inatumia kipindi hiki "
            "hicho; tuma baada ya kufunga au tumia kipendi tofauti."
        )
    _log_event(db, report, event="PREPARED", actor=actor,
               to_status=GovReportStatus.DRAFT, note=f"{title[:120]}")
    _audit(db, actor, "GOV_REPORT_PREPARED", report, {"reference": report.reference})
    db.commit()
    return report


def update_draft(
    db: Session, *, actor: User, report: GovReport,
    title: str | None, summary: str | None, review_deadline_days: int | None,
) -> GovReport:
    """Drafts may be edited by their preparing officer only."""
    if report.status != GovReportStatus.DRAFT:
        raise ValueError("Ripoti iliyowasilishwa hairuhusiwi kubadilishwa kimya.")
    if report.prepared_by_id != actor.id and actor.role not in (
        UserRole.ADMIN, UserRole.NATIONAL_OFFICER,
    ):
        raise PermissionError("Mwandishi wa rasimu pekee anaweza kuiboresha.")
    if title is not None:
        report.title = title
    if summary is not None:
        report.summary = summary
    if review_deadline_days is not None:
        report.review_deadline_at = utcnow() + timedelta(days=review_deadline_days)
    _log_event(db, report, event="DRAFT_UPDATED", actor=actor, note="rasimu imeboreshwa")
    _audit(db, actor, "GOV_REPORT_DRAFT_UPDATED", report, {"reference": report.reference})
    db.commit()
    return report


def submit_report(db: Session, *, actor: User, report: GovReport) -> GovReport:
    """Stage B/C: formal submission with upward transmission.

    The receiving authority is computed from the hierarchy. When the
    receiving level is national, the report terminates there. Submission
    is rejected for duplicates (same live fingerprint) and for reports
    whose area has no parent authority at all (should not happen with the
    five-level hierarchy — defensive).
    """
    if report.status != GovReportStatus.DRAFT:
        raise ValueError("Ripoti hii imesha wasilishwa.")
    if report.prepared_by_id != actor.id and actor.role not in (
        UserRole.ADMIN, UserRole.NATIONAL_OFFICER,
    ):
        raise PermissionError("Mwandishi wa ripoti pekee ndiye anaweza kuwasilisha.")

    duplicate = _live_duplicate(db, report, report.source_fingerprint)
    if duplicate is not None and duplicate.id != report.id:
        raise ValueError(
            f"Wasilisho lingi (namba {duplicate.reference}) linatumia kipindi hiki "
            "hicho likiwa haija closed."
        )

    recipient = next_recipient(db, report)
    if recipient is None:
        raise ValueError("Ripoti hii haina ngazi ya juu ya kupokea kwenye mfumo.")

    role, area_id = recipient
    report.status = GovReportStatus.SUBMITTED
    report.submitted_at = utcnow()
    report.submitted_by_id = actor.id
    report.current_recipient_role = role
    report.current_recipient_area_id = area_id

    _log_event(db, report, event="SUBMITTED", actor=actor,
               from_status=GovReportStatus.DRAFT, to_status=GovReportStatus.SUBMITTED,
               recipient_role=role, recipient_area_id=area_id)
    _audit(db, actor, "GOV_REPORT_SUBMITTED", report, {
        "reference": report.reference, "recipient_role": role, "recipient_area_id": area_id,
    })
    _notify(
        db,
        alert_type=AlertType.GOV_REPORT_SUBMITTED,
        title=f"Ripoti {report.reference} imewasilishwa",
        message=(
            f"Ripoti \"{report.title[:80]}\" ({report.reference}) imewasilishwa na "
            f"{actor_label(actor)} kwa ngazi ya {role}. Inasubiri kupokelewa."
        ),
        area_id=area_id,
        entity_id=report.id,
    )
    db.commit()
    return report


# ---------------------------------------------------------------------------
# Stage D — receipt and acknowledgement
# ---------------------------------------------------------------------------


def acknowledge_receipt(db: Session, *, actor: User, report: GovReport) -> GovReport:
    """The receiving officer confirms receipt (distinct from approval)."""
    if report.status != GovReportStatus.SUBMITTED:
        raise ValueError("Ripoti haitaji kupokelewa kwa hali yake ya sasa.")
    _require_recipient(db, actor, report)
    report.status = GovReportStatus.RECEIVED
    report.received_at = utcnow()
    report.received_by_id = actor.id
    _log_event(db, report, event="RECEIPT_ACKNOWLEDGED", actor=actor,
               from_status=GovReportStatus.SUBMITTED, to_status=GovReportStatus.RECEIVED,
               recipient_role=role_value(actor.role), recipient_area_id=actor.area_id)
    _audit(db, actor, "GOV_REPORT_RECEIVED", report, {"reference": report.reference})
    _notify(
        db,
        alert_type=AlertType.GOV_REPORT_RECEIVED,
        title=f"Ripoti {report.reference} imepokelewa",
        message=(
            f"Ripoti {report.reference} imepokelewa na {actor_label(actor)}. "
            "Kupokea si kupitisha — inasubiri ukaguzi."
        ),
        area_id=report.area_id,
        entity_id=report.id,
    )
    db.commit()
    return report


def _require_recipient(db: Session, actor: User, report: GovReport) -> None:
    """The actor must be the current receiving authority (server-side check)."""
    expected_role = report.current_recipient_role
    expected_area = report.current_recipient_area_id
    if expected_role is None:
        return
    if role_value(actor.role) != expected_role:
        raise PermissionError(
            f"Ngazi ya kupokea ni {expected_role}; wewe ni {role_value(actor.role)}."
        )
    if expected_area is not None and actor.area_id != expected_area:
        # Specialized institutions may hold a stake without owning the chain.
        if actor.role in (UserRole.POLICE, UserRole.AUDITOR):
            return
        raise PermissionError("Upeo wa eneo lako haujalipi ripoti hii.")
    unrestricted = actor.role in (UserRole.ADMIN,)
    if unrestricted:
        return


def _require_recipient_area(db: Session, actor: User, report: GovReport) -> None:
    """Variant for actors whose area scope must cover the report area."""
    scope = subtree_ids(db, actor.area_id) if actor.area_id else set()
    if actor.role in (UserRole.ADMIN,):
        return
    if report.area_id not in scope:
        raise PermissionError("Ripoti iko nje ya eneo lako la mamlaka.")


# ---------------------------------------------------------------------------
# Stage E — review and supervision
# ---------------------------------------------------------------------------


def submit_review(
    db: Session, *, actor: User, report: GovReport,
    decision: GovReviewDecision, observations: str, instructions: str,
    referral_target: GovReferralTarget | None,
) -> GovReport:
    """Supervisory review: approve, reject, request correction or refer."""
    if report.status != GovReportStatus.RECEIVED:
        raise ValueError("Ripoti iko kwenye hali isiyoruhusu ukaguzi sasa.")
    _require_recipient(db, actor, report)
    # Never review your own report: the preparing officer cannot be the
    # reviewer unless a higher authority explicitly handles it.
    if report.prepared_by_id == actor.id and actor.role not in (UserRole.ADMIN,):
        raise PermissionError("Mwandishi wa ripoti hawezi kui-review yenyewe.")

    review = GovReview(
        report_id=report.id,
        decision=decision,
        observations=observations,
        instructions=instructions,
        referral_target=referral_target,
        reviewer_id=actor.id,
        reviewer_name=actor_label(actor),
        decided_at=utcnow(),
    )
    db.add(review)

    if decision == GovReviewDecision.APPROVE:
        report.status = GovReportStatus.APPROVED
        report.approval_at = utcnow()
        report.approved_by_id = actor.id
        _log_event(db, report, event="REVIEW_APPROVED", actor=actor,
                   from_status=GovReportStatus.RECEIVED, to_status=GovReportStatus.APPROVED)
    elif decision == GovReviewDecision.REJECT:
        report.status = GovReportStatus.REJECTED
        _log_event(db, report, event="REVIEW_REJECTED", actor=actor,
                   from_status=GovReportStatus.RECEIVED, to_status=GovReportStatus.REJECTED,
                   note=observations[:200])
    elif decision == GovReviewDecision.REQUEST_CORRECTION:
        report.status = GovReportStatus.RETURNED_FOR_CORRECTION
        report.returned_at = utcnow()
        report.returned_reason = instructions
        _log_event(db, report, event="RETURNED_FOR_CORRECTION", actor=actor,
                   from_status=GovReportStatus.RECEIVED,
                   to_status=GovReportStatus.RETURNED_FOR_CORRECTION,
                   note=instructions[:200])
        _notify(
            db,
            alert_type=AlertType.GOV_REPORT_RETURNED,
            title=f"Ripoti {report.reference} imerudishwa",
            message=(
                f"Ripoti {report.reference} imerudishwa kwa makosa: "
                f"{instructions[:180]}"
            ),
            area_id=report.area_id,
            entity_id=report.id,
        )
    else:  # REFER_SPECIALIZED
        report.status = GovReportStatus.ESCALATED
        _log_event(db, report, event="REFERRED_SPECIALIZED", actor=actor,
                   from_status=GovReportStatus.RECEIVED, to_status=GovReportStatus.ESCALATED,
                   note=f"referral: {referral_target.value if referral_target else 'NONE'}")
        db.add(
            GovEscalation(
                report_id=report.id,
                escalation_type=GovEscalationType.SPECIALIST_REFERRAL,
                reason=instructions or "Specialized oversight required",
                initiated_by_id=actor.id,
                initiator_name=actor_label(actor),
                previous_recipient_role=report.current_recipient_role,
                new_recipient_role=(
                    REFERRAL_ROLE[referral_target].value if referral_target else None
                ),
                new_recipient_area_id=None,
                status=GovEscalationStatus.PENDING,
                evidence_hash="",
            )
        )
        _notify(
            db,
            alert_type=AlertType.GOV_REPORT_ESCALATED,
            title=f"Ripoti {report.reference} imerufushwa kwa taasisi maalum",
            message=(
                f"Ripoti {report.reference} imerufushwa kwa "
                f"{referral_target.value if referral_target else 'taasisi maalum'} "
                f"kwa sababu: {instructions[:150]}"
            ),
            area_id=report.area_id,
            entity_id=report.id,
            severity=AlertSeverity.RED,
        )

    _audit(db, actor, "GOV_REPORT_REVIEWED", report, {
        "reference": report.reference,
        "decision": decision.value,
        "observations": observations[:200],
    })
    db.commit()
    return report


# ---------------------------------------------------------------------------
# Stage F — response from the originating level
# ---------------------------------------------------------------------------


def respond_to_correction(
    db: Session, *, actor: User, report: GovReport,
    response_type: GovResponseType, body: str,
) -> GovReport:
    """The preparing side answers a correction request, returning the report."""
    if report.status != GovReportStatus.RETURNED_FOR_CORRECTION:
        raise ValueError("Ripoti hairudishwi kwa makosa sasa.")
    if report.prepared_by_id != actor.id and actor.role not in (
        UserRole.ADMIN, UserRole.NATIONAL_OFFICER,
    ):
        raise PermissionError("Mwandishi wa ripoti pekee anaweza kujibu makosa.")
    db.add(
        GovResponse(
            report_id=report.id,
            response_type=response_type,
            body=body,
            actor_id=actor.id,
            actor_name=actor_label(actor),
        )
    )
    report.correction_response_at = utcnow()
    report.correction_response_by_id = actor.id
    report.correction_response = body
    # The answered report goes back to the receiving authority for re-review.
    recipient = next_recipient(db, report)
    if recipient is not None:
        report.current_recipient_role, report.current_recipient_area_id = recipient
    report.status = GovReportStatus.RECEIVED
    _log_event(db, report, event="CORRECTION_ANSWERED", actor=actor,
               from_status=GovReportStatus.RETURNED_FOR_CORRECTION,
               to_status=GovReportStatus.RECEIVED, note=body[:200])
    _audit(db, actor, "GOV_CORRECTION_ANSWERED", report, {
        "reference": report.reference, "response_type": response_type.value,
    })
    db.commit()
    return report


# ---------------------------------------------------------------------------
# Stage F — corrective actions
# ---------------------------------------------------------------------------


def create_action(
    db: Session, *, actor: User, report: GovReport,
    issue: str, instruction: str, responsible_office: str,
    owner_user_id: int | None, due_days: int,
    evidence_required: bool, requires_independent_verification: bool,
) -> GovCorrectiveAction:
    """Create a corrective action traceable to its generating report."""
    if report.status not in (GovReportStatus.RECEIVED, GovReportStatus.APPROVED,
                             GovReportStatus.ESCALATED):
        raise ValueError("Hatua za kusahihisha zinahitaji ripoti iliyopokelewa.")
    _require_recipient_area(db, actor, report)
    action = GovCorrectiveAction(
        report_id=report.id,
        issue=issue,
        instruction=instruction,
        responsible_office=responsible_office,
        owner_user_id=owner_user_id,
        due_date=utcnow() + timedelta(days=due_days),
        evidence_required=evidence_required,
        requires_independent_verification=requires_independent_verification,
        status=CorrectiveActionStatus.PROPOSED,
        proposed_by_id=actor.id,
    )
    db.add(action)
    db.flush()
    _audit(db, actor, "GOV_ACTION_PROPOSED", report, {
        "action_id": action.id, "responsible_office": responsible_office,
    })
    db.commit()
    return action


def assign_action(
    db: Session, *, actor: User, action: GovCorrectiveAction, owner: User,
) -> GovCorrectiveAction:
    """Assign an action to a responsible officer (PROPOSED → ASSIGNED)."""
    if action.status != CorrectiveActionStatus.PROPOSED:
        raise ValueError("Hatua hii haiwezi kugawiwa kwa hali yake ya sasa.")
    _require_recipient_area(db, actor, action.report)
    if not owner.is_active:
        raise ValueError("Mmiliki aliyechaguliwa hana akaunti hai.")
    if owner.role not in GOV_MANAGERS:
        raise ValueError("Mmiliki lazima awe mwenye jukumu la kusimamia hatua.")
    action.owner_user_id = owner.id
    action.status = CorrectiveActionStatus.ASSIGNED
    action.assigned_by_id = actor.id
    _append_progress(action, f"assigned to {owner.full_name} by {actor_label(actor)}")
    _log_event(db, action.report, event="ACTION_ASSIGNED", actor=actor,
               note=f"action #{action.id} → {owner.full_name}")
    _notify(
        db,
        alert_type=AlertType.GOV_ACTION_ASSIGNED,
        title=f"Hatua #{action.id} imegawiwa",
        message=(
            f"Hatua ya kusahihisha #{action.id} (ripoti {action.report.reference}) "
            f"imegawiwa kwa {owner.full_name} — {action.issue[:150]}."
        ),
        area_id=action.report.area_id,
        entity_id=action.report.id,
    )
    _audit(db, actor, "GOV_ACTION_ASSIGNED", action.report, {
        "action_id": action.id, "owner": owner.full_name,
    })
    db.commit()
    return action


def _append_progress(action: GovCorrectiveAction, entry: str) -> None:
    history = json.loads(action.progress_history or "[]")
    history.append({"at": utcnow().isoformat(), "entry": entry})
    action.progress_history = json.dumps(history, ensure_ascii=False)


def update_progress(
    db: Session, *, actor: User, action: GovCorrectiveAction, note: str,
) -> GovCorrectiveAction:
    """The responsible officer records implementation progress (Stage G)."""
    if action.status not in (CorrectiveActionStatus.ASSIGNED, CorrectiveActionStatus.IN_PROGRESS):
        raise ValueError("Hatua haitaji maelezo ya maendeleo kwa hali yake ya sasa.")
    if action.owner_user_id != actor.id and actor.role not in (
        UserRole.ADMIN, UserRole.NATIONAL_OFFICER,
    ):
        raise PermissionError("Mmiliki wa hatua pekee ndiye anasasisha maendeleo.")
    _append_progress(action, note)
    if action.status == CorrectiveActionStatus.ASSIGNED:
        action.status = CorrectiveActionStatus.IN_PROGRESS
    _audit(db, actor, "GOV_ACTION_PROGRESS", action.report, {
        "action_id": action.id, "note": note[:200],
    })
    db.commit()
    return action


def submit_evidence(
    db: Session, *, actor: User, action: GovCorrectiveAction, note: str,
) -> GovCorrectiveAction:
    """The responsible officer submits supporting evidence for completion."""
    if action.status not in (CorrectiveActionStatus.IN_PROGRESS,):
        raise ValueError("Hatua iko kwenye hali isiyoruhusu uthibitisho wa ushahidi sasa.")
    if action.owner_user_id != actor.id and actor.role not in (
        UserRole.ADMIN, UserRole.NATIONAL_OFFICER,
    ):
        raise PermissionError("Mmiliki wa hatua pekee ndiye anatuma ushahidi.")
    action.evidence_note = note
    action.evidence_at = utcnow()
    _append_progress(action, f"evidence submitted: {note[:120]}")
    _notify(
        db,
        alert_type=AlertType.GOV_VERIFICATION_REQUESTED,
        title=f"Ushahidi wa hatua #{action.id} umefika",
        message=(
            f"Hatua #{action.id} (ripoti {action.report.reference}) imetuma ushahidi — "
            "inasubiri uthibitisho. Hakuna kukamilika bila uthibitisho."
        ),
        area_id=action.report.area_id,
        entity_id=action.report.id,
    )
    _audit(db, actor, "GOV_ACTION_EVIDENCE", action.report, {
        "action_id": action.id, "note": note[:200],
    })
    db.commit()
    return action


def verify_action(
    db: Session, *, actor: User, action: GovCorrectiveAction,
    confirmed: bool, note: str,
) -> GovCorrectiveAction:
    """Authorized verification of a corrective action (never a bare status flip).

    When evidence is required, it must exist. When independent verification
    is required, the verifier must be AUDITOR (or ADMIN). The verifier is
    never the action owner — an officer cannot verify their own work.
    """
    if action.status != CorrectiveActionStatus.IN_PROGRESS:
        raise ValueError("Hatua iko kwenye hali isiyoruhusu uthibitisho sasa.")
    if action.evidence_required and (not action.evidence_note or not action.evidence_at):
        raise ValueError("Hatua hii inahitaji ushahidi kabla ya uthibitisho.")
    if action.owner_user_id == actor.id and actor.role != UserRole.ADMIN:
        raise PermissionError("Mmiliki wa hatua hawezi kuthibitisha kazi yake mwenyewe.")
    if action.requires_independent_verification and actor.role not in (
        UserRole.AUDITOR, UserRole.ADMIN,
    ):
        raise PermissionError("Uthibitisho huru unahitaji AUDITOR (au ADMIN).")
    if confirmed:
        action.status = CorrectiveActionStatus.VERIFIED
        action.verified_at = utcnow()
        action.verified_by_id = actor.id
        action.verifier_name = actor_label(actor)
        action.verification_note = note
        _append_progress(action, f"verified by {actor_label(actor)}")
    else:
        action.status = CorrectiveActionStatus.IN_PROGRESS
        action.verification_note = note
        _append_progress(action, f"verification rejected: {note[:120]}")
    _audit(db, actor, "GOV_ACTION_VERIFIED" if confirmed else "GOV_ACTION_VERIFICATION_REJECTED",
           action.report, {"action_id": action.id, "note": note[:200]})
    db.commit()
    return action


# ---------------------------------------------------------------------------
# Stage H — escalation
# ---------------------------------------------------------------------------


def escalate(
    db: Session, *, actor: User, report: GovReport,
    escalation_type: GovEscalationType, reason: str, evidence_hash: str,
) -> GovEscalation:
    """Escalate a matter to the higher authority; never bypass procedure."""
    if report.status not in (GovReportStatus.RECEIVED, GovReportStatus.ESCALATED,
                             GovReportStatus.RETURNED_FOR_CORRECTION):
        raise ValueError("Ripoti hii haitaji kurufushwa kwa hali yake ya sasa.")
    _require_recipient_area(db, actor, report)

    # The escalation target is one level above where the report currently
    # sits (the current receiving authority), not above its origin: a report
    # received at ward escalates to council. Reports that have no explicit
    # recipient yet (just submitted) sit at their origin's parent.
    base_area_id = report.current_recipient_area_id or next_recipient_area_id(db, report)
    area = db.get(Area, base_area_id) if base_area_id else None
    if area is None or area.parent_id is None:
        raise ValueError("Ripoti hii tayari iko kwenye ngazi ya juu kabisa.")
    parent = db.get(Area, area.parent_id)
    role = RECIPIENT_ROLE_BY_AREA_LEVEL.get(parent.level) if parent else None
    if role is None:
        raise ValueError("Hakuna ngazi ya juu zaidi ya kurufushia.")
    new_role, new_area = (role.value, parent.id)

    escalation = GovEscalation(
        report_id=report.id,
        escalation_type=escalation_type,
        reason=reason,
        initiated_by_id=actor.id,
        initiator_name=actor_label(actor),
        previous_recipient_role=report.current_recipient_role,
        new_recipient_role=new_role,
        new_recipient_area_id=new_area,
        status=GovEscalationStatus.PENDING,
        evidence_hash=evidence_hash,
    )
    db.add(escalation)
    db.flush()
    report.status = GovReportStatus.ESCALATED
    report.current_recipient_role = new_role
    report.current_recipient_area_id = new_area
    _log_event(db, report, event="ESCALATED", actor=actor,
               to_status=GovReportStatus.ESCALATED, recipient_role=new_role,
               recipient_area_id=new_area, note=reason[:200])
    _notify(
        db,
        alert_type=AlertType.GOV_REPORT_ESCALATED,
        title=f"Ripoti {report.reference} imerufushwa",
        message=(
            f"Ripoti {report.reference} imerufushwa ({escalation_type.value}) kwa "
            f"{new_role}: {reason[:180]}"
        ),
        area_id=new_area,
        entity_id=report.id,
        severity=AlertSeverity.RED,
    )
    _audit(db, actor, "GOV_REPORT_ESCALATED", report, {
        "reference": report.reference, "escalation_id": escalation.id,
        "to_role": new_role, "reason": reason[:200],
    })
    db.commit()
    return escalation


def decide_escalation(
    db: Session, *, actor: User, escalation: GovEscalation, decision: str, note: str,
) -> GovReport:
    """The higher authority records its decision on the escalation."""
    report = escalation.report
    if escalation.status != GovEscalationStatus.PENDING:
        raise ValueError("Maamuzi ya kurufushwa haya yameshafanywa.")
    if actor.role not in GOV_MANAGERS:
        raise PermissionError("Kuamua kurufushwa ni jukumu la msimamizi.")
    escalation.status = GovEscalationStatus.RESOLVED
    escalation.decided_at = utcnow()
    escalation.decided_by_id = actor.id
    escalation.decision_note = note
    if decision == "RESUME_REVIEW":
        report.status = GovReportStatus.RECEIVED
    elif decision == "RETURN_FOR_CORRECTION":
        report.status = GovReportStatus.RETURNED_FOR_CORRECTION
        report.returned_at = utcnow()
        report.returned_reason = note
    elif decision == "CLOSE":
        report.status = GovReportStatus.CLOSED
        report.closed_at = utcnow()
        report.closed_by_id = actor.id
        report.closure_note = note
    else:
        raise ValueError("Maamuzi hayajulikani.")
    _log_event(db, report, event="ESCALATION_DECIDED", actor=actor, note=note[:200])
    _audit(db, actor, "GOV_ESCALATION_DECIDED", report, {
        "escalation_id": escalation.id, "decision": decision,
    })
    db.commit()
    return report


# ---------------------------------------------------------------------------
# Stage I — closure
# ---------------------------------------------------------------------------


def close_report(db: Session, *, actor: User, report: GovReport, note: str) -> GovReport:
    """Formal closure after all conditions are verified (never silent).

    Conditions:
    * The report was reviewed (approval recorded, or a rejection/escalation
      decision handled it).
    * Any correction request was answered.
    * Every corrective action generated by this report is VERIFIED or the
      report carries an unresolved escalation that was formally referred
      (its outstanding status is preserved — history is never deleted).
    """
    if report.status not in (GovReportStatus.APPROVED, GovReportStatus.ESCALATED):
        raise ValueError(
            "Ripoti inaweza kufungwa baada ya kupitishwa au maamuzi ya kurufushwa."
        )
    prior_status = report.status
    if report.status == GovReportStatus.APPROVED and report.correction_response_at is None \
            and report.returned_at is not None:
        raise ValueError("Makosa yaliyoombwa hayajajibiwa.")
    actions = db.scalars(
        select(GovCorrectiveAction).where(GovCorrectiveAction.report_id == report.id)
    ).all()
    pending = [
        a for a in actions
        if a.status != CorrectiveActionStatus.VERIFIED
    ]
    unresolved_escalations = db.scalars(
        select(GovEscalation).where(
            GovEscalation.report_id == report.id,
            GovEscalation.status == GovEscalationStatus.PENDING,
        )
    ).all()
    if pending or unresolved_escalations:
        raise ValueError(
            "Kuna hatua zisizothibitishwa au kurufushwa ambazo hazijakamilika; "
            "historia haiwezi kufungwa hivi sasa."
        )
    report.status = GovReportStatus.CLOSED
    report.closed_at = utcnow()
    report.closed_by_id = actor.id
    report.closure_note = note
    _log_event(db, report, event="CLOSED", actor=actor,
               from_status=prior_status, to_status=GovReportStatus.CLOSED, note=note[:200])
    _notify(
        db,
        alert_type=AlertType.GOV_REPORT_CLOSED,
        title=f"Ripoti {report.reference} imefungwa",
        message=(
            f"Ripoti {report.reference} imefungwa rasmi na {actor_label(actor)}: "
            f"{note[:180]}"
        ),
        area_id=report.area_id,
        entity_id=report.id,
    )
    _audit(db, actor, "GOV_REPORT_CLOSED", report, {
        "reference": report.reference, "note": note[:200],
    })
    db.commit()
    return report


# ---------------------------------------------------------------------------
# Stage G — follow-up sweep (scheduler entry point)
# ---------------------------------------------------------------------------


def sweep_overdue(db: Session) -> dict[str, int]:
    """Detect overdue reviews/actions and raise GOV alerts.

    Run by cron in production; exposed via POST /gov/sweep.
    """
    now = utcnow()
    created = {"review_overdue": 0, "action_overdue": 0, "action_due_soon": 0}

    overdue_reports = db.scalars(
        select(GovReport).where(
            GovReport.status.in_((GovReportStatus.SUBMITTED, GovReportStatus.RECEIVED)),
            GovReport.review_deadline_at.is_not(None),
            GovReport.review_deadline_at < now,
        )
    ).all()
    for report in overdue_reports:
        _notify(
            db,
            alert_type=AlertType.GOV_REVIEW_OVERDUE,
            title=f"Ukaguzi wa {report.reference} umepita muda",
            message=(
                f"Ripoti {report.reference} ({report.title[:80]}) imepitwa muda wa "
                "ukaguzi; inahitaji kupokelewa/kaguliwa bila delay."
            ),
            area_id=report.current_recipient_area_id or report.area_id,
            entity_id=report.id,
            severity=AlertSeverity.RED,
        )
        created["review_overdue"] += 1

    actions = db.scalars(select(GovCorrectiveAction)).all()
    for action in actions:
        if action.status in (CorrectiveActionStatus.PROPOSED, CorrectiveActionStatus.ASSIGNED,
                             CorrectiveActionStatus.IN_PROGRESS) and action.due_date:
            if action.due_date < now:
                _notify(
                    db,
                    alert_type=AlertType.GOV_ACTION_OVERDUE,
                    title=f"Hatua #{action.id} imepita muda",
                    message=(
                        f"Hatua ya kusahihisha #{action.id} (ripoti "
                        f"{action.report.reference}) imepitwa tarehe ya kukamilika. "
                        "Inahitaji ufuatiliaji."
                    ),
                    area_id=action.report.area_id,
                    entity_id=action.report.id,
                    severity=AlertSeverity.RED,
                )
                created["action_overdue"] += 1
            elif (action.due_date - now) <= timedelta(days=3):
                _notify(
                    db,
                    alert_type=AlertType.GOV_ACTION_DUE_SOON,
                    title=f"Hatua #{action.id} inakaribia mwisho",
                    message=(
                        f"Hatua #{action.id} (ripoti {action.report.reference}) "
                        "inatakaribia tarehe yake ya kukamilika."
                    ),
                    area_id=action.report.area_id,
                    entity_id=action.report.id,
                )
                created["action_due_soon"] += 1

    if any(created.values()):
        record_audit(
            db,
            actor="system:gov-sweep",
            action="GOV_SWEEP_RUN",
            entity="gov_report",
            payload=created,
        )
        db.commit()
    return created
