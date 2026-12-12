"""Performance indicators (Section 11): four clusters, provisional weights.

For measurement and learning — not automatic judgement. Stale (GREY) data is
never used in comparisons or KPIs (principle 8).
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_area_access
from app.core.freshness import freshness, freshness_note
from app.core.types import (
    AREA_LEVEL_NUMBER,
    AreaLevel,
    ComplaintStatus,
    ProjectStatus,
    UserRole,
)
from app.db.session import get_db
from app.models.area import Area
from app.models.complaint import Complaint
from app.models.project import Project, ProjectFeedback, ProjectMilestone, ProofOfLifeCheck
from app.models.user import User
from app.services.areas import subtree_ids

router = APIRouter(prefix="/reports", tags=["reports"])

# Aggregate reporting is restricted to authorized government staff.
REPORT_STAFF = {
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.POLICE,
    UserRole.AUDITOR,
    UserRole.ADMIN,
}


def _authorized_report_scope(db: Session, user: User, area_id: int) -> set[int]:
    if user.role not in REPORT_STAFF:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Role is not authorized for reports",
        )
    require_area_access(db, user, area_id)
    return subtree_ids(db, area_id)


WEIGHTS = {
    "project_and_resolution_delivery": 30,
    "data_quality_and_financial_alignment": 25,
    "fairness_and_citizen_satisfaction": 25,
    "accountability_and_bottleneck_control": 20,
}


def _pct(numerator: int, denominator: int) -> float | None:
    return round(100.0 * numerator / denominator, 1) if denominator else None


def _authorized_report_area(db: Session, user: User, area_id: int) -> Area:
    """Patch A: aggregate reporting requires staff role AND area-scope access.

    Deny by default: the area must exist (404 otherwise — it is not data the
    caller is entitled to probe), and the full requested subtree must fall
    inside the caller's authorized visibility. National-level roles
    (ADMIN/NATIONAL_OFFICER/AUDITOR) retain unrestricted access.
    """
    if user.role not in REPORT_STAFF:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Ripoti za kpi ni za watumishi; raia wanatumia /complaints/track.",
        )
    return require_area_access(db, user, area_id)


@router.get("/kpi")
def kpi_report(
    area_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """KPI clusters for one area (and its subtree), GREY data excluded."""
    scope = _authorized_report_scope(db, current, area_id)

    complaints = [
        c
        for c in db.scalars(select(Complaint).where(Complaint.area_id.in_(scope)))
        if freshness(c.updated_at) != "GREY"
    ]
    projects = [
        p
        for p in db.scalars(select(Project).where(Project.area_id.in_(scope)))
        if freshness(p.updated_at) != "GREY"
    ]
    project_ids = [p.id for p in projects]

    milestones = (
        db.scalars(select(ProjectMilestone).where(ProjectMilestone.project_id.in_(project_ids)))
        if project_ids
        else []
    )
    done_milestones = [m for m in milestones if m.completed_at is not None]
    feedbacks = (
        db.scalars(select(ProjectFeedback).where(ProjectFeedback.project_id.in_(project_ids)))
        if project_ids
        else []
    )
    pol = (
        db.scalars(select(ProofOfLifeCheck).where(ProofOfLifeCheck.project_id.in_(project_ids)))
        if project_ids
        else []
    )

    closed = [c for c in complaints if c.status == ComplaintStatus.CLOSED_VERIFIED]
    on_time = [
        c
        for c in closed
        if c.deadline_at and c.closed_at and c.closed_at <= c.deadline_at
    ]
    reopened = [c for c in complaints if c.reopen_count > 0]
    net_times = [c.net_seconds for c in closed if c.net_seconds]
    ratings = [f.rating for f in feedbacks]
    pol_ok = [c.still_working for c in pol]
    stalled = [p for p in projects if p.status in (ProjectStatus.STALLED, ProjectStatus.SUSPENDED)]
    day15 = [
        c
        for c in complaints
        if c.deadline_at
        and (datetime.now(UTC) - c.deadline_at).days >= 15
        and c.status != ComplaintStatus.CLOSED_VERIFIED
    ]
    recurring = [
        (cat, aid)
        for cat in {c.category for c in complaints}
        for aid in scope
        if sum(1 for c in complaints if c.category == cat and c.area_id == aid) >= 3
    ]

    fresh_data = [
        (AREA_LEVEL_NUMBER.get(a.level, 1), freshness(a.updated_at))
        for a in db.scalars(select(Area).where(Area.id.in_(scope)))
    ]
    villages = [f for f in fresh_data if f[0] == AREA_LEVEL_NUMBER[AreaLevel.VILLAGE]]
    reporting_villages = [f for f in villages if f[1] != "GREY"]

    cluster1 = {
        "weight": WEIGHTS["project_and_resolution_delivery"],
        "milestones_done_pct": _pct(len(done_milestones), len(milestones)),
        "resolutions_on_time_pct": _pct(len(on_time), len(closed)),
        "proof_of_life_success_pct": (
            round(100.0 * sum(pol_ok) / len(pol_ok), 1) if pol_ok else None
        ),
    }
    cluster2 = {
        "weight": WEIGHTS["data_quality_and_financial_alignment"],
        "villages_reporting_pct": _pct(len(reporting_villages), len(villages)),
        "stalled_or_suspended_projects": len(stalled),
        "note": "Ulishanishi wa fedha na kazi unapatikana kwenye /projects "
        "(money_work_gap kwa kila mradi).",
    }
    cluster3 = {
        "weight": WEIGHTS["fairness_and_citizen_satisfaction"],
        "verified_closure_pct": _pct(len(closed), len(complaints)),
        "reopen_rate_pct": _pct(len(reopened), len(complaints)),
        "avg_net_resolution_hours": (
            round(sum(net_times) / 3600 / len(net_times), 1) if net_times else None
        ),
        "avg_satisfaction_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
    }
    cluster4 = {
        "weight": WEIGHTS["accountability_and_bottleneck_control"],
        "recurring_patterns": len(recurring),
        "day15_plus_open": len(day15),
    }

    return {
        "area_id": area_id,
        "generated_at": datetime.now(UTC),
        "freshness_scale": freshness_note(),
        "clusters": {
            "1_project_and_resolution_delivery": cluster1,
            "2_data_quality_and_financial_alignment": cluster2,
            "3_fairness_and_citizen_satisfaction": cluster3,
            "4_accountability_and_bottleneck_control": cluster4,
        },
        "note": (
            "Speed alone can encourage rapid false closure: resolution time is "
            "measured together with verification quality and reopen rate "
            "(Section 11)."
        ),
    }


@router.get("/freshness")
def freshness_report(
    area_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """GREEN / YELLOW / GREY breakdown of every data type in the subtree."""
    scope = _authorized_report_scope(db, current, area_id)
    breakdown: dict[str, dict[str, int]] = {}
    for name, rows in (
        ("complaints", db.scalars(select(Complaint).where(Complaint.area_id.in_(scope)))),
        ("projects", db.scalars(select(Project).where(Project.area_id.in_(scope)))),
    ):
        counts = {"GREEN": 0, "YELLOW": 0, "GREY": 0}
        for row in rows:
            counts[freshness(row.updated_at)] += 1
        breakdown[name] = counts
    return {
        "area_id": area_id,
        "green_days": "0-2",
        "yellow_days": "3-13",
        "grey_days": "14+ (excluded from KPIs)",
        "breakdown": breakdown,
    }
