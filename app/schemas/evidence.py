"""Evidence schemas: GPS + photo + timestamp + SHA-256."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import EvidenceKind


class EvidenceIn(BaseModel):
    """Either provide file_hash, or base64 data and the server hashes it."""

    kind: EvidenceKind = EvidenceKind.PHOTO
    data_base64: str | None = Field(default=None, description="Raw file bytes, base64 encoded")
    file_hash: str | None = Field(default=None, min_length=64, max_length=64,
                                  description="SHA-256 hex digest if hashing client-side")
    doc_type: str | None = Field(default=None, max_length=80)
    doc_number: str | None = Field(default=None, max_length=80)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    captured_at: datetime | None = None
    context: str = Field(default="", max_length=1000)
    submitted_by_name: str = Field(default="Mwananchi", max_length=160)
    project_id: int | None = None
    complaint_id: int | None = None


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: EvidenceKind
    file_hash: str
    doc_type: str | None
    doc_number: str | None
    lat: float | None
    lon: float | None
    captured_at: datetime
    usable_until: datetime | None
    context: str
    submitted_by_name: str
    project_id: int | None
    complaint_id: int | None
    created_at: datetime
