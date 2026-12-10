"""Project transparency loop (Section 7): plan → budget → expenditure →
geo-tagged evidence → citizen feedback → Proof-of-Life."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import ProjectStatus, TransparencyLevel
from app.db.base import Base, TimestampMixin


class Project(TimestampMixin, Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # PlanRep link
    name: Mapped[str] = mapped_column(String(200))
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    status: Mapped[ProjectStatus] = mapped_column(default=ProjectStatus.PLANNED, index=True)

    budget: Mapped[float] = mapped_column(Float, default=0.0)          # TSh
    expenditure: Mapped[float] = mapped_column(Float, default=0.0)     # TSh (FFARS/GePG)
    funding_source: Mapped[str] = mapped_column(String(160), default="")

    # Money vs work matching (Section 7.2)
    physical_progress: Mapped[float] = mapped_column(Float, default=0.0)  # verified %

    contractor: Mapped[str] = mapped_column(String(160), default="")
    responsible_officer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    planned_completion: Mapped[date | None] = mapped_column(Date)
    last_verification_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    transparency_level: Mapped[TransparencyLevel] = mapped_column(
        default=TransparencyLevel.L1_INTERNAL
    )

    milestones: Mapped[list[ProjectMilestone]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    feedbacks: Mapped[list[ProjectFeedback]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    proof_of_life_checks: Mapped[list[ProofOfLifeCheck]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ProjectMilestone(TimestampMixin, Base):
    __tablename__ = "project_milestones"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    due_date: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress_at_completion: Mapped[float | None] = mapped_column(Float)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))

    project: Mapped[Project] = relationship(back_populates="milestones")


class ProjectFeedback(TimestampMixin, Base):
    """Structured citizen feedback linked to a project (Section 7.4)."""

    __tablename__ = "project_feedbacks"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)  # 1–5
    comment: Mapped[str] = mapped_column(Text, default="")
    submitted_by_name: Mapped[str] = mapped_column(String(160), default="Mwananchi")

    project: Mapped[Project] = relationship(back_populates="feedbacks")


class ProofOfLifeCheck(TimestampMixin, Base):
    """Random short citizen check 6–12 months after handover (Section 7.3)."""

    __tablename__ = "proof_of_life_checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    still_working: Mapped[bool] = mapped_column(Boolean, default=True)
    respondents: Mapped[int] = mapped_column(Integer, default=1)
    note: Mapped[str] = mapped_column(Text, default="")

    project: Mapped[Project] = relationship(back_populates="proof_of_life_checks")
