"""Rapid emergency & disaster channel (Section 6C.5)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import EmergencyStatus, EmergencyType
from app.db.base import Base, TimestampMixin


class EmergencyReport(TimestampMixin, Base):
    __tablename__ = "emergency_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    emergency_type: Mapped[EmergencyType]
    description: Mapped[str] = mapped_column(Text, default="")
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    image_evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    reported_by_name: Mapped[str] = mapped_column(String(160), default="Mwananchi")
    status: Mapped[EmergencyStatus] = mapped_column(
        default=EmergencyStatus.OPEN, index=True
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
