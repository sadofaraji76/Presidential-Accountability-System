"""Complaint (ticket) workflow — the verified-closure core (Section 5).

Rules enforced here:
* A ticket is never closed by a status change alone — a verification record
  (citizen, Village Truth Network or independent reviewer) is required.
* Non-response is never treated as satisfaction: 14 days after the outcome was
  submitted, the case moves to an independent reviewer.
* High-value cases (HIGH priority) close only with Village Truth Network or
  independent reviewer confirmation.
* Pausing the SLA clock requires a written reason and a supervisor who is not
  the ticket owner; both gross and net time are kept.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hashchain import record_audit
from app.core.types import (
    CATEGORY_ROUTING,
    AlertSeverity,
    AlertType,
    Channel,
    ComplaintCategory,
    ComplaintStatus,
    Priority,
    VerificationMethod,
)
from app.models.alert import Alert
from app.models.complaint import Complaint, ComplaintAction, SLAPause
from app.models.user import User

OPEN_STATES = (ComplaintStatus.RECEIVED, ComplaintStatus.IN_PROGRESS, ComplaintStatus.REOPENED)


def utcnow() -> datetime:
    return datetime.now(UTC)


def next_reference(db: Session) -> str:
    year = utcnow().year
    count = len(db.query(Complaint).all())
    return f"PAS-{year}-{count + 1:06d}"


def resolution_deadline(priority: Priority, start: datetime) -> datetime:
    days = {
        Priority.EMERGENCY: settings.resolution_sla_days_emergency,
        Priority.HIGH: settings.resolution_sla_days_high,
    }.get(priority, settings.resolution_sla_days_normal)
    return start + timedelta(days=days)


def create_complaint(
    db: Session,
    *,
    title: str,
    description: str,
    category: ComplaintCategory,
    area_id: int,
    channel: Channel,
    priority: Priority = Priority.NORMAL,
    vault_ref: str | None = None,
    is_anonymous: bool = False,
    actor: str = "system:intake",
) -> Complaint:
    """Intake: reference issued, routed by category, deadline set by priority."""
    complaint = Complaint(
        reference=next_reference(db),
        title=title,
        description=description,
        category=category,
        channel=channel,
        priority=priority,
        status=ComplaintStatus.RECEIVED,
        area_id=area_id,
        vault_ref=vault_ref,
        is_anonymous=is_anonymous,
        routed_to=CATEGORY_ROUTING.get(category),
        deadline_at=resolution_deadline(priority, utcnow()),
    )
    db.add(complaint)
    db.flush()
    record_audit(
        db,
        actor=actor,
        action="COMPLAINT_RECEIVED",
        entity="complaint",
        entity_id=complaint.id,
        payload={"reference": complaint.reference, "category": category, "area_id": area_id},
    )
    db.commit()
    return complaint


def log_action(
    db: Session,
    complaint: Complaint,
    *,
    actor: User | None,
    action: str,
    note: str = "",
    reason: str | None = None,
    deadline_at: datetime | None = None,
) -> ComplaintAction:
    entry = ComplaintAction(
        complaint_id=complaint.id,
        actor_id=actor.id if actor else None,
        actor_name=actor.full_name if actor else "Mfumo",
        action=action,
        note=note,
        reason=reason,
        deadline_at=deadline_at,
    )
    db.add(entry)
    return entry


def assign(
    db: Session, complaint: Complaint, owner: User, actor: User, deadline_at: datetime | None = None
) -> Complaint:
    """Single owner, single action, single deadline → IN_PROGRESS."""
    if complaint.status not in OPEN_STATES:
        raise ValueError("Tiketi imefungwa; fungua upya kwanza (reopen).")
    complaint.assigned_to_id = owner.id
    complaint.status = ComplaintStatus.IN_PROGRESS
    complaint.deadline_at = deadline_at or (
        resolution_deadline(complaint.priority, utcnow())
    )
    if complaint.first_response_at is None:
        complaint.first_response_at = utcnow()  # first response ≠ resolution
    log_action(db, complaint, actor=actor, action="ASSIGN", note=f"Owner: {owner.full_name}",
               deadline_at=complaint.deadline_at)
    record_audit(db, actor=f"{actor.role}:{actor.full_name}", action="COMPLAINT_ASSIGNED",
                 entity="complaint", entity_id=complaint.id,
                 payload={"owner": owner.full_name, "status": complaint.status.value})
    db.commit()
    return complaint


def submit_outcome(db: Session, complaint: Complaint, actor: User, outcome: str) -> Complaint:
    """Outcome submitted → PENDING_VERIFICATION (never closed directly)."""
    if complaint.status != ComplaintStatus.IN_PROGRESS:
        raise ValueError("Tiketi haitawi kufungwa bila mmiliki (assign kwanza).")
    complaint.status = ComplaintStatus.PENDING_VERIFICATION
    complaint.verification_deadline_at = utcnow() + timedelta(
        days=settings.verification_timeout_days
    )
    log_action(db, complaint, actor=actor, action="SUBMIT_OUTCOME", note=outcome)
    record_audit(db, actor=f"{actor.role}:{actor.full_name}", action="OUTCOME_SUBMITTED",
                 entity="complaint", entity_id=complaint.id, payload={"outcome": outcome[:200]})
    db.commit()
    return complaint


def verify(
    db: Session,
    complaint: Complaint,
    *,
    method: VerificationMethod,
    confirmed: bool,
    verifier_name: str,
    notes: str = "",
) -> Complaint:
    """Verification decides closure. Rejected outcomes go back to IN_PROGRESS.

    Patch A: ``verifier_name`` must be supplied by the API layer from the
    authenticated server-side user (format ``ROLE:Full Name``); it is never
    taken from client input.
    """
    from app.models.complaint import ComplaintVerification

    if complaint.status != ComplaintStatus.PENDING_VERIFICATION:
        raise ValueError("Hali sio PENDING_VERIFICATION.")

    if (
        confirmed
        and settings.village_truth_required
        and complaint.priority == Priority.HIGH
        and method in (VerificationMethod.CITIZEN,)
    ):
        raise ValueError(
            "Kesi za thamani kubwa (HIGH) hufungwa na Village Truth Network "
            "au independent reviewer tu — sio uthibitisho wa mzazi pekeake."
        )

    db.add(
        ComplaintVerification(
            complaint_id=complaint.id,
            method=method.value,
            verified_by_name=verifier_name,
            confirmed=confirmed,
            notes=notes,
        )
    )
    if confirmed:
        now = utcnow()
        complaint.status = ComplaintStatus.CLOSED_VERIFIED
        complaint.closed_at = now
        start = complaint.created_at or now
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        complaint.gross_seconds = (now - start).total_seconds()
        complaint.net_seconds = complaint.gross_seconds - complaint.paused_seconds
    else:
        complaint.status = ComplaintStatus.IN_PROGRESS
    record_audit(
        db,
        actor=f"verify:{verifier_name}",
        action="VERIFIED" if confirmed else "VERIFICATION_REJECTED",
        entity="complaint",
        entity_id=complaint.id,
        payload={"method": method.value, "notes": notes[:200]},
    )
    db.commit()
    return complaint


def reopen(db: Session, complaint: Complaint, actor: User, reason: str) -> Complaint:
    """Reopening possible for cause; history retained."""
    if complaint.status != ComplaintStatus.CLOSED_VERIFIED:
        raise ValueError("Tiketi haijafungwa; haitawi kufunguliwa upya.")
    complaint.status = ComplaintStatus.REOPENED
    complaint.reopen_count += 1
    complaint.closed_at = None
    complaint.verification_deadline_at = None
    complaint.independent_review_due = False
    complaint.deadline_at = resolution_deadline(complaint.priority, utcnow())
    log_action(db, complaint, actor=actor, action="REOPEN", reason=reason)
    record_audit(db, actor=f"{actor.role}:{actor.full_name}", action="COMPLAINT_REOPENED",
                 entity="complaint", entity_id=complaint.id, payload={"reason": reason})
    db.commit()
    return complaint


def pause_clock(db: Session, complaint: Complaint, requester: User, reason: str) -> Complaint:
    """Record a pause with a written reason.

    Patch A: ``requester`` is the authenticated user asking for the pause
    (previously a client-supplied "supervisor" whose identity was trusted
    blindly). The approver recorded on the pause, in the action log and in
    the hash-chained audit entry is that same authenticated requester, who
    remains accountable. The supervisor-≠-owner rule is still enforced: the
    ticket owner cannot pause their own clock. A full two-step approval
    (request → separate supervisor decision) is deferred to PAS v3.0.
    """
    if complaint.clock_paused:
        raise ValueError("Saa imekwisha simamishwa.")
    if requester.id == complaint.assigned_to_id:
        raise ValueError("Supervisor lazima awe tofauti na mmiliki wa tiketi.")
    db.add(
        SLAPause(
            complaint_id=complaint.id,
            started_at=utcnow(),
            reason=reason,
            approved_by_id=requester.id,
        )
    )
    complaint.clock_paused = True
    log_action(db, complaint, actor=requester, action="PAUSE_CLOCK", reason=reason)
    record_audit(db, actor=f"{requester.role}:{requester.full_name}", action="CLOCK_PAUSED",
                 entity="complaint", entity_id=complaint.id, payload={"reason": reason})
    db.commit()
    return complaint


def resume_clock(db: Session, complaint: Complaint, actor: User) -> Complaint:
    if not complaint.clock_paused:
        raise ValueError("Saa haijasimamishwa.")
    pause = (
        db.query(SLAPause)
        .filter(SLAPause.complaint_id == complaint.id, SLAPause.ended_at.is_(None))
        .order_by(SLAPause.id.desc())
        .first()
    )
    if pause:
        ended = utcnow()
        started = pause.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        pause.ended_at = ended
        complaint.paused_seconds += (ended - started).total_seconds()
    complaint.clock_paused = False
    log_action(db, complaint, actor=actor, action="RESUME_CLOCK")
    record_audit(db, actor=f"{actor.role}:{actor.full_name}", action="CLOCK_RESUMED",
                 entity="complaint", entity_id=complaint.id)
    db.commit()
    return complaint


def elapsed_net_seconds(complaint: Complaint) -> float:
    """Gross minus paused; live value for open tickets."""
    now = utcnow()
    start = complaint.created_at or now
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    gross = (now - start).total_seconds()
    live_pause = 0.0
    if complaint.clock_paused:
        # approximated at service level by the caller if needed
        live_pause = 0.0
    return max(gross - complaint.paused_seconds - live_pause, 0.0)


def process_verification_timeouts(db: Session) -> list[Complaint]:
    """14 days without verification → independent reviewer (never auto-closed).

    Run periodically (cron / scheduler); exposed as an API endpoint.
    """
    cutoff = utcnow()
    stuck = db.scalars(
        select(Complaint).where(
            Complaint.status == ComplaintStatus.PENDING_VERIFICATION,
            Complaint.independent_review_due.is_(False),
            Complaint.verification_deadline_at.is_not(None),
            Complaint.verification_deadline_at <= cutoff,
        )
    ).all()
    for complaint in stuck:
        complaint.independent_review_due = True
        db.add(
            Alert(
                alert_type=AlertType.VERIFICATION_TIMEOUT,
                severity=AlertSeverity.SOFT,
                title=f"Uthibitisho umepita siku {settings.verification_timeout_days}",
                message=(
                    f"Tiketi {complaint.reference} imepitwa muda wa uthibitisho; "
                    "imeturnishwa kwa independent reviewer. Haitafungwa kimya."
                ),
                entity="complaint",
                entity_id=complaint.id,
                area_id=complaint.area_id,
                detected_at=utcnow(),
            )
        )
        record_audit(db, actor="system:scheduler", action="VERIFICATION_TIMEOUT",
                     entity="complaint", entity_id=complaint.id,
                     payload={"reference": complaint.reference})
    if stuck:
        db.commit()
    return list(stuck)
