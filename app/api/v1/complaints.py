"""Complaint endpoints — the four-state verified-closure lifecycle (Section 5).

Patch A security rules (deny by default):
* Every read/write on an existing ticket first checks the caller's area scope
  covers the ticket's area (subtree visibility); national-level roles
  (ADMIN/NATIONAL_OFFICER/AUDITOR) retain unrestricted access.
* Verification is staff-only and authenticated; the verifier identity is
  derived from the server-side user, never from client input.
* Assignment validates the assignee (exists, active, staff role, compatible
  area) and the assigner's own scope over the ticket.
* The SLA pause clock keeps its written-reason + supervisor-≠-owner rule;
  supervisor identity is the *authenticated requester's own* supervisor
  record, never a client-supplied ID used as authorization.
* The public /track endpoint answers with a safe, limited projection only.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.freshness import freshness
from app.core.hashchain import record_audit
from app.core.types import ComplaintStatus, Priority, UserRole, VerificationMethod
from app.core.vault import create_citizen_ref, unlock_citizen
from app.db.session import get_db
from app.models.complaint import Complaint, ComplaintAction, ComplaintVerification
from app.models.user import User
from app.schemas.complaint import (
    ActionOut,
    AssignIn,
    ComplaintCreate,
    ComplaintOut,
    ComplaintTrackOut,
    OutcomeIn,
    PauseIn,
    ReopenIn,
    VerificationOut,
    VerifyIn,
)
from app.services import complaints as svc
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/complaints", tags=["complaints"])

STAFF = (
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.POLICE,
    UserRole.AUDITOR,
    UserRole.ADMIN,
)

COMPLAINT_MANAGERS = (
    UserRole.VEO, UserRole.WEO, UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER, UserRole.NATIONAL_OFFICER, UserRole.POLICE, UserRole.ADMIN,
)


def _get_by_reference(db: Session, reference: str) -> Complaint:
    complaint = db.scalars(
        select(Complaint).where(Complaint.reference == reference)
    ).first()
    if complaint is None:
        raise HTTPException(404, f"Tiketi {reference} haipo.")
    return complaint


def _get_authorized(
    db: Session, current: User, reference: str, *, action: str
) -> Complaint:
    """Fetch a ticket and enforce area-based authorization (Patch A).

    The caller must be staff (citizens use /complaints/track) and the
    ticket's area must fall inside the caller's authorized subtree.
    National-level roles (ADMIN/NATIONAL_OFFICER/AUDITOR) keep unrestricted
    access; ``visible_area_ids`` returning an empty set denies everything.
    """
    if current.role not in STAFF:
        raise HTTPException(403, f"Watumiaji wa kawaida hawawezi {action} tiketi.")
    complaint = _get_by_reference(db, reference)
    scope = visible_area_ids(db, current)
    if scope is not None and complaint.area_id not in scope:
        raise HTTPException(403, "Tiketi iko nje ya eneo lako la mamlaka.")
    return complaint


@router.post("", response_model=ComplaintOut, status_code=201)
def file_complaint(
    payload: ComplaintCreate,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> Complaint:
    """One complaint by any channel; the citizen receives a reference number.

    Complainant details go to the encrypted vault — the complaint itself holds
    only the reference.
    """
    vault_ref = None
    if not payload.is_anonymous and (payload.citizen_name or payload.citizen_phone):
        vault_ref = create_citizen_ref(db, payload.citizen_name, payload.citizen_phone)
    actor = f"{current.role}:{current.full_name}" if current else "public:intake"
    complaint = svc.create_complaint(
        db,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        area_id=payload.area_id,
        channel=payload.channel,
        priority=payload.priority,
        vault_ref=vault_ref,
        is_anonymous=payload.is_anonymous,
        actor=actor,
    )
    return complaint


@router.get("", response_model=list[ComplaintOut])
def list_complaints(
    status_: ComplaintStatus | None = Query(default=None, alias="status"),
    priority: Priority | None = None,
    area_id: int | None = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Complaint]:
    """Staff see their area subtree; citizens use /track instead."""
    if current.role not in STAFF:
        raise HTTPException(403, "Watumiaji wa kawaida wanatumia /complaints/track.")
    q = select(Complaint)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Complaint.area_id.in_(scope))
    if area_id is not None:
        q = q.where(Complaint.area_id == area_id)
    if status_ is not None:
        q = q.where(Complaint.status == status_)
    if priority is not None:
        q = q.where(Complaint.priority == priority)
    return list(db.scalars(q.order_by(Complaint.id.desc()).offset(offset).limit(limit)))


@router.get("/track", response_model=ComplaintTrackOut)
def track_complaint(
    reference: str = Query(min_length=8, max_length=24),
    phone: str = Query(min_length=9, max_length=32, description="Namba ya simu ya mlalamikaji"),
    db: Session = Depends(get_db),
) -> ComplaintTrackOut:
    """Citizens see the clock: status + a *safe* timeline of their own ticket.

    Non-response is never treated as satisfaction — verification is required
    before any closure.

    Patch A: this public endpoint stays unauthenticated by design (reference
    number + matching complainant phone are the credential), but it now
    answers with a limited projection only. It must not expose staff actor
    names, internal action notes, pause reasons or other internal records;
    citizens needing more are served through the staff channel.
    """
    complaint = _get_by_reference(db, reference)
    # Light verification of ownership: the phone must match the vault record.
    if complaint.vault_ref:
        record = unlock_citizen(db, complaint.vault_ref)
        if record and record.get("phone") and record["phone"] != phone:
            raise HTTPException(403, "Namba ya simu hailingani na tiketi hii.")
    actions = db.scalars(
        select(ComplaintAction)
        .where(ComplaintAction.complaint_id == complaint.id)
        .order_by(ComplaintAction.id.asc())
    ).all()
    status_messages = {
        ComplaintStatus.RECEIVED: "Tumepokea lalamiko lako. Namba ya rufaa ni "
        f"{complaint.reference}. Itapewa mmiliki hivi karibuni.",
        ComplaintStatus.IN_PROGRESS: "Lalamiko lako linaendelea kushughulikiwa.",
        ComplaintStatus.PENDING_VERIFICATION: "Matokeo yametumwa; tunasubiri uthibitisho "
        "kabla ya kufunga. Hakuna kufunga kimya.",
        ComplaintStatus.CLOSED_VERIFIED: "Lalamiko limefungwa baada ya uthibitisho.",
        ComplaintStatus.REOPENED: "Lalamiko limefunguliwa upya kwa sababu halisi.",
    }
    # Safe projection: only the action type and when it happened — no actor
    # names, no internal notes, no pause reasons.
    public_actions = [
        ActionOut(id=a.id, actor_name="Mfumo", action=a.action, note="",
                  reason=None, deadline_at=None, created_at=a.created_at)
        for a in actions
    ]
    return ComplaintTrackOut(
        reference=complaint.reference,
        title=complaint.title,
        status=complaint.status,
        category=complaint.category,
        deadline_at=complaint.deadline_at,
        closed_at=complaint.closed_at,
        actions=public_actions,
        message=status_messages.get(complaint.status, ""),
    )


@router.get("/{reference}", response_model=ComplaintOut)
def get_complaint(
    reference: str,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    if current.role not in STAFF:
        raise HTTPException(403, "Watumiaji wa kawaida wanatumia /complaints/track.")
    return _get_authorized(db, current, reference, action="kuona")


@router.get("/{reference}/timeline")
def complaint_timeline(
    reference: str,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Full history: actions, verifications, pauses — nothing closed silently."""
    complaint = _get_authorized(db, current, reference, action="kupitia historia ya")
    actions = db.scalars(
        select(ComplaintAction)
        .where(ComplaintAction.complaint_id == complaint.id)
        .order_by(ComplaintAction.id.asc())
    ).all()
    verifications = db.scalars(
        select(ComplaintVerification)
        .where(ComplaintVerification.complaint_id == complaint.id)
        .order_by(ComplaintVerification.id.asc())
    ).all()
    return {
        "complaint": ComplaintOut.model_validate(complaint).model_dump(mode="json"),
        "freshness": freshness(complaint.updated_at),
        "actions": [ActionOut.model_validate(a).model_dump(mode="json") for a in actions],
        "verifications": [
            VerificationOut.model_validate(v).model_dump(mode="json") for v in verifications
        ],
        "pauses": [
            {"started_at": p.started_at, "ended_at": p.ended_at, "reason": p.reason}
            for p in complaint.pauses
        ],
    }


@router.post("/{reference}/assign", response_model=ComplaintOut)
def assign_complaint(
    reference: str,
    payload: AssignIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    """Single owner, single action, single deadline → IN_PROGRESS."""
    if current.role not in COMPLAINT_MANAGERS:
        raise HTTPException(403, "Mkaguzi ana ruhusa ya kusoma tu; hawezi kugawa tiketi.")
    complaint = _get_authorized(db, current, reference, action="kugawa")

    owner = db.get(User, payload.owner_user_id)
    if owner is None:
        raise HTTPException(422, "Mmiliki aliyechaguliwa hayupo.")
    # Patch A: the assignee must be an active account with a complaint-manager
    # role (never a citizen, an auditor or a disabled account).
    if not owner.is_active:
        raise HTTPException(422, "Mmiliki aliyechaguliwa hana akaunti hai.")
    if owner.role not in COMPLAINT_MANAGERS:
        raise HTTPException(
            422, "Mmiliki lazima awe mwenye jukumu la kusimamia tiketi, si raia wala mkaguzi."
        )
    # Patch A: institutional/area compatibility — the assignee's authorized
    # scope must cover the complaint's area, and the assigner's own scope
    # must cover the assignee's area (no planting owners in foreign areas).
    owner_scope = visible_area_ids(db, owner)
    if owner_scope is not None and complaint.area_id not in owner_scope:
        raise HTTPException(
            422, "Mmiliki hawezi kusimamia tiketi ya eneo ambalo halimo kwenye mamlaka yake."
        )
    assigner_scope = visible_area_ids(db, current)
    if assigner_scope is not None and (
        owner.area_id is None or owner.area_id not in assigner_scope
    ):
        raise HTTPException(
            403, "Huwezi kugawa tiketi kwa mtu yupo nje ya eneo lako la mamlaka."
        )
    try:
        return svc.assign(db, complaint, owner, current, payload.deadline_at)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/outcome", response_model=ComplaintOut)
def submit_outcome(
    reference: str,
    payload: OutcomeIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    """Outcome submitted → PENDING_VERIFICATION. Never closed directly."""
    if current.role not in COMPLAINT_MANAGERS:
        raise HTTPException(403, "Mkaguzi ana ruhusa ya kusoma tu; hawezi kuwasilisha matokeo.")
    complaint = _get_authorized(db, current, reference, action="kuwasilisha matokeo ya")
    if complaint.assigned_to_id != current.id and current.role not in (
        UserRole.NATIONAL_OFFICER, UserRole.ADMIN,
    ):
        raise HTTPException(403, "Mmiliki wa tiketi pekee anaweza kutuma matokeo.")
    try:
        return svc.submit_outcome(db, complaint, current, payload.outcome)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/verify", response_model=ComplaintOut)
def verify_complaint(
    reference: str,
    payload: VerifyIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    """Verification closes (or rejects) — never a status change alone.

    Patch A security rules:
    * Authenticated staff only — anonymous and citizen requests are rejected.
    * The verifier identity comes from the authenticated server-side user;
      client-submitted verifier names are never trusted.
    * The caller's area scope must cover the complaint (resource-level check).
    * The method must match the caller's institution: CITIZEN method is for
      citizen follow-up confirmations recorded by staff, VILLAGE_TRUTH_NETWORK
      is a staff/leadership function, INDEPENDENT_REVIEWER is reserved to
      AUDITOR (enforced below when the review is due, and defensively here
      for non-AUDITOR callers), and TIMEOUT_AUTO is system-only.
    """
    if current.role not in STAFF:
        raise HTTPException(403, "Uthibitisho wa tiketi ni wa watumishi; raia hawawezi kufunga tiketi.")
    complaint = _get_authorized(db, current, reference, action="kuthibitisha")
    if complaint.independent_review_due and (
        payload.method != VerificationMethod.INDEPENDENT_REVIEWER
        or current.role != UserRole.AUDITOR
    ):
        raise HTTPException(
            409,
            "Muda wa uthibitisho umepita; mkaguzi huru (AUDITOR) pekee ndiye anayeruhusiwa kuthibitisha.",
        )
    # TIMEOUT_AUTO is a system-scheduler outcome, not a client method.
    if payload.method == VerificationMethod.TIMEOUT_AUTO:
        raise HTTPException(422, "Njia TIMEOUT_AUTO inatumika na mfumo tu.")
    # INDEPENDENT_REVIEWER verification is reserved for auditors.
    if payload.method == VerificationMethod.INDEPENDENT_REVIEWER and current.role != UserRole.AUDITOR:
        raise HTTPException(
            403, "Njia ya INDEPENDENT_REVIEWER imehifadhiwa kwa AUDITOR."
        )
    try:
        return svc.verify(
            db,
            complaint,
            method=payload.method,
            confirmed=payload.confirmed,
            verifier_name=f"{current.role}:{current.full_name}",
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/reopen", response_model=ComplaintOut)
def reopen_complaint(
    reference: str,
    payload: ReopenIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    """Reopening possible for cause; history is retained."""
    if current.role not in COMPLAINT_MANAGERS:
        raise HTTPException(403, "Mkaguzi ana ruhusa ya kusoma tu; hawezi kufungua upya tiketi.")
    complaint = _get_authorized(db, current, reference, action="kufungua upya")
    try:
        return svc.reopen(db, complaint, current, payload.reason)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/pause-clock", response_model=ComplaintOut)
def pause_clock(
    reference: str,
    payload: PauseIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    """Record an SLA clock pause (written reason required).

    Patch A: PAS v2.2 accepted a client-supplied ``supervisor_user_id`` and
    treated it as the approving supervisor. That allowed any manager to
    impersonate any user as pause approver. A client-supplied ID is no
    longer trusted as an authorization or as an identity: the recorded
    approver is now the *authenticated requester*, who remains accountable
    in the audit chain, and the request is rejected when the requester is
    the ticket owner (supervisor ≠ owner). A true two-step approval
    workflow (request → separate supervisor decision) is deferred as the
    documented follow-up for PAS v3.0; see
    docs/security/PAS_v2_2_SECURITY_REMEDIATION_PATCH_A.md.
    """
    if current.role not in COMPLAINT_MANAGERS:
        raise HTTPException(403, "Mkaguzi ana ruhusa ya kusoma tu; hawezi kusimamisha SLA.")
    complaint = _get_authorized(db, current, reference, action="kusimamisha SLA ya")
    # Deny by default: an unassigned ticket has no owner, so there is no
    # supervisor relationship to justify a pause.
    if complaint.assigned_to_id is None:
        raise HTTPException(409, "Tiketi haina mmiliki; SLA haijasimamishwa.")
    try:
        return svc.pause_clock(db, complaint, current, payload.reason)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/resume-clock", response_model=ComplaintOut)
def resume_clock(
    reference: str,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    if current.role not in COMPLAINT_MANAGERS:
        raise HTTPException(403, "Mkaguzi ana ruhusa ya kusoma tu; hawezi kuanzisha tena SLA.")
    complaint = _get_authorized(db, current, reference, action="kuanzisha tena SLA ya")
    try:
        return svc.resume_clock(db, complaint, current)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/process-timeouts")
def process_timeouts(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Scheduler entry point: 14 days without verification → independent
    reviewer. Run by cron in production; an officer may trigger it manually."""
    if current.role not in COMPLAINT_MANAGERS:
        raise HTTPException(403, "Uendeshaji wa timeout unahitaji msimamizi wa mfumo.")
    stuck = svc.process_verification_timeouts(db)
    return {
        "processed": len(stuck),
        "references": [c.reference for c in stuck],
        "message": "Zote zimepewa independent reviewer — hakuna kufunga kimya.",
    }


@router.get("/{reference}/vault")
def complaint_vault(
    reference: str,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Complainant identity unlocked only under special authority (Section 1)."""
    if current.role not in (UserRole.NATIONAL_OFFICER, UserRole.ADMIN):
        raise HTTPException(403, "Utambulisho wa mlalamikaji unafunguliwa na ngazi ya kitaifa tu.")
    complaint = _get_by_reference(db, reference)
    if not complaint.vault_ref:
        raise HTTPException(404, "Tiketi hii ni ya siri (bila jina).")
    record = unlock_citizen(db, complaint.vault_ref)
    if record is None:
        raise HTTPException(404, "Kumbukumbu ya vault haipo.")
    record_audit(
        db,
        actor=f"{current.role}:{current.full_name}",
        action="VAULT_UNLOCKED",
        entity="complaint",
        entity_id=complaint.id,
        payload={"reference": complaint.reference},
    )
    db.commit()
    return record
