"""Subsidy, input & relief distribution tracking (Section 6C.3)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import SubsidyType
from app.db.base import Base, TimestampMixin


class SubsidyDistribution(TimestampMixin, Base):
    __tablename__ = "subsidy_distributions"

    id: Mapped[int] = mapped_column(primary_key=True)
    program: Mapped[str] = mapped_column(String(160))
    subsidy_type: Mapped[SubsidyType]
    item: Mapped[str] = mapped_column(String(160), default="")
    quantity: Mapped[float] = mapped_column(Float, default=0.0)
    recipients_planned: Mapped[int] = mapped_column(Integer, default=0)
    recipients_reported: Mapped[int] = mapped_column(Integer, default=0)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    officer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    list_evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    distributed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    confirmations: Mapped[list[SubsidyConfirmation]] = relationship(
        back_populates="distribution", cascade="all, delete-orphan"
    )


class SubsidyConfirmation(TimestampMixin, Base):
    """Beneficiary confirms receipt via WhatsApp/USSD reply."""

    __tablename__ = "subsidy_confirmations"

    id: Mapped[int] = mapped_column(primary_key=True)
    distribution_id: Mapped[int] = mapped_column(
        ForeignKey("subsidy_distributions.id"), index=True
    )
    beneficiary_ref: Mapped[str | None] = mapped_column(String(32))  # vault ref if identified
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    channel: Mapped[str] = mapped_column(String(16), default="WHATSAPP")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    distribution: Mapped[SubsidyDistribution] = relationship(back_populates="confirmations")
