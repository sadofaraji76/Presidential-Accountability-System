"""Daily service status for health, education and key offices (Section 6C.1)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.types import UserRole
from app.db.session import get_db
from app.models.service_status import Facility, ServiceStatusReport
from app.models.user import User
from app.schemas.service_status import (
    FacilityCreate,
    FacilityOut,
    StatusReportIn,
    StatusReportOut,
)
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/service-status", tags=["service-status"])

STAFF = (
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.ADMIN,
)


@router.post("/facilities", response_model=FacilityOut, status_code=201)
def create_facility(
    payload: FacilityCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Facility:
    if current.role == UserRole.CITIZEN:
        raise HTTPException(403, "VEO au ngazi ya juu inahitajika.")
    facility = Facility(**payload.model_dump())
    db.add(facility)
    db.commit()
    db.refresh(facility)
    return facility


@router.get("/facilities", response_model=list[FacilityOut])
def list_facilities(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Facility]:
    q = select(Facility)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Facility.area_id.in_(scope))
    return list(db.scalars(q.order_by(Facility.id)))


@router.post("/facilities/{facility_id}/reports", response_model=StatusReportOut)
def submit_status_report(
    facility_id: int,
    payload: StatusReportIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> ServiceStatusReport:
    """One structured short report per facility per day (upsert by date).

    Rapid visibility for ward and council the same day — support instead of
    delayed complaints.
    """
    facility = db.get(Facility, facility_id)
    if facility is None:
        raise HTTPException(404, "Kituo hakipo.")
    report_date = payload.report_date or datetime.now(UTC).date()
    report = db.scalars(
        select(ServiceStatusReport).where(
            ServiceStatusReport.facility_id == facility_id,
            ServiceStatusReport.report_date == report_date,
        )
    ).first()
    data = payload.model_dump(exclude={"report_date"})
    if report is None:
        report = ServiceStatusReport(
            facility_id=facility_id, report_date=report_date, **data
        )
        db.add(report)
    else:
        for key, value in data.items():
            setattr(report, key, value)
    db.commit()
    db.refresh(report)
    return report


@router.get("/today")
def today_status(
    area_id: int | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Ward / council view: which facilities reported today, which did not."""
    q = select(Facility)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Facility.area_id.in_(scope))
    if area_id is not None:
        q = q.where(Facility.area_id == area_id)
    facilities = list(db.scalars(q))
    today = datetime.now(UTC).date()
    reports = {
        r.facility_id: r
        for r in db.scalars(
            select(ServiceStatusReport).where(ServiceStatusReport.report_date == today)
        )
    }
    reported = [
        {
            "facility": f.name,
            "is_open": reports[f.id].is_open,
            "staff_present": reports[f.id].staff_present,
            "medicine_available": reports[f.id].medicine_available,
            "water_available": reports[f.id].water_available,
            "electricity_available": reports[f.id].electricity_available,
        }
        for f in facilities
        if f.id in reports
    ]
    missing = [f.name for f in facilities if f.id not in reports]
    open_pct = (
        round(100.0 * sum(1 for r in reported if r["is_open"]) / len(reported), 1)
        if reported
        else None
    )
    return {
        "date": today,
        "facilities_total": len(facilities),
        "reported": len(reported),
        "missing_today": missing,
        "open_pct": open_pct,
        "reports": reported,
    }


@router.get("/reports", response_model=list[StatusReportOut])
def list_reports(
    facility_id: int | None = None,
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[ServiceStatusReport]:
    q = select(ServiceStatusReport)
    if facility_id is not None:
        q = q.where(ServiceStatusReport.facility_id == facility_id)
    return list(db.scalars(q.order_by(ServiceStatusReport.id.desc()).limit(limit)))
