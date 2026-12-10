"""Small infrastructure assets (Section 6C.2)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import AssetCondition, AssetType


class AssetCreate(BaseModel):
    asset_code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    asset_type: AssetType
    area_id: int
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    condition: AssetCondition = AssetCondition.WORKING


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_code: str
    name: str
    asset_type: AssetType
    condition: AssetCondition
    area_id: int
    lat: float | None
    lon: float | None
    last_verified_at: datetime | None
    report_count: int
    priority_score: int
    created_at: datetime


class AssetReportIn(BaseModel):
    condition: AssetCondition
    note: str = Field(default="", max_length=2000)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    reported_by_name: str = Field(default="Mwananchi", max_length=160)


class AssetReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    reported_by_name: str
    condition: AssetCondition
    note: str
    created_ticket_ref: str | None
    created_at: datetime
