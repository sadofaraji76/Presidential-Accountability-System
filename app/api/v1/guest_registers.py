"""Guest-house security registers — kitabu cha wageni (Section 6B)."""

from __future__ import annotations

import base64
import binascii
import hashlib
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.hashchain import record_audit
from app.core.types import UserRole
from app.db.session import get_db
from app.models.guest_register import Establishment, GuestRegisterSubmission
from app.models.user import User
from app.schemas.guest_register import (
    EstablishmentCreate,
    EstablishmentOut,
    GuestSubmissionIn,
    GuestSubmissionOut,
    GuestSubmissionResult,
)
from app.services.areas import subtree_ids, visible_area_ids

router = APIRouter(prefix="/guest-registers", tags=["guest-registers"])


@router.post("/establishments", response_model=EstablishmentOut, status_code=201)
def register_establishment(
    payload: EstablishmentCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Establishment:
    """Register the sending phone number against the licensed establishment
    to reduce anonymous spam."""
    if current.role not in (UserRole.POLICE, UserRole.WEO, UserRole.COUNCIL_OFFICER,
                            UserRole.NATIONAL_OFFICER, UserRole.ADMIN):
        raise HTTPException(403, "Polisi wa kituo (ward) au ngazi ya juu inahitajika.")
    establishment = Establishment(**payload.model_dump())
    db.add(establishment)
    db.commit()
    db.refresh(establishment)
    return establishment


@router.get("/establishments", response_model=list[EstablishmentOut])
def list_establishments(
    ward_id: int | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Establishment]:
    q = select(Establishment)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Establishment.ward_id.in_(scope))
    if ward_id is not None:
        q = q.where(Establishment.ward_id == ward_id)
    return list(db.scalars(q.order_by(Establishment.id)))


@router.post("/submissions", response_model=GuestSubmissionResult, status_code=201)
def submit_register(
    payload: GuestSubmissionIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> GuestSubmissionResult:
    """Photo of the day's page → hashed, timestamped, routed to the ward police.

    The paper register remains valid; this creates a durable digital copy and
    audit trail. A confirmation is returned to the operator.
    """
    establishment = db.scalars(
        select(Establishment).where(Establishment.phone == payload.establishment_phone)
    ).first()
    if establishment is None:
        raise HTTPException(
            422,
            "Namba hii ya simu haijasajiliwa kwa kituo chochote. Wasiliana na polisi wa kituo.",
        )

    if payload.image_hash:
        image_hash = payload.image_hash.lower()
    elif payload.image_base64:
        try:
            raw = base64.b64decode(payload.image_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "image_base64 si sahihi.") from None
        image_hash = hashlib.sha256(raw).hexdigest()
    else:
        raise HTTPException(422, "Tuma image_hash au image_base64.")

    submission = GuestRegisterSubmission(
        establishment_id=establishment.id,
        register_date=payload.register_date or datetime.now(UTC).date(),
        image_hash=image_hash,
        lat=payload.lat,
        lon=payload.lon,
        routed_ward_id=establishment.ward_id,
    )
    db.add(submission)
    db.flush()
    record_audit(
        db,
        actor=f"establishment:{establishment.name}",
        action="GUEST_REGISTER_SUBMITTED",
        entity="guest_register_submission",
        entity_id=submission.id,
        payload={"ward_id": establishment.ward_id, "hash": image_hash[:16] + "…"},
    )
    db.commit()
    db.refresh(submission)
    return GuestSubmissionResult(
        submission=submission,
        message=(
            f"Asante {establishment.name}. Picha ya kitabu cha wageni imepokelewa "
            f"na imeshughulikiwa kwa usalama. Endelea kujaza kitabu kama kawaida."
        ),
    )


@router.get("/submissions")
def list_submissions(
    ward_id: int | None = None,
    register_date: str | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Ward police archive view: submissions + establishments still missing
    today (soft alert threshold, Section 6B)."""
    if current.role not in (UserRole.POLICE, UserRole.WEO, UserRole.COUNCIL_OFFICER,
                            UserRole.REGION_OFFICER, UserRole.NATIONAL_OFFICER, UserRole.ADMIN,
                            UserRole.AUDITOR):
        raise HTTPException(403, "Polisi wa kituo au ngazi ya juu inahitajika.")
    q = select(GuestRegisterSubmission)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(GuestRegisterSubmission.routed_ward_id.in_(scope))
    if ward_id is not None:
        q = q.where(GuestRegisterSubmission.routed_ward_id == ward_id)
    if register_date:
        q = q.where(GuestRegisterSubmission.register_date == register_date)
    submissions = list(db.scalars(q.order_by(GuestRegisterSubmission.id.desc())))
    today = datetime.now(UTC).date().isoformat()
    est_q = select(Establishment)
    if scope is not None:
        est_q = est_q.where(Establishment.ward_id.in_(scope))
    establishments = list(db.scalars(est_q))
    submitted_ids = {s.establishment_id for s in submissions} if register_date == today else set(
        db.scalars(
            select(GuestRegisterSubmission.establishment_id).where(
                GuestRegisterSubmission.register_date == today
            )
        ).all()
    )
    return {
        "submissions": [
            GuestSubmissionOut.model_validate(s).model_dump(mode="json") for s in submissions[:100]
        ],
        "missing_today": [
            {"id": e.id, "name": e.name, "phone": e.phone}
            for e in establishments
            if e.id not in submitted_ids
        ],
        "note": "Missing daily submissions generate a soft alert to the ward level.",
    }


@router.get("/ward/{ward_id}/subtree")
def ward_subtree(ward_id: int, db: Session = Depends(get_db)) -> dict:
    return {"ward_id": ward_id, "subtree": sorted(subtree_ids(db, ward_id))}
