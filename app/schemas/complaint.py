"""Complaint schemas — the four-state verified-closure lifecycle."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import (
    Channel,
    ComplaintCategory,
    ComplaintStatus,
    Priority,
    VerificationMethod,
)


class ComplaintCreate(BaseModel):
    """Intake from any channel. PII goes to the vault, not this record."""

    title: str = Field(min_length=4, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    category: ComplaintCategory
    area_id: int
    channel: Channel = Channel.PWA
    priority: Priority = Priority.NORMAL
    citizen_name: str | None = Field(default=None, max_length=160)
    citizen_phone: str | None = Field(default=None, max_length=32)
    is_anonymous: bool = False


class ComplaintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    title: str
    description: str
    category: ComplaintCategory
    channel: Channel
    priority: Priority
    status: ComplaintStatus
    area_id: int
    routed_to: str | None
    assigned_to_id: int | None
    deadline_at: datetime | None
    verification_deadline_at: datetime | None
    independent_review_due: bool
    reopen_count: int
    gross_seconds: float | None
    net_seconds: float | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_name: str
    action: str
    note: str
    reason: str | None
    deadline_at: datetime | None
    created_at: datetime


class VerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    method: str
    verified_by_name: str
    confirmed: bool
    notes: str
    created_at: datetime


class AssignIn(BaseModel):
    owner_user_id: int
    deadline_at: datetime | None = None


class OutcomeIn(BaseModel):
    outcome: str = Field(min_length=10, max_length=5000)


class VerifyIn(BaseModel):
    """Verification request. The verifier identity is NEVER taken from this
    payload: it is derived server-side from the authenticated user (Patch A)."""

    method: VerificationMethod
    confirmed: bool
    notes: str = ""


class ReopenIn(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)


class PauseIn(BaseModel):
    """Pausing the clock: written reason required.

    Patch A: ``supervisor_user_id`` is DEPRECATED and no longer trusted.
    It is accepted (ignored) only for wire compatibility with older
    clients; the recorded approver is the authenticated requester.
    """

    reason: str = Field(min_length=10, max_length=2000)
    supervisor_user_id: int | None = Field(
        default=None,
        deprecated=True,
        description="Ignored since Patch A; never trusted as authorization.",
    )


class ComplaintTrackOut(BaseModel):
    """Citizen-facing view: the visible clock (Section 6)."""

    reference: str
    title: str
    status: ComplaintStatus
    category: ComplaintCategory
    deadline_at: datetime | None
    closed_at: datetime | None
    actions: list[ActionOut]
    message: str
