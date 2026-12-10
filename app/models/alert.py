"""AI / rule-engine alerts (Section 10).

The AI layer only issues alerts — every alert is an invitation to review,
never an accusation. Authorised officers review evidence and issue written
decisions (principle 4).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import AlertSeverity, AlertStatus, AlertType
from app.db.base import Base, TimestampMixin


class Alert(TimestampMixin, Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_type: Mapped[AlertType] = mapped_column(index=True)
    severity: Mapped[AlertSeverity] = mapped_column(default=AlertSeverity.SOFT, index=True)
    status: Mapped[AlertStatus] = mapped_column(default=AlertStatus.OPEN, index=True)
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    entity: Mapped[str] = mapped_column(String(60), index=True)   # "project", "complaint"…
    entity_id: Mapped[int | None] = mapped_column(Integer, index=True)
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"), index=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)  # model confidence if AI
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str] = mapped_column(Text, default="")  # written human decision
