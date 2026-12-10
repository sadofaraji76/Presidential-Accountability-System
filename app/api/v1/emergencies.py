"""Rapid emergency & disaster channel (Section 6C.5) — highest SLA urgency."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.hashchain import record_audit
from app.core.types import AlertSeverity, AlertType, EmergencyStatus, UserRole
from app.db.session import get_db
from app.models.alert import Alert
from app.models.emergency import EmergencyReport
from app.models.user import User
from app.schemas.emergency import EmergencyCreate, EmergencyOut
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/emergencies", tags=["emergencies"])

RESPONSE_ROLES = (
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.ADMIN,
    UserRole.POLICE,
)


@router.post("", response_model=EmergencyOut, status_code=201)
def report_emergency(
    payload: EmergencyCreate,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> EmergencyReport:
    """Floods, fires, major accidents, outbreaks — photo + location, routed
    immediately to the ward/district emergency focal point. Distinct from
    ordinary complaints; does not replace existing emergency numbers."""
    emergency = EmergencyReport(
        **payload.model_dump(),
        reported_by_name=payload.reported_by_name
        or (current.full_name if current else "Mwananchi"),
    )
    db.add(emergency)
    db.flush()
    db.add(
        Alert(
            alert_type=AlertType.SLA_BREACH,
            severity=AlertSeverity.RED,
            title=f"DHARURA: {payload.emergency_type.value}",
            message=(
                f"Ripoti ya dharura ({payload.emergency_type.value}) eneo #{payload.area_id}: "
                f"{payload.description[:200]}. Imerudishwa mara moja kwa kituo cha dharura "
                "cha ward/district. SLA ya juu kabisa."
            ),
            entity="emergency_report",
            entity_id=emergency.id,
            area_id=payload.area_id,
            detected_at=datetime.now(UTC),
        )
    )
    record_audit(
        db,
        actor=f"citizen:{emergency.reported_by_name}",
        action="EMERGENCY_REPORTED",
        entity="emergency_report",
        entity_id=emergency.id,
        payload={"type": payload.emergency_type.value, "area_id": payload.area_id},
    )
    db.commit()
    db.refresh(emergency)
    return emergency


@router.get("", response_model=list[EmergencyOut])
def list_emergencies(
    status: EmergencyStatus | None = None,
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[EmergencyReport]:
    q = select(EmergencyReport)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(EmergencyReport.area_id.in_(scope))
    if status is not None:
        q = q.where(EmergencyReport.status == status)
    return list(db.scalars(q.order_by(EmergencyReport.id.desc()).limit(limit)))


@router.post("/{emergency_id}/respond", response_model=EmergencyOut)
def respond(
    emergency_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> EmergencyReport:
    if current.role not in RESPONSE_ROLES:
        raise HTTPException(403, "Kituo cha dharura kinahitajika.")
    emergency = db.get(EmergencyReport, emergency_id)
    if emergency is None:
        raise HTTPException(404, "Ripoti haipo.")
    emergency.status = EmergencyStatus.RESPONDING
    emergency.responded_at = datetime.now(UTC)
    db.commit()
    db.refresh(emergency)
    return emergency


@router.post("/{emergency_id}/resolve", response_model=EmergencyOut)
def resolve(
    emergency_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> EmergencyReport:
    if current.role not in RESPONSE_ROLES:
        raise HTTPException(403, "Kituo cha dharura kinahitajika.")
    emergency = db.get(EmergencyReport, emergency_id)
    if emergency is None:
        raise HTTPException(404, "Ripoti haipo.")
    emergency.status = EmergencyStatus.RESOLVED
    emergency.resolved_at = datetime.now(UTC)
    db.commit()
    db.refresh(emergency)
    return emergency
