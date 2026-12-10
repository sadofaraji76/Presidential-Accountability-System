"""Daily service status (Section 6C.1): open/closed, staff presence and
basic supplies for health facilities, schools and key offices."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import FacilityType
from app.db.base import Base, TimestampMixin


class Facility(TimestampMixin, Base):
    __tablename__ = "facilities"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    facility_type: Mapped[FacilityType]
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)

    reports: Mapped[list[ServiceStatusReport]] = relationship(
        back_populates="facility", cascade="all, delete-orphan"
    )


class ServiceStatusReport(TimestampMixin, Base):
    __tablename__ = "service_status_reports"
    __table_args__ = (UniqueConstraint("facility_id", "report_date", name="uq_daily_report"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"), index=True)
    report_date: Mapped[date] = mapped_column(Date, index=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)
    staff_present: Mapped[bool] = mapped_column(Boolean, default=True)
    medicine_available: Mapped[bool] = mapped_column(Boolean, default=True)
    water_available: Mapped[bool] = mapped_column(Boolean, default=True)
    electricity_available: Mapped[bool] = mapped_column(Boolean, default=True)
    submitted_by_name: Mapped[str] = mapped_column(String(160), default="")
    note: Mapped[str] = mapped_column(Text, default="")

    facility: Mapped[Facility] = relationship(back_populates="reports")
