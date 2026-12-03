"""Database persistence for high-priority emergency incidents and audit events."""

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EmergencyIncident(Base):
    __tablename__ = "emergency_incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    incident_type: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="RECEIVED", index=True)
    activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responding_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reporter_user_id: Mapped[int | None] = mapped_column(Integer)
    reporter_role: Mapped[str | None] = mapped_column(String(32))
    reporter_fingerprint: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    phone_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    location_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    location_consent: Mapped[bool] = mapped_column(default=False, nullable=False)
    assigned_unit: Mapped[str | None] = mapped_column(String(160))
    assigned_actor: Mapped[str | None] = mapped_column(String(160))
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="NOT_CONFIGURED")
    provider_delivery_reference: Mapped[str | None] = mapped_column(String(200))
    acknowledged_by: Mapped[str | None] = mapped_column(String(160))
    duplicate_of: Mapped[str | None] = mapped_column(String(32))
    cancellation_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancellation_reason: Mapped[str | None] = mapped_column(Text)


Index("emergency_incidents_fingerprint_time_idx", EmergencyIncident.reporter_fingerprint, EmergencyIncident.activated_at)


class EmergencyIncidentEvent(Base):
    __tablename__ = "emergency_incident_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_ref: Mapped[str] = mapped_column(String(160), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TelecomAssistanceRequest(Base):
    """Auditable request boundary; it does not trace numbers without a provider."""
    __tablename__ = "telecom_assistance_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(200))
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="NOT_REQUESTED")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requested_by: Mapped[str] = mapped_column(String(160), nullable=False)
    response_summary: Mapped[str | None] = mapped_column(Text)
