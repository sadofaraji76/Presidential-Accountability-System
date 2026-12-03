"""Services and encrypted-storage boundary for emergency Fast Call."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.emergency_incident import EmergencyIncident, EmergencyIncidentEvent, TelecomAssistanceRequest


class EmergencyRuleError(ValueError):
    """Expected emergency workflow rejection."""


def _cipher() -> Fernet:
    key = settings.vault_encryption_key.get_secret_value()
    if key:
        return Fernet(key.encode("utf-8"))
    derived = hashlib.sha256(settings.jwt_secret.get_secret_value().encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(derived))


def _seal(value: dict | None) -> bytes | None:
    if value is None:
        return None
    return _cipher().encrypt(json.dumps(value, separators=(",", ":")).encode())


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _record_event(db: Session, incident: EmergencyIncident, *, target: str, actor: str, role: str, note: str) -> None:
    db.add(EmergencyIncidentEvent(
        incident_id=incident.id, from_status=incident.status, to_status=target,
        actor_ref=actor, actor_role=role, note=note, occurred_at=datetime.now(UTC),
    ))
    incident.status = target


def create_incident(db: Session, *, phone: str | None, location: dict | None,
                    reporter_user_id: int | None, reporter_role: str | None,
                    network_fingerprint: str) -> tuple[EmergencyIncident, bool]:
    now = datetime.now(UTC)
    fingerprint = _fingerprint(phone or f"network:{network_fingerprint}")
    if settings.emergency_rate_limit_count > 0:
        recent = db.scalar(select(EmergencyIncident.id).where(
            EmergencyIncident.reporter_fingerprint == fingerprint,
            EmergencyIncident.activated_at >= now - timedelta(seconds=settings.emergency_rate_limit_window_seconds),
        ).limit(settings.emergency_rate_limit_count))
        count = len(db.scalars(select(EmergencyIncident.id).where(
            EmergencyIncident.reporter_fingerprint == fingerprint,
            EmergencyIncident.activated_at >= now - timedelta(seconds=settings.emergency_rate_limit_window_seconds),
        )).all())
        if recent is not None and count >= settings.emergency_rate_limit_count:
            raise EmergencyRuleError("Too many recent alerts; contact emergency services directly if danger is immediate")
    duplicate = db.scalar(select(EmergencyIncident).where(
        EmergencyIncident.reporter_fingerprint == fingerprint,
        EmergencyIncident.status.in_(["RECEIVED", "ACKNOWLEDGED", "ASSIGNED", "RESPONDING"]),
        EmergencyIncident.activated_at >= now - timedelta(seconds=settings.emergency_duplicate_window_seconds),
    ).order_by(EmergencyIncident.id.desc()).limit(1))
    ref = f"PAS-EM-{now:%Y%m%d}-{uuid4().hex[:8].upper()}"
    incident = EmergencyIncident(
        reference=ref, incident_type="SUSPECTED_KIDNAPPING", status="RECEIVED",
        activated_at=now, reporter_user_id=reporter_user_id, reporter_role=reporter_role,
        reporter_fingerprint=fingerprint, phone_ciphertext=_seal({"phone": phone}) if phone else None,
        location_ciphertext=_seal(location), location_consent=location is not None,
        delivery_status="NOT_CONFIGURED", duplicate_of=duplicate.reference if duplicate else None,
        cancellation_deadline=now + timedelta(seconds=settings.emergency_cancel_window_seconds),
    )
    db.add(incident)
    db.flush()
    _record_event(db, incident, target="RECEIVED", actor=str(reporter_user_id or "anonymous"),
                  role=reporter_role or "ANONYMOUS", note="Emergency Fast Call activated")
    db.commit()
    db.refresh(incident)
    return incident, duplicate is not None


def transition_incident(db: Session, incident: EmergencyIncident, *, target: str,
                         actor: str, role: str, note: str, assigned_unit: str | None = None) -> EmergencyIncident:
    allowed = {
        "RECEIVED": {"ACKNOWLEDGED", "CANCELLED", "FALSE_ALARM", "UNABLE_TO_LOCATE"},
        "ACKNOWLEDGED": {"ASSIGNED", "RESPONDING", "FALSE_ALARM", "UNABLE_TO_LOCATE"},
        "ASSIGNED": {"RESPONDING", "FALSE_ALARM", "UNABLE_TO_LOCATE"},
        "RESPONDING": {"RESOLVED", "FALSE_ALARM", "UNABLE_TO_LOCATE"},
    }
    if target not in allowed.get(incident.status, set()):
        raise EmergencyRuleError(f"Invalid emergency transition: {incident.status} -> {target}")
    now = datetime.now(UTC)
    _record_event(db, incident, target=target, actor=actor, role=role, note=note)
    if target == "ACKNOWLEDGED":
        incident.acknowledged_at = now
        incident.acknowledged_by = actor
    elif target == "ASSIGNED":
        if not assigned_unit:
            raise EmergencyRuleError("An authorized response unit is required for assignment")
        incident.assigned_at = now
        incident.assigned_unit = assigned_unit
        incident.assigned_actor = actor
    elif target == "RESPONDING":
        incident.responding_at = now
    elif target in {"RESOLVED", "FALSE_ALARM", "UNABLE_TO_LOCATE", "CANCELLED"}:
        incident.resolved_at = now
    db.commit()
    db.refresh(incident)
    return incident


def cancel_accidental(db: Session, incident: EmergencyIncident, *, actor: str, role: str, reason: str) -> EmergencyIncident:
    now = datetime.now(UTC)
    if incident.status != "RECEIVED" or now > incident.cancellation_deadline:
        raise EmergencyRuleError("Accidental-cancel window has elapsed; request authorized review")
    incident.cancellation_reason = reason
    result = transition_incident(db, incident, target="CANCELLED", actor=actor, role=role, note=reason)
    return result


def create_telecom_assistance_request(db: Session, incident: EmergencyIncident, *, actor: str,
                                      legal_authority_reference: str, provider_reference: str | None) -> TelecomAssistanceRequest:
    request = TelecomAssistanceRequest(
        incident_id=incident.id, provider_reference=provider_reference,
        verification_status="PENDING_PROVIDER", requested_at=datetime.now(UTC), requested_by=actor,
        response_summary=f"Legal authority reference: {legal_authority_reference}",
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request
