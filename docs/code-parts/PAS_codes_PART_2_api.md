# Presidential Accountability System v2.2 — Schemas, API & seed

Sehemu hii ina files zifuatazo za repo (code kamili, copy-paste):

- `app/__init__.py`
- `app/api/__init__.py`
- `app/api/deps.py`
- `app/api/v1/__init__.py`
- `app/api/v1/alerts.py`
- `app/api/v1/areas.py`
- `app/api/v1/assets.py`
- `app/api/v1/audit.py`
- `app/api/v1/auth.py`
- `app/api/v1/channels.py`
- `app/api/v1/complaints.py`
- `app/api/v1/contracts.py`
- `app/api/v1/emergencies.py`
- `app/api/v1/evidence.py`
- `app/api/v1/facilities.py`
- `app/api/v1/guest_registers.py`
- `app/api/v1/land_disputes.py`
- `app/api/v1/projects.py`
- `app/api/v1/reports.py`
- `app/api/v1/subsidies.py`
- `app/api/v1/suggestions.py`
- `app/main.py`
- `app/schemas/__init__.py`
- `app/schemas/alert.py`
- `app/schemas/area.py`
- `app/schemas/asset.py`
- `app/schemas/auth.py`
- `app/schemas/common.py`
- `app/schemas/complaint.py`
- `app/schemas/contract.py`
- `app/schemas/emergency.py`
- `app/schemas/evidence.py`
- `app/schemas/guest_register.py`
- `app/schemas/land_dispute.py`
- `app/schemas/project.py`
- `app/schemas/service_status.py`
- `app/schemas/subsidy.py`
- `app/schemas/suggestion.py`
- `app/seed.py`

> Mwongozo wa kujenga project: tengeneza kila file kwa jira lake lililoonyeshwa hapo juu, kisha copy maudhui ya block ya chini yake.

---

## `app/__init__.py`

```python
"""Presidential Accountability System — reference implementation package."""

__version__ = "2.2.0"

```

## `app/api/__init__.py`

```python
"""HTTP API package."""

```

## `app/api/deps.py`

```python
"""Authentication and authorisation dependencies.

Privacy by design (principle 3): every user sees only the information
permitted by their role and area. Higher levels see aggregates over their
subtree; the complainant's identity stays in the vault.
"""

from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.core.types import UserRole
from app.db.session import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token ya usalama inahitajika (Bearer).",
        )
    try:
        payload = decode_token(credentials.credentials)
    except PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Token si sahihi au imeisha."
        ) from None
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Mtumiaji hayupo au hajanafiiki."
        )
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Optional identity: public intake endpoints work without an account."""
    if credentials is None:
        return None
    try:
        payload = decode_token(credentials.credentials)
    except PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Token si sahihi au imeisha."
        ) from None
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Mtumiaji hayupo au hajanafiiki."
        )
    return user


def require_roles(*roles: UserRole):
    """Route guard: only the listed roles may call the endpoint."""

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Jukumu lako ({user.role.value}) halina ruhusa ya hatua hii.",
            )
        return user

    return dependency


STAFF_ROLES = (
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.POLICE,
    UserRole.AUDITOR,
    UserRole.ADMIN,
)

```

## `app/api/v1/__init__.py`

```python
"""API v1 — all routers."""

from fastapi import APIRouter

from app.api.v1 import (
    alerts,
    areas,
    assets,
    audit,
    auth,
    channels,
    complaints,
    contracts,
    emergencies,
    evidence,
    facilities,
    guest_registers,
    land_disputes,
    projects,
    reports,
    subsidies,
    suggestions,
)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(areas.router)
api_router.include_router(complaints.router)
api_router.include_router(projects.router)
api_router.include_router(evidence.router)
api_router.include_router(assets.router)
api_router.include_router(facilities.router)
api_router.include_router(guest_registers.router)
api_router.include_router(subsidies.router)
api_router.include_router(emergencies.router)
api_router.include_router(land_disputes.router)
api_router.include_router(contracts.router)
api_router.include_router(suggestions.router)
api_router.include_router(alerts.router)
api_router.include_router(reports.router)
api_router.include_router(audit.router)
api_router.include_router(channels.router)

```

## `app/api/v1/alerts.py`

```python
"""Alert endpoints — the review desk (Section 10: AI alerts; humans decide)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.hashchain import record_audit
from app.core.types import AlertSeverity, AlertStatus, AlertType, UserRole
from app.db.session import get_db
from app.models.alert import Alert
from app.models.user import User
from app.schemas.alert import AlertOut, AlertReviewIn
from app.services.alerts import run_detection
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/alerts", tags=["alerts"])

REVIEWERS = (UserRole.WEO, UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
             UserRole.NATIONAL_OFFICER, UserRole.AUDITOR, UserRole.ADMIN)


@router.get("", response_model=list[AlertOut])
def list_alerts(
    alert_type: AlertType | None = None,
    severity: AlertSeverity | None = None,
    status: AlertStatus | None = None,
    area_id: int | None = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Alert]:
    q = select(Alert)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Alert.area_id.in_(scope))
    if alert_type is not None:
        q = q.where(Alert.alert_type == alert_type)
    if severity is not None:
        q = q.where(Alert.severity == severity)
    if status is not None:
        q = q.where(Alert.status == status)
    if area_id is not None:
        q = q.where(Alert.area_id == area_id)
    return list(
        db.scalars(q.order_by(Alert.severity.desc(), Alert.id.desc()).offset(offset).limit(limit))
    )


@router.get("/{alert_id}", response_model=AlertOut)
def get_alert(
    alert_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)
) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert haipo.")
    return alert


@router.post("/{alert_id}/review", response_model=AlertOut)
def review_alert(
    alert_id: int,
    payload: AlertReviewIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Alert:
    """A red flag is an invitation to review — never an accusation (principle 7).

    The written decision is mandatory and is kept in the hash-chained audit log.
    """
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Mkaguzi mhusika anahitajika.")
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(404, "Alert haipo.")
    alert.status = payload.status
    alert.review_note = payload.note
    alert.reviewed_by_id = current.id
    alert.reviewed_at = datetime.now(UTC)
    record_audit(
        db,
        actor=f"{current.role}:{current.full_name}",
        action="ALERT_REVIEWED",
        entity="alert",
        entity_id=alert.id,
        payload={"decision": payload.status, "note": payload.note},
    )
    db.commit()
    db.refresh(alert)
    return alert


@router.post("/run-detection")
def trigger_detection(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Run the predictive radar now (scheduler entry point)."""
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Ruhusa za ukaguzi zinahitajika.")
    return run_detection(db)

```

## `app/api/v1/areas.py`

```python
"""Areas: five-level hierarchy + the 60-second picture (Section 1)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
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
def sixty_second_picture(area_id: int, db: Session = Depends(get_db)) -> dict:
    """The leader's 60-second picture: every number with its refresh date.

    National leaders see aggregates; complainant identity is never included
    (it stays in the vault).
    """
    area = db.get(Area, area_id)
    if area is None:
        raise HTTPException(404, "Eneo halipo.")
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

```

## `app/api/v1/assets.py`

```python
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

```

## `app/api/v1/audit.py`

```python
"""Audit log endpoints — tamper-evident hash chain (Section 10)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.hashchain import verify_chain
from app.core.types import UserRole
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.user import User

router = APIRouter(prefix="/audit", tags=["audit"])

READERS = (UserRole.NATIONAL_OFFICER, UserRole.AUDITOR, UserRole.ADMIN)


@router.get("")
def list_audit(
    entity: str | None = None,
    entity_id: int | None = None,
    limit: int = Query(default=100, le=1000),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[dict]:
    if current.role not in READERS:
        raise HTTPException(403, "Audit log ni ya ngazi ya kitaifa / wakaguzi.")
    q = select(AuditLog)
    if entity:
        q = q.where(AuditLog.entity == entity)
    if entity_id is not None:
        q = q.where(AuditLog.entity_id == entity_id)
    entries = list(db.scalars(q.order_by(AuditLog.id.desc()).offset(offset).limit(limit)))
    return [
        {
            "id": e.id,
            "timestamp": e.timestamp,
            "actor": e.actor,
            "action": e.action,
            "entity": e.entity,
            "entity_id": e.entity_id,
            "payload": e.payload,
            "hash": e.hash[:16] + "…",
        }
        for e in entries
    ]


@router.get("/verify")
def verify_audit_chain(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Integrity check of the whole chain — the G1 stage-gate requirement."""
    if current.role not in READERS:
        raise HTTPException(403, "Uthibitisho wa mnyororo ni wa wakaguzi.")
    return verify_chain(db)

```

## `app/api/v1/auth.py`

```python
"""Authentication endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.hashchain import record_audit
from app.core.security import create_access_token, hash_password, verify_password
from app.core.types import UserRole
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

STAFF_ROLES = {
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.POLICE,
    UserRole.AUDITOR,
    UserRole.ADMIN,
}


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, db: Session = Depends(get_db)) -> User:
    """Register a citizen account. Staff accounts require an area."""
    if db.query(User).filter(User.phone == payload.phone).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Namba hii ya simu imekwisha sajiliwa.")
    if payload.role in STAFF_ROLES and payload.area_id is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Akaunti za watumishi (VEO/WEO/…) zinahitaji area_id.",
        )
    user = User(
        full_name=payload.full_name,
        phone=payload.phone,
        role=payload.role,
        area_id=payload.area_id,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.flush()
    record_audit(db, actor=f"public:{payload.phone}", action="USER_REGISTERED",
                 entity="user", entity_id=user.id, payload={"role": payload.role})
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)) -> TokenOut:
    user = db.query(User).filter(User.phone == payload.phone).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Simu au nenosiri si sahihi.")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akaunti imezimwa.")
    token = create_access_token(str(user.id), user.role.value, user.area_id)
    return TokenOut(access_token=token, role=user.role, full_name=user.full_name)


@router.get("/me", response_model=UserOut)
def me(current: User = Depends(get_current_user)) -> User:
    return current

```

## `app/api/v1/channels.py`

```python
"""Citizen channel webhooks: WhatsApp / Telegram adapters (Section 6).

These endpoints receive provider callbacks (Meta WhatsApp Cloud API, Telegram
Bot API) and route each message into the right module. The adapters here are
deliberately simple and provider-agnostic so the pilot can plug real
credentials in without touching the rest of the system. The service is always
free and never asks for money.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hashchain import record_audit
from app.core.types import (
    AlertSeverity,
    AlertType,
    Channel,
    ComplaintCategory,
    EmergencyType,
    Priority,
)
from app.core.vault import create_citizen_ref
from app.db.session import get_db
from app.models.alert import Alert
from app.models.area import Area
from app.models.emergency import EmergencyReport
from app.services import complaints as csvc

router = APIRouter(prefix="/channels", tags=["channels"])

# Simple keyword classifier — the production system upgrades this to the AI
# classification layer (Section 10) behind the same interface.
EMERGENCY_KEYWORDS = {
    "dharura": EmergencyType.OTHER,
    "mafuriko": EmergencyType.FLOOD,
    "moto ": EmergencyType.FIRE,
    "moto.": EmergencyType.FIRE,
    "ajali": EmergencyType.ACCIDENT,
    "mlipuko": EmergencyType.FIRE,
    "wagonjwa wengi": EmergencyType.OUTBREAK,
    "cholera": EmergencyType.OUTBREAK,
}

CATEGORY_KEYWORDS = {
    "maji": ComplaintCategory.WATER,
    "madini": ComplaintCategory.WATER,
    "barabara": ComplaintCategory.ROADS,
    "njia": ComplaintCategory.ROADS,
    "afya": ComplaintCategory.HEALTH,
    "hospitali": ComplaintCategory.HEALTH,
    "shule": ComplaintCategory.EDUCATION,
    "elimu": ComplaintCategory.EDUCATION,
    "umeme": ComplaintCategory.ELECTRICITY,
    "usalama": ComplaintCategory.SECURITY,
    "ardhi": ComplaintCategory.LAND,
    "rushwa": ComplaintCategory.CORRUPTION,
    "kilimo": ComplaintCategory.AGRICULTURE,
    "mazingira": ComplaintCategory.ENVIRONMENT,
}


class InboundMessage(BaseModel):
    from_phone: str = Field(min_length=9, max_length=32)
    text: str = Field(min_length=3, max_length=3000)
    image_base64: str | None = None
    image_hash: str | None = Field(default=None, min_length=64, max_length=64)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    area_id: int = Field(description="ID ya kijiji/mtaa kilipo tatizo")
    citizen_name: str | None = Field(default=None, max_length=160)


def _check_webhook_secret(x_webhook_secret: str | None) -> None:
    if not x_webhook_secret or x_webhook_secret != settings.webhook_secret:
        raise HTTPException(401, "Webhook secret si sahihi.")


def _image_hash(msg: InboundMessage) -> str | None:
    if msg.image_hash:
        return msg.image_hash.lower()
    if msg.image_base64:
        try:
            raw = base64.b64decode(msg.image_base64, validate=True)
        except (binascii.Error, ValueError):
            return None
        return hashlib.sha256(raw).hexdigest()
    return None


def _classify(text: str) -> tuple[bool, EmergencyType | None, ComplaintCategory]:
    lower = text.lower()
    for keyword, etype in EMERGENCY_KEYWORDS.items():
        if keyword in lower:
            return True, etype, ComplaintCategory.OTHER
    for keyword, category in CATEGORY_KEYWORDS.items():
        if keyword in lower:
            return False, None, category
    return False, None, ComplaintCategory.OTHER


def _handle_inbound(msg: InboundMessage, db: Session, channel: Channel) -> dict:
    is_emergency, etype, category = _classify(msg.text)
    image_hash = _image_hash(msg)

    if is_emergency and etype is not None:
        emergency = EmergencyReport(
            emergency_type=etype,
            description=msg.text,
            area_id=msg.area_id,
            lat=msg.lat,
            lon=msg.lon,
            reported_by_name=f"{channel.value}:{msg.from_phone}",
        )
        db.add(emergency)
        db.flush()
        db.add(
            Alert(
                alert_type=AlertType.SLA_BREACH,
                severity=AlertSeverity.RED,
                title=f"DHARURA ({etype.value}) imeingia kwa {channel.value}",
                message=msg.text[:500],
                entity="emergency_report",
                entity_id=emergency.id,
                area_id=msg.area_id,
                detected_at=datetime.now(UTC),
            )
        )
        record_audit(db, actor=f"channel:{msg.from_phone}", action="EMERGENCY_REPORTED",
                     entity="emergency_report", entity_id=emergency.id,
                     payload={"type": etype.value, "channel": channel.value})
        db.commit()
        return {
            "kind": "EMERGENCY",
            "reply": (
                "Ripoti yako ya dharura imepokelewa NA imerudishwa mara moja kwa "
                "kituo cha dharura cha eneo lako. Kama kuna hatari ya papo hapo, "
                "pia piga namba za dharura rasmi (112/114)."
            ),
        }

    vault_ref = create_citizen_ref(db, msg.citizen_name, msg.from_phone)
    complaint = csvc.create_complaint(
        db,
        title=msg.text[:80],
        description=msg.text + (f"\n[Picha: {image_hash[:16]}…]" if image_hash else ""),
        category=category,
        area_id=msg.area_id,
        channel=channel,
        priority=Priority.NORMAL,
        vault_ref=vault_ref,
        actor=f"channel:{channel.value}:{msg.from_phone}",
    )
    return {
        "kind": "COMPLAINT",
        "reference": complaint.reference,
        "reply": (
            f"Asante. Lalamiko lako limepokelewa. Namba yake ya rufaa ni "
            f"{complaint.reference}. Tutakufahamisha kila hatua. "
            "Huduma hii ni bure kabisa — hatuombi pesa."
        ),
    }


@router.post("/whatsapp")
def whatsapp_webhook(
    msg: InboundMessage,
    db: Session = Depends(get_db),
    x_webhook_secret: str | None = Header(default=None),
) -> dict:
    """Meta WhatsApp Cloud API callback → complaint or emergency."""
    _check_webhook_secret(x_webhook_secret)
    return _handle_inbound(msg, db, Channel.WHATSAPP)


@router.post("/telegram")
def telegram_webhook(
    msg: InboundMessage,
    db: Session = Depends(get_db),
    x_webhook_secret: str | None = Header(default=None),
) -> dict:
    """Telegram Bot API callback → complaint or emergency."""
    _check_webhook_secret(x_webhook_secret)
    return _handle_inbound(msg, db, Channel.TELEGRAM)


@router.get("/areas/lookup")
def lookup_village(code: str, db: Session = Depends(get_db)) -> dict:
    """Helper for bots: resolve a village code to an area id."""
    from sqlalchemy import select

    area = db.scalars(select(Area).where(Area.code == code)).first()
    if area is None:
        raise HTTPException(404, "Kodi ya eneo haipo.")
    return {"area_id": area.id, "name": area.name, "level": area.level}

```

## `app/api/v1/complaints.py`

```python
"""Complaint endpoints — the four-state verified-closure lifecycle (Section 5)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.freshness import freshness
from app.core.hashchain import record_audit
from app.core.types import ComplaintStatus, Priority, UserRole, VerificationMethod
from app.core.vault import create_citizen_ref, unlock_citizen
from app.db.session import get_db
from app.models.complaint import Complaint, ComplaintAction, ComplaintVerification
from app.models.user import User
from app.schemas.complaint import (
    ActionOut,
    AssignIn,
    ComplaintCreate,
    ComplaintOut,
    ComplaintTrackOut,
    OutcomeIn,
    PauseIn,
    ReopenIn,
    VerificationOut,
    VerifyIn,
)
from app.services import complaints as svc
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/complaints", tags=["complaints"])

STAFF = (
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.POLICE,
    UserRole.AUDITOR,
    UserRole.ADMIN,
)


def _get_by_reference(db: Session, reference: str) -> Complaint:
    complaint = db.scalars(
        select(Complaint).where(Complaint.reference == reference)
    ).first()
    if complaint is None:
        raise HTTPException(404, f"Tiketi {reference} haipo.")
    return complaint


@router.post("", response_model=ComplaintOut, status_code=201)
def file_complaint(
    payload: ComplaintCreate,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> Complaint:
    """One complaint by any channel; the citizen receives a reference number.

    Complainant details go to the encrypted vault — the complaint itself holds
    only the reference.
    """
    vault_ref = None
    if not payload.is_anonymous and (payload.citizen_name or payload.citizen_phone):
        vault_ref = create_citizen_ref(db, payload.citizen_name, payload.citizen_phone)
    actor = f"{current.role}:{current.full_name}" if current else "public:intake"
    complaint = svc.create_complaint(
        db,
        title=payload.title,
        description=payload.description,
        category=payload.category,
        area_id=payload.area_id,
        channel=payload.channel,
        priority=payload.priority,
        vault_ref=vault_ref,
        is_anonymous=payload.is_anonymous,
        actor=actor,
    )
    return complaint


@router.get("", response_model=list[ComplaintOut])
def list_complaints(
    status_: ComplaintStatus | None = Query(default=None, alias="status"),
    priority: Priority | None = None,
    area_id: int | None = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Complaint]:
    """Staff see their area subtree; citizens use /track instead."""
    if current.role not in STAFF:
        raise HTTPException(403, "Watumiaji wa kawaida wanatumia /complaints/track.")
    q = select(Complaint)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Complaint.area_id.in_(scope))
    if area_id is not None:
        q = q.where(Complaint.area_id == area_id)
    if status_ is not None:
        q = q.where(Complaint.status == status_)
    if priority is not None:
        q = q.where(Complaint.priority == priority)
    return list(db.scalars(q.order_by(Complaint.id.desc()).offset(offset).limit(limit)))


@router.get("/track", response_model=ComplaintTrackOut)
def track_complaint(
    reference: str = Query(min_length=8, max_length=24),
    phone: str = Query(min_length=9, max_length=32, description="Namba ya simu ya mlalamikaji"),
    db: Session = Depends(get_db),
) -> ComplaintTrackOut:
    """Citizens see the clock: status + timeline of their own ticket.

    Non-response is never treated as satisfaction — verification is required
    before any closure.
    """
    complaint = _get_by_reference(db, reference)
    # Light verification of ownership: the phone must match the vault record.
    if complaint.vault_ref:
        record = unlock_citizen(db, complaint.vault_ref)
        if record and record.get("phone") and record["phone"] != phone:
            raise HTTPException(403, "Namba ya simu hailingani na tiketi hii.")
    actions = db.scalars(
        select(ComplaintAction)
        .where(ComplaintAction.complaint_id == complaint.id)
        .order_by(ComplaintAction.id.asc())
    ).all()
    status_messages = {
        ComplaintStatus.RECEIVED: "Tumepokea lalamiko lako. Namba ya rufaa ni "
        f"{complaint.reference}. Itapewa mmiliki hivi karibuni.",
        ComplaintStatus.IN_PROGRESS: "Lalamiko lako linaendelea kushughulikiwa.",
        ComplaintStatus.PENDING_VERIFICATION: "Matokeo yametumwa; tunasubiri uthibitisho "
        "kabla ya kufunga. Hakuna kufunga kimya.",
        ComplaintStatus.CLOSED_VERIFIED: "Lalamiko limefungwa baada ya uthibitisho.",
        ComplaintStatus.REOPENED: "Lalamiko limefunguliwa upya kwa sababu halisi.",
    }
    return ComplaintTrackOut(
        reference=complaint.reference,
        title=complaint.title,
        status=complaint.status,
        category=complaint.category,
        deadline_at=complaint.deadline_at,
        closed_at=complaint.closed_at,
        actions=[ActionOut.model_validate(a) for a in actions],
        message=status_messages.get(complaint.status, ""),
    )


@router.get("/{reference}", response_model=ComplaintOut)
def get_complaint(
    reference: str,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    if current.role not in STAFF:
        raise HTTPException(403, "Watumiaji wa kawaida wanatumia /complaints/track.")
    return _get_by_reference(db, reference)


@router.get("/{reference}/timeline")
def complaint_timeline(
    reference: str,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Full history: actions, verifications, pauses — nothing closed silently."""
    if current.role not in STAFF:
        raise HTTPException(403, "Piga rufaa kwa njia ya /complaints/track.")
    complaint = _get_by_reference(db, reference)
    actions = db.scalars(
        select(ComplaintAction)
        .where(ComplaintAction.complaint_id == complaint.id)
        .order_by(ComplaintAction.id.asc())
    ).all()
    verifications = db.scalars(
        select(ComplaintVerification)
        .where(ComplaintVerification.complaint_id == complaint.id)
        .order_by(ComplaintVerification.id.asc())
    ).all()
    return {
        "complaint": ComplaintOut.model_validate(complaint).model_dump(mode="json"),
        "freshness": freshness(complaint.updated_at),
        "actions": [ActionOut.model_validate(a).model_dump(mode="json") for a in actions],
        "verifications": [
            VerificationOut.model_validate(v).model_dump(mode="json") for v in verifications
        ],
        "pauses": [
            {"started_at": p.started_at, "ended_at": p.ended_at, "reason": p.reason}
            for p in complaint.pauses
        ],
    }


@router.post("/{reference}/assign", response_model=ComplaintOut)
def assign_complaint(
    reference: str,
    payload: AssignIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    """Single owner, single action, single deadline → IN_PROGRESS."""
    if current.role not in STAFF:
        raise HTTPException(403, "Ruhusa za watumishi zinahitajika.")
    complaint = _get_by_reference(db, reference)
    owner = db.get(User, payload.owner_user_id)
    if owner is None:
        raise HTTPException(422, "Mmiliki aliyechaguliwa hayupo.")
    try:
        return svc.assign(db, complaint, owner, current, payload.deadline_at)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/outcome", response_model=ComplaintOut)
def submit_outcome(
    reference: str,
    payload: OutcomeIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    """Outcome submitted → PENDING_VERIFICATION. Never closed directly."""
    if current.role not in STAFF:
        raise HTTPException(403, "Ruhusa za watumishi zinahitajika.")
    complaint = _get_by_reference(db, reference)
    if complaint.assigned_to_id != current.id and current.role not in (
        UserRole.NATIONAL_OFFICER, UserRole.ADMIN, UserRole.AUDITOR,
    ):
        raise HTTPException(403, "Mmiliki wa tiketi pekee anaweza kutuma matokeo.")
    try:
        return svc.submit_outcome(db, complaint, current, payload.outcome)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/verify", response_model=ComplaintOut)
def verify_complaint(
    reference: str,
    payload: VerifyIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> Complaint:
    """Verification closes (or rejects) — never a status change alone."""
    complaint = _get_by_reference(db, reference)
    if complaint.independent_review_due and payload.method not in (
        VerificationMethod.INDEPENDENT_REVIEWER, VerificationMethod.TIMEOUT_AUTO,
    ):
        raise HTTPException(
            409,
            "Muda wa uthibitisho umepita; independent reviewer tu anaweza kufunga.",
        )
    try:
        return svc.verify(
            db,
            complaint,
            method=payload.method,
            confirmed=payload.confirmed,
            verifier_name=payload.verifier_name,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/reopen", response_model=ComplaintOut)
def reopen_complaint(
    reference: str,
    payload: ReopenIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    """Reopening possible for cause; history is retained."""
    if current.role not in STAFF:
        raise HTTPException(403, "Ruhusa za watumishi zinahitajika.")
    complaint = _get_by_reference(db, reference)
    try:
        return svc.reopen(db, complaint, current, payload.reason)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/pause-clock", response_model=ComplaintOut)
def pause_clock(
    reference: str,
    payload: PauseIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    """Pausing requires written reason + supervisor different from the owner."""
    if current.role not in STAFF:
        raise HTTPException(403, "Ruhusa za watumishi zinahitajika.")
    complaint = _get_by_reference(db, reference)
    supervisor = db.get(User, payload.supervisor_user_id)
    if supervisor is None:
        raise HTTPException(422, "Supervisor hayupo.")
    try:
        return svc.pause_clock(db, complaint, supervisor, payload.reason)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/{reference}/resume-clock", response_model=ComplaintOut)
def resume_clock(
    reference: str,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Complaint:
    complaint = _get_by_reference(db, reference)
    try:
        return svc.resume_clock(db, complaint, current)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@router.post("/process-timeouts")
def process_timeouts(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Scheduler entry point: 14 days without verification → independent
    reviewer. Run by cron in production; an officer may trigger it manually."""
    if current.role not in STAFF:
        raise HTTPException(403, "Ruhusa za watumishi zinahitajika.")
    stuck = svc.process_verification_timeouts(db)
    return {
        "processed": len(stuck),
        "references": [c.reference for c in stuck],
        "message": "Zote zimepewa independent reviewer — hakuna kufunga kimya.",
    }


@router.get("/{reference}/vault")
def complaint_vault(
    reference: str,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Complainant identity unlocked only under special authority (Section 1)."""
    if current.role not in (UserRole.NATIONAL_OFFICER, UserRole.ADMIN):
        raise HTTPException(403, "Utambulisho wa mlalamikaji unafunguliwa na ngazi ya kitaifa tu.")
    complaint = _get_by_reference(db, reference)
    if not complaint.vault_ref:
        raise HTTPException(404, "Tiketi hii ni ya siri (bila jina).")
    record = unlock_citizen(db, complaint.vault_ref)
    if record is None:
        raise HTTPException(404, "Kumbukumbu ya vault haipo.")
    record_audit(
        db,
        actor=f"{current.role}:{current.full_name}",
        action="VAULT_UNLOCKED",
        entity="complaint",
        entity_id=complaint.id,
        payload={"reference": complaint.reference},
    )
    db.commit()
    return record

```

## `app/api/v1/contracts.py`

```python
"""Local small contract & tender notices (Section 6C.7)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.types import TransparencyLevel, UserRole
from app.db.session import get_db
from app.models.contract import LocalContract
from app.models.user import User
from app.schemas.contract import ContractCreate, ContractOut
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/contracts", tags=["contracts"])

MANAGEMENT = (UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
              UserRole.NATIONAL_OFFICER, UserRole.ADMIN)


@router.post("", response_model=ContractOut, status_code=201)
def create_contract(
    payload: ContractCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LocalContract:
    """Short notice after award: contractor, amount, scope, duration —
    visible to residents under the Graduated Transparency Ladder."""
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ngazi ya halmashati inahitajika.")
    contract = LocalContract(**payload.model_dump())
    db.add(contract)
    db.commit()
    db.refresh(contract)
    return contract


@router.get("", response_model=list[ContractOut])
def list_contracts(
    area_id: int | None = None,
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[LocalContract]:
    q = select(LocalContract)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(LocalContract.area_id.in_(scope))
    if area_id is not None:
        q = q.where(LocalContract.area_id == area_id)
    return list(db.scalars(q.order_by(LocalContract.id.desc()).limit(limit)))


@router.get("/{contract_id}", response_model=ContractOut)
def get_contract(
    contract_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LocalContract:
    contract = db.get(LocalContract, contract_id)
    if contract is None:
        raise HTTPException(404, "Kandarasi haipo.")
    if contract.transparency_level == TransparencyLevel.L1_INTERNAL and current.role not in (
        UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER, UserRole.NATIONAL_OFFICER,
        UserRole.AUDITOR, UserRole.ADMIN,
    ):
        raise HTTPException(
            403,
            "Notisi hii bado iko L1 (ya ndani) kwa ngazi ya Transparency Ladder.",
        )
    return contract


@router.post("/{contract_id}/complete", response_model=ContractOut)
def complete_contract(
    contract_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LocalContract:
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ngazi ya halmashati inahitajika.")
    contract = db.get(LocalContract, contract_id)
    if contract is None:
        raise HTTPException(404, "Kandarasi haipo.")
    contract.is_completed = True
    db.commit()
    db.refresh(contract)
    return contract

```

## `app/api/v1/emergencies.py`

```python
"""Rapid emergency & disaster channel (Section 6C.5) — highest SLA urgency."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.hashchain import record_audit
from app.core.types import AlertSeverity, AlertType, EmergencyStatus, UserRole
from app.db.session import get_db
from app.models.alert import Alert
from app.models.emergency import EmergencyReport
from app.models.user import User
from app.schemas.emergency import EmergencyCreate, EmergencyOut
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/emergencies", tags=["emergencies"])

RESPONSE_ROLES = (
    UserRole.VEO,
    UserRole.WEO,
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.ADMIN,
    UserRole.POLICE,
)


@router.post("", response_model=EmergencyOut, status_code=201)
def report_emergency(
    payload: EmergencyCreate,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> EmergencyReport:
    """Floods, fires, major accidents, outbreaks — photo + location, routed
    immediately to the ward/district emergency focal point. Distinct from
    ordinary complaints; does not replace existing emergency numbers."""
    emergency = EmergencyReport(
        **payload.model_dump(),
        reported_by_name=payload.reported_by_name
        or (current.full_name if current else "Mwananchi"),
    )
    db.add(emergency)
    db.flush()
    db.add(
        Alert(
            alert_type=AlertType.SLA_BREACH,
            severity=AlertSeverity.RED,
            title=f"DHARURA: {payload.emergency_type.value}",
            message=(
                f"Ripoti ya dharura ({payload.emergency_type.value}) eneo #{payload.area_id}: "
                f"{payload.description[:200]}. Imerudishwa mara moja kwa kituo cha dharura "
                "cha ward/district. SLA ya juu kabisa."
            ),
            entity="emergency_report",
            entity_id=emergency.id,
            area_id=payload.area_id,
            detected_at=datetime.now(UTC),
        )
    )
    record_audit(
        db,
        actor=f"citizen:{emergency.reported_by_name}",
        action="EMERGENCY_REPORTED",
        entity="emergency_report",
        entity_id=emergency.id,
        payload={"type": payload.emergency_type.value, "area_id": payload.area_id},
    )
    db.commit()
    db.refresh(emergency)
    return emergency


@router.get("", response_model=list[EmergencyOut])
def list_emergencies(
    status: EmergencyStatus | None = None,
    limit: int = Query(default=50, le=200),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[EmergencyReport]:
    q = select(EmergencyReport)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(EmergencyReport.area_id.in_(scope))
    if status is not None:
        q = q.where(EmergencyReport.status == status)
    return list(db.scalars(q.order_by(EmergencyReport.id.desc()).limit(limit)))


@router.post("/{emergency_id}/respond", response_model=EmergencyOut)
def respond(
    emergency_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> EmergencyReport:
    if current.role not in RESPONSE_ROLES:
        raise HTTPException(403, "Kituo cha dharura kinahitajika.")
    emergency = db.get(EmergencyReport, emergency_id)
    if emergency is None:
        raise HTTPException(404, "Ripoti haipo.")
    emergency.status = EmergencyStatus.RESPONDING
    emergency.responded_at = datetime.now(UTC)
    db.commit()
    db.refresh(emergency)
    return emergency


@router.post("/{emergency_id}/resolve", response_model=EmergencyOut)
def resolve(
    emergency_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> EmergencyReport:
    if current.role not in RESPONSE_ROLES:
        raise HTTPException(403, "Kituo cha dharura kinahitajika.")
    emergency = db.get(EmergencyReport, emergency_id)
    if emergency is None:
        raise HTTPException(404, "Ripoti haipo.")
    emergency.status = EmergencyStatus.RESOLVED
    emergency.resolved_at = datetime.now(UTC)
    db.commit()
    db.refresh(emergency)
    return emergency

```

## `app/api/v1/evidence.py`

```python
"""Evidence endpoints: GPS + photo + timestamp + SHA-256 (Sections 7.3, 8)."""

from __future__ import annotations

import base64
import binascii
import hashlib
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.types import AlertSeverity, AlertType
from app.db.session import get_db
from app.models.alert import Alert
from app.models.evidence import Evidence
from app.models.user import User
from app.schemas.evidence import EvidenceIn, EvidenceOut
from app.services import projects as psvc

router = APIRouter(prefix="/evidence", tags=["evidence"])


def _hash_of(payload: EvidenceIn) -> str:
    if payload.file_hash:
        return payload.file_hash.lower()
    if payload.data_base64:
        try:
            raw = base64.b64decode(payload.data_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "data_base64 si sahihi.") from None
        return hashlib.sha256(raw).hexdigest()
    raise HTTPException(422, "Tuma file_hash au data_base64.")


def _anti_reuse_check(db: Session, payload: EvidenceIn, file_hash: str) -> None:
    """Document anti-reuse (Section 8): type + number + file hash.

    A previously used document is rejected and a red alert is raised.
    """
    reused = None
    if payload.doc_number and payload.doc_type:
        reused = db.scalars(
            select(Evidence).where(
                Evidence.doc_number == payload.doc_number,
                Evidence.doc_type == payload.doc_type,
            )
        ).first()
    else:
        reused = db.scalars(
            select(Evidence).where(Evidence.file_hash == file_hash)
        ).first()
    if reused is not None:
        db.add(
            Alert(
                alert_type=AlertType.DOC_REUSE,
                severity=AlertSeverity.RED,
                title="Jaribio la kutumia hati iliyotumika",
                message=(
                    f"Hati (hash {file_hash[:16]}…, doc {payload.doc_number}) "
                    f"ilitumika tayari kwenye uthibitisho #{reused.id}. "
                    "Hu ni mwaliko wa ukaguzi — sio shtaka."
                ),
                entity="evidence",
                entity_id=reused.id,
                detected_at=datetime.now(UTC),
            )
        )
        db.commit()
        raise HTTPException(
            409,
            "Hati hii imetumika tayari. Alert nyekundu imetolewa kwa ukaguzi.",
        )


@router.post("", response_model=EvidenceOut, status_code=201)
def submit_evidence(
    payload: EvidenceIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Evidence:
    """Attach geo-tagged evidence with an integrity hash and expiry window."""
    file_hash = _hash_of(payload)
    _anti_reuse_check(db, payload, file_hash)
    captured_at = payload.captured_at or datetime.now(UTC)
    evidence = Evidence(
        kind=payload.kind,
        file_hash=file_hash,
        doc_type=payload.doc_type,
        doc_number=payload.doc_number,
        lat=payload.lat,
        lon=payload.lon,
        captured_at=captured_at,
        usable_until=None,
        context=payload.context,
        submitted_by_name=payload.submitted_by_name
        or (current.full_name if current else "Mwananchi"),
        project_id=payload.project_id,
        complaint_id=payload.complaint_id,
    )
    psvc.set_new_evidence_window(evidence)
    db.add(evidence)
    db.commit()
    db.refresh(evidence)
    return evidence


@router.get("", response_model=list[EvidenceOut])
def list_evidence(
    project_id: int | None = None,
    complaint_id: int | None = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Evidence]:
    q = select(Evidence)
    if project_id is not None:
        q = q.where(Evidence.project_id == project_id)
    if complaint_id is not None:
        q = q.where(Evidence.complaint_id == complaint_id)
    return list(db.scalars(q.order_by(Evidence.id.desc()).offset(offset).limit(limit)))


@router.get("/{evidence_id}", response_model=EvidenceOut)
def get_evidence(
    evidence_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)
) -> Evidence:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise HTTPException(404, "Uthibitisho haupo.")
    return evidence

```

## `app/api/v1/facilities.py`

```python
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

```

## `app/api/v1/guest_registers.py`

```python
"""Guest-house security registers — kitabu cha wageni (Section 6B)."""

from __future__ import annotations

import base64
import binascii
import hashlib
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.hashchain import record_audit
from app.core.types import UserRole
from app.db.session import get_db
from app.models.guest_register import Establishment, GuestRegisterSubmission
from app.models.user import User
from app.schemas.guest_register import (
    EstablishmentCreate,
    EstablishmentOut,
    GuestSubmissionIn,
    GuestSubmissionOut,
    GuestSubmissionResult,
)
from app.services.areas import subtree_ids, visible_area_ids

router = APIRouter(prefix="/guest-registers", tags=["guest-registers"])


@router.post("/establishments", response_model=EstablishmentOut, status_code=201)
def register_establishment(
    payload: EstablishmentCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Establishment:
    """Register the sending phone number against the licensed establishment
    to reduce anonymous spam."""
    if current.role not in (UserRole.POLICE, UserRole.WEO, UserRole.COUNCIL_OFFICER,
                            UserRole.NATIONAL_OFFICER, UserRole.ADMIN):
        raise HTTPException(403, "Polisi wa kituo (ward) au ngazi ya juu inahitajika.")
    establishment = Establishment(**payload.model_dump())
    db.add(establishment)
    db.commit()
    db.refresh(establishment)
    return establishment


@router.get("/establishments", response_model=list[EstablishmentOut])
def list_establishments(
    ward_id: int | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Establishment]:
    q = select(Establishment)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Establishment.ward_id.in_(scope))
    if ward_id is not None:
        q = q.where(Establishment.ward_id == ward_id)
    return list(db.scalars(q.order_by(Establishment.id)))


@router.post("/submissions", response_model=GuestSubmissionResult, status_code=201)
def submit_register(
    payload: GuestSubmissionIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> GuestSubmissionResult:
    """Photo of the day's page → hashed, timestamped, routed to the ward police.

    The paper register remains valid; this creates a durable digital copy and
    audit trail. A confirmation is returned to the operator.
    """
    establishment = db.scalars(
        select(Establishment).where(Establishment.phone == payload.establishment_phone)
    ).first()
    if establishment is None:
        raise HTTPException(
            422,
            "Namba hii ya simu haijasajiliwa kwa kituo chochote. Wasiliana na polisi wa kituo.",
        )

    if payload.image_hash:
        image_hash = payload.image_hash.lower()
    elif payload.image_base64:
        try:
            raw = base64.b64decode(payload.image_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "image_base64 si sahihi.") from None
        image_hash = hashlib.sha256(raw).hexdigest()
    else:
        raise HTTPException(422, "Tuma image_hash au image_base64.")

    submission = GuestRegisterSubmission(
        establishment_id=establishment.id,
        register_date=payload.register_date or datetime.now(UTC).date(),
        image_hash=image_hash,
        lat=payload.lat,
        lon=payload.lon,
        routed_ward_id=establishment.ward_id,
    )
    db.add(submission)
    db.flush()
    record_audit(
        db,
        actor=f"establishment:{establishment.name}",
        action="GUEST_REGISTER_SUBMITTED",
        entity="guest_register_submission",
        entity_id=submission.id,
        payload={"ward_id": establishment.ward_id, "hash": image_hash[:16] + "…"},
    )
    db.commit()
    db.refresh(submission)
    return GuestSubmissionResult(
        submission=submission,
        message=(
            f"Asante {establishment.name}. Picha ya kitabu cha wageni imepokelewa "
            f"na imeshughulikiwa kwa usalama. Endelea kujaza kitabu kama kawaida."
        ),
    )


@router.get("/submissions")
def list_submissions(
    ward_id: int | None = None,
    register_date: str | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Ward police archive view: submissions + establishments still missing
    today (soft alert threshold, Section 6B)."""
    if current.role not in (UserRole.POLICE, UserRole.WEO, UserRole.COUNCIL_OFFICER,
                            UserRole.REGION_OFFICER, UserRole.NATIONAL_OFFICER, UserRole.ADMIN,
                            UserRole.AUDITOR):
        raise HTTPException(403, "Polisi wa kituo au ngazi ya juu inahitajika.")
    q = select(GuestRegisterSubmission)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(GuestRegisterSubmission.routed_ward_id.in_(scope))
    if ward_id is not None:
        q = q.where(GuestRegisterSubmission.routed_ward_id == ward_id)
    if register_date:
        q = q.where(GuestRegisterSubmission.register_date == register_date)
    submissions = list(db.scalars(q.order_by(GuestRegisterSubmission.id.desc())))
    today = datetime.now(UTC).date().isoformat()
    est_q = select(Establishment)
    if scope is not None:
        est_q = est_q.where(Establishment.ward_id.in_(scope))
    establishments = list(db.scalars(est_q))
    submitted_ids = {s.establishment_id for s in submissions} if register_date == today else set(
        db.scalars(
            select(GuestRegisterSubmission.establishment_id).where(
                GuestRegisterSubmission.register_date == today
            )
        ).all()
    )
    return {
        "submissions": [
            GuestSubmissionOut.model_validate(s).model_dump(mode="json") for s in submissions[:100]
        ],
        "missing_today": [
            {"id": e.id, "name": e.name, "phone": e.phone}
            for e in establishments
            if e.id not in submitted_ids
        ],
        "note": "Missing daily submissions generate a soft alert to the ward level.",
    }


@router.get("/ward/{ward_id}/subtree")
def ward_subtree(ward_id: int, db: Session = Depends(get_db)) -> dict:
    return {"ward_id": ward_id, "subtree": sorted(subtree_ids(db, ward_id))}

```

## `app/api/v1/land_disputes.py`

```python
"""Early land & boundary dispute logging (Section 6C.6)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.hashchain import record_audit
from app.core.types import LandDisputeStatus, UserRole
from app.db.session import get_db
from app.models.land_dispute import LandDispute
from app.models.user import User
from app.schemas.land_dispute import LandDisputeCreate, LandDisputeOut
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/land-disputes", tags=["land-disputes"])

STAFF = (UserRole.WEO, UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
         UserRole.NATIONAL_OFFICER, UserRole.ADMIN)


@router.post("", response_model=LandDisputeOut, status_code=201)
def log_dispute(
    payload: LandDisputeCreate,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> LandDispute:
    """Creates an official timestamped entry — the matter cannot later be
    denied or forgotten. It does not decide ownership."""
    dispute = LandDispute(
        **payload.model_dump(),
        filed_by_name=payload.filed_by_name
        or (current.full_name if current else "Mwananchi"),
    )
    db.add(dispute)
    db.flush()
    record_audit(
        db,
        actor=f"citizen:{dispute.filed_by_name}",
        action="LAND_DISPUTE_LOGGED",
        entity="land_dispute",
        entity_id=dispute.id,
        payload={"area_id": dispute.area_id},
    )
    db.commit()
    db.refresh(dispute)
    return dispute


@router.get("", response_model=list[LandDisputeOut])
def list_disputes(
    status: LandDisputeStatus | None = None,
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[LandDispute]:
    q = select(LandDispute)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(LandDispute.area_id.in_(scope))
    if status is not None:
        q = q.where(LandDispute.status == status)
    return list(db.scalars(q.order_by(LandDispute.id.desc()).limit(limit)))


@router.post("/{dispute_id}/refer", response_model=LandDisputeOut)
def refer_dispute(
    dispute_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LandDispute:
    """Refer to the relevant land office / ward tribunal support structure."""
    if current.role not in STAFF:
        raise HTTPException(403, "Ngazi ya ward au juu zaidi inahitajika.")
    dispute = db.get(LandDispute, dispute_id)
    if dispute is None:
        raise HTTPException(404, "Kumbukumbu haipo.")
    dispute.status = LandDisputeStatus.REFERRED
    dispute.referred_at = datetime.now(UTC)
    db.commit()
    db.refresh(dispute)
    return dispute


@router.post("/{dispute_id}/resolve", response_model=LandDisputeOut)
def resolve_dispute(
    dispute_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LandDispute:
    if current.role not in STAFF:
        raise HTTPException(403, "Ngazi ya ward au juu zaidi inahitajika.")
    dispute = db.get(LandDispute, dispute_id)
    if dispute is None:
        raise HTTPException(404, "Kumbukumbu haipo.")
    dispute.status = LandDisputeStatus.RESOLVED
    dispute.resolved_at = datetime.now(UTC)
    db.commit()
    db.refresh(dispute)
    return dispute

```

## `app/api/v1/projects.py`

```python
"""Project transparency endpoints (Section 7)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.freshness import freshness
from app.core.types import ProjectStatus, UserRole
from app.db.session import get_db
from app.models.evidence import Evidence
from app.models.project import (
    Project,
    ProjectFeedback,
    ProjectMilestone,
    ProofOfLifeCheck,
)
from app.models.user import User
from app.schemas.project import (
    FeedbackIn,
    FeedbackOut,
    MilestoneCreate,
    MilestoneOut,
    ProjectCreate,
    ProjectDetailOut,
    ProjectOut,
    ProjectUpdate,
    ProofOfLifeIn,
)
from app.services import projects as psvc
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/projects", tags=["projects"])

MANAGEMENT = (
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.ADMIN,
)


def _get_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Mradi haupo.")
    return project


def _detail(db: Session, project: Project) -> ProjectDetailOut:
    milestones = db.scalars(
        select(ProjectMilestone).where(ProjectMilestone.project_id == project.id)
    ).all()
    feedbacks = db.scalars(
        select(ProjectFeedback).where(ProjectFeedback.project_id == project.id)
    ).all()
    pol = db.scalars(
        select(ProofOfLifeCheck).where(ProofOfLifeCheck.project_id == project.id)
    ).all()
    ratings = [f.rating for f in feedbacks]
    pol_ok = [c.still_working for c in pol]
    base = ProjectOut.model_validate(project)
    return ProjectDetailOut(
        **base.model_dump(),
        spend_pct=psvc.spend_pct(project),
        money_work_gap=psvc.money_work_gap(project),
        milestone_count=len(milestones),
        milestones_done=len([m for m in milestones if m.completed_at is not None]),
        avg_rating=round(sum(ratings) / len(ratings), 2) if ratings else None,
        proof_of_life_ok_pct=(
            round(100 * sum(pol_ok) / len(pol_ok), 1) if pol_ok else None
        ),
    )


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Project:
    """Every tracked project carries the mandatory minimum field set (7.1)."""
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ngazi ya halmashati (council) au juu zaidi inahitajika.")
    project = Project(
        **payload.model_dump(),
        responsible_officer_id=current.id,
    )
    db.add(project)
    db.flush()
    db.commit()
    db.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(
    area_id: int | None = None,
    status: ProjectStatus | None = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Project]:
    q = select(Project)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Project.area_id.in_(scope))
    if area_id is not None:
        q = q.where(Project.area_id == area_id)
    if status is not None:
        q = q.where(Project.status == status)
    return list(db.scalars(q.order_by(Project.id.desc()).offset(offset).limit(limit)))


@router.get("/{project_id}", response_model=ProjectDetailOut)
def get_project(
    project_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)
) -> ProjectDetailOut:
    return _detail(db, _get_project(db, project_id))


@router.patch("/{project_id}", response_model=ProjectDetailOut)
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> ProjectDetailOut:
    """Money/progress update. Physical progress requires geo-tagged photo/video
    evidence; a large money-vs-work gap raises a red-flag review (7.2)."""
    if current.role not in MANAGEMENT and current.role != UserRole.AUDITOR:
        raise HTTPException(403, "Ruhusa hazitoshi.")
    project = _get_project(db, project_id)

    if payload.physical_progress is not None:
        if payload.evidence_id is None:
            raise HTTPException(
                422,
                "Maendeleo ya kimwili yanahitaji uthibitisho (picha/video na GPS).",
            )
        evidence = db.get(Evidence, payload.evidence_id)
        if evidence is None or evidence.project_id != project.id:
            raise HTTPException(422, "Uthibitisho haupo au hauhusiani na mradi huu.")
        try:
            psvc.require_progress_evidence(project, evidence)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        project.physical_progress = payload.physical_progress
        project.last_verification_at = datetime.now(UTC)

    if payload.expenditure is not None:
        project.expenditure = payload.expenditure
    if payload.status is not None:
        project.status = payload.status
    if payload.contractor is not None:
        project.contractor = payload.contractor
    if payload.planned_completion is not None:
        project.planned_completion = payload.planned_completion

    db.flush()
    psvc.check_money_work(db, project)  # red-flag review when gap ≥ threshold
    db.refresh(project)
    return _detail(db, project)


@router.post("/{project_id}/milestones", response_model=MilestoneOut, status_code=201)
def add_milestone(
    project_id: int,
    payload: MilestoneCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> ProjectMilestone:
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ruhusa hazitoshi.")
    project = _get_project(db, project_id)
    milestone = ProjectMilestone(project_id=project.id, **payload.model_dump())
    db.add(milestone)
    db.commit()
    db.refresh(milestone)
    return milestone


@router.post("/{project_id}/milestones/{milestone_id}/complete", response_model=MilestoneOut)
def complete_milestone(
    project_id: int,
    milestone_id: int,
    progress: float = Query(ge=0, le=100),
    evidence_id: int | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> ProjectMilestone:
    """Milestones achieved with evidence (Section 11, cluster 1)."""
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ruhusa hazitoshi.")
    _get_project(db, project_id)
    milestone = db.get(ProjectMilestone, milestone_id)
    if milestone is None or milestone.project_id != project_id:
        raise HTTPException(404, "Awamu (milestone) haipo.")
    milestone.completed_at = datetime.now(UTC)
    milestone.progress_at_completion = progress
    milestone.evidence_id = evidence_id
    db.commit()
    db.refresh(milestone)
    return milestone


@router.get("/{project_id}/feedbacks", response_model=list[FeedbackOut])
def list_feedbacks(
    project_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[ProjectFeedback]:
    _get_project(db, project_id)
    return list(
        db.scalars(
            select(ProjectFeedback)
            .where(ProjectFeedback.project_id == project_id)
            .order_by(ProjectFeedback.id.desc())
        )
    )


@router.post("/{project_id}/feedbacks", response_model=FeedbackOut, status_code=201)
def submit_feedback(
    project_id: int,
    payload: FeedbackIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> ProjectFeedback:
    """Structured citizen feedback linked to the project (7.4)."""
    project = _get_project(db, project_id)
    feedback = ProjectFeedback(
        project_id=project.id,
        rating=payload.rating,
        comment=payload.comment,
        submitted_by_name=payload.submitted_by_name
        or (current.full_name if current else "Mwananchi"),
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return feedback


@router.post("/{project_id}/proof-of-life", status_code=201)
def proof_of_life(
    project_id: int,
    payload: ProofOfLifeIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Random short citizen check 6–12 months after handover (7.3):
    "Is this facility still working?" """
    project = _get_project(db, project_id)
    if project.status not in (ProjectStatus.COMPLETED, ProjectStatus.HANDOVER):
        raise HTTPException(
            409, "Proof-of-Life inafanyika baada ya mradi kukamilika/kutambuliwa rasmi."
        )
    check = ProofOfLifeCheck(
        project_id=project.id,
        checked_at=datetime.now(UTC),
        still_working=payload.still_working,
        respondents=payload.respondents,
        note=payload.note,
    )
    db.add(check)
    db.commit()
    ok = db.scalar(
        select(func.count(ProofOfLifeCheck.id)).where(
            ProofOfLifeCheck.project_id == project.id, ProofOfLifeCheck.still_working.is_(True)
        )
    )
    total = db.scalar(
        select(func.count(ProofOfLifeCheck.id)).where(
            ProofOfLifeCheck.project_id == project.id
        )
    )
    return {
        "project_id": project.id,
        "still_working_pct": round(100.0 * ok / total, 1) if total else None,
        "freshness": freshness(project.updated_at),
    }

```

## `app/api/v1/reports.py`

```python
"""Performance indicators (Section 11): four clusters, provisional weights.

For measurement and learning — not automatic judgement. Stale (GREY) data is
never used in comparisons or KPIs (principle 8).
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.freshness import freshness, freshness_note
from app.core.types import (
    AREA_LEVEL_NUMBER,
    AreaLevel,
    ComplaintStatus,
    ProjectStatus,
)
from app.db.session import get_db
from app.models.area import Area
from app.models.complaint import Complaint
from app.models.project import Project, ProjectFeedback, ProjectMilestone, ProofOfLifeCheck
from app.models.user import User
from app.services.areas import subtree_ids

router = APIRouter(prefix="/reports", tags=["reports"])

WEIGHTS = {
    "project_and_resolution_delivery": 30,
    "data_quality_and_financial_alignment": 25,
    "fairness_and_citizen_satisfaction": 25,
    "accountability_and_bottleneck_control": 20,
}


def _pct(numerator: int, denominator: int) -> float | None:
    return round(100.0 * numerator / denominator, 1) if denominator else None


@router.get("/kpi")
def kpi_report(
    area_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """KPI clusters for one area (and its subtree), GREY data excluded."""
    scope = subtree_ids(db, area_id)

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
    scope = subtree_ids(db, area_id)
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

```

## `app/api/v1/subsidies.py`

```python
"""Subsidy, input & relief distribution tracking (Section 6C.3)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.types import UserRole
from app.db.session import get_db
from app.models.subsidy import SubsidyConfirmation, SubsidyDistribution
from app.models.user import User
from app.schemas.subsidy import ConfirmationIn, DistributionCreate, DistributionOut
from app.services.alerts import detect_subsidy_gaps
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/subsidies", tags=["subsidies"])

OFFICERS = (UserRole.VEO, UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
            UserRole.NATIONAL_OFFICER, UserRole.ADMIN)


@router.post("/distributions", response_model=DistributionOut, status_code=201)
def create_distribution(
    payload: DistributionCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> SubsidyDistribution:
    """Officer records the distribution with photo of the list + recipients."""
    if current.role not in OFFICERS:
        raise HTTPException(403, "Afisa mhusika anahitajika.")
    data = payload.model_dump(exclude={"officer_id"})
    distribution = SubsidyDistribution(
        **data,
        officer_id=payload.officer_id or current.id,
        distributed_at=datetime.now(UTC),
    )
    db.add(distribution)
    db.commit()
    db.refresh(distribution)
    return distribution


@router.get("/distributions", response_model=list[DistributionOut])
def list_distributions(
    area_id: int | None = None,
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[SubsidyDistribution]:
    q = select(SubsidyDistribution)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(SubsidyDistribution.area_id.in_(scope))
    if area_id is not None:
        q = q.where(SubsidyDistribution.area_id == area_id)
    return list(db.scalars(q.order_by(SubsidyDistribution.id.desc()).limit(limit)))


@router.get("/distributions/{distribution_id}")
def distribution_detail(
    distribution_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Distribution vs confirmed receipts; large gaps → automatic review."""
    distribution = db.get(SubsidyDistribution, distribution_id)
    if distribution is None:
        raise HTTPException(404, "Usambazaji haupo.")
    confirmations = list(
        db.scalars(
            select(SubsidyConfirmation).where(
                SubsidyConfirmation.distribution_id == distribution.id
            )
        )
    )
    confirmed = [c for c in confirmations if c.confirmed]
    confirmed_pct = (
        round(100.0 * len(confirmed) / distribution.recipients_reported, 1)
        if distribution.recipients_reported
        else None
    )
    return {
        "distribution": DistributionOut.model_validate(distribution).model_dump(mode="json"),
        "confirmed_count": len(confirmed),
        "confirmed_pct": confirmed_pct,
        "gap_pct": round(100.0 - confirmed_pct, 1) if confirmed_pct is not None else None,
        "confirmations": [
            {"confirmed": c.confirmed, "channel": c.channel, "confirmed_at": c.confirmed_at}
            for c in confirmations
        ],
    }


@router.post("/distributions/{distribution_id}/confirmations", status_code=201)
def confirm_receipt(
    distribution_id: int,
    payload: ConfirmationIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> dict:
    """Beneficiary confirms (or denies) receipt via a simple reply."""
    distribution = db.get(SubsidyDistribution, distribution_id)
    if distribution is None:
        raise HTTPException(404, "Usambazaji haupo.")
    db.add(
        SubsidyConfirmation(
            distribution_id=distribution.id,
            confirmed=payload.confirmed,
            channel=payload.channel,
            confirmed_at=datetime.now(UTC),
        )
    )
    db.commit()
    # Large gaps between "distributed" and "confirmed received" generate an
    # automatic review alert — run the detector immediately.
    created = detect_subsidy_gaps(db)
    new_for_this = [a for a in created if a.entity_id == distribution.id]
    if new_for_this:
        db.commit()
    return {
        "confirmed": payload.confirmed,
        "message": "Asante kwa kuthibitisha." if payload.confirmed
        else "Taarifa yako imepokewa; itafanyiwa ukaguzi.",
        "review_alert_raised": bool(new_for_this),
    }

```

## `app/api/v1/suggestions.py`

```python
"""Positive suggestions & local innovations channel (Section 6C.8)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.hashchain import record_audit
from app.core.types import SuggestionStatus, UserRole
from app.db.session import get_db
from app.models.suggestion import Suggestion
from app.models.user import User
from app.schemas.suggestion import AdoptIn, SuggestionCreate, SuggestionOut
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/suggestions", tags=["suggestions"])

REVIEWERS = (UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER, UserRole.NATIONAL_OFFICER,
             UserRole.ADMIN)


@router.post("", response_model=SuggestionOut, status_code=201)
def submit_suggestion(
    payload: SuggestionCreate,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> Suggestion:
    """Not every submission is a complaint — constructive ideas are welcome."""
    suggestion = Suggestion(
        title=payload.title,
        body=payload.body,
        area_id=payload.area_id,
        submitted_by_name=payload.submitted_by_name
        or (current.full_name if current else "Mwananchi"),
        submitted_by_id=current.id if current else None,
    )
    db.add(suggestion)
    db.commit()
    db.refresh(suggestion)
    return suggestion


@router.get("", response_model=list[SuggestionOut])
def list_suggestions(
    status: SuggestionStatus | None = None,
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Suggestion]:
    q = select(Suggestion)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Suggestion.area_id.in_(scope))
    if status is not None:
        q = q.where(Suggestion.status == status)
    return list(db.scalars(q.order_by(Suggestion.id.desc()).limit(limit)))


@router.post("/{suggestion_id}/review", response_model=SuggestionOut)
def review_suggestion(
    suggestion_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Suggestion:
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Ngazi ya halmashati au juu zaidi inahitajika.")
    suggestion = db.get(Suggestion, suggestion_id)
    if suggestion is None:
        raise HTTPException(404, "Pendekezo halipo.")
    if suggestion.status != SuggestionStatus.SUBMITTED:
        raise HTTPException(409, "Pendekezo hili limeshaanza kupitiwa.")
    suggestion.status = SuggestionStatus.UNDER_REVIEW
    db.commit()
    db.refresh(suggestion)
    return suggestion


@router.post("/{suggestion_id}/adopt", response_model=SuggestionOut)
def adopt_suggestion(
    suggestion_id: int,
    payload: AdoptIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Suggestion:
    """Adopted and verified ideas earn Integrity Points (Section 0: incentives)."""
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Ngazi ya halmashati au juu zaidi inahitajika.")
    suggestion = db.get(Suggestion, suggestion_id)
    if suggestion is None:
        raise HTTPException(404, "Pendekezo halipo.")
    if suggestion.status not in (SuggestionStatus.SUBMITTED, SuggestionStatus.UNDER_REVIEW):
        raise HTTPException(409, "Pendekezo haliwezi kupitishwa tena.")
    suggestion.status = SuggestionStatus.ADOPTED
    suggestion.adopted_at = datetime.now(UTC)
    suggestion.integrity_points_awarded = payload.points
    if suggestion.submitted_by_id:
        author = db.get(User, suggestion.submitted_by_id)
        if author:
            author.integrity_points += payload.points
    record_audit(
        db,
        actor=f"{current.role}:{current.full_name}",
        action="SUGGESTION_ADOPTED",
        entity="suggestion",
        entity_id=suggestion.id,
        payload={"points": payload.points},
    )
    db.commit()
    db.refresh(suggestion)
    return suggestion


@router.post("/{suggestion_id}/reject", response_model=SuggestionOut)
def reject_suggestion(
    suggestion_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Suggestion:
    if current.role not in REVIEWERS:
        raise HTTPException(403, "Ngazi ya halmashati au juu zaidi inahitajika.")
    suggestion = db.get(Suggestion, suggestion_id)
    if suggestion is None:
        raise HTTPException(404, "Pendekezo halipo.")
    suggestion.status = SuggestionStatus.REJECTED
    db.commit()
    db.refresh(suggestion)
    return suggestion

```

## `app/main.py`

```python
"""Application entry point — modular monolith, API-first (Section 10).

Run locally:
    uvicorn app.main:app --reload
Interactive docs (Swahili-first API):
    http://localhost:8000/docs
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1 import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import engine

DESCRIPTION = """
**Presidential Accountability System (PAS) v2.2** — United Republic of Tanzania.

*One system. Five levels. Verified accountability.*

* Mfumo mmoja. Ngazi tano. Uwajibikaji uthibitishwa.

This is the reference implementation of the enhanced proposal: complaint
lifecycle with verified closure, project transparency loop (money vs work),
guest-house security registers, daily service status, small infrastructure,
subsidy tracking, emergency channel, land-dispute early logging, local
contract notices, positive suggestions with Integrity Points, a hash-chained
audit log and a predictive alert radar — where **AI alerts; humans decide**.

Every figure has a source and a refresh date. Every duty has an owner.
Every action has a deadline. Every outcome is verified.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Dev convenience: create tables on startup. Production uses migrations.
    if settings.auto_init_db:
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description=DESCRIPTION,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten in production (official app + PWA origins)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/", tags=["meta"])
def root() -> dict:
    return {
        "system": settings.app_name,
        "version": __version__,
        "tagline": "One system. Five levels. Verified accountability.",
        "docs": "/docs",
        "api": "/api/v1",
        "health": "/health",
    }


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "env": settings.env}

```

## `app/schemas/__init__.py`

```python
"""Pydantic v2 schemas — the API-first contract of the system."""

from app.schemas.alert import AlertOut, AlertReviewIn
from app.schemas.area import AreaCreate, AreaOut
from app.schemas.asset import AssetCreate, AssetOut, AssetReportIn, AssetReportOut
from app.schemas.auth import RegisterIn, TokenOut, UserOut
from app.schemas.complaint import (
    AssignIn,
    ComplaintCreate,
    ComplaintOut,
    ComplaintTrackOut,
    OutcomeIn,
    PauseIn,
    ReopenIn,
    VerifyIn,
)
from app.schemas.contract import ContractCreate, ContractOut
from app.schemas.emergency import EmergencyCreate, EmergencyOut
from app.schemas.evidence import EvidenceIn, EvidenceOut
from app.schemas.guest_register import (
    EstablishmentCreate,
    EstablishmentOut,
    GuestSubmissionIn,
    GuestSubmissionOut,
)
from app.schemas.land_dispute import LandDisputeCreate, LandDisputeOut
from app.schemas.project import (
    FeedbackIn,
    MilestoneCreate,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
    ProofOfLifeIn,
)
from app.schemas.service_status import FacilityCreate, FacilityOut, StatusReportIn, StatusReportOut
from app.schemas.subsidy import ConfirmationIn, DistributionCreate, DistributionOut
from app.schemas.suggestion import SuggestionCreate, SuggestionOut

__all__ = [
    "AlertOut",
    "AlertReviewIn",
    "AreaCreate",
    "AreaOut",
    "AssetCreate",
    "AssetOut",
    "AssetReportIn",
    "AssetReportOut",
    "AssignIn",
    "ComplaintCreate",
    "ComplaintOut",
    "ComplaintTrackOut",
    "ConfirmationIn",
    "ContractCreate",
    "ContractOut",
    "DistributionCreate",
    "DistributionOut",
    "EmergencyCreate",
    "EmergencyOut",
    "EstablishmentCreate",
    "EstablishmentOut",
    "EvidenceIn",
    "EvidenceOut",
    "FacilityCreate",
    "FacilityOut",
    "FeedbackIn",
    "GuestSubmissionIn",
    "GuestSubmissionOut",
    "LandDisputeCreate",
    "LandDisputeOut",
    "MilestoneCreate",
    "OutcomeIn",
    "PauseIn",
    "ProjectCreate",
    "ProjectOut",
    "ProjectUpdate",
    "ProofOfLifeIn",
    "RegisterIn",
    "ReopenIn",
    "StatusReportIn",
    "StatusReportOut",
    "SuggestionCreate",
    "SuggestionOut",
    "TokenOut",
    "UserOut",
    "VerifyIn",
]

```

## `app/schemas/alert.py`

```python
"""Alert schemas — AI/rule alerts are invitations to review, never accusations."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.types import AlertSeverity, AlertStatus, AlertType


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alert_type: AlertType
    severity: AlertSeverity
    status: AlertStatus
    title: str
    message: str
    entity: str
    entity_id: int | None
    area_id: int | None
    confidence: float
    detected_at: datetime
    reviewed_by_id: int | None
    reviewed_at: datetime | None
    review_note: str


class AlertReviewIn(BaseModel):
    """Human decision — required before an alert drives any action."""

    status: AlertStatus
    note: str = Field(min_length=10, max_length=3000,
                      description="Written decision: why this alert is resolved/dismissed")

    @field_validator("status")
    @classmethod
    def not_open(cls, v: AlertStatus) -> AlertStatus:
        if v == AlertStatus.OPEN:
            raise ValueError("Hali ya ukaguzi haiwezi kubakia OPEN — chagua maamuzi.")
        return v

```

## `app/schemas/area.py`

```python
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

```

## `app/schemas/asset.py`

```python
"""Small infrastructure assets (Section 6C.2)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import AssetCondition, AssetType


class AssetCreate(BaseModel):
    asset_code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    asset_type: AssetType
    area_id: int
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    condition: AssetCondition = AssetCondition.WORKING


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_code: str
    name: str
    asset_type: AssetType
    condition: AssetCondition
    area_id: int
    lat: float | None
    lon: float | None
    last_verified_at: datetime | None
    report_count: int
    priority_score: int
    created_at: datetime


class AssetReportIn(BaseModel):
    condition: AssetCondition
    note: str = Field(default="", max_length=2000)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    reported_by_name: str = Field(default="Mwananchi", max_length=160)


class AssetReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    reported_by_name: str
    condition: AssetCondition
    note: str
    created_ticket_ref: str | None
    created_at: datetime

```

## `app/schemas/auth.py`

```python
"""Auth schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import UserRole


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=9, max_length=32, pattern=r"^\+?[0-9]{9,15}$")
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.CITIZEN
    area_id: int | None = None  # required for VEO/WEO/… accounts


class LoginIn(BaseModel):
    phone: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    full_name: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    phone: str
    role: UserRole
    area_id: int | None
    integrity_points: int
    is_active: bool

```

## `app/schemas/common.py`

```python
"""Shared schema helpers."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    """Base for read models mapped from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    detail: str

```

## `app/schemas/complaint.py`

```python
"""Complaint schemas — the four-state verified-closure lifecycle."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import (
    Channel,
    ComplaintCategory,
    ComplaintStatus,
    Priority,
    VerificationMethod,
)


class ComplaintCreate(BaseModel):
    """Intake from any channel. PII goes to the vault, not this record."""

    title: str = Field(min_length=4, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    category: ComplaintCategory
    area_id: int
    channel: Channel = Channel.PWA
    priority: Priority = Priority.NORMAL
    citizen_name: str | None = Field(default=None, max_length=160)
    citizen_phone: str | None = Field(default=None, max_length=32)
    is_anonymous: bool = False


class ComplaintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    title: str
    description: str
    category: ComplaintCategory
    channel: Channel
    priority: Priority
    status: ComplaintStatus
    area_id: int
    routed_to: str | None
    assigned_to_id: int | None
    deadline_at: datetime | None
    verification_deadline_at: datetime | None
    independent_review_due: bool
    reopen_count: int
    gross_seconds: float | None
    net_seconds: float | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_name: str
    action: str
    note: str
    reason: str | None
    deadline_at: datetime | None
    created_at: datetime


class VerificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    method: str
    verified_by_name: str
    confirmed: bool
    notes: str
    created_at: datetime


class AssignIn(BaseModel):
    owner_user_id: int
    deadline_at: datetime | None = None


class OutcomeIn(BaseModel):
    outcome: str = Field(min_length=10, max_length=5000)


class VerifyIn(BaseModel):
    method: VerificationMethod
    confirmed: bool
    verifier_name: str = Field(min_length=2, max_length=160)
    notes: str = ""


class ReopenIn(BaseModel):
    reason: str = Field(min_length=10, max_length=2000)


class PauseIn(BaseModel):
    """Pausing the clock: written reason + supervisor ≠ owner."""

    reason: str = Field(min_length=10, max_length=2000)
    supervisor_user_id: int


class ComplaintTrackOut(BaseModel):
    """Citizen-facing view: the visible clock (Section 6)."""

    reference: str
    title: str
    status: ComplaintStatus
    category: ComplaintCategory
    deadline_at: datetime | None
    closed_at: datetime | None
    actions: list[ActionOut]
    message: str

```

## `app/schemas/contract.py`

```python
"""Local small contract / tender notice schemas (Section 6C.7)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import TransparencyLevel


class ContractCreate(BaseModel):
    title: str = Field(min_length=4, max_length=200)
    contractor: str = Field(min_length=2, max_length=160)
    amount: float = Field(ge=0, default=0.0)
    scope: str = Field(default="", max_length=3000)
    area_id: int
    awarded_at: date
    duration_days: int = Field(default=30, ge=1, le=3650)
    transparency_level: TransparencyLevel = TransparencyLevel.L1_INTERNAL


class ContractOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    contractor: str
    amount: float
    scope: str
    area_id: int
    awarded_at: date
    duration_days: int
    transparency_level: TransparencyLevel
    is_completed: bool
    created_at: datetime

```

## `app/schemas/emergency.py`

```python
"""Emergency / disaster channel schemas (Section 6C.5)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import EmergencyStatus, EmergencyType


class EmergencyCreate(BaseModel):
    emergency_type: EmergencyType
    description: str = Field(min_length=4, max_length=3000)
    area_id: int
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    image_evidence_id: int | None = None
    reported_by_name: str = Field(default="Mwananchi", max_length=160)


class EmergencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    emergency_type: EmergencyType
    description: str
    area_id: int
    lat: float | None
    lon: float | None
    image_evidence_id: int | None
    reported_by_name: str
    status: EmergencyStatus
    responded_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime

```

## `app/schemas/evidence.py`

```python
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

```

## `app/schemas/guest_register.py`

```python
"""Guest-house security register schemas (Section 6B)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class EstablishmentCreate(BaseModel):
    """Register a guest house / lodge against its sending phone number."""

    name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=9, max_length=32)
    ward_id: int


class EstablishmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone: str
    ward_id: int


class GuestSubmissionIn(BaseModel):
    """Daily photo of the completed page of the paper register."""

    establishment_phone: str = Field(min_length=9, max_length=32)
    image_hash: str | None = Field(default=None, min_length=64, max_length=64)
    image_base64: str | None = None  # hashed server-side when provided
    register_date: date | None = None  # default today
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)


class GuestSubmissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    establishment_id: int
    register_date: date
    image_hash: str
    lat: float | None
    lon: float | None
    routed_ward_id: int
    created_at: datetime


class GuestSubmissionResult(BaseModel):
    submission: GuestSubmissionOut
    message: str  # confirmation returned to the operator

```

## `app/schemas/land_dispute.py`

```python
"""Early land & boundary dispute log schemas (Section 6C.6)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import LandDisputeStatus


class LandDisputeCreate(BaseModel):
    """Early record — creates an official timestamped entry only."""

    description: str = Field(min_length=10, max_length=5000)
    area_id: int
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    image_evidence_id: int | None = None
    filed_by_name: str = Field(default="Mwananchi", max_length=160)


class LandDisputeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    description: str
    area_id: int
    lat: float | None
    lon: float | None
    image_evidence_id: int | None
    filed_by_name: str
    status: LandDisputeStatus
    referred_at: datetime | None
    resolved_at: datetime | None
    created_at: datetime

```

## `app/schemas/project.py`

```python
"""Project transparency schemas (Section 7)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import ProjectStatus, TransparencyLevel


class ProjectCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=4, max_length=200)
    area_id: int
    status: ProjectStatus = ProjectStatus.PLANNED
    budget: float = Field(ge=0, default=0.0)
    expenditure: float = Field(ge=0, default=0.0)
    funding_source: str = ""
    contractor: str = ""
    planned_completion: date | None = None
    transparency_level: TransparencyLevel = TransparencyLevel.L1_INTERNAL


class ProjectUpdate(BaseModel):
    """Money and progress updates; progress requires geo-tagged evidence."""

    expenditure: float | None = Field(default=None, ge=0)
    physical_progress: float | None = Field(default=None, ge=0, le=100)
    status: ProjectStatus | None = None
    evidence_id: int | None = None  # mandatory when physical_progress is set
    contractor: str | None = None
    planned_completion: date | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    area_id: int
    status: ProjectStatus
    budget: float
    expenditure: float
    funding_source: str
    physical_progress: float
    contractor: str
    planned_completion: date | None
    last_verification_at: datetime | None
    transparency_level: TransparencyLevel
    created_at: datetime
    updated_at: datetime


class ProjectDetailOut(ProjectOut):
    spend_pct: float
    money_work_gap: float
    milestone_count: int
    milestones_done: int
    avg_rating: float | None
    proof_of_life_ok_pct: float | None


class MilestoneCreate(BaseModel):
    name: str = Field(min_length=4, max_length=200)
    due_date: date | None = None
    evidence_id: int | None = None


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    due_date: date | None
    completed_at: datetime | None
    progress_at_completion: float | None
    evidence_id: int | None


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=3000)
    submitted_by_name: str = Field(default="Mwananchi", max_length=160)


class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rating: int
    comment: str
    submitted_by_name: str
    created_at: datetime


class ProofOfLifeIn(BaseModel):
    still_working: bool
    respondents: int = Field(default=1, ge=1, le=1000)
    note: str = ""

```

## `app/schemas/service_status.py`

```python
"""Daily service status schemas (Section 6C.1)."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import FacilityType


class FacilityCreate(BaseModel):
    code: str = Field(min_length=2, max_length=32)
    name: str = Field(min_length=2, max_length=160)
    facility_type: FacilityType
    area_id: int


class FacilityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    facility_type: FacilityType
    area_id: int


class StatusReportIn(BaseModel):
    report_date: date | None = None  # default today
    is_open: bool = True
    staff_present: bool = True
    medicine_available: bool = True
    water_available: bool = True
    electricity_available: bool = True
    submitted_by_name: str = Field(default="Mwananchi", max_length=160)
    note: str = Field(default="", max_length=2000)


class StatusReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    facility_id: int
    report_date: date
    is_open: bool
    staff_present: bool
    medicine_available: bool
    water_available: bool
    electricity_available: bool
    submitted_by_name: str
    note: str
    created_at: datetime

```

## `app/schemas/subsidy.py`

```python
"""Subsidy / relief distribution schemas (Section 6C.3)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import SubsidyType


class DistributionCreate(BaseModel):
    program: str = Field(min_length=2, max_length=160)
    subsidy_type: SubsidyType
    item: str = Field(default="", max_length=160)
    quantity: float = Field(default=0.0, ge=0)
    recipients_planned: int = Field(default=0, ge=0)
    recipients_reported: int = Field(ge=1)
    area_id: int
    list_evidence_id: int | None = None  # photo of the distribution list
    officer_id: int | None = None


class DistributionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    program: str
    subsidy_type: SubsidyType
    item: str
    quantity: float
    recipients_planned: int
    recipients_reported: int
    area_id: int
    officer_id: int | None
    list_evidence_id: int | None
    distributed_at: datetime


class ConfirmationIn(BaseModel):
    """Beneficiary reply: did you actually receive it?"""

    confirmed: bool
    beneficiary_name: str | None = Field(default=None, max_length=160)
    channel: str = "WHATSAPP"

```

## `app/schemas/suggestion.py`

```python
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

```

## `app/seed.py`

```python
"""Demo seed: python -m app.seed

Creates the five-level hierarchy for two regions, staff and citizen accounts,
and realistic data in every module — including one project with an 80/30
money-vs-work mismatch so the red-flag radar has something to find.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.hashchain import record_audit
from app.core.security import hash_password
from app.core.types import (
    AssetCondition,
    AssetType,
    Channel,
    ComplaintCategory,
    EmergencyType,
    FacilityType,
    LandDisputeStatus,
    Priority,
    ProjectStatus,
    SubsidyType,
    SuggestionStatus,
    TransparencyLevel,
    VerificationMethod,
)
from app.core.vault import create_citizen_ref
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models import (
    Area,
    Asset,
    AssetReport,
    EmergencyReport,
    Establishment,
    Evidence,
    Facility,
    GuestRegisterSubmission,
    LandDispute,
    LocalContract,
    Project,
    ProjectFeedback,
    ProjectMilestone,
    ServiceStatusReport,
    SubsidyConfirmation,
    SubsidyDistribution,
    Suggestion,
    User,
)
from app.services import complaints as csvc
from app.services.alerts import run_detection

DEMO_PASSWORD = "Demo1234!"


def build_areas(db) -> dict[str, Area]:
    areas: dict[str, Area] = {}

    def add(code: str, name: str, level, parent: Area | None) -> Area:
        area = Area(code=code, name=name, level=level, parent_id=parent.id if parent else None)
        db.add(area)
        db.flush()
        areas[code] = area
        return area

    tz = add("TZ", "Tanzania", "NATIONAL", None)
    dodoma = add("REG-DOM", "Mkoa wa Dodoma", "REGION", tz)
    mwanza = add("REG-MWA", "Mkoa wa Mwanza", "REGION", tz)
    dcc = add("CC-DOM", "Halmashauri ya Dodoma", "COUNCIL", dodoma)
    ncc = add("CC-NYA", "Halmashauri ya Nyamagana", "COUNCIL", mwanza)
    kikuyu = add("WRD-KK", "Kikwakumbi", "WARD", dcc)  # Kikuyu Kaskazini area
    add("VIL-MTU", "Mtumba", "VILLAGE", kikuyu)
    chihanga = add("VIL-CHI", "Chihanga", "VILLAGE", kikuyu)
    makole = add("WRD-MKL", "Makole", "WARD", dcc)
    mtambani = add("VIL-MTB", "Mtambani", "VILLAGE", makole)
    nyamagana = add("WRD-NYA", "Nyamagana Kati", "WARD", ncc)
    add("VIL-MKLJ", "Mtaa wa Mkuyuni", "VILLAGE", nyamagana)
    _ = chihanga, mtambani  # reserved villages for expansion
    return areas


def build_users(db, areas) -> dict[str, User]:
    users: dict[str, User] = {}

    def add(name: str, phone: str, role: str, area: Area | None) -> User:
        user = User(
            full_name=name,
            phone=phone,
            role=role,
            area_id=area.id if area else None,
            hashed_password=hash_password(DEMO_PASSWORD),
        )
        db.add(user)
        db.flush()
        users[name] = user
        return user

    add("Admin Mfumo", "+255700000001", "ADMIN", None)
    add("Nelly Nchini", "+255700000002", "NATIONAL_OFFICER", None)
    add("Robert Mkoa", "+255700000003", "REGION_OFFICER", areas["REG-DOM"])
    add("Diana Ded", "+255700000004", "COUNCIL_OFFICER", areas["CC-DOM"])
    add("William Weo", "+255700000005", "WEO", areas["WRD-KK"])
    add("Victor Veo", "+255700000006", "VEO", areas["VIL-MTU"])
    add("Pendo Polisi", "+255700000007", "POLICE", areas["WRD-KK"])
    add("Amina Auditor", "+255700000008", "AUDITOR", None)
    add("Juma Mwananchi", "+255710000001", "CITIZEN", areas["VIL-MTU"])
    add("Neema Mwalimu", "+255710000002", "CITIZEN", areas["VIL-MTU"])
    return users


def seed(db) -> None:
    now = datetime.now(UTC)
    areas = build_areas(db)
    users = build_users(db, areas)

    # ── Complaints in different states (Section 5 lifecycle) ────────────────
    ref = create_citizen_ref(db, "Juma Mwananchi", "+255710000001")
    c1 = csvc.create_complaint(
        db,
        title="Chimbiko la Mtumba limelahuka",
        description="Chimbiko la maji la kijiji kimetoka maji tatu siku.",
        category=ComplaintCategory.WATER,
        area_id=areas["VIL-MTU"].id,
        channel=Channel.WHATSAPP,
        vault_ref=ref,
        actor="citizen:Juma Mwananchi",
    )
    csvc.assign(db, c1, users["Victor Veo"], users["William Weo"])
    csvc.submit_outcome(
        db, c1, users["Victor Veo"],
        "Mabomba yanarekebishwa na maji yatarudi kesho asubuhi.",
    )
    csvc.verify(
        db, c1,
        method=VerificationMethod.VILLAGE_TRUTH_NETWORK,
        confirmed=True,
        verifier_name="VTN Mtumba (wanakijiji 5)",
        notes="Wanakijiji wamethibitisha maji yamerudi.",
    )

    c2 = csvc.create_complaint(
        db,
        title="Barabara ya Chihanga imeharibika",
        description="Sehemu ya barabara imefurika na hali ni hatari kwa wanafunzi.",
        category=ComplaintCategory.ROADS,
        area_id=areas["VIL-MTU"].id,
        channel=Channel.USSD,
        priority=Priority.HIGH,
        vault_ref=create_citizen_ref(db, "Neema Mwalimu", "+255710000002"),
        actor="citizen:Neema Mwalimu",
    )
    csvc.assign(db, c2, users["Victor Veo"], users["William Weo"])

    c3 = csvc.create_complaint(
        db,
        title="Duka la dawa la zahanati — dawa hazipo",
        description="Mwananchi amefika zahanati akapata dawa hazipo wiki mbili.",
        category=ComplaintCategory.HEALTH,
        area_id=areas["VIL-MTU"].id,
        channel=Channel.PWA,
        actor="citizen:unknown",
    )
    db.flush()

    # ── Projects: one healthy, one with an 80/30 red flag (7.2) ──────────
    p1 = Project(
        code="PRJ-2026-001", name="Ujenzi wa madarasa 6 Mtumba",
        area_id=areas["VIL-MTU"].id, status=ProjectStatus.ONGOING,
        budget=250_000_000, expenditure=120_000_000,
        physical_progress=48.0, funding_source="Force Account + LGDG",
        contractor="Kampuni ya Ujenzi K Ltd",
        planned_completion=(now + timedelta(days=120)).date(),
        transparency_level=TransparencyLevel.L1_INTERNAL,
        responsible_officer_id=users["Diana Ded"].id,
    )
    p2 = Project(
        code="PRJ-2026-002", name="Mradi wa maji safi Chihanga",
        area_id=areas["VIL-MTU"].id, status=ProjectStatus.ONGOING,
        budget=400_000_000, expenditure=320_000_000,
        physical_progress=30.0, funding_source="RWSSP",
        contractor="Maji Constructors Co.",
        planned_completion=(now + timedelta(days=60)).date(),
        transparency_level=TransparencyLevel.L2_AGGREGATE,
        responsible_officer_id=users["Diana Ded"].id,
    )
    db.add_all([p1, p2])
    db.flush()
    db.add(ProjectMilestone(project_id=p1.id, name="Kumaliza msingi",
                            due_date=(now - timedelta(days=30)).date(),
                            completed_at=now - timedelta(days=25),
                            progress_at_completion=20.0))
    db.add(ProjectMilestone(project_id=p1.id, name="Kumaliza ukuta",
                            due_date=(now + timedelta(days=20)).date()))
    db.add(ProjectFeedback(project_id=p1.id, rating=4,
                           comment="Kazi inaendelea vizuri kwa sasa."))
    db.add(ProjectFeedback(project_id=p2.id, rating=2,
                           comment="Kazi imesimama wiki nyingi."))
    db.flush()

    ev = Evidence(
        kind="PHOTO",
        file_hash="a" * 64,
        lat=-6.1630, lon=35.7516,
        captured_at=now,
        usable_until=now + timedelta(days=180),
        context="Picha ya maendeleo ya madarasa Mtumba",
        submitted_by_name="Victor Veo",
        project_id=p1.id,
    )
    db.add(ev)

    # ── Facilities & daily status (6C.1) ────────────────────────────────────
    f1 = Facility(code="FAC-DSP-MTU", name="Zahanati ya Mtumba",
                  facility_type=FacilityType.DISPENSARY, area_id=areas["VIL-MTU"].id)
    f2 = Facility(code="FAC-PS-MTU", name="Shule ya Msingi Mtumba",
                  facility_type=FacilityType.PRIMARY_SCHOOL, area_id=areas["VIL-MTU"].id)
    db.add_all([f1, f2])
    db.flush()
    db.add(ServiceStatusReport(facility_id=f1.id, report_date=now.date(), is_open=True,
                               staff_present=True, medicine_available=False,
                               water_available=True, electricity_available=True,
                               submitted_by_name="Victor Veo", note="Dawa za malaria zimeisha."))
    db.add(ServiceStatusReport(facility_id=f2.id, report_date=now.date(), is_open=True,
                               staff_present=True, medicine_available=True,
                               water_available=False, electricity_available=True,
                               submitted_by_name="Victor Veo"))

    # ── Small infrastructure assets (6C.2) ────────────────────────────────
    a1 = Asset(asset_code="AST-WP-001", name="Kioski ya maji Mtumba",
               asset_type=AssetType.WATER_POINT, condition=AssetCondition.DRY,
               area_id=areas["VIL-MTU"].id, lat=-6.1630, lon=35.7516,
               last_verified_at=now)
    a2 = Asset(asset_code="AST-BR-001", name="Daraja la mto Mtumba",
               asset_type=AssetType.BRIDGE, condition=AssetCondition.NEEDS_REPAIR,
               area_id=areas["VIL-MTU"].id, last_verified_at=now)
    db.add_all([a1, a2])
    db.flush()
    db.add(AssetReport(asset_id=a1.id, reported_by_name="Juma Mwananchi",
                       condition=AssetCondition.DRY, note="Kioski yamekauka wiki mbili.",
                       lat=-6.1630, lon=35.7516))

    # ── Guest registers (6B) ──────────────────────────────────────────────
    est = Establishment(name="Guest House Amani Mtumba", phone="+255720000001",
                        ward_id=areas["WRD-KK"].id)
    db.add(est)
    db.flush()
    db.add(GuestRegisterSubmission(
        establishment_id=est.id, register_date=now.date(),
        image_hash="b" * 64, lat=-6.1630, lon=35.7516,
        routed_ward_id=areas["WRD-KK"].id,
    ))

    # ── Subsidy with a gap (6C.3) ─────────────────────────────────────────
    sub = SubsidyDistribution(
        program="Mbolea ya Serikali 2026", subsidy_type=SubsidyType.FERTILIZER,
        item="Mbolea ya Urea 50kg", quantity=200, recipients_planned=200,
        recipients_reported=100, area_id=areas["VIL-MTU"].id,
        officer_id=users["Victor Veo"].id, distributed_at=now,
    )
    db.add(sub)
    db.flush()
    for _ in range(40):  # only 40 of 100 reported confirm receipt → gap
        db.add(SubsidyConfirmation(distribution_id=sub.id, confirmed=True,
                                   channel="USSD", confirmed_at=now))

    # ── Emergency, land dispute, contract, suggestion ────────────────────
    db.add(EmergencyReport(
        emergency_type=EmergencyType.FLOOD, area_id=areas["VIL-MTU"].id,
        description="Mto umefurika karibu na daraja la mto Mtumba.",
        reported_by_name="Juma Mwananchi",
    ))
    db.add(LandDispute(
        description="Mipaka ya shamba kati ya familia mbimekuwa na utata.",
        area_id=areas["VIL-MTU"].id, filed_by_name="Juma Mwananchi",
        status=LandDisputeStatus.LOGGED,
    ))
    db.add(LocalContract(
        title="Utengenezaji wa kisima Mtumba", contractor="Kampuni ya Maji B Ltd",
        amount=45_000_000, scope="Utengenezaji wa kisima na maji ya bomba 3",
        area_id=areas["WRD-KK"].id, awarded_at=now.date(), duration_days=90,
        transparency_level=TransparencyLevel.L2_AGGREGATE,
    ))
    db.add(Suggestion(
        title="Kabati la dawa la zahanati",
        body="Tungependa kabati maalumu ya kuhifadhia dawa za zahanati ili "
             "zisiharibike kwa joto.",
        area_id=areas["VIL-MTU"].id, submitted_by_name="Neema Mwalimu",
        submitted_by_id=users["Neema Mwalimu"].id, status=SuggestionStatus.SUBMITTED,
    ))
    db.flush()

    record_audit(db, actor="system:seed", action="DEMO_DATA_LOADED", entity="system",
                 payload={"regions": 2, "councils": 2, "wards": 3, "villages": 4})
    db.commit()

    # Run the predictive radar so demo alerts exist immediately.
    run_detection(db)

    print("✅ Demo data loaded.")
    print(f"   Users (password: {DEMO_PASSWORD}):")
    for name, user in users.items():
        print(f"   - {name:16s} {user.phone}  ({user.role})")
    print(f"   Complaints: {c1.reference}, {c2.reference}, {c3.reference}")
    print("   Run: uvicorn app.main:app --reload  →  http://localhost:8000/docs")


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Area).count() > 0:
            print("ℹ️  Database already seeded — skipping. Delete pas.db to reseed.")
            return
        seed(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()

```
