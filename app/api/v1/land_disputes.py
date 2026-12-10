"""Early land & boundary dispute logging (Section 6C.6)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.hashchain import record_audit
from app.core.types import LandDisputeStatus, UserRole
from app.db.session import get_db
from app.models.land_dispute import LandDispute
from app.models.user import User
from app.schemas.land_dispute import LandDisputeCreate, LandDisputeOut
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/land-disputes", tags=["land-disputes"])

STAFF = (UserRole.WEO, UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
         UserRole.NATIONAL_OFFICER, UserRole.ADMIN)


@router.post("", response_model=LandDisputeOut, status_code=201)
def log_dispute(
    payload: LandDisputeCreate,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> LandDispute:
    """Creates an official timestamped entry — the matter cannot later be
    denied or forgotten. It does not decide ownership."""
    dispute = LandDispute(
        **payload.model_dump(),
        filed_by_name=payload.filed_by_name
        or (current.full_name if current else "Mwananchi"),
    )
    db.add(dispute)
    db.flush()
    record_audit(
        db,
        actor=f"citizen:{dispute.filed_by_name}",
        action="LAND_DISPUTE_LOGGED",
        entity="land_dispute",
        entity_id=dispute.id,
        payload={"area_id": dispute.area_id},
    )
    db.commit()
    db.refresh(dispute)
    return dispute


@router.get("", response_model=list[LandDisputeOut])
def list_disputes(
    status: LandDisputeStatus | None = None,
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[LandDispute]:
    q = select(LandDispute)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(LandDispute.area_id.in_(scope))
    if status is not None:
        q = q.where(LandDispute.status == status)
    return list(db.scalars(q.order_by(LandDispute.id.desc()).limit(limit)))


@router.post("/{dispute_id}/refer", response_model=LandDisputeOut)
def refer_dispute(
    dispute_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LandDispute:
    """Refer to the relevant land office / ward tribunal support structure."""
    if current.role not in STAFF:
        raise HTTPException(403, "Ngazi ya ward au juu zaidi inahitajika.")
    dispute = db.get(LandDispute, dispute_id)
    if dispute is None:
        raise HTTPException(404, "Kumbukumbu haipo.")
    dispute.status = LandDisputeStatus.REFERRED
    dispute.referred_at = datetime.now(UTC)
    db.commit()
    db.refresh(dispute)
    return dispute


@router.post("/{dispute_id}/resolve", response_model=LandDisputeOut)
def resolve_dispute(
    dispute_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LandDispute:
    if current.role not in STAFF:
        raise HTTPException(403, "Ngazi ya ward au juu zaidi inahitajika.")
    dispute = db.get(LandDispute, dispute_id)
    if dispute is None:
        raise HTTPException(404, "Kumbukumbu haipo.")
    dispute.status = LandDisputeStatus.RESOLVED
    dispute.resolved_at = datetime.now(UTC)
    db.commit()
    db.refresh(dispute)
    return dispute
