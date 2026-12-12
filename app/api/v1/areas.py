"""Areas: five-level hierarchy + the 60-second picture (Section 1)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_area_access, require_roles
from app.core.freshness import freshness, freshness_note
from app.core.types import AlertStatus, AreaLevel, ComplaintStatus, UserRole
from app.db.session import get_db
from app.models.alert import Alert
from app.models.area import Area
from app.models.asset import Asset, AssetCondition
from app.models.complaint import Complaint
from app.models.project import Project
from app.models.service_status import Facility, ServiceStatusReport
from app.models.user import User
from app.schemas.area import AreaCreate, AreaOut
from app.services.areas import subtree_ids
from app.services.projects import money_work_gap, spend_pct

router = APIRouter(prefix="/areas", tags=["areas"])

MANAGEMENT_ROLES = (UserRole.NATIONAL_OFFICER, UserRole.ADMIN)


@router.get("", response_model=list[AreaOut])
def list_areas(
    level: AreaLevel | None = None,
    parent_id: int | None = None,
    limit: int = Query(default=100, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
) -> list[Area]:
    q = select(Area)
    if level:
        q = q.where(Area.level == level)
    if parent_id is not None:
        q = q.where(Area.parent_id == parent_id)
    return list(db.scalars(q.order_by(Area.id).offset(offset).limit(limit)))


@router.post("", response_model=AreaOut, status_code=201)
def create_area(
    payload: AreaCreate,
    db: Session = Depends(get_db),
    current: User = Depends(require_roles(*MANAGEMENT_ROLES)),
) -> Area:
    """Only the national host manages the hierarchy."""
    if payload.parent_id is not None and db.get(Area, payload.parent_id) is None:
        raise HTTPException(422, "parent_id haipo.")
    area = Area(**payload.model_dump())
    db.add(area)
    db.commit()
    db.refresh(area)
    return area


@router.get("/{area_id}", response_model=AreaOut)
def get_area(area_id: int, db: Session = Depends(get_db)) -> Area:
    area = db.get(Area, area_id)
    if area is None:
        raise HTTPException(404, "Eneo halipo.")
    return area


@router.get("/{area_id}/children", response_model=list[AreaOut])
def list_children(area_id: int, db: Session = Depends(get_db)) -> list[Area]:
    return list(db.scalars(select(Area).where(Area.parent_id == area_id)))


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


@router.get("/{area_id}/picture")
def sixty_second_picture(
    area_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """The leader's 60-second picture: every number with its refresh date.

    National leaders see aggregates; complainant identity is never included
    (it stays in the vault). Patch A: requires authentication and the
    caller's area scope covers the requested subtree.
    """
    require_area_access(db, current, area_id)
    area = db.get(Area, area_id)
    if area is None:
        raise HTTPException(404, "Eneo halipo.")
    if current.role == UserRole.CITIZEN:
        raise HTTPException(403, "Role is not authorized for area picture.")
    require_area_access(db, current, area_id)
    scope = subtree_ids(db, area_id)
    now = datetime.now(UTC)

    complaints = db.scalars(
        select(Complaint).where(Complaint.area_id.in_(scope))
    ).all()
    open_states = (
        ComplaintStatus.RECEIVED,
        ComplaintStatus.IN_PROGRESS,
        ComplaintStatus.PENDING_VERIFICATION,
        ComplaintStatus.REOPENED,
    )
    closed = [c for c in complaints if c.status == ComplaintStatus.CLOSED_VERIFIED]
    open_now = [c for c in complaints if c.status in open_states]
    net_times = [c.net_seconds for c in closed if c.net_seconds is not None]
    reopen_rate = (
        round(sum(c.reopen_count for c in complaints) / len(complaints) * 100, 1)
        if complaints
        else 0.0
    )

    projects = db.scalars(select(Project).where(Project.area_id.in_(scope))).all()
    red_flags = db.scalars(
        select(func.count(Alert.id)).where(
            Alert.area_id.in_(scope), Alert.status != AlertStatus.DISMISSED
        )
    ).one()

    assets = db.scalars(select(Asset).where(Asset.area_id.in_(scope))).all()
    broken = [a for a in assets if a.condition != AssetCondition.WORKING]

    facilities = db.scalars(select(Facility).where(Facility.area_id.in_(scope))).all()
    today = now.date()
    today_reports = db.scalars(
        select(ServiceStatusReport).where(
            ServiceStatusReport.report_date == today,
            ServiceStatusReport.facility_id.in_([f.id for f in facilities]),
        )
    ).all()
    open_today = [r for r in today_reports if r.is_open]

    latest_complaint = max((c.updated_at for c in complaints), default=None)
    latest_project = max((p.updated_at for p in projects), default=None)

    return {
        "area": AreaOut.model_validate(area).model_dump(),
        "generated_at": now,
        "complaints": {
            "total": len(complaints),
            "open": len(open_now),
            "pending_verification": len(
                [c for c in complaints if c.status == ComplaintStatus.PENDING_VERIFICATION]
            ),
            "closed_verified": len(closed),
            "avg_net_resolution_hours": (
                round(sum(net_times) / 3600 / len(net_times), 1) if net_times else None
            ),
            "reopen_rate_pct": reopen_rate,
            "last_updated": latest_complaint,
            "freshness": freshness(latest_complaint, now),
        },
        "projects": {
            "count": len(projects),
            "total_budget": round(sum(p.budget for p in projects), 2),
            "total_expenditure": round(sum(p.expenditure for p in projects), 2),
            "avg_physical_progress": _avg([p.physical_progress for p in projects]),
            "worst_money_work_gaps": sorted(
                (
                    {"code": p.code, "name": p.name, "gap": money_work_gap(p),
                     "spend_pct": spend_pct(p)}
                    for p in projects
                ),
                key=lambda x: -x["gap"],
            )[:3],
            "last_updated": latest_project,
            "freshness": freshness(latest_project, now),
        },
        "service_status": {
            "facilities_total": len(facilities),
            "reported_today": len(today_reports),
            "open_today": len(open_today),
            "note": "Ripoti za leo" if today_reports else "Hakuna ripoti ya leo bado",
        },
        "assets": {
            "total": len(assets),
            "not_working": len(broken),
            "examples": [
                {"code": a.asset_code, "name": a.name, "condition": a.condition}
                for a in broken[:5]
            ],
        },
        "alerts": {"total_not_dismissed": int(red_flags)},
        "freshness_scale": freshness_note(),
    }
