"""Complaint (ticket) lifecycle — four states + verification (Section 5).

A ticket is NEVER closed by a status change alone: citizen confirmation,
Village Truth Network (high-value cases) or an independent reviewer must
confirm. Non-response is never treated as satisfaction.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import Channel, ComplaintCategory, ComplaintStatus, Priority
from app.db.base import Base, TimestampMixin


class Complaint(TimestampMixin, Base):
    __tablename__ = "complaints"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True, index=True)  # PAS-YYYY-###### 
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[ComplaintCategory] = mapped_column(index=True)
    channel: Mapped[Channel] = mapped_column(default=Channel.PWA)
    priority: Mapped[Priority] = mapped_column(default=Priority.NORMAL, index=True)
    status: Mapped[ComplaintStatus] = mapped_column(
        default=ComplaintStatus.RECEIVED, index=True
    )

    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    vault_ref: Mapped[str | None] = mapped_column(String(32), nullable=True)  # PII stays in vault
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False)
    routed_to: Mapped[str | None] = mapped_column(String(120))  # auto-routing target

    # Ownership: single owner, single action, single deadline (Section 5)
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # SLA bookkeeping: gross time and net time (pauses excluded)
    clock_paused: Mapped[bool] = mapped_column(Boolean, default=False)
    paused_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    gross_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    independent_review_due: Mapped[bool] = mapped_column(Boolean, default=False)
    reopen_count: Mapped[int] = mapped_column(Integer, default=0)

    actions: Mapped[list[ComplaintAction]] = relationship(
        back_populates="complaint", cascade="all, delete-orphan"
    )
    verifications: Mapped[list[ComplaintVerification]] = relationship(
        back_populates="complaint", cascade="all, delete-orphan"
    )
    pauses: Mapped[list[SLAPause]] = relationship(
        back_populates="complaint", cascade="all, delete-orphan"
    )


class ComplaintAction(TimestampMixin, Base):
    """Actions carry date, source and responsible person (Section 5)."""

    __tablename__ = "complaint_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(
        ForeignKey("complaints.id"), index=True
    )
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str] = mapped_column(String(160))
    action: Mapped[str] = mapped_column(String(40))  # ASSIGN/COMMENT/SUBMIT_OUTCOME/…
    note: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str | None] = mapped_column(Text)  # BLOCKED / pause requires written reason
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    complaint: Mapped[Complaint] = relationship(back_populates="actions")


class ComplaintVerification(TimestampMixin, Base):
    __tablename__ = "complaint_verifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(
        ForeignKey("complaints.id"), index=True
    )
    method: Mapped[str] = mapped_column(String(40))  # VerificationMethod value
    verified_by_name: Mapped[str] = mapped_column(String(160), default="")
    confirmed: Mapped[bool] = mapped_column(Boolean)
    notes: Mapped[str] = mapped_column(Text, default="")

    complaint: Mapped[Complaint] = relationship(back_populates="verifications")


class SLAPause(TimestampMixin, Base):
    """Pausing the clock requires a written reason and a supervisor ≠ owner."""

    __tablename__ = "sla_pauses"

    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text)
    approved_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    complaint: Mapped[Complaint] = relationship(back_populates="pauses")
