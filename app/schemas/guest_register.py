"""Guest-house security register schemas (Section 6B)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class EstablishmentCreate(BaseModel):
    """Register a guest house / lodge against its sending phone number."""

    name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=9, max_length=32)
    ward_id: int


class EstablishmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: str
    ward_id: int


class GuestSubmissionIn(BaseModel):
    """Daily photo of the completed page of the paper register."""

    establishment_phone: str = Field(min_length=9, max_length=32)
    image_hash: str | None = Field(default=None, min_length=64, max_length=64)
    image_base64: str | None = None  # hashed server-side when provided
    register_date: date | None = None  # default today
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)


class GuestSubmissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    establishment_id: int
    register_date: date
    image_hash: str
    lat: float | None
    lon: float | None
    routed_ward_id: int
    created_at: datetime


class GuestSubmissionResult(BaseModel):
    submission: GuestSubmissionOut
    message: str  # confirmation returned to the operator
