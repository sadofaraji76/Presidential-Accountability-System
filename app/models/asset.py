"""Small infrastructure status (Section 6C.2): water points, bridges,
classrooms — every asset has an ID; repeated reports raise priority and
create a tracked ticket."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import AssetCondition, AssetType
from app.db.base import Base, TimestampMixin


class Asset(TimestampMixin, Base):
    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    asset_type: Mapped[AssetType] = mapped_column(index=True)
    condition: Mapped[AssetCondition] = mapped_column(
        default=AssetCondition.WORKING, index=True
    )
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    report_count: Mapped[int] = mapped_column(Integer, default=0)
    priority_score: Mapped[int] = mapped_column(Integer, default=0)

    reports: Mapped[list[AssetReport]] = relationship(
        back_populates="asset", cascade="all, delete-orphan"
    )


class AssetReport(TimestampMixin, Base):
    __tablename__ = "asset_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id"), index=True)
    reported_by_name: Mapped[str] = mapped_column(String(160), default="Mwananchi")
    condition: Mapped[AssetCondition]
    note: Mapped[str] = mapped_column(Text, default="")
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_ticket_ref: Mapped[str | None] = mapped_column(String(24))  # auto-created complaint

    asset: Mapped[Asset] = relationship(back_populates="reports")
