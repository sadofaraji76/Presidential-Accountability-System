"""Government System schemas — the institutional report lifecycle.

Wire conventions follow the complaint schemas; identity fields are never
taken from client input — actors are derived server-side.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import (
    CorrectiveActionStatus,
    GovEscalationDecision,
    GovEscalationStatus,
    GovEscalationType,
    GovReferralTarget,
    GovReportCategory,
    GovReportStatus,
    GovResponseType,
    GovReviewDecision,
)


# ---------------------------------------------------------------------------
# Read models
# ---------------------------------------------------------------------------


class GovReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    title: str
    summary: str
    category: GovReportCategory
    status: GovReportStatus
    area_id: int
    prepared_by_id: int
    period_start: datetime
    period_end: datetime
    submitted_at: datetime | None
    current_recipient_role: str | None
    current_recipient_area_id: int | None
    review_deadline_at: datetime | None
    received_at: datetime | None
    returned_at: datetime | None
    returned_reason: str
    approval_at: datetime | None
    correction_response_at: datetime | None
    correction_response: str
    closed_at: datetime | None
    closure_note: str
    source_fingerprint: str
    created_at: datetime
    updated_at: datetime


class GovEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event: str
    from_status: str | None
    to_status: str | None
    actor_name: str
    recipient_role: str | None
    recipient_area_id: int | None
    note: str
    occurred_at: datetime


class GovReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    decision: str
    observations: str
    instructions: str
    referral_target: str | None
    reviewer_name: str
    decided_at: datetime


class GovResponseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    response_type: GovResponseType
    body: str
    actor_name: str
    created_at: datetime


class GovActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    report_id: int
    issue: str
    instruction: str
    responsible_office: str
    owner_user_id: int | None
    status: CorrectiveActionStatus
    due_date: datetime | None
    evidence_required: bool
    requires_independent_verification: bool
    evidence_note: str
    evidence_at: datetime | None
    verified_at: datetime | None
    verifier_name: str
    verification_note: str
    created_at: datetime
    updated_at: datetime


class GovEscalationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    report_id: int
    escalation_type: GovEscalationType
    reason: str
    initiator_name: str
    previous_recipient_role: str | None
    new_recipient_role: str | None
    new_recipient_area_id: int | None
    status: GovEscalationStatus
    decision_note: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Write models
# ---------------------------------------------------------------------------


class GovReportCreate(BaseModel):
    title: str = Field(min_length=4, max_length=200)
    summary: str = Field(min_length=10, max_length=8000)
    category: GovReportCategory
    area_id: int
    period_start: datetime
    period_end: datetime
    review_deadline_days: int = Field(default=7, ge=1, le=90)


class GovReportUpdate(BaseModel):
    """Draft editing only — submitted reports are never silently changed."""

    title: str | None = Field(default=None, min_length=4, max_length=200)
    summary: str | None = Field(default=None, min_length=10, max_length=8000)
    review_deadline_days: int | None = Field(default=None, ge=1, le=90)


class GovReviewIn(BaseModel):
    decision: GovReviewDecision
    observations: str = Field(default="", max_length=4000)
    instructions: str = Field(default="", max_length=4000)
    referral_target: GovReferralTarget | None = None


class GovRespondIn(BaseModel):
    response_type: GovResponseType = GovResponseType.CLARIFICATION
    body: str = Field(min_length=10, max_length=8000)


class GovActionCreateIn(BaseModel):
    issue: str = Field(min_length=10, max_length=4000)
    instruction: str = Field(default="", max_length=4000)
    responsible_office: str = Field(min_length=4, max_length=160)
    owner_user_id: int | None = None
    due_days: int = Field(default=14, ge=1, le=365)
    evidence_required: bool = False
    requires_independent_verification: bool = False


class GovActionProgressIn(BaseModel):
    note: str = Field(min_length=5, max_length=4000)


class GovActionEvidenceIn(BaseModel):
    note: str = Field(min_length=10, max_length=4000)


class GovActionVerifyIn(BaseModel):
    note: str = Field(default="", max_length=4000)
    confirmed: bool = True


class GovEscalateIn(BaseModel):
    escalation_type: GovEscalationType
    reason: str = Field(min_length=10, max_length=4000)
    evidence_hash: str = Field(default="", max_length=64)


class GovEscalationDecisionIn(BaseModel):
    decision: GovEscalationDecision
    note: str = Field(min_length=10, max_length=4000)


class GovCloseIn(BaseModel):
    note: str = Field(min_length=10, max_length=4000)
