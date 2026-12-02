"""Emergency / disaster channel schemas (Section 6C.5)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import EmergencyStatus, EmergencyType


class EmergencyCreate(BaseModel):
    emergency_type: EmergencyType
    description: str = Field(min_length=4, max_length=3000)
    area_id: int
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    image_evidence_id: int | None = None
    reported_by_name: str = Field(default="Mwananchi", max_length=160)


class EmergencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    emergency_type: EmergencyType
    description: str
    area_id: int
    lat: float | None
    lon: float | None
    image_evidence_id: int | None
    reported_by_name: str
    status: EmergencyStatus
    responded_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime
