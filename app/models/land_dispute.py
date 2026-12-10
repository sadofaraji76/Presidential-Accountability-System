"""Early land & boundary dispute logging (Section 6C.6).

The record does not decide ownership; it creates an official timestamped
entry so the matter cannot later be denied or forgotten.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import LandDisputeStatus
from app.db.base import Base, TimestampMixin


class LandDispute(TimestampMixin, Base):
    __tablename__ = "land_disputes"

    id: Mapped[int] = mapped_column(primary_key=True)
    description: Mapped[str] = mapped_column(Text)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    image_evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    filed_by_name: Mapped[str] = mapped_column(String(160), default="Mwananchi")
    status: Mapped[LandDisputeStatus] = mapped_column(
        default=LandDisputeStatus.LOGGED, index=True
    )
    referred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
