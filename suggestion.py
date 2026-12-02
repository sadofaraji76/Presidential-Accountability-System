"""Positive suggestions & local innovations schemas (Section 6C.8)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import SuggestionStatus


class SuggestionCreate(BaseModel):
    title: str = Field(min_length=4, max_length=200)
    body: str = Field(min_length=10, max_length=5000)
    area_id: int
    submitted_by_name: str = Field(default="Mwananchi", max_length=160)


class SuggestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    body: str
    area_id: int
    submitted_by_name: str
    submitted_by_id: int | None
    status: SuggestionStatus
    adopted_at: datetime | None
    integrity_points_awarded: int
    created_at: datetime


class AdoptIn(BaseModel):
    points: int = Field(default=10, ge=1, le=1000)
