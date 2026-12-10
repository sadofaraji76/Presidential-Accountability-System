"""Area schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import AreaLevel


class AreaCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    level: AreaLevel
    parent_id: int | None = None


class AreaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    level: AreaLevel
    parent_id: int | None
