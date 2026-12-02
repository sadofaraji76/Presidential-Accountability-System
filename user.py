"""System users and their role in the accountability chain."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import UserRole
from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.area import Area


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # +2557xxxxxxxx
    role: Mapped[UserRole] = mapped_column(default=UserRole.CITIZEN, index=True)
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"), index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    integrity_points: Mapped[int] = mapped_column(Integer, default=0)  # Section 0: incentives

    area: Mapped[Area | None] = relationship(back_populates="users")
