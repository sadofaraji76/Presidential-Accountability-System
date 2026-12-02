"""Daily service status schemas (Section 6C.1)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import FacilityType


class FacilityCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    facility_type: FacilityType
    area_id: int


class FacilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    facility_type: FacilityType
    area_id: int


class StatusReportIn(BaseModel):
    report_date: date | None = None  # default today
    is_open: bool = True
    staff_present: bool = True
    medicine_available: bool = True
    water_available: bool = True
    electricity_available: bool = True
    submitted_by_name: str = Field(default="Mwananchi", max_length=160)
    note: str = Field(default="", max_length=2000)


class StatusReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    facility_id: int
    report_date: date
    is_open: bool
    staff_present: bool
    medicine_available: bool
    water_available: bool
    electricity_available: bool
    submitted_by_name: str
    note: str
    created_at: datetime
