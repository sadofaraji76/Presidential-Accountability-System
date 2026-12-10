"""Positive suggestions & local innovations channel (Section 6C.8)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.hashchain import record_audit
from app.core.types import SuggestionStatus, UserRole
from app.db.session import get_db
from app.models.suggestion import Suggestion
from app.models.user import User
from app.schemas.suggestion import AdoptIn, SuggestionCreate, SuggestionOut
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/suggestions", tags=["suggestions"])

REVIEWERS = (UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER, UserRole.NATIONAL_OFFICER,
             UserRole.ADMIN)


@router.post("", response_model=SuggestionOut, status_code=201)
def submit_suggestion(
    payload: SuggestionCreate,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> Suggestion:
    """Not every submission is a complaint — constructive ideas are welcome."""
    suggestion = Suggestion(
        title=payload.title,
        body=payload.body,
        area_id=payload.area_id,
        submitted_by_name=payload.submitted_by_name
        or (current.full_name if current else "Mwananchi"),
        submitted_by_id=current.id if current else None,
    )
    db.add(suggestion)
    db.commit()
    db.refresh(suggestion)
    return suggestion


@router.get("", response_model=list[SuggestionOut])
def list_suggestions(
    status: SuggestionStatus | None = None,
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Suggestion]:
    q = select(Suggestion)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Suggestion.area_id.in_(scope))
    if status is not None:
        q = q.where(Suggestion.status == status)
    return list(db.scalars(q.order_by(Suggestion.id.desc()).limit(limit)))


@router.post("/{suggestion_id}/review", response_model=SuggestionOut)
def review_suggestion(
    suggestion_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Suggestion:
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Ngazi ya halmashati au juu zaidi inahitajika.")
    suggestion = db.get(Suggestion, suggestion_id)
    if suggestion is None:
        raise HTTPException(404, "Pendekezo halipo.")
    if suggestion.status != SuggestionStatus.SUBMITTED:
        raise HTTPException(409, "Pendekezo hili limeshaanza kupitiwa.")
    suggestion.status = SuggestionStatus.UNDER_REVIEW
    db.commit()
    db.refresh(suggestion)
    return suggestion


@router.post("/{suggestion_id}/adopt", response_model=SuggestionOut)
def adopt_suggestion(
    suggestion_id: int,
    payload: AdoptIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Suggestion:
    """Adopted and verified ideas earn Integrity Points (Section 0: incentives)."""
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Ngazi ya halmashati au juu zaidi inahitajika.")
    suggestion = db.get(Suggestion, suggestion_id)
    if suggestion is None:
        raise HTTPException(404, "Pendekezo halipo.")
    if suggestion.status not in (SuggestionStatus.SUBMITTED, SuggestionStatus.UNDER_REVIEW):
        raise HTTPException(409, "Pendekezo haliwezi kupitishwa tena.")
    suggestion.status = SuggestionStatus.ADOPTED
    suggestion.adopted_at = datetime.now(UTC)
    suggestion.integrity_points_awarded = payload.points
    if suggestion.submitted_by_id:
        author = db.get(User, suggestion.submitted_by_id)
        if author:
            author.integrity_points += payload.points
    record_audit(
        db,
        actor=f"{current.role}:{current.full_name}",
        action="SUGGESTION_ADOPTED",
        entity="suggestion",
        entity_id=suggestion.id,
        payload={"points": payload.points},
    )
    db.commit()
    db.refresh(suggestion)
    return suggestion


@router.post("/{suggestion_id}/reject", response_model=SuggestionOut)
def reject_suggestion(
    suggestion_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Suggestion:
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Ngazi ya halmashati au juu zaidi inahitajika.")
    suggestion = db.get(Suggestion, suggestion_id)
    if suggestion is None:
        raise HTTPException(404, "Pendekezo halipo.")
    suggestion.status = SuggestionStatus.REJECTED
    db.commit()
    db.refresh(suggestion)
    return suggestion
