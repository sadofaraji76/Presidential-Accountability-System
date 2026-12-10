"""Public Fast Call and restricted emergency-response API."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user, require_roles
from app.core.config import settings
from app.core.types import UserRole
from app.db.session import get_db
from app.models.emergency_incident import EmergencyIncident, EmergencyIncidentEvent
from app.models.user import User
from app.schemas.emergency_incident import (
    AccidentalCancelIn, DeliveryConfirmationIn, EmergencyActivationIn,
    EmergencyActivationOut, EmergencyIncidentOut, IncidentTransitionIn, TelecomAssistanceIn,
)
from app.services import emergency_fast_call as service

router = APIRouter(prefix="/emergency-fast-call", tags=["emergency-fast-call"])
RESPONDERS = (UserRole.POLICE, UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
              UserRole.NATIONAL_OFFICER, UserRole.AUDITOR, UserRole.ADMIN)
INCIDENT_MANAGERS = (UserRole.POLICE, UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
                     UserRole.NATIONAL_OFFICER, UserRole.ADMIN)


def _incident_or_404(db: Session, reference: str) -> EmergencyIncident:
    incident = db.scalar(select(EmergencyIncident).where(EmergencyIncident.reference == reference))
    if incident is None:
        raise HTTPException(404, "Incident not found")
    return incident


def _safe(incident: EmergencyIncident) -> EmergencyIncidentOut:
    return EmergencyIncidentOut(
        reference=incident.reference, incident_type=incident.incident_type,
        status=incident.status, activated_at=incident.activated_at,
        acknowledged_at=incident.acknowledged_at, assigned_at=incident.assigned_at,
        responding_at=incident.responding_at, resolved_at=incident.resolved_at,
        delivery_status=incident.delivery_status, assigned_unit=incident.assigned_unit,
    )


@router.get("/config")
def fast_call_config() -> dict:
    number = settings.kidnapping_emergency_number.strip()
    return {
        "configured": bool(number),
        "emergency_number": number or None,
        "tap_to_call_uri": f"tel:{number}" if number else None,
        "incident_type": "SUSPECTED_KIDNAPPING",
        "message": "Call emergency services now" if number else "Emergency number is not configured; use local emergency services",
    }


@router.post("/activate", response_model=EmergencyActivationOut, status_code=201)
def activate(
    payload: EmergencyActivationIn, request: Request,
    db: Session = Depends(get_db), actor: User | None = Depends(get_optional_user),
) -> EmergencyActivationOut:
    location = None
    if payload.location_consent and payload.latitude is not None and payload.longitude is not None:
        location = {"latitude": payload.latitude, "longitude": payload.longitude}
    network = request.client.host if request.client else "unknown"
    try:
        incident, duplicate = service.create_incident(
            db, phone=payload.phone_number, location=location,
            reporter_user_id=actor.id if actor else None,
            reporter_role=actor.role.value if actor else None,
            network_fingerprint=network,
        )
    except service.EmergencyRuleError as exc:
        raise HTTPException(429, str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(503, "Emergency report could not be recorded; call emergency services") from exc
    return EmergencyActivationOut(
        reference=incident.reference, incident_type=incident.incident_type,
        status=incident.status, activated_at=incident.activated_at,
        delivery_status=incident.delivery_status, location_received=location is not None,
        duplicate_of=incident.duplicate_of,
        message="Alert recorded. If danger is immediate, call the configured number or local emergency services.",
    )


@router.get("/incidents", response_model=list[EmergencyIncidentOut])
def list_incidents(
    db: Session = Depends(get_db), actor: User = Depends(require_roles(*RESPONDERS)),
    limit: int = 50,
) -> list[EmergencyIncidentOut]:
    rows = db.scalars(select(EmergencyIncident).order_by(EmergencyIncident.activated_at.desc()).limit(min(max(limit, 1), 200))).all()
    return [_safe(row) for row in rows]


@router.get("/incidents/{reference}", response_model=EmergencyIncidentOut)
def incident_detail(
    reference: str, db: Session = Depends(get_db), actor: User = Depends(require_roles(*RESPONDERS)),
) -> EmergencyIncidentOut:
    return _safe(_incident_or_404(db, reference))


@router.post("/incidents/{reference}/transition", response_model=EmergencyIncidentOut)
def transition(
    reference: str, payload: IncidentTransitionIn, db: Session = Depends(get_db),
    actor: User = Depends(require_roles(*INCIDENT_MANAGERS)),
) -> EmergencyIncidentOut:
    incident = _incident_or_404(db, reference)
    try:
        incident = service.transition_incident(
            db, incident, target=payload.status, actor=str(actor.id), role=actor.role.value,
            note=payload.note, assigned_unit=payload.assigned_unit,
        )
    except service.EmergencyRuleError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc
    return _safe(incident)


@router.post("/incidents/{reference}/cancel-accidental", response_model=EmergencyIncidentOut)
def cancel_accidental(
    reference: str, payload: AccidentalCancelIn, db: Session = Depends(get_db),
    actor: User | None = Depends(get_optional_user),
) -> EmergencyIncidentOut:
    incident = _incident_or_404(db, reference)
    if actor is None or incident.reporter_user_id != actor.id:
        raise HTTPException(403, "Only the authenticated reporting account may cancel")
    try:
        return _safe(service.cancel_accidental(
            db, incident, actor=str(actor.id), role=actor.role.value, reason=payload.reason
        ))
    except service.EmergencyRuleError as exc:
        db.rollback()
        raise HTTPException(409, str(exc)) from exc


@router.post("/incidents/{reference}/telecom-assistance")
def request_telecom_assistance(
    reference: str, payload: TelecomAssistanceIn, db: Session = Depends(get_db),
    actor: User = Depends(require_roles(UserRole.NATIONAL_OFFICER, UserRole.ADMIN)),
) -> dict:
    incident = _incident_or_404(db, reference)
    request_record = service.create_telecom_assistance_request(
        db, incident, actor=str(actor.id), legal_authority_reference=payload.legal_authority_reference,
        provider_reference=payload.provider_reference,
    )
    return {"request_id": request_record.id, "status": request_record.verification_status,
            "provider_integrated": False, "message": "No live telecom tracing is provided by PAS."}


@router.post("/incidents/{reference}/delivery-confirmation", response_model=EmergencyIncidentOut)
def confirm_delivery(
    reference: str, payload: DeliveryConfirmationIn, db: Session = Depends(get_db),
    actor: User = Depends(require_roles(UserRole.ADMIN, UserRole.NATIONAL_OFFICER)),
) -> EmergencyIncidentOut:
    incident = _incident_or_404(db, reference)
    # This route records an authenticated provider callback; it does not infer delivery.
    incident.delivery_status = "DELIVERED" if payload.delivered else "FAILED"
    incident.provider_delivery_reference = payload.provider_reference
    db.commit()
    db.refresh(incident)
    return _safe(incident)
