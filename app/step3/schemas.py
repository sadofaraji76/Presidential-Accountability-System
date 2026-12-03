"""Pydantic request/response contracts for PAS business engines."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator


class Page(BaseModel):
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class FreshnessRecordIn(BaseModel):
    record_type: str = Field(min_length=1, max_length=80)
    record_id: str = Field(min_length=1, max_length=160)
    original_reported_at: datetime
    last_updated_at: datetime
    source_reference: str = Field(min_length=1, max_length=500)
    institution: str = Field(min_length=1, max_length=200)
    officer_ref: str = Field(min_length=1, max_length=160)
    payload: dict[str, Any] = Field(default_factory=dict)


class PauseRequestIn(BaseModel):
    reason: str = Field(min_length=10, max_length=3000)
    evidence_reference: str = Field(min_length=1, max_length=500)


class PauseDecisionIn(BaseModel):
    approved: bool
    decision_note: str = Field(min_length=10, max_length=3000)


class ProjectObservationIn(BaseModel):
    project_ref: str = Field(min_length=1, max_length=160)
    institution: str = Field(min_length=1, max_length=200)
    budget: float | None = Field(default=None, ge=0)
    expenditure: float | None = Field(default=None, ge=0)
    reported_financial_pct: float | None = Field(default=None, ge=0, le=100)
    reported_physical_pct: float | None = Field(default=None, ge=0, le=100)
    verified_physical_pct: float | None = Field(default=None, ge=0, le=100)
    evidence_refs: list[str] = Field(default_factory=list)
    source_reference: str = Field(min_length=1, max_length=500)
    observed_at: datetime

    @model_validator(mode="after")
    def aware_timestamp(self):
        if self.observed_at.tzinfo is None:
            raise ValueError("observed_at requires timezone / observed_at lazima iwe na timezone")
        return self


class DocumentIn(BaseModel):
    doc_type: str = Field(min_length=1, max_length=80)
    doc_no: str = Field(min_length=1, max_length=160)
    content_base64: str = Field(min_length=4, max_length=15_000_000)
    source_institution: str = Field(min_length=1, max_length=200)
    project_ref: str | None = Field(default=None, max_length=160)
    transaction_ref: str | None = Field(default=None, max_length=160)
    metadata: dict[str, Any] = Field(default_factory=dict)
    shared_reference_allowed: bool = False
    source_reference: str = Field(min_length=1, max_length=500)


class ReviewIn(BaseModel):
    outcome: str = Field(pattern="^(EVIDENCE_SUBMITTED|EXPLANATION|DISPUTED|CONFIRMED|RESOLVED|LEGITIMATE_SHARED_REFERENCE)$")
    note: str = Field(min_length=10, max_length=3000)
    evidence_reference: str | None = Field(default=None, max_length=500)
