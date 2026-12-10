"""Alert endpoints — the review desk (Section 10: AI alerts; humans decide)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.hashchain import record_audit
from app.core.types import AlertSeverity, AlertStatus, AlertType, UserRole
from app.db.session import get_db
from app.models.alert import Alert
from app.models.user import User
from app.schemas.alert import AlertOut, AlertReviewIn
from app.services.alerts import run_detection
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/alerts", tags=["alerts"])

REVIEWERS = (UserRole.WEO, UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
             UserRole.NATIONAL_OFFICER, UserRole.AUDITOR, UserRole.ADMIN)


@router.get("", response_model=list[AlertOut])
def list_alerts(
    alert_type: AlertType | None = None,
    severity: AlertSeverity | None = None,
    status: AlertStatus | None = None,
    area_id: int | None = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Alert]:
    q = select(Alert)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Alert.area_id.in_(scope))
    if alert_type is not None:
        q = q.where(Alert.alert_type == alert_type)
    if severity is not None:
        q = q.where(Alert.severity == severity)
    if status is not None:
        q = q.where(Alert.status == status)
    if area_id is not None:
        q = q.where(Alert.area_id == area_id)
    return list(
        db.scalars(q.order_by(Alert.severity.desc(), Alert.id.desc()).offset(offset).limit(limit))
    )


@router.get("/{alert_id}", response_model=AlertOut)
def get_alert(
    alert_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)
) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert haipo.")
    return alert


@router.post("/{alert_id}/review", response_model=AlertOut)
def review_alert(
    alert_id: int,
    payload: AlertReviewIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Alert:
    """A red flag is an invitation to review — never an accusation (principle 7).

    The written decision is mandatory and is kept in the hash-chained audit log.
    """
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Mkaguzi mhusika anahitajika.")
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert haipo.")
    alert.status = payload.status
    alert.review_note = payload.note
    alert.reviewed_by_id = current.id
    alert.reviewed_at = datetime.now(UTC)
    record_audit(
        db,
        actor=f"{current.role}:{current.full_name}",
        action="ALERT_REVIEWED",
        entity="alert",
        entity_id=alert.id,
        payload={"decision": payload.status, "note": payload.note},
    )
    db.commit()
    db.refresh(alert)
    return alert


@router.post("/run-detection")
def trigger_detection(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Run the predictive radar now (scheduler entry point)."""
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Ruhusa za ukaguzi zinahitajika.")
    return run_detection(db)
