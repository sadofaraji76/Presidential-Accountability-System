"""Project transparency schemas (Section 7)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import ProjectStatus, TransparencyLevel


class ProjectCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=4, max_length=200)
    area_id: int
    status: ProjectStatus = ProjectStatus.PLANNED
    budget: float = Field(ge=0, default=0.0)
    expenditure: float = Field(ge=0, default=0.0)
    funding_source: str = ""
    contractor: str = ""
    planned_completion: date | None = None
    transparency_level: TransparencyLevel = TransparencyLevel.L1_INTERNAL


class ProjectUpdate(BaseModel):
    """Money and progress updates; progress requires geo-tagged evidence."""

    expenditure: float | None = Field(default=None, ge=0)
    physical_progress: float | None = Field(default=None, ge=0, le=100)
    status: ProjectStatus | None = None
    evidence_id: int | None = None  # mandatory when physical_progress is set
    contractor: str | None = None
    planned_completion: date | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    area_id: int
    status: ProjectStatus
    budget: float
    expenditure: float
    funding_source: str
    physical_progress: float
    contractor: str
    planned_completion: date | None
    last_verification_at: datetime | None
    transparency_level: TransparencyLevel
    created_at: datetime
    updated_at: datetime


class ProjectDetailOut(ProjectOut):
    spend_pct: float
    money_work_gap: float
    milestone_count: int
    milestones_done: int
    avg_rating: float | None
    proof_of_life_ok_pct: float | None


class MilestoneCreate(BaseModel):
    name: str = Field(min_length=4, max_length=200)
    due_date: date | None = None
    evidence_id: int | None = None


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    due_date: date | None
    completed_at: datetime | None
    progress_at_completion: float | None
    evidence_id: int | None


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=3000)
    submitted_by_name: str = Field(default="Mwananchi", max_length=160)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rating: int
    comment: str
    submitted_by_name: str
    created_at: datetime


class ProofOfLifeIn(BaseModel):
    still_working: bool
    respondents: int = Field(default=1, ge=1, le=1000)
    note: str = ""
