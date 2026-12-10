"""Subsidy / relief distribution schemas (Section 6C.3)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import SubsidyType


class DistributionCreate(BaseModel):
    program: str = Field(min_length=2, max_length=160)
    subsidy_type: SubsidyType
    item: str = Field(default="", max_length=160)
    quantity: float = Field(default=0.0, ge=0)
    recipients_planned: int = Field(default=0, ge=0)
    recipients_reported: int = Field(ge=1)
    area_id: int
    list_evidence_id: int | None = None  # photo of the distribution list
    officer_id: int | None = None


class DistributionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    program: str
    subsidy_type: SubsidyType
    item: str
    quantity: float
    recipients_planned: int
    recipients_reported: int
    area_id: int
    officer_id: int | None
    list_evidence_id: int | None
    distributed_at: datetime


class ConfirmationIn(BaseModel):
    """Beneficiary reply: did you actually receive it?"""

    confirmed: bool
    beneficiary_name: str | None = Field(default=None, max_length=160)
    channel: str = "WHATSAPP"
