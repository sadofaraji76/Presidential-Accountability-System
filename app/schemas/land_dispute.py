"""Early land & boundary dispute log schemas (Section 6C.6)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import LandDisputeStatus


class LandDisputeCreate(BaseModel):
    """Early record — creates an official timestamped entry only."""

    description: str = Field(min_length=10, max_length=5000)
    area_id: int
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    image_evidence_id: int | None = None
    filed_by_name: str = Field(default="Mwananchi", max_length=160)


class LandDisputeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    description: str
    area_id: int
    lat: float | None
    lon: float | None
    image_evidence_id: int | None
    filed_by_name: str
    status: LandDisputeStatus
    referred_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime
