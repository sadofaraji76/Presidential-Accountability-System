"""Government System: institutional report lifecycle (Stages A–I).

An institutional report originates at its administrative level, moves upward
to the receiving authority derived from the five-level area hierarchy, is
acknowledged, reviewed, answered, generates traceable corrective actions,
escalates when necessary, and closes only after verified conditions.

Design rules carried over from the complaint core (Section 5):
* A report is never closed by a status change alone — closure requires
  recorded decisions and, where corrective actions exist, their verified
  completion.
* Every event has an identifiable author, timestamp and reason where the
  workflow requires one; all state transitions are hash-chain audited.
* Identity is server-side only: actor columns are derived from the
  authenticated user, never from client input.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Enum as SAEnum,
    Boolean,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import (
    CorrectiveActionStatus,
    GovEscalationStatus,
    GovEscalationType,
    GovReferralTarget,
    GovReportCategory,
    GovReportStatus,
    GovResponseType,
    GovReviewDecision,
)
from app.db.base import Base, TimestampMixin


class GovReport(TimestampMixin, Base):
    __tablename__ = "gov_reports"
    __table_args__ = (
        UniqueConstraint(
            "reference",
            name="uq_gov_reports_reference",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    category: Mapped[GovReportCategory] = mapped_column(SAEnum(GovReportCategory, native_enum=False, length=40), index=True)
    status: Mapped[GovReportStatus] = mapped_column(
        SAEnum(GovReportStatus, native_enum=False, length=40),
        default=GovReportStatus.DRAFT, index=True
    )

    # Origin (Stage A): reporting officer, administrative unit, area, period.
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    prepared_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Submission & upward transmission (Stages B–C).
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    current_recipient_role: Mapped[str | None] = mapped_column(String(40))
    current_recipient_area_id: Mapped[int | None] = mapped_column(
        ForeignKey("areas.id"), index=True
    )
    review_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Receipt (Stage D) — receipt is distinct from approval.
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    # Review outcome (Stage E).
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    returned_reason: Mapped[str] = mapped_column(Text, default="")
    approval_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    # Response (Stage F): originating level answers corrections.
    correction_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    correction_response_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id")
    )
    correction_response: Mapped[str] = mapped_column(Text, default="")

    # Closure (Stage I).
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    closure_note: Mapped[str] = mapped_column(Text, default="")

    # Duplicate-submission guard: one live report per officer+area+category+period.
    source_fingerprint: Mapped[str] = mapped_column(String(64), index=True)

    events: Mapped[list["GovReportEvent"]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )
    reviews: Mapped[list["GovReview"]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )
    responses: Mapped[list["GovResponse"]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )
    corrective_actions: Mapped[list["GovCorrectiveAction"]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )
    escalations: Mapped[list["GovEscalation"]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )


class GovReportEvent(TimestampMixin, Base):
    """Append-only transmission and state history (Stages C, D, I).

    Every hop upward and every status change leaves a traceable event;
    history is never rewritten — corrections produce new events.
    """

    __tablename__ = "gov_report_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("gov_reports.id"), index=True, nullable=False
    )
    event: Mapped[str] = mapped_column(String(48), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(40))
    to_status: Mapped[str | None] = mapped_column(String(40))
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    actor_name: Mapped[str] = mapped_column(String(160), nullable=False)
    recipient_role: Mapped[str | None] = mapped_column(String(40))
    recipient_area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"))
    note: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    report: Mapped[GovReport] = relationship(back_populates="events")


class GovReview(TimestampMixin, Base):
    """Supervisory review decisions (Stage E)."""

    __tablename__ = "gov_reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("gov_reports.id"), index=True, nullable=False
    )
    decision: Mapped[GovReviewDecision] = mapped_column(SAEnum(GovReviewDecision, native_enum=False, length=40), nullable=False)
    observations: Mapped[str] = mapped_column(Text, default="")
    instructions: Mapped[str] = mapped_column(Text, default="")
    referral_target: Mapped[GovReferralTarget | None] = mapped_column(String(32))
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reviewer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    report: Mapped[GovReport] = relationship(back_populates="reviews")


class GovResponse(TimestampMixin, Base):
    """Originating level answers a correction request (Stage F)."""

    __tablename__ = "gov_responses"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("gov_reports.id"), index=True, nullable=False
    )
    response_type: Mapped[GovResponseType] = mapped_column(SAEnum(GovResponseType, native_enum=False, length=40), nullable=False)
    body: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    actor_name: Mapped[str] = mapped_column(String(160), nullable=False)

    report: Mapped[GovReport] = relationship(back_populates="responses")


class GovCorrectiveAction(TimestampMixin, Base):
    """A corrective action is always traceable to the report that generated it.

    Lifecycle: PROPOSED → ASSIGNED → IN_PROGRESS → AWAITING_VERIFICATION →
    VERIFIED. Completion without required evidence or authorized verification
    is rejected by the service layer.
    """

    __tablename__ = "gov_corrective_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("gov_reports.id"), index=True, nullable=False
    )
    issue: Mapped[str] = mapped_column(Text, nullable=False)
    instruction: Mapped[str] = mapped_column(Text, default="")
    responsible_office: Mapped[str] = mapped_column(String(160), nullable=False)
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True
    )
    status: Mapped[CorrectiveActionStatus] = mapped_column(
        SAEnum(CorrectiveActionStatus, native_enum=False, length=40),
        default=CorrectiveActionStatus.PROPOSED, index=True
    )
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence_required: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_independent_verification: Mapped[bool] = mapped_column(
        Boolean, default=False
    )
    evidence_note: Mapped[str] = mapped_column(Text, default="")
    evidence_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    verifier_name: Mapped[str] = mapped_column(String(160), default="")
    verification_note: Mapped[str] = mapped_column(Text, default="")
    progress_history: Mapped[str] = mapped_column(Text, default="[]")
    proposed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    assigned_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    report: Mapped[GovReport] = relationship(back_populates="corrective_actions")


class GovEscalation(TimestampMixin, Base):
    """Escalation of matters beyond the current receiving authority (Stage H)."""

    __tablename__ = "gov_escalations"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        "report_id", ForeignKey("gov_reports.id"), index=True, nullable=False
    )
    escalation_type: Mapped[GovEscalationType] = mapped_column(SAEnum(GovEscalationType, native_enum=False, length=48), nullable=False)
    reason: Mapped[str] = mapped_column(Text)
    initiated_by_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    initiator_name: Mapped[str] = mapped_column(String(160), nullable=False)
    previous_recipient_role: Mapped[str | None] = mapped_column(String(40))
    new_recipient_role: Mapped[str | None] = mapped_column(String(40))
    new_recipient_area_id: Mapped[int | None] = mapped_column(
        ForeignKey("areas.id")
    )
    status: Mapped[GovEscalationStatus] = mapped_column(
        SAEnum(GovEscalationStatus, native_enum=False, length=40),
        default=GovEscalationStatus.PENDING, index=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decision_note: Mapped[str] = mapped_column(Text, default="")
    evidence_hash: Mapped[str] = mapped_column(String(64), default="")

    report: Mapped[GovReport] = relationship(back_populates="escalations")





