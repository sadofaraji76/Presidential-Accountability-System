"""Subsidy, input & relief distribution tracking (Section 6C.3)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.types import UserRole
from app.db.session import get_db
from app.models.subsidy import SubsidyConfirmation, SubsidyDistribution
from app.models.user import User
from app.schemas.subsidy import ConfirmationIn, DistributionCreate, DistributionOut
from app.services.alerts import detect_subsidy_gaps
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/subsidies", tags=["subsidies"])

OFFICERS = (UserRole.VEO, UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
            UserRole.NATIONAL_OFFICER, UserRole.ADMIN)


@router.post("/distributions", response_model=DistributionOut, status_code=201)
def create_distribution(
    payload: DistributionCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> SubsidyDistribution:
    """Officer records the distribution with photo of the list + recipients."""
    if current.role not in OFFICERS:
        raise HTTPException(403, "Afisa mhusika anahitajika.")
    data = payload.model_dump(exclude={"officer_id"})
    distribution = SubsidyDistribution(
        **data,
        officer_id=payload.officer_id or current.id,
        distributed_at=datetime.now(UTC),
    )
    db.add(distribution)
    db.commit()
    db.refresh(distribution)
    return distribution


@router.get("/distributions", response_model=list[DistributionOut])
def list_distributions(
    area_id: int | None = None,
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[SubsidyDistribution]:
    q = select(SubsidyDistribution)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(SubsidyDistribution.area_id.in_(scope))
    if area_id is not None:
        q = q.where(SubsidyDistribution.area_id == area_id)
    return list(db.scalars(q.order_by(SubsidyDistribution.id.desc()).limit(limit)))


@router.get("/distributions/{distribution_id}")
def distribution_detail(
    distribution_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Distribution vs confirmed receipts; large gaps → automatic review."""
    distribution = db.get(SubsidyDistribution, distribution_id)
    if distribution is None:
        raise HTTPException(404, "Usambazaji haupo.")
    confirmations = list(
        db.scalars(
            select(SubsidyConfirmation).where(
                SubsidyConfirmation.distribution_id == distribution.id
            )
        )
    )
    confirmed = [c for c in confirmations if c.confirmed]
    confirmed_pct = (
        round(100.0 * len(confirmed) / distribution.recipients_reported, 1)
        if distribution.recipients_reported
        else None
    )
    return {
        "distribution": DistributionOut.model_validate(distribution).model_dump(mode="json"),
        "confirmed_count": len(confirmed),
        "confirmed_pct": confirmed_pct,
        "gap_pct": round(100.0 - confirmed_pct, 1) if confirmed_pct is not None else None,
        "confirmations": [
            {"confirmed": c.confirmed, "channel": c.channel, "confirmed_at": c.confirmed_at}
            for c in confirmations
        ],
    }


@router.post("/distributions/{distribution_id}/confirmations", status_code=201)
def confirm_receipt(
    distribution_id: int,
    payload: ConfirmationIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> dict:
    """Beneficiary confirms (or denies) receipt via a simple reply."""
    distribution = db.get(SubsidyDistribution, distribution_id)
    if distribution is None:
        raise HTTPException(404, "Usambazaji haupo.")
    db.add(
        SubsidyConfirmation(
            distribution_id=distribution.id,
            confirmed=payload.confirmed,
            channel=payload.channel,
            confirmed_at=datetime.now(UTC),
        )
    )
    db.commit()
    # Large gaps between "distributed" and "confirmed received" generate an
    # automatic review alert — run the detector immediately.
    created = detect_subsidy_gaps(db)
    new_for_this = [a for a in created if a.entity_id == distribution.id]
    if new_for_this:
        db.commit()
    return {
        "confirmed": payload.confirmed,
        "message": "Asante kwa kuthibitisha." if payload.confirmed
        else "Taarifa yako imepokewa; itafanyiwa ukaguzi.",
        "review_alert_raised": bool(new_for_this),
    }
