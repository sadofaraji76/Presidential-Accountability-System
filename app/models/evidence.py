"""Evidence with integrity guarantees (Sections 1, 7.3, 8).

GPS + photo + timestamp + SHA-256. Anti-reuse: a document (type + number +
file hash) previously used is rejected and raises a red alert.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import EvidenceKind
from app.db.base import Base, TimestampMixin


class Evidence(TimestampMixin, Base):
    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[EvidenceKind] = mapped_column(default=EvidenceKind.PHOTO, index=True)
    file_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # SHA-256
    doc_type: Mapped[str | None] = mapped_column(String(80), nullable=True)   # receipt/voucher
    doc_number: Mapped[str | None] = mapped_column(String(80), nullable=True)  # anti-reuse key
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    usable_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    submitted_by_name: Mapped[str] = mapped_column(String(160), default="")
    context: Mapped[str] = mapped_column(Text, default="")  # free description of what it shows

    # Optional links to the record the evidence supports
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"), index=True)
    complaint_id: Mapped[int | None] = mapped_column(ForeignKey("complaints.id"), index=True)
