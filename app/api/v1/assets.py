"""Small infrastructure assets (Section 6C.2)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.config import settings
from app.core.types import (
    AlertSeverity,
    AlertType,
    AssetCondition,
    Channel,
    ComplaintCategory,
    Priority,
    UserRole,
)
from app.db.session import get_db
from app.models.alert import Alert
from app.models.asset import Asset, AssetReport
from app.models.user import User
from app.schemas.asset import AssetCreate, AssetOut, AssetReportIn, AssetReportOut
from app.services import complaints as csvc
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/assets", tags=["assets"])

ASSET_CATEGORY = {
    "WATER_POINT": ComplaintCategory.WATER,
    "BOREHOLE": ComplaintCategory.WATER,
    "BRIDGE": ComplaintCategory.ROADS,
    "CULVERT": ComplaintCategory.ROADS,
    "VILLAGE_ROAD": ComplaintCategory.ROADS,
    "CLASSROOM": ComplaintCategory.EDUCATION,
    "OTHER": ComplaintCategory.OTHER,
}


@router.post("", response_model=AssetOut, status_code=201)
def create_asset(
    payload: AssetCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Asset:
    """Every critical small asset gets a simple ID (VEO / ward level)."""
    if current.role == UserRole.CITIZEN:
        raise HTTPException(403, "VEO au ngazi ya juu inahitajika kusajili asset.")
    asset = Asset(**payload.model_dump(), last_verified_at=datetime.now(UTC))
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@router.get("", response_model=list[AssetOut])
def list_assets(
    area_id: int | None = None,
    condition: AssetCondition | None = None,
    limit: int = Query(default=100, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Asset]:
    q = select(Asset)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Asset.area_id.in_(scope))
    if area_id is not None:
        q = q.where(Asset.area_id == area_id)
    if condition is not None:
        q = q.where(Asset.condition == condition)
    ordered = q.order_by(Asset.priority_score.desc(), Asset.id).offset(offset).limit(limit)
    return list(db.scalars(ordered))


@router.post("/{asset_id}/reports", response_model=AssetReportOut, status_code=201)
def report_asset(
    asset_id: int,
    payload: AssetReportIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> AssetReport:
    """Photo + short status with optional GPS. Repeated reports on the same
    asset automatically raise its priority and create a tracked ticket."""
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(404, "Asset haipo.")

    reporter = payload.reported_by_name or (current.full_name if current else "Mwananchi")
    report = AssetReport(
        asset_id=asset.id,
        reported_by_name=reporter,
        condition=payload.condition,
        note=payload.note,
        lat=payload.lat,
        lon=payload.lon,
    )
    db.add(report)

    asset.condition = payload.condition
    asset.last_verified_at = datetime.now(UTC)
    asset.report_count += 1
    if payload.condition != AssetCondition.WORKING:
        asset.priority_score = min(asset.priority_score + 1, 100)

    db.flush()

    # Repeated reports → tracked ticket (Section 6C.2). One ticket at the
    # threshold, then one more at every further full cycle of reports.
    if asset.report_count >= settings.asset_report_threshold and (
        asset.report_count % settings.asset_report_threshold == 0
    ):
        complaint = csvc.create_complaint(
            db,
            title=f"Asset {asset.asset_code} ({asset.name}) — ripoti mara {asset.report_count}",
            description=(
                f"Asset {asset.asset_code} imeripotiwa hali isiyo ya kawaida mara "
                f"{asset.report_count}. Hali ya mwisho: {payload.condition}. "
                f"Maoni: {payload.note}"
            ),
            category=ASSET_CATEGORY.get(asset.asset_type, ComplaintCategory.OTHER),
            area_id=asset.area_id,
            channel=Channel.PWA,
            priority=Priority.NORMAL,
            actor=f"citizen:{reporter}",
        )
        report.created_ticket_ref = complaint.reference
        db.add(
            Alert(
                alert_type=AlertType.REPEATED_ASSET_REPORT,
                severity=AlertSeverity.SOFT,
                title=f"Ripoti zinajirudia: {asset.name}",
                message=(
                    f"Asset {asset.asset_code} imepokea ripoti {asset.report_count}. "
                    f"Tiketi {complaint.reference} imeundwa kufuatilia."
                ),
                entity="asset",
                entity_id=asset.id,
                area_id=asset.area_id,
                detected_at=datetime.now(UTC),
            )
        )

    db.commit()
    db.refresh(report)
    return report


@router.get("/{asset_id}/reports", response_model=list[AssetReportOut])
def list_asset_reports(
    asset_id: int,
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[AssetReport]:
    return list(
        db.scalars(
            select(AssetReport)
            .where(AssetReport.asset_id == asset_id)
            .order_by(AssetReport.id.desc())
        ).limit(limit)
    )
