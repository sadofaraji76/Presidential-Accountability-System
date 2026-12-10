"""Local small contract / tender notice schemas (Section 6C.7)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import TransparencyLevel


class ContractCreate(BaseModel):
    title: str = Field(min_length=4, max_length=200)
    contractor: str = Field(min_length=2, max_length=160)
    amount: float = Field(ge=0, default=0.0)
    scope: str = Field(default="", max_length=3000)
    area_id: int
    awarded_at: date
    duration_days: int = Field(default=30, ge=1, le=3650)
    transparency_level: TransparencyLevel = TransparencyLevel.L1_INTERNAL


class ContractOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    contractor: str
    amount: float
    scope: str
    area_id: int
    awarded_at: date
    duration_days: int
    transparency_level: TransparencyLevel
    is_completed: bool
    created_at: datetime
