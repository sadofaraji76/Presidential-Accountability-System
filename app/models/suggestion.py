"""Positive suggestions & local innovations (Section 6C.8).

Ideas that are adopted and verified earn recognition through Integrity
Points — the system is not only a channel for problems.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import SuggestionStatus
from app.db.base import Base, TimestampMixin


class Suggestion(TimestampMixin, Base):
    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    submitted_by_name: Mapped[str] = mapped_column(String(160), default="Mwananchi")
    submitted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[SuggestionStatus] = mapped_column(
        default=SuggestionStatus.SUBMITTED, index=True
    )
    adopted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    integrity_points_awarded: Mapped[int] = mapped_column(Integer, default=0)
