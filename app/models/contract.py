"""Local small contract & tender notices (Section 6C.7)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import TransparencyLevel
from app.db.base import Base, TimestampMixin


class LocalContract(TimestampMixin, Base):
    __tablename__ = "local_contracts"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    contractor: Mapped[str] = mapped_column(String(160))
    amount: Mapped[float] = mapped_column(Float, default=0.0)  # TSh
    scope: Mapped[str] = mapped_column(Text, default="")
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    awarded_at: Mapped[date] = mapped_column(Date)
    duration_days: Mapped[int] = mapped_column(Integer, default=30)
    transparency_level: Mapped[TransparencyLevel] = mapped_column(
        default=TransparencyLevel.L1_INTERNAL
    )
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)
