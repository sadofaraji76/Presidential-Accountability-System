"""Guest-house security registers (Section 6B) — daily photo of the paper
register (kitabu cha wageni) via WhatsApp → timestamped, hashed archive at
ward police level. The paper register remains valid."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Date, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Establishment(TimestampMixin, Base):
    """A guest house / lodge / rest house registered to submit daily photos."""

    __tablename__ = "establishments"
    __table_args__ = (UniqueConstraint("phone", "ward_id", name="uq_phone_ward"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(32), index=True)  # registered sender number
    ward_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)


class GuestRegisterSubmission(TimestampMixin, Base):
    __tablename__ = "guest_register_submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    establishment_id: Mapped[int] = mapped_column(
        ForeignKey("establishments.id"), index=True
    )
    register_date: Mapped[date] = mapped_column(Date, index=True)
    image_hash: Mapped[str] = mapped_column(String(64))  # SHA-256 of the photo
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    routed_ward_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
