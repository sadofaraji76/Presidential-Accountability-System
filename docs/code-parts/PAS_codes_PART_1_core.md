# Presidential Accountability System v2.2 — Core, database & models

Sehemu hii ina files zifuatazo za repo (code kamili, copy-paste):

- `.env.example`
- `.github/workflows/ci.yml`
- `.gitignore`
- `Dockerfile`
- `LICENSE`
- `Makefile`
- `app/core/__init__.py`
- `app/core/config.py`
- `app/core/freshness.py`
- `app/core/hashchain.py`
- `app/core/security.py`
- `app/core/types.py`
- `app/core/vault.py`
- `app/db/__init__.py`
- `app/db/base.py`
- `app/db/session.py`
- `app/models/__init__.py`
- `app/models/alert.py`
- `app/models/area.py`
- `app/models/asset.py`
- `app/models/audit.py`
- `app/models/complaint.py`
- `app/models/contract.py`
- `app/models/emergency.py`
- `app/models/evidence.py`
- `app/models/guest_register.py`
- `app/models/land_dispute.py`
- `app/models/project.py`
- `app/models/service_status.py`
- `app/models/subsidy.py`
- `app/models/suggestion.py`
- `app/models/user.py`
- `app/models/vault.py`
- `app/services/__init__.py`
- `app/services/alerts.py`
- `app/services/areas.py`
- `app/services/complaints.py`
- `app/services/projects.py`
- `docker-compose.yml`
- `pyproject.toml`
- `requirements-dev.txt`
- `requirements.txt`

> Mwongozo wa kujenga project: tengeneza kila file kwa jira lake lililoonyeshwa hapo juu, kisha copy maudhui ya block ya chini yake.

---

## `.env.example`

```ini
# ── Presidential Accountability System · environment template ─────────────
# Copy to .env and adjust. NEVER commit a real .env file.

# Application
APP_NAME="Presidential Accountability System"
ENV=development                # development | staging | production
DEBUG=true
AUTO_INIT_DB=true              # create tables on startup (disable in production; use migrations)

# Database
# Local quick start (no server needed):
DATABASE_URL="sqlite:///./pas.db"
# Production (PostgreSQL + PostGIS as specified in the proposal):
# DATABASE_URL="postgresql+psycopg://pas:change-me@db:5432/pas"

# Security ─ CHANGE THESE IN PRODUCTION ────────────────────────────────────
# Generate: python -c "import secrets; print(secrets.token_hex(32))"
JWT_SECRET="dev-only-secret-change-me"
JWT_ALGORITHM="HS256"
ACCESS_TOKEN_EXPIRE_MINUTES=480

# Citizen PII vault (Fernet key). Generate:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
VAULT_ENCRYPTION_KEY=""

# Channel webhooks (WhatsApp / Telegram adapters)
WEBHOOK_SECRET="dev-webhook-secret"

# ── Accountability rules (Section 3, 5, 6, 7 of the proposal) ─────────────
FRESHNESS_GREEN_DAYS=2         # < 2 days  → GREEN  (fully usable)
FRESHNESS_GREY_DAYS=14         # ≥ 14 days → GREY   (excluded from KPIs)
VERIFICATION_TIMEOUT_DAYS=14   # pending verification → independent reviewer
FIRST_RESPONSE_SLA_HOURS=24    # first response distinct from resolution
RESOLUTION_SLA_DAYS_NORMAL=7  # council-level SLA window (days 0–7)
RESOLUTION_SLA_DAYS_HIGH=3
RESOLUTION_SLA_DAYS_EMERGENCY=1
VILLAGE_TRUTH_REQUIRED=true    # VTN verification required for high-value cases

# Project transparency (Section 7)
MONEY_WORK_GAP_THRESHOLD=50    # spent% − progress% ≥ 50 → red-flag review
EVIDENCE_EXPIRY_DAYS=180      # photos/documents older than this cannot be reused

# Predictive alerts (Section 10)
SILENT_AREA_DAYS=7             # no submission for N days → soft alert
SUBSIDY_GAP_ALERT_PCT=20      # confirmed gap ≥ 20% → review alert
ASSET_REPORT_THRESHOLD=3       # repeated reports → tracked ticket

```

## `.github/workflows/ci.yml`

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.11", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip
      - name: Install dependencies
        run: pip install -r requirements-dev.txt
      - name: Lint
        run: ruff check app tests
      - name: Test
        run: pytest

```

## `.gitignore`

```gitignore
# Byte-compiled / cache
__pycache__/
*.py[cod]
*.egg-info/
.eggs/
build/
dist/

# Environments
.venv/
venv/
env/

# Environment configuration (never commit real secrets)
.env

# Databases
*.db
*.sqlite3

# Tooling caches
.pytest_cache/
.ruff_cache/
.mypy_cache/
.coverage
htmlcov/

# Editors / OS
.vscode/
.idea/
.DS_Store

```

## `Dockerfile`

```dockerfile
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Simple, single-process start. For production put behind a reverse proxy
# (nginx/traefik) and run multiple workers: `uvicorn app.main:app --workers 4`.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

```

## `LICENSE`

```
MIT License

Copyright (c) 2026 Presidential Accountability System Contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

NOTE: This is the license of the reference implementation. A government
deployment may adopt a different license ("Government property" per the
proposal, Section 10) after the recommended security assessment.

```

## `Makefile`

```
.PHONY: install dev seed test lint fmt run docker-up docker-down clean

install:            ## Install runtime + dev dependencies
	pip install -r requirements-dev.txt

dev:               ## Run locally with auto-reload (SQLite, zero config)
	uvicorn app.main:app --reload --port 8000

seed:              ## Create tables + load demo data
	python -m app.seed

test:              ## Run the test suite
	pytest

lint:              ## Static checks
	ruff check app tests

fmt:               ## Auto-format imports & style
	ruff check --fix app tests

docker-up:         ## Full stack: API + PostgreSQL/PostGIS
	docker compose up --build

docker-down:
	docker compose down -v

clean:
	rm -rf .pytest_cache .ruff_cache pas.db **/__pycache__

```

## `app/core/__init__.py`

```python
"""Core building blocks: config, security, hash chain, vault, freshness."""

```

## `app/core/config.py`

```python
"""Central configuration.

Every operational rule of the proposal that is expressed as a number
(SLA windows, freshness thresholds, verification timeouts) lives here so the
Steering Committee can tune behaviour without touching code.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── Application ────────────────────────────────────────────────────────
    app_name: str = "Presidential Accountability System"
    env: str = "development"
    debug: bool = True
    auto_init_db: bool = True  # create tables at startup (dev convenience)

    # ── Database ──────────────────────────────────────────────────────────
    database_url: str = "sqlite:///./pas.db"

    # ── Security ──────────────────────────────────────────────────────────
    jwt_secret: str = "dev-only-secret-change-me-0123456789abcdef"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    vault_encryption_key: str = ""  # empty → derived from jwt_secret (dev only)
    webhook_secret: str = "dev-webhook-secret"

    # ── Data freshness (Section 3) ────────────────────────────────────────
    freshness_green_days: int = 2      # < 2 days → GREEN (fully usable)
    freshness_grey_days: int = 14     # ≥ 14 days → GREY (excluded from KPIs)

    # ── Ticket lifecycle (Section 5) ──────────────────────────────────────
    verification_timeout_days: int = 14
    first_response_sla_hours: int = 24
    resolution_sla_days_normal: int = 7
    resolution_sla_days_high: int = 3
    resolution_sla_days_emergency: int = 1
    village_truth_required: bool = True  # high-value cases need VTN or reviewer

    # ── Project transparency (Section 7) ─────────────────────────────────
    money_work_gap_threshold: int = 50   # spent% − progress% ≥ 50 → red flag
    evidence_expiry_days: int = 180       # anti-gaming: evidence reuse window

    # ── Predictive alerts (Section 10) ────────────────────────────────────
    silent_area_days: int = 7
    subsidy_gap_alert_pct: int = 20
    asset_report_threshold: int = 3


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

```

## `app/core/freshness.py`

```python
"""Data freshness rules (proposal Section 3).

GREEN  (< 2 days)  → fully usable
YELLOW (3–13 days) → use with caution
GREY   (≥ 14 days) → stale data is not information: excluded from KPIs
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.config import settings

GREEN = "GREEN"
YELLOW = "YELLOW"
GREY = "GREY"


def as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; normalise them to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def freshness(updated_at: datetime | None, now: datetime | None = None) -> str:
    """Classify a timestamp as GREEN / YELLOW / GREY."""
    if updated_at is None:
        return GREY
    now = now or datetime.now(UTC)
    age_days = (as_utc(now) - as_utc(updated_at)).days
    if age_days < settings.freshness_green_days:
        return GREEN
    if age_days < settings.freshness_grey_days:
        return YELLOW
    return GREY


def usable_in_kpi(status: str) -> bool:
    """Out-of-date data is never used in comparisons or KPIs (principle 8)."""
    return status != GREY


def freshness_note() -> str:
    return (
        f"GREEN < {settings.freshness_green_days} days, "
        f"YELLOW {settings.freshness_green_days}–{settings.freshness_grey_days - 1} days, "
        f"GREY ≥ {settings.freshness_grey_days} days (excluded from KPIs)"
    )


def stale_before(days: int, now: datetime | None = None) -> datetime:
    """Timestamp cutoff: anything older than `days` is considered stale."""
    return (now or datetime.now(UTC)) - timedelta(days=days)

```

## `app/core/hashchain.py`

```python
"""Hash-chain audit log (proposal Section 10).

"Complete hash-chain on audit_log (must be completed before Phase 1)".
Every mutation of consequence appends a record whose SHA-256 hash covers the
previous record's hash. Later tampering with any row breaks the chain and is
detectable via `verify_chain` — exposed at GET /api/v1/audit/verify.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import AuditLog

GENESIS = "GENESIS"


def _payload_digest(payload: dict[str, Any] | None) -> str:
    if not payload:
        return ""
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()


def compute_hash(
    prev_hash: str,
    entry_id: int,
    timestamp: datetime,
    actor: str,
    action: str,
    entity: str,
    entity_id: int | None,
    payload: dict[str, Any] | None,
) -> str:
    # Normalise timezone so a naive timestamp read back from SQLite hashes
    # identically to the aware datetime used at insert time.
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    material = "|".join(
        [
            prev_hash,
            str(entry_id),
            timestamp.isoformat(),
            actor,
            action,
            entity,
            str(entity_id),
            _payload_digest(payload),
        ]
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def record_audit(
    db: Session,
    *,
    actor: str,
    action: str,
    entity: str,
    entity_id: int | None = None,
    payload: dict[str, Any] | None = None,
) -> AuditLog:
    """Append one immutable, chained entry. Caller commits the session."""
    last = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(1).first()
    prev_hash = last.hash if last else GENESIS

    entry = AuditLog(
        timestamp=datetime.now(UTC),
        actor=actor,
        action=action,
        entity=entity,
        entity_id=entity_id,
        payload=json.dumps(payload or {}, sort_keys=True, ensure_ascii=False, default=str),
        prev_hash=prev_hash,
        hash="PENDING",  # replaced by the real chain hash right after id assignment
    )
    db.add(entry)
    db.flush()  # assign entry.id so the chain covers it
    entry.hash = compute_hash(
        prev_hash, entry.id, entry.timestamp, actor, action, entity, entity_id, payload
    )
    db.flush()
    return entry


def verify_chain(db: Session) -> dict[str, Any]:
    """Recompute the whole chain. Returns validity and first broken entry."""
    entries = db.query(AuditLog).order_by(AuditLog.id.asc()).all()
    prev_hash = GENESIS
    for entry in entries:
        expected = compute_hash(
            prev_hash,
            entry.id,
            entry.timestamp,
            entry.actor,
            entry.action,
            entry.entity,
            entry.entity_id,
            json.loads(entry.payload) if entry.payload else None,
        )
        if entry.prev_hash != prev_hash or entry.hash != expected:
            return {"valid": False, "entries": len(entries), "broken_at_id": entry.id}
        prev_hash = entry.hash
    return {"valid": True, "entries": len(entries), "broken_at_id": None}

```

## `app/core/security.py`

```python
"""Password hashing and JWT tokens (HS256)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt

from app.core.config import settings


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(subject: str, role: str, area_id: int | None) -> str:
    expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "area_id": area_id,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict[str, Any]:
    """Raise jwt.PyJWTError on invalid/expired tokens."""
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])

```

## `app/core/types.py`

```python
"""Domain enums shared by models, schemas and services.

Level numbers follow the proposal Section 4:
1 Village/Mtaa → 2 Ward → 3 Council → 4 Region → 5 National.
"""

from __future__ import annotations

from enum import StrEnum


class AreaLevel(StrEnum):
    """The five administrative levels of the system."""

    VILLAGE = "VILLAGE"
    WARD = "WARD"
    COUNCIL = "COUNCIL"
    REGION = "REGION"
    NATIONAL = "NATIONAL"


# Numeric ordering of levels (1 = village … 5 = national), per Section 4.
AREA_LEVEL_NUMBER: dict[AreaLevel, int] = {
    AreaLevel.VILLAGE: 1,
    AreaLevel.WARD: 2,
    AreaLevel.COUNCIL: 3,
    AreaLevel.REGION: 4,
    AreaLevel.NATIONAL: 5,
}


class UserRole(StrEnum):
    """Role-based access (Section 2, principle 3: privacy by design)."""

    CITIZEN = "CITIZEN"                    # files complaints, confirms outcomes
    VEO = "VEO"                            # village executive officer
    WEO = "WEO"                            # ward executive officer
    COUNCIL_OFFICER = "COUNCIL_OFFICER"    # DED + heads of department
    REGION_OFFICER = "REGION_OFFICER"      # RC / RAS secretariat
    NATIONAL_OFFICER = "NATIONAL_OFFICER"  # eGA / OWM command centre
    POLICE = "POLICE"                      # ward police (guest registers)
    AUDITOR = "AUDITOR"                     # independent reviewer (outside chain)
    ADMIN = "ADMIN"


class Channel(StrEnum):
    """Citizen intake channels (Section 6)."""

    WHATSAPP = "WHATSAPP"
    TELEGRAM = "TELEGRAM"
    USSD = "USSD"
    SMS = "SMS"
    VOICE = "VOICE"
    PWA = "PWA"
    WALK_IN = "WALK_IN"


class ComplaintStatus(StrEnum):
    """Four states + reopening (Section 5). Never closed by status change alone."""

    RECEIVED = "RECEIVED"
    IN_PROGRESS = "IN_PROGRESS"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    CLOSED_VERIFIED = "CLOSED_VERIFIED"
    REOPENED = "REOPENED"


class ComplaintCategory(StrEnum):
    WATER = "WATER"
    ROADS = "ROADS"
    HEALTH = "HEALTH"
    EDUCATION = "EDUCATION"
    ELECTRICITY = "ELECTRICITY"
    SECURITY = "SECURITY"
    LAND = "LAND"
    CORRUPTION = "CORRUPTION"
    AGRICULTURE = "AGRICULTURE"
    ENVIRONMENT = "ENVIRONMENT"
    OTHER = "OTHER"


class Priority(StrEnum):
    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    EMERGENCY = "EMERGENCY"


class VerificationMethod(StrEnum):
    CITIZEN = "CITIZEN"
    VILLAGE_TRUTH_NETWORK = "VILLAGE_TRUTH_NETWORK"
    INDEPENDENT_REVIEWER = "INDEPENDENT_REVIEWER"
    TIMEOUT_AUTO = "TIMEOUT_AUTO"  # 14-day timeout → independent reviewer


class EvidenceKind(StrEnum):
    PHOTO = "PHOTO"
    VIDEO = "VIDEO"
    RECEIPT = "RECEIPT"
    DOCUMENT = "DOCUMENT"


class ProjectStatus(StrEnum):
    PLANNED = "PLANNED"
    ONGOING = "ONGOING"
    COMPLETED = "COMPLETED"
    HANDOVER = "HANDOVER"
    STALLED = "STALLED"
    SUSPENDED = "SUSPENDED"


class AssetType(StrEnum):
    WATER_POINT = "WATER_POINT"
    BOREHOLE = "BOREHOLE"
    BRIDGE = "BRIDGE"
    CLASSROOM = "CLASSROOM"
    CULVERT = "CULVERT"
    VILLAGE_ROAD = "VILLAGE_ROAD"
    OTHER = "OTHER"


class AssetCondition(StrEnum):
    WORKING = "WORKING"
    BROKEN = "BROKEN"
    DRY = "DRY"
    NEEDS_REPAIR = "NEEDS_REPAIR"


class FacilityType(StrEnum):
    DISPENSARY = "DISPENSARY"
    HEALTH_CENTRE = "HEALTH_CENTRE"
    PRIMARY_SCHOOL = "PRIMARY_SCHOOL"
    SECONDARY_SCHOOL = "SECONDARY_SCHOOL"
    OFFICE = "OFFICE"


class EmergencyType(StrEnum):
    FLOOD = "FLOOD"
    FIRE = "FIRE"
    ACCIDENT = "ACCIDENT"
    OUTBREAK = "OUTBREAK"
    OTHER = "OTHER"


class EmergencyStatus(StrEnum):
    OPEN = "OPEN"
    RESPONDING = "RESPONDING"
    RESOLVED = "RESOLVED"


class SubsidyType(StrEnum):
    FERTILIZER = "FERTILIZER"
    SEEDS = "SEEDS"
    FOOD_RELIEF = "FOOD_RELIEF"
    CASH_TRANSFER = "CASH_TRANSFER"
    OTHER = "OTHER"


class LandDisputeStatus(StrEnum):
    LOGGED = "LOGGED"
    REFERRED = "REFERRED"
    RESOLVED = "RESOLVED"


class SuggestionStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    ADOPTED = "ADOPTED"
    REJECTED = "REJECTED"


class AlertType(StrEnum):
    """AI/rule outputs — always an invitation to review, never an accusation."""

    MONEY_WORK_MISMATCH = "MONEY_WORK_MISMATCH"  # Section 7.2
    DOC_REUSE = "DOC_REUSE"                      # Section 8
    SILENT_AREA = "SILENT_AREA"                  # Section 7.5
    SUBSIDY_GAP = "SUBSIDY_GAP"                  # Section 6C.3
    SLA_BREACH = "SLA_BREACH"                    # Section 5
    BOTTLENECK = "BOTTLENECK"                    # Section 10
    MISSING_REGISTER = "MISSING_REGISTER"        # Section 6B
    REPEATED_ASSET_REPORT = "REPEATED_ASSET_REPORT"  # Section 6C.2
    VERIFICATION_TIMEOUT = "VERIFICATION_TIMEOUT"    # Section 5


class AlertSeverity(StrEnum):
    INFO = "INFO"
    SOFT = "SOFT"  # early warning
    RED = "RED"    # review required


class AlertStatus(StrEnum):
    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class TransparencyLevel(StrEnum):
    """Graduated Transparency Ladder (Section 9)."""

    L1_INTERNAL = "L1_INTERNAL"
    L2_AGGREGATE = "L2_AGGREGATE"
    L3_OWN_TICKETS = "L3_OWN_TICKETS"
    L4_OPEN_DATA = "L4_OPEN_DATA"


# Automatic routing by category (Section 5): water → utility, roads →
# TARURA/TANROADS, corruption → PCCB via secure channel.
CATEGORY_ROUTING: dict[ComplaintCategory, str] = {
    ComplaintCategory.WATER: "Water Utility (AUWSA/ruvuna za maji)",
    ComplaintCategory.ROADS: "TARURA / TANROADS",
    ComplaintCategory.CORRUPTION: "PCCB (secure channel)",
}

```

## `app/core/vault.py`

```python
"""Complainant protection vault (proposal Sections 1 and 6).

Personal data is held in an encrypted vault; the complaint table holds only a
reference. Identity is unlocked only under special authority (National level),
and every unlock is audited.
"""

from __future__ import annotations

import base64
import hashlib
import uuid
from datetime import UTC, datetime

from cryptography.fernet import Fernet
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.vault import CitizenVault


def _fernet() -> Fernet:
    """Use the configured key; derive a stable dev key when none is set."""
    key = settings.vault_encryption_key
    if not key:
        derived = hashlib.sha256(settings.jwt_secret.encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(derived).decode("utf-8")
    return Fernet(key.encode("utf-8") if isinstance(key, str) else key)


def create_citizen_ref(db: Session, name: str | None, phone: str | None) -> str:
    """Store PII encrypted; return the opaque reference used by complaints."""
    f = _fernet()
    ref = f"PAS-V-{uuid.uuid4().hex[:12].upper()}"
    db.add(
        CitizenVault(
            vault_ref=ref,
            encrypted_name=f.encrypt((name or "").encode("utf-8")),
            encrypted_phone=f.encrypt((phone or "").encode("utf-8")),
        )
    )
    return ref


def unlock_citizen(db: Session, vault_ref: str) -> dict[str, str | datetime] | None:
    """Decrypt vault PII. NATIONAL_OFFICER/ADMIN only — enforced by the router."""
    entry = db.query(CitizenVault).filter(CitizenVault.vault_ref == vault_ref).first()
    if entry is None:
        return None
    f = _fernet()
    return {
        "vault_ref": entry.vault_ref,
        "name": f.decrypt(bytes(entry.encrypted_name)).decode("utf-8"),
        "phone": f.decrypt(bytes(entry.encrypted_phone)).decode("utf-8"),
        "created_at": entry.created_at or datetime.now(UTC),
    }

```

## `app/db/__init__.py`

```python
"""Database base and session management."""

from app.db.base import Base
from app.db.session import engine, get_db

__all__ = ["Base", "engine", "get_db"]

```

## `app/db/base.py`

```python
"""Declarative base + shared mixins."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    """Every row carries creation/update stamps — the basis of freshness."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


def utcnow() -> datetime:
    return datetime.now(UTC)

```

## `app/db/session.py`

```python
"""Engine and session dependency.

Default is SQLite so the project runs with zero configuration
(`make dev`). Point DATABASE_URL at PostgreSQL + PostGIS for production,
exactly as the proposal specifies (Section 10).
"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(settings.database_url, connect_args=connect_args, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

```

## `app/models/__init__.py`

```python
"""All ORM models — imported so Base.metadata sees every table."""

from app.models.alert import Alert
from app.models.area import Area
from app.models.asset import Asset, AssetReport
from app.models.audit import AuditLog
from app.models.complaint import Complaint, ComplaintAction, ComplaintVerification, SLAPause
from app.models.contract import LocalContract
from app.models.emergency import EmergencyReport
from app.models.evidence import Evidence
from app.models.guest_register import Establishment, GuestRegisterSubmission
from app.models.land_dispute import LandDispute
from app.models.project import (
    Project,
    ProjectFeedback,
    ProjectMilestone,
    ProofOfLifeCheck,
)
from app.models.service_status import Facility, ServiceStatusReport
from app.models.subsidy import SubsidyConfirmation, SubsidyDistribution
from app.models.suggestion import Suggestion
from app.models.user import User
from app.models.vault import CitizenVault

__all__ = [
    "Alert",
    "Area",
    "Asset",
    "AssetReport",
    "AuditLog",
    "CitizenVault",
    "Complaint",
    "ComplaintAction",
    "ComplaintVerification",
    "EmergencyReport",
    "Establishment",
    "Evidence",
    "Facility",
    "GuestRegisterSubmission",
    "LandDispute",
    "LocalContract",
    "Project",
    "ProjectFeedback",
    "ProjectMilestone",
    "ProofOfLifeCheck",
    "ServiceStatusReport",
    "SLAPause",
    "SubsidyConfirmation",
    "SubsidyDistribution",
    "Suggestion",
    "User",
]

```

## `app/models/alert.py`

```python
"""AI / rule-engine alerts (Section 10).

The AI layer only issues alerts — every alert is an invitation to review,
never an accusation. Authorised officers review evidence and issue written
decisions (principle 4).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import AlertSeverity, AlertStatus, AlertType
from app.db.base import Base, TimestampMixin


class Alert(TimestampMixin, Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_type: Mapped[AlertType] = mapped_column(index=True)
    severity: Mapped[AlertSeverity] = mapped_column(default=AlertSeverity.SOFT, index=True)
    status: Mapped[AlertStatus] = mapped_column(default=AlertStatus.OPEN, index=True)
    title: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    entity: Mapped[str] = mapped_column(String(60), index=True)   # "project", "complaint"…
    entity_id: Mapped[int | None] = mapped_column(Integer, index=True)
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"), index=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)  # model confidence if AI
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str] = mapped_column(Text, default="")  # written human decision

```

## `app/models/area.py`

```python
"""Five levels: Village/Mtaa → Ward → Council → Region → National."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import AreaLevel
from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class Area(TimestampMixin, Base):
    __tablename__ = "areas"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    level: Mapped[AreaLevel] = mapped_column(default=AreaLevel.VILLAGE, index=True)
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("areas.id"), nullable=True, index=True
    )

    parent: Mapped[Area | None] = relationship(remote_side="Area.id", back_populates="children")
    children: Mapped[list[Area]] = relationship(back_populates="parent")
    users: Mapped[list[User]] = relationship(back_populates="area")

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return f"{self.name} ({self.level})"

```

## `app/models/asset.py`

```python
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

```

## `app/models/audit.py`

```python
"""Hash-chained audit log. See app/core/hashchain.py for the chain logic."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AuditLog(Base):
    """Immutable append-only log: prev_hash + hash form a tamper-evident chain."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    actor: Mapped[str] = mapped_column(String(200))  # "role:full_name"
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity: Mapped[str] = mapped_column(String(60), index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, index=True)
    payload: Mapped[str] = mapped_column(Text, default="{}")  # JSON
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), index=True)

```

## `app/models/complaint.py`

```python
"""Complaint (ticket) lifecycle — four states + verification (Section 5).

A ticket is NEVER closed by a status change alone: citizen confirmation,
Village Truth Network (high-value cases) or an independent reviewer must
confirm. Non-response is never treated as satisfaction.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import Channel, ComplaintCategory, ComplaintStatus, Priority
from app.db.base import Base, TimestampMixin


class Complaint(TimestampMixin, Base):
    __tablename__ = "complaints"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True, index=True)  # PAS-YYYY-###### 
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[ComplaintCategory] = mapped_column(index=True)
    channel: Mapped[Channel] = mapped_column(default=Channel.PWA)
    priority: Mapped[Priority] = mapped_column(default=Priority.NORMAL, index=True)
    status: Mapped[ComplaintStatus] = mapped_column(
        default=ComplaintStatus.RECEIVED, index=True
    )

    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    vault_ref: Mapped[str | None] = mapped_column(String(32), nullable=True)  # PII stays in vault
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False)
    routed_to: Mapped[str | None] = mapped_column(String(120))  # auto-routing target

    # Ownership: single owner, single action, single deadline (Section 5)
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # SLA bookkeeping: gross time and net time (pauses excluded)
    clock_paused: Mapped[bool] = mapped_column(Boolean, default=False)
    paused_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    gross_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verification_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    independent_review_due: Mapped[bool] = mapped_column(Boolean, default=False)
    reopen_count: Mapped[int] = mapped_column(Integer, default=0)

    actions: Mapped[list[ComplaintAction]] = relationship(
        back_populates="complaint", cascade="all, delete-orphan"
    )
    verifications: Mapped[list[ComplaintVerification]] = relationship(
        back_populates="complaint", cascade="all, delete-orphan"
    )
    pauses: Mapped[list[SLAPause]] = relationship(
        back_populates="complaint", cascade="all, delete-orphan"
    )


class ComplaintAction(TimestampMixin, Base):
    """Actions carry date, source and responsible person (Section 5)."""

    __tablename__ = "complaint_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(
        ForeignKey("complaints.id"), index=True
    )
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    actor_name: Mapped[str] = mapped_column(String(160))
    action: Mapped[str] = mapped_column(String(40))  # ASSIGN/COMMENT/SUBMIT_OUTCOME/…
    note: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str | None] = mapped_column(Text)  # BLOCKED / pause requires written reason
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    complaint: Mapped[Complaint] = relationship(back_populates="actions")


class ComplaintVerification(TimestampMixin, Base):
    __tablename__ = "complaint_verifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(
        ForeignKey("complaints.id"), index=True
    )
    method: Mapped[str] = mapped_column(String(40))  # VerificationMethod value
    verified_by_name: Mapped[str] = mapped_column(String(160), default="")
    confirmed: Mapped[bool] = mapped_column(Boolean)
    notes: Mapped[str] = mapped_column(Text, default="")

    complaint: Mapped[Complaint] = relationship(back_populates="verifications")


class SLAPause(TimestampMixin, Base):
    """Pausing the clock requires a written reason and a supervisor ≠ owner."""

    __tablename__ = "sla_pauses"

    id: Mapped[int] = mapped_column(primary_key=True)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text)
    approved_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    complaint: Mapped[Complaint] = relationship(back_populates="pauses")

```

## `app/models/contract.py`

```python
"""Local small contract & tender notices (Section 6C.7)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Boolean, Date, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import TransparencyLevel
from app.db.base import Base, TimestampMixin


class LocalContract(TimestampMixin, Base):
    __tablename__ = "local_contracts"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    contractor: Mapped[str] = mapped_column(String(160))
    amount: Mapped[float] = mapped_column(Float, default=0.0)  # TSh
    scope: Mapped[str] = mapped_column(Text, default="")
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    awarded_at: Mapped[date] = mapped_column(Date)
    duration_days: Mapped[int] = mapped_column(Integer, default=30)
    transparency_level: Mapped[TransparencyLevel] = mapped_column(
        default=TransparencyLevel.L1_INTERNAL
    )
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False)

```

## `app/models/emergency.py`

```python
"""Rapid emergency & disaster channel (Section 6C.5)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import EmergencyStatus, EmergencyType
from app.db.base import Base, TimestampMixin


class EmergencyReport(TimestampMixin, Base):
    __tablename__ = "emergency_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    emergency_type: Mapped[EmergencyType]
    description: Mapped[str] = mapped_column(Text, default="")
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    image_evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    reported_by_name: Mapped[str] = mapped_column(String(160), default="Mwananchi")
    status: Mapped[EmergencyStatus] = mapped_column(
        default=EmergencyStatus.OPEN, index=True
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

```

## `app/models/evidence.py`

```python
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

```

## `app/models/guest_register.py`

```python
"""Guest-house security registers (Section 6B) — daily photo of the paper
register (kitabu cha wageni) via WhatsApp → timestamped, hashed archive at
ward police level. The paper register remains valid."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Date, Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class Establishment(TimestampMixin, Base):
    """A guest house / lodge / rest house registered to submit daily photos."""

    __tablename__ = "establishments"
    __table_args__ = (UniqueConstraint("phone", "ward_id", name="uq_phone_ward"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(32), index=True)  # registered sender number
    ward_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)


class GuestRegisterSubmission(TimestampMixin, Base):
    __tablename__ = "guest_register_submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    establishment_id: Mapped[int] = mapped_column(
        ForeignKey("establishments.id"), index=True
    )
    register_date: Mapped[date] = mapped_column(Date, index=True)
    image_hash: Mapped[str] = mapped_column(String(64))  # SHA-256 of the photo
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    routed_ward_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)

```

## `app/models/land_dispute.py`

```python
"""Early land & boundary dispute logging (Section 6C.6).

The record does not decide ownership; it creates an official timestamped
entry so the matter cannot later be denied or forgotten.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import LandDisputeStatus
from app.db.base import Base, TimestampMixin


class LandDispute(TimestampMixin, Base):
    __tablename__ = "land_disputes"

    id: Mapped[int] = mapped_column(primary_key=True)
    description: Mapped[str] = mapped_column(Text)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    image_evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    filed_by_name: Mapped[str] = mapped_column(String(160), default="Mwananchi")
    status: Mapped[LandDisputeStatus] = mapped_column(
        default=LandDisputeStatus.LOGGED, index=True
    )
    referred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

```

## `app/models/project.py`

```python
"""Project transparency loop (Section 7): plan → budget → expenditure →
geo-tagged evidence → citizen feedback → Proof-of-Life."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import ProjectStatus, TransparencyLevel
from app.db.base import Base, TimestampMixin


class Project(TimestampMixin, Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # PlanRep link
    name: Mapped[str] = mapped_column(String(200))
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    status: Mapped[ProjectStatus] = mapped_column(default=ProjectStatus.PLANNED, index=True)

    budget: Mapped[float] = mapped_column(Float, default=0.0)          # TSh
    expenditure: Mapped[float] = mapped_column(Float, default=0.0)     # TSh (FFARS/GePG)
    funding_source: Mapped[str] = mapped_column(String(160), default="")

    # Money vs work matching (Section 7.2)
    physical_progress: Mapped[float] = mapped_column(Float, default=0.0)  # verified %

    contractor: Mapped[str] = mapped_column(String(160), default="")
    responsible_officer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    planned_completion: Mapped[date | None] = mapped_column(Date)
    last_verification_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    transparency_level: Mapped[TransparencyLevel] = mapped_column(
        default=TransparencyLevel.L1_INTERNAL
    )

    milestones: Mapped[list[ProjectMilestone]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    feedbacks: Mapped[list[ProjectFeedback]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    proof_of_life_checks: Mapped[list[ProofOfLifeCheck]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class ProjectMilestone(TimestampMixin, Base):
    __tablename__ = "project_milestones"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    due_date: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    progress_at_completion: Mapped[float | None] = mapped_column(Float)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))

    project: Mapped[Project] = relationship(back_populates="milestones")


class ProjectFeedback(TimestampMixin, Base):
    """Structured citizen feedback linked to a project (Section 7.4)."""

    __tablename__ = "project_feedbacks"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)  # 1–5
    comment: Mapped[str] = mapped_column(Text, default="")
    submitted_by_name: Mapped[str] = mapped_column(String(160), default="Mwananchi")

    project: Mapped[Project] = relationship(back_populates="feedbacks")


class ProofOfLifeCheck(TimestampMixin, Base):
    """Random short citizen check 6–12 months after handover (Section 7.3)."""

    __tablename__ = "proof_of_life_checks"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    still_working: Mapped[bool] = mapped_column(Boolean, default=True)
    respondents: Mapped[int] = mapped_column(Integer, default=1)
    note: Mapped[str] = mapped_column(Text, default="")

    project: Mapped[Project] = relationship(back_populates="proof_of_life_checks")

```

## `app/models/service_status.py`

```python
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

```

## `app/models/subsidy.py`

```python
"""Subsidy, input & relief distribution tracking (Section 6C.3)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import SubsidyType
from app.db.base import Base, TimestampMixin


class SubsidyDistribution(TimestampMixin, Base):
    __tablename__ = "subsidy_distributions"

    id: Mapped[int] = mapped_column(primary_key=True)
    program: Mapped[str] = mapped_column(String(160))
    subsidy_type: Mapped[SubsidyType]
    item: Mapped[str] = mapped_column(String(160), default="")
    quantity: Mapped[float] = mapped_column(Float, default=0.0)
    recipients_planned: Mapped[int] = mapped_column(Integer, default=0)
    recipients_reported: Mapped[int] = mapped_column(Integer, default=0)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    officer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    list_evidence_id: Mapped[int | None] = mapped_column(ForeignKey("evidence.id"))
    distributed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    confirmations: Mapped[list[SubsidyConfirmation]] = relationship(
        back_populates="distribution", cascade="all, delete-orphan"
    )


class SubsidyConfirmation(TimestampMixin, Base):
    """Beneficiary confirms receipt via WhatsApp/USSD reply."""

    __tablename__ = "subsidy_confirmations"

    id: Mapped[int] = mapped_column(primary_key=True)
    distribution_id: Mapped[int] = mapped_column(
        ForeignKey("subsidy_distributions.id"), index=True
    )
    beneficiary_ref: Mapped[str | None] = mapped_column(String(32))  # vault ref if identified
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    channel: Mapped[str] = mapped_column(String(16), default="WHATSAPP")
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    distribution: Mapped[SubsidyDistribution] = relationship(back_populates="confirmations")

```

## `app/models/suggestion.py`

```python
"""Positive suggestions & local innovations (Section 6C.8).

Ideas that are adopted and verified earn recognition through Integrity
Points — the system is not only a channel for problems.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.types import SuggestionStatus
from app.db.base import Base, TimestampMixin


class Suggestion(TimestampMixin, Base):
    __tablename__ = "suggestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    area_id: Mapped[int] = mapped_column(ForeignKey("areas.id"), index=True)
    submitted_by_name: Mapped[str] = mapped_column(String(160), default="Mwananchi")
    submitted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    status: Mapped[SuggestionStatus] = mapped_column(
        default=SuggestionStatus.SUBMITTED, index=True
    )
    adopted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    integrity_points_awarded: Mapped[int] = mapped_column(Integer, default=0)

```

## `app/models/user.py`

```python
"""System users and their role in the accountability chain."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.types import UserRole
from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.area import Area


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True)  # +2557xxxxxxxx
    role: Mapped[UserRole] = mapped_column(default=UserRole.CITIZEN, index=True)
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"), index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    integrity_points: Mapped[int] = mapped_column(Integer, default=0)  # Section 0: incentives

    area: Mapped[Area | None] = relationship(back_populates="users")

```

## `app/models/vault.py`

```python
"""Encrypted citizen PII (vault). Complaints hold only the reference."""

from sqlalchemy import LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class CitizenVault(TimestampMixin, Base):
    __tablename__ = "citizen_vault"

    id: Mapped[int] = mapped_column(primary_key=True)
    vault_ref: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    encrypted_name: Mapped[bytes] = mapped_column(LargeBinary)
    encrypted_phone: Mapped[bytes] = mapped_column(LargeBinary)

```

## `app/services/__init__.py`

```python
"""Domain services — business rules of the accountability framework."""

```

## `app/services/alerts.py`

```python
"""Predictive radar (Section 10): rule-based detectors that generate alerts.

"AI issues alerts; humans decide." Detectors here are deterministic rules;
an ML layer can be plugged in later behind the same Alert model. Every alert
carries entity, date and confidence and must be reviewed by a human before it
drives any action.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hashchain import record_audit
from app.core.types import AlertSeverity, AlertStatus, AlertType, AreaLevel
from app.models.alert import Alert
from app.models.area import Area
from app.models.complaint import Complaint, ComplaintStatus
from app.models.guest_register import Establishment, GuestRegisterSubmission
from app.models.project import Project
from app.models.subsidy import SubsidyDistribution
from app.services.complaints import utcnow


def _exists(db: Session, alert_type: AlertType, entity: str, entity_id: int | None) -> bool:
    q = select(Alert.id).where(
        Alert.alert_type == alert_type,
        Alert.entity == entity,
        Alert.entity_id == entity_id,
        Alert.status != AlertStatus.DISMISSED,
    )
    return db.scalar(q) is not None


def detect_money_work_mismatches(db: Session, now: datetime | None = None) -> list[Alert]:
    """Sweep all ongoing projects for money-vs-work gaps (Section 7.2).

    The same rule also runs immediately on every progress/expenditure update;
    this sweep catches projects created by imports (PlanRep/FFARS sync).
    """
    from app.services.projects import money_work_gap, spend_pct

    now = now or utcnow()
    created: list[Alert] = []
    projects = db.scalars(select(Project)).all()
    for project in projects:
        gap = money_work_gap(project)
        if gap < settings.money_work_gap_threshold or spend_pct(project) < 50:
            continue
        if _exists(db, AlertType.MONEY_WORK_MISMATCH, "project", project.id):
            continue
        alert = Alert(
            alert_type=AlertType.MONEY_WORK_MISMATCH,
            severity=AlertSeverity.RED,
            title=f"Fedha zikitangulia kazi: {project.name}",
            message=(
                f"Mradi {project.code}: {spend_pct(project)}% ya fedha imetumika "
                f"lakini {project.physical_progress}% pekee ya kazi imethibitishwa "
                f"(tofauti {gap} points). Huu ni mwaliko wa ukaguzi, sio shtaka — "
                "jukumu la wataalamu husika."
            ),
            entity="project",
            entity_id=project.id,
            area_id=project.area_id,
            detected_at=now,
        )
        db.add(alert)
        created.append(alert)
    return created


def detect_silent_areas(db: Session, now: datetime | None = None) -> list[Alert]:
    """Silent Period Detection (7.5): villages that normally report go quiet."""
    now = now or utcnow()
    cutoff = now - timedelta(days=settings.silent_area_days)
    created: list[Alert] = []
    villages = db.scalars(select(Area).where(Area.level == AreaLevel.VILLAGE)).all()
    for village in villages:
        last_activity = db.scalar(
            select(func.max(Complaint.updated_at)).where(Complaint.area_id == village.id)
        )
        if last_activity is None:
            continue  # never reported — not "gone quiet"
        if last_activity.tzinfo is None:
            last_activity = last_activity.replace(tzinfo=UTC)
        if last_activity < cutoff and not _exists(
            db, AlertType.SILENT_AREA, "area", village.id
        ):
            alert = Alert(
                alert_type=AlertType.SILENT_AREA,
                severity=AlertSeverity.SOFT,
                title=f"Kijiji {village.name} kimenyama",
                message=(
                    f"Kijiji {village.name} hakijaripoti tangu "
                    f"{last_activity.date().isoformat()} (zaidi ya siku "
                    f"{settings.silent_area_days}). Inahitaji kuangaliwa kwa ukarimu — "
                    "labda kuna tatizo la uwezo (data bundles, mafunzo)."
                ),
                entity="area",
                entity_id=village.id,
                area_id=village.id,
                detected_at=now,
            )
            db.add(alert)
            created.append(alert)
    return created


def detect_sla_breaches(db: Session, now: datetime | None = None) -> list[Alert]:
    """Open tickets past their SLA window (day 15+ → national bottleneck)."""
    now = now or utcnow()
    created: list[Alert] = []
    open_states = [ComplaintStatus.RECEIVED, ComplaintStatus.IN_PROGRESS,
                   ComplaintStatus.PENDING_VERIFICATION, ComplaintStatus.REOPENED]
    tickets = db.scalars(
        select(Complaint).where(Complaint.status.in_(open_states),
                                Complaint.deadline_at.is_not(None),
                                Complaint.deadline_at < now)
    ).all()
    for c in tickets:
        overdue_days = (now - c.deadline_at).days if c.deadline_at else 0
        if overdue_days < 1:
            continue
        if _exists(db, AlertType.SLA_BREACH, "complaint", c.id):
            continue
        severity = AlertSeverity.RED if overdue_days >= 15 else AlertSeverity.SOFT
        alert = Alert(
            alert_type=AlertType.SLA_BREACH,
            severity=severity,
            title=f"Tiketi {c.reference} imepita SLA (siku {overdue_days})",
            message=(
                f"Tiketi {c.reference} ({c.title[:80]}) imepitwa deadline "
                f"{c.deadline_at.date().isoformat()} kwa siku {overdue_days}. "
                "Bottleneck radar: tathmini uwezo na njia ya ufumbuzi."
            ),
            entity="complaint",
            entity_id=c.id,
            area_id=c.area_id,
            detected_at=now,
        )
        db.add(alert)
        created.append(alert)
    return created


def detect_subsidy_gaps(db: Session, now: datetime | None = None) -> list[Alert]:
    """Distribution vs confirmed receipt gap ≥ threshold (Section 6C.3)."""
    now = now or utcnow()
    created: list[Alert] = []
    distributions = db.scalars(select(SubsidyDistribution)).all()
    for d in distributions:
        if d.recipients_reported <= 0:
            continue
        confirmed = sum(1 for c in d.confirmations if c.confirmed)
        confirmed_pct = round(confirmed / d.recipients_reported * 100.0, 1)
        gap_pct = round(100.0 - confirmed_pct, 1)
        if gap_pct >= settings.subsidy_gap_alert_pct and not _exists(
            db, AlertType.SUBSIDY_GAP, "subsidy_distribution", d.id
        ):
            alert = Alert(
                alert_type=AlertType.SUBSIDY_GAP,
                severity=AlertSeverity.RED,
                title=f"Tofauti kubwa kwenye {d.program}",
                message=(
                    f"{d.program}: walioripotiwa {d.recipients_reported} "
                    f"wakati waliyathibitisha ni {confirmed} "
                    f"(tofauti {gap_pct}% ≥ {settings.subsidy_gap_alert_pct}%). "
                    "Mwaliko wa ukaguzi — sio shtaka."
                ),
                entity="subsidy_distribution",
                entity_id=d.id,
                area_id=d.area_id,
                detected_at=now,
            )
            db.add(alert)
            created.append(alert)
    return created


def detect_missing_registers(db: Session, on_date: date | None = None) -> list[Alert]:
    """Guest houses that did not submit the daily register photo (Section 6B)."""
    on_date = on_date or utcnow().date()
    created: list[Alert] = []
    establishments = db.scalars(select(Establishment)).all()
    submitted_ids = set(
        db.scalars(
            select(GuestRegisterSubmission.establishment_id).where(
                GuestRegisterSubmission.register_date == on_date
            )
        ).all()
    )
    for est in establishments:
        if est.id in submitted_ids:
            continue
        if _exists(db, AlertType.MISSING_REGISTER, "establishment", est.id):
            continue
        ward = db.get(Area, est.ward_id)
        alert = Alert(
            alert_type=AlertType.MISSING_REGISTER,
            severity=AlertSeverity.SOFT,
            title=f"Kitabu cha wageni hajatumizi: {est.name}",
            message=(
                f"{est.name} (simu {est.phone}) hawajatuma picha ya kitabu cha wageni "
                f"ya tarehe {on_date.isoformat()}. Kituo cha polisi "
                f"{ward.name if ward else ''} kiangalie kwa upole — soft alert."
            ),
            entity="establishment",
            entity_id=est.id,
            area_id=est.ward_id,
            detected_at=utcnow(),
        )
        db.add(alert)
        created.append(alert)
    return created


def run_detection(db: Session) -> dict[str, int]:
    """Run all detectors. Designed to be called by a scheduler/cron job."""
    created: list[Alert] = []
    created += detect_silent_areas(db)
    created += detect_sla_breaches(db)
    created += detect_subsidy_gaps(db)
    created += detect_missing_registers(db)
    created += detect_money_work_mismatches(db)
    if created:
        record_audit(
            db,
            actor="system:radar",
            action="DETECTION_RUN",
            entity="alert",
            payload={"created": len(created)},
        )
        db.commit()
    return {
        "silent_areas": sum(1 for a in created if a.alert_type == AlertType.SILENT_AREA),
        "sla_breaches": sum(1 for a in created if a.alert_type == AlertType.SLA_BREACH),
        "subsidy_gaps": sum(1 for a in created if a.alert_type == AlertType.SUBSIDY_GAP),
        "missing_registers": sum(
            1 for a in created if a.alert_type == AlertType.MISSING_REGISTER
        ),
        "money_work_mismatches": sum(
            1 for a in created if a.alert_type == AlertType.MONEY_WORK_MISMATCH
        ),
        "total_created": len(created),
    }

```

## `app/services/areas.py`

```python
"""Area helpers: hierarchy traversal and role-based visibility."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.types import AREA_LEVEL_NUMBER, AreaLevel, UserRole
from app.models.area import Area
from app.models.user import User


def subtree_ids(db: Session, area_id: int) -> set[int]:
    """All IDs in the area subtree (BFS). A user sees their subtree only."""
    ids = {area_id}
    frontier = [area_id]
    while frontier:
        children = db.scalars(
            select(Area.id).where(Area.parent_id.in_(frontier))
        ).all()
        frontier = [cid for cid in children if cid not in ids]
        ids.update(frontier)
    return ids


def visible_area_ids(db: Session, user: User) -> set[int] | None:
    """None → sees everything (national command centre / auditors)."""
    if user.role in (UserRole.NATIONAL_OFFICER, UserRole.AUDITOR, UserRole.ADMIN):
        return None
    if user.area_id is None:
        return set()
    return subtree_ids(db, user.area_id)


def min_level_of(user: User) -> int:
    """Numeric level of the user's area (1=village … 5=national)."""
    if user.role in (UserRole.NATIONAL_OFFICER, UserRole.AUDITOR, UserRole.ADMIN):
        return AREA_LEVEL_NUMBER[AreaLevel.NATIONAL]
    if user.area_id is None:
        return 0
    area = db_area_level(user)
    return AREA_LEVEL_NUMBER.get(area, 0) if area else 0


def db_area_level(user: User) -> AreaLevel | None:
    """Level of the user's own area (lazy — requires the area to be loaded)."""
    return user.area.level if user.area is not None else None


def ensure_level_at_least(user: User, minimum: int) -> bool:
    return min_level_of(user) >= minimum

```

## `app/services/complaints.py`

```python
"""Complaint (ticket) workflow — the verified-closure core (Section 5).

Rules enforced here:
* A ticket is never closed by a status change alone — a verification record
  (citizen, Village Truth Network or independent reviewer) is required.
* Non-response is never treated as satisfaction: 14 days after the outcome was
  submitted, the case moves to an independent reviewer.
* High-value cases (HIGH priority) close only with Village Truth Network or
  independent reviewer confirmation.
* Pausing the SLA clock requires a written reason and a supervisor who is not
  the ticket owner; both gross and net time are kept.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hashchain import record_audit
from app.core.types import (
    CATEGORY_ROUTING,
    AlertSeverity,
    AlertType,
    Channel,
    ComplaintCategory,
    ComplaintStatus,
    Priority,
    VerificationMethod,
)
from app.models.alert import Alert
from app.models.complaint import Complaint, ComplaintAction, SLAPause
from app.models.user import User

OPEN_STATES = (ComplaintStatus.RECEIVED, ComplaintStatus.IN_PROGRESS, ComplaintStatus.REOPENED)


def utcnow() -> datetime:
    return datetime.now(UTC)


def next_reference(db: Session) -> str:
    year = utcnow().year
    count = len(db.query(Complaint).all())
    return f"PAS-{year}-{count + 1:06d}"


def resolution_deadline(priority: Priority, start: datetime) -> datetime:
    days = {
        Priority.EMERGENCY: settings.resolution_sla_days_emergency,
        Priority.HIGH: settings.resolution_sla_days_high,
    }.get(priority, settings.resolution_sla_days_normal)
    return start + timedelta(days=days)


def create_complaint(
    db: Session,
    *,
    title: str,
    description: str,
    category: ComplaintCategory,
    area_id: int,
    channel: Channel,
    priority: Priority = Priority.NORMAL,
    vault_ref: str | None = None,
    is_anonymous: bool = False,
    actor: str = "system:intake",
) -> Complaint:
    """Intake: reference issued, routed by category, deadline set by priority."""
    complaint = Complaint(
        reference=next_reference(db),
        title=title,
        description=description,
        category=category,
        channel=channel,
        priority=priority,
        status=ComplaintStatus.RECEIVED,
        area_id=area_id,
        vault_ref=vault_ref,
        is_anonymous=is_anonymous,
        routed_to=CATEGORY_ROUTING.get(category),
        deadline_at=resolution_deadline(priority, utcnow()),
    )
    db.add(complaint)
    db.flush()
    record_audit(
        db,
        actor=actor,
        action="COMPLAINT_RECEIVED",
        entity="complaint",
        entity_id=complaint.id,
        payload={"reference": complaint.reference, "category": category, "area_id": area_id},
    )
    db.commit()
    return complaint


def log_action(
    db: Session,
    complaint: Complaint,
    *,
    actor: User | None,
    action: str,
    note: str = "",
    reason: str | None = None,
    deadline_at: datetime | None = None,
) -> ComplaintAction:
    entry = ComplaintAction(
        complaint_id=complaint.id,
        actor_id=actor.id if actor else None,
        actor_name=actor.full_name if actor else "Mfumo",
        action=action,
        note=note,
        reason=reason,
        deadline_at=deadline_at,
    )
    db.add(entry)
    return entry


def assign(
    db: Session, complaint: Complaint, owner: User, actor: User, deadline_at: datetime | None = None
) -> Complaint:
    """Single owner, single action, single deadline → IN_PROGRESS."""
    if complaint.status not in OPEN_STATES:
        raise ValueError("Tiketi imefungwa; fungua upya kwanza (reopen).")
    complaint.assigned_to_id = owner.id
    complaint.status = ComplaintStatus.IN_PROGRESS
    complaint.deadline_at = deadline_at or (
        resolution_deadline(complaint.priority, utcnow())
    )
    if complaint.first_response_at is None:
        complaint.first_response_at = utcnow()  # first response ≠ resolution
    log_action(db, complaint, actor=actor, action="ASSIGN", note=f"Owner: {owner.full_name}",
               deadline_at=complaint.deadline_at)
    record_audit(db, actor=f"{actor.role}:{actor.full_name}", action="COMPLAINT_ASSIGNED",
                 entity="complaint", entity_id=complaint.id,
                 payload={"owner": owner.full_name, "status": complaint.status.value})
    db.commit()
    return complaint


def submit_outcome(db: Session, complaint: Complaint, actor: User, outcome: str) -> Complaint:
    """Outcome submitted → PENDING_VERIFICATION (never closed directly)."""
    if complaint.status != ComplaintStatus.IN_PROGRESS:
        raise ValueError("Tiketi haitawi kufungwa bila mmiliki (assign kwanza).")
    complaint.status = ComplaintStatus.PENDING_VERIFICATION
    complaint.verification_deadline_at = utcnow() + timedelta(
        days=settings.verification_timeout_days
    )
    log_action(db, complaint, actor=actor, action="SUBMIT_OUTCOME", note=outcome)
    record_audit(db, actor=f"{actor.role}:{actor.full_name}", action="OUTCOME_SUBMITTED",
                 entity="complaint", entity_id=complaint.id, payload={"outcome": outcome[:200]})
    db.commit()
    return complaint


def verify(
    db: Session,
    complaint: Complaint,
    *,
    method: VerificationMethod,
    confirmed: bool,
    verifier_name: str,
    notes: str = "",
) -> Complaint:
    """Verification decides closure. Rejected outcomes go back to IN_PROGRESS."""
    from app.models.complaint import ComplaintVerification

    if complaint.status != ComplaintStatus.PENDING_VERIFICATION:
        raise ValueError("Hali sio PENDING_VERIFICATION.")

    if (
        confirmed
        and settings.village_truth_required
        and complaint.priority == Priority.HIGH
        and method in (VerificationMethod.CITIZEN,)
    ):
        raise ValueError(
            "Kesi za thamani kubwa (HIGH) hufungwa na Village Truth Network "
            "au independent reviewer tu — sio uthibitisho wa mzazi pekeake."
        )

    db.add(
        ComplaintVerification(
            complaint_id=complaint.id,
            method=method.value,
            verified_by_name=verifier_name,
            confirmed=confirmed,
            notes=notes,
        )
    )
    if confirmed:
        now = utcnow()
        complaint.status = ComplaintStatus.CLOSED_VERIFIED
        complaint.closed_at = now
        start = complaint.created_at or now
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        complaint.gross_seconds = (now - start).total_seconds()
        complaint.net_seconds = complaint.gross_seconds - complaint.paused_seconds
    else:
        complaint.status = ComplaintStatus.IN_PROGRESS
    record_audit(
        db,
        actor=f"verify:{verifier_name}",
        action="VERIFIED" if confirmed else "VERIFICATION_REJECTED",
        entity="complaint",
        entity_id=complaint.id,
        payload={"method": method.value, "notes": notes[:200]},
    )
    db.commit()
    return complaint


def reopen(db: Session, complaint: Complaint, actor: User, reason: str) -> Complaint:
    """Reopening possible for cause; history retained."""
    if complaint.status != ComplaintStatus.CLOSED_VERIFIED:
        raise ValueError("Tiketi haijafungwa; haitawi kufunguliwa upya.")
    complaint.status = ComplaintStatus.REOPENED
    complaint.reopen_count += 1
    complaint.closed_at = None
    complaint.verification_deadline_at = None
    complaint.independent_review_due = False
    complaint.deadline_at = resolution_deadline(complaint.priority, utcnow())
    log_action(db, complaint, actor=actor, action="REOPEN", reason=reason)
    record_audit(db, actor=f"{actor.role}:{actor.full_name}", action="COMPLAINT_REOPENED",
                 entity="complaint", entity_id=complaint.id, payload={"reason": reason})
    db.commit()
    return complaint


def pause_clock(db: Session, complaint: Complaint, supervisor: User, reason: str) -> Complaint:
    """Pause requires written reason + a supervisor different from the owner."""
    if complaint.clock_paused:
        raise ValueError("Saa imekwisha simamishwa.")
    if supervisor.id == complaint.assigned_to_id:
        raise ValueError("Supervisor lazima awe tofauti na mmiliki wa tiketi.")
    db.add(
        SLAPause(
            complaint_id=complaint.id,
            started_at=utcnow(),
            reason=reason,
            approved_by_id=supervisor.id,
        )
    )
    complaint.clock_paused = True
    log_action(db, complaint, actor=supervisor, action="PAUSE_CLOCK", reason=reason)
    record_audit(db, actor=f"{supervisor.role}:{supervisor.full_name}", action="CLOCK_PAUSED",
                 entity="complaint", entity_id=complaint.id, payload={"reason": reason})
    db.commit()
    return complaint


def resume_clock(db: Session, complaint: Complaint, actor: User) -> Complaint:
    if not complaint.clock_paused:
        raise ValueError("Saa haijasimamishwa.")
    pause = (
        db.query(SLAPause)
        .filter(SLAPause.complaint_id == complaint.id, SLAPause.ended_at.is_(None))
        .order_by(SLAPause.id.desc())
        .first()
    )
    if pause:
        ended = utcnow()
        started = pause.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        pause.ended_at = ended
        complaint.paused_seconds += (ended - started).total_seconds()
    complaint.clock_paused = False
    log_action(db, complaint, actor=actor, action="RESUME_CLOCK")
    record_audit(db, actor=f"{actor.role}:{actor.full_name}", action="CLOCK_RESUMED",
                 entity="complaint", entity_id=complaint.id)
    db.commit()
    return complaint


def elapsed_net_seconds(complaint: Complaint) -> float:
    """Gross minus paused; live value for open tickets."""
    now = utcnow()
    start = complaint.created_at or now
    if start.tzinfo is None:
        start = start.replace(tzinfo=UTC)
    gross = (now - start).total_seconds()
    live_pause = 0.0
    if complaint.clock_paused:
        # approximated at service level by the caller if needed
        live_pause = 0.0
    return max(gross - complaint.paused_seconds - live_pause, 0.0)


def process_verification_timeouts(db: Session) -> list[Complaint]:
    """14 days without verification → independent reviewer (never auto-closed).

    Run periodically (cron / scheduler); exposed as an API endpoint.
    """
    cutoff = utcnow() - timedelta(days=settings.verification_timeout_days)
    stuck = db.scalars(
        select(Complaint).where(
            Complaint.status == ComplaintStatus.PENDING_VERIFICATION,
            Complaint.independent_review_due.is_(False),
            Complaint.verification_deadline_at.is_not(None),
            Complaint.verification_deadline_at < cutoff,
        )
    ).all()
    for complaint in stuck:
        complaint.independent_review_due = True
        db.add(
            Alert(
                alert_type=AlertType.VERIFICATION_TIMEOUT,
                severity=AlertSeverity.SOFT,
                title=f"Uthibitisho umepita siku {settings.verification_timeout_days}",
                message=(
                    f"Tiketi {complaint.reference} imepitwa muda wa uthibitisho; "
                    "imeturnishwa kwa independent reviewer. Haitafungwa kimya."
                ),
                entity="complaint",
                entity_id=complaint.id,
                area_id=complaint.area_id,
                detected_at=utcnow(),
            )
        )
        record_audit(db, actor="system:scheduler", action="VERIFICATION_TIMEOUT",
                     entity="complaint", entity_id=complaint.id,
                     payload={"reference": complaint.reference})
    if stuck:
        db.commit()
    return list(stuck)

```

## `app/services/projects.py`

```python
"""Project transparency rules (Section 7): money vs work, evidence standards,
anti-gaming controls."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hashchain import record_audit
from app.core.types import AlertSeverity, AlertType, EvidenceKind
from app.models.alert import Alert
from app.models.evidence import Evidence
from app.models.project import Project


def utcnow() -> datetime:
    return datetime.now(UTC)


def spend_pct(project: Project) -> float:
    if project.budget <= 0:
        return 0.0
    return round(project.expenditure / project.budget * 100.0, 2)


def money_work_gap(project: Project) -> float:
    """Positive gap = money ahead of verified work (Section 7.2)."""
    return round(spend_pct(project) - project.physical_progress, 2)


def check_money_work(db: Session, project: Project) -> Alert | None:
    """E.g. 80% spent but 30% verified progress → red-flag review.

    This is an invitation to review, not an accusation (principle 7).
    """
    gap = money_work_gap(project)
    if gap >= settings.money_work_gap_threshold and spend_pct(project) >= 50:
        alert = Alert(
            alert_type=AlertType.MONEY_WORK_MISMATCH,
            severity=AlertSeverity.RED,
            title=f"-fedha zikitangulia kazi: {project.name}",
            message=(
                f"Mradi {project.code}: {spend_pct(project)}% ya fedha imetumika "
                f"lakini {project.physical_progress}% pekee ya kazi imethibitishwa "
                f"(tofauti {gap} points). Huu ni mwaliko wa ukaguzi, sio shtaka — "
                "jukumu la wataalamu husika."
            ),
            entity="project",
            entity_id=project.id,
            area_id=project.area_id,
            detected_at=utcnow(),
        )
        db.add(alert)
        db.flush()
        record_audit(db, actor="system:rules", action="MONEY_WORK_ALERT",
                     entity="project", entity_id=project.id,
                     payload={"gap": gap, "spent_pct": spend_pct(project),
                              "progress": project.physical_progress})
        db.commit()
        return alert
    return None


def validate_evidence_fresh(evidence: Evidence) -> None:
    """Anti-gaming: evidence older than the window cannot support new claims."""
    if evidence.usable_until is None:
        return
    until = evidence.usable_until
    if until.tzinfo is None:
        until = until.replace(tzinfo=UTC)
    if until < utcnow():
        raise ValueError(
            f"Uthibitisho umepita muda (muda wa matumizi ulikuwa "
            f"{until.date().isoformat()}). Tuma picha mpya."
        )


def evidence_is_geo_tagged(evidence: Evidence) -> bool:
    return evidence.lat is not None and evidence.lon is not None


def require_progress_evidence(project: Project, evidence: Evidence) -> None:
    """Geo-tagged photo/video is mandatory for physical progress updates."""
    if evidence.kind not in (EvidenceKind.PHOTO, EvidenceKind.VIDEO):
        raise ValueError("Maendeleo ya kimwili yanahitaji picha/video.")
    if not evidence_is_geo_tagged(evidence):
        raise ValueError("Picha/video lazima iwe na GPS (lat/lon).")
    validate_evidence_fresh(evidence)


def set_new_evidence_window(evidence: Evidence) -> Evidence:
    evidence.usable_until = utcnow() + timedelta(days=settings.evidence_expiry_days)
    return evidence

```

## `docker-compose.yml`

```yaml
services:
  db:
    # PostgreSQL + PostGIS as specified in proposal Section 10.
    image: postgis/postgis:16-3.4
    environment:
      POSTGRES_USER: pas
      POSTGRES_PASSWORD: change-me
      POSTGRES_DB: pas
    volumes:
      - pas-db:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U pas -d pas"]
      interval: 5s
      timeout: 5s
      retries: 10
    ports:
      - "5432:5432"

  api:
    build: .
    depends_on:
      db:
        condition: service_healthy
    environment:
      ENV: production
      DEBUG: "false"
      AUTO_INIT_DB: "true"        # first boot convenience; switch to migrations later
      DATABASE_URL: "postgresql+psycopg://pas:change-me@db:5432/pas"
      JWT_SECRET: "${JWT_SECRET:-please-change-this-secret}"
      VAULT_ENCRYPTION_KEY: "${VAULT_ENCRYPTION_KEY:-}"
      WEBHOOK_SECRET: "${WEBHOOK_SECRET:-dev-webhook-secret}"
    ports:
      - "8000:8000"
    # Seed demo data on first boot (comment out for a clean production DB):
    # command: sh -c "python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000"

volumes:
  pas-db:

```

## `pyproject.toml`

```toml
[project]
name = "presidential-accountability-system"
version = "2.2.0"
description = "Reference implementation of the Presidential Accountability System v2.2 (United Republic of Tanzania) — one system, five levels, verified accountability."
readme = "README.md"
requires-python = ">=3.11"
license = { text = "MIT" }
authors = [{ name = "PAS Contributors" }]
keywords = ["accountability", "tanzania", "civic-tech", "fastapi", "governance"]
dependencies = [
    "fastapi>=0.115,<1.0",
    "uvicorn[standard]>=0.32",
    "sqlalchemy>=2.0,<3.0",
    "pydantic>=2.9,<3.0",
    "pydantic-settings>=2.6,<3.0",
    "pyjwt>=2.9,<3.0",
    "bcrypt>=4.1,<5.0",
    "cryptography>=43.0",
    "httpx>=0.27",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "ruff>=0.7",
]

[tool.setuptools.packages.find]
include = ["app*"]

[tool.ruff]
line-length = 100
target-version = "py311"

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]
ignore = ["B008"]  # FastAPI Depends() in defaults is idiomatic

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q"

```

## `requirements-dev.txt`

```text
-r requirements.txt
pytest>=8.0
ruff>=0.7

```

## `requirements.txt`

```text
fastapi>=0.115,<1.0
uvicorn[standard]>=0.32
sqlalchemy>=2.0,<3.0
pydantic>=2.9,<3.0
pydantic-settings>=2.6,<3.0
pyjwt>=2.9,<3.0
bcrypt>=4.1,<5.0
cryptography>=43.0
httpx>=0.27

```
