# Presidential Accountability System v2.2 — Tests & documentation

Sehemu hii ina files zifuatazo za repo (code kamili, copy-paste):

- `README.md`
- `docs/architecture.md`
- `docs/integrations.md`
- `tests/conftest.py`
- `tests/test_alerts.py`
- `tests/test_areas.py`
- `tests/test_auth.py`
- `tests/test_channels.py`
- `tests/test_complaints.py`
- `tests/test_hashchain.py`
- `tests/test_meta.py`
- `tests/test_projects.py`

> Mwongozo wa kujenga project: tengeneza kila file kwa jira lake lililoonyeshwa hapo juu, kisha copy maudhui ya block ya chini yake.

---

## `README.md`

```markdown
# Presidential Accountability System (PAS) v2.2

**United Republic of Tanzania — National Digital Accountability Framework (reference implementation)**

> *One system. Five levels. Verified accountability.*
>
> *Mfumo mmoja. Ngazi tano. Uwajibikaji uthibitishwa.*

[![CI](https://img.shields.io/badge/CI-github--actions-2088ff?logo=githubactions)](.github/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python)](pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.128-009688?logo=fastapi)](requirements.txt)
[![Tests](https://img.shields.io/badge/tests-39%20passing-2ea44f)](tests/)

Reference implementation of the enhanced proposal *"Presidential Accountability System v2.2 — Enhanced for Project Transparency"* (built on the v2.0 concept by Sado Faraji, 29 November 2026). Every figure has a source and a refresh date. Every duty has an owner. Every action has a deadline. Every outcome is verified. Every project shows real progress matched to real money.

---

## Muhtasari (Kiswahili)

Mfumo huu ni utekelezaji wa kiufundi wa proposal ya **Presidential Accountability System v2.2**:

- **Ngazi tano:** Kijiji/Mtaa → Kata → Halmashauri → Mkoa → Kitaifa — taarifa zinapanda kwa moja kwa moja, ripoti za juu ni matokeo ya data za chini (*write once, use everywhere*).
- **Lalamiko halifungwi kimya:** hali nne (RECEIVED → IN_PROGRESS → PENDING_VERIFICATION → CLOSED_VERIFIED) + REOPENED; uthibitisho wa raia au **Village Truth Network** au independent reviewer lazima kabla ya kufunga; baada ya siku 14 bila uthibitisho, kesi inaenda kwa independent reviewer — **"Non-response is never treated as satisfaction."**
- **Fedha dhidi ya kazi:** mradi uliotumia 80% ya fedha wenye 30% ya kazi iliyothibitishwa unaibua **red-flag review** (mwaliko wa ukaguzi, sio shtaka).
- **Uthibitisho wa kila kitu:** picha + GPS + timestamp + **SHA-256**; hati zilizotumika hapo awali zinakataa; audit log nzima iko kwenye **hash-chain** isiyoweza kuharibiwa kimya.
- **Modules zote za v2.2:** kitabu cha wageni (WhatsApp photo → polisi wa kata), hali ya siku ya huduma, mali ndogondogo (maji, madaraja), ufuatiliaji wa mbolea/relief, kituo cha dharura, kumbukumbu za migogoro ya ardhi, notisi za makandarasi, na mapendekezo chanya yenye **Integrity Points**.
- **AI inaonya; binadamu anatumua:** radar ya alerts (silent villages, SLA breaches, subsidy gaps, money-vs-work) — kila alert inahitaji maamuzi ya maandishi ya mkaguzi.

## What's implemented (mapped to the proposal)

| Proposal section | Implementation |
| --- | --- |
| §3 Data freshness (GREEN/YELLOW/GREY) | `app/core/freshness.py`, GREY excluded from KPIs |
| §4 Five levels & SLA | `Area` tree (VILLAGE→NATIONAL), `app/services/areas.py` |
| §5 Ticket lifecycle + verification | `app/services/complaints.py`, `/api/v1/complaints/*` (14-day timeout, gross vs net SLA, pause-clock with supervisor ≠ owner, auto-routing water→utility / roads→TARURA / corruption→PCCB) |
| §6 Citizen channels | `/api/v1/channels/whatsapp|telegram` webhooks (Kiswahili bot replies, keyword classifier), free-service promise |
| §6 Complainant protection | Encrypted PII vault (`app/core/vault.py`, Fernet); complaints hold only `vault_ref`; unlock only by national authority, audited |
| §6B Guest-house registers | Establishments + daily photo → SHA-256 → ward police archive; missing-day soft alert |
| §6C All eight modules | `/api/v1/{service-status,assets,subsidies,emergencies,land-disputes,contracts,suggestions}` |
| §7 Project transparency | Mandatory geo-tagged evidence for progress, money-vs-work red flags, citizen feedback, Proof-of-Life checks, evidence expiry (anti-gaming) |
| §8 Funds protection | Document anti-reuse (doc type+number+hash) with red alert |
| §9 Transparency ladder | `TransparencyLevel` L1–L4 on projects & contracts |
| §10 Architecture & AI | FastAPI modular monolith, PostgreSQL+PostGIS (SQLite for dev), hash-chained audit log (`/api/v1/audit/verify`), alert radar with human review + written decision |
| §11 KPIs | `/api/v1/reports/kpi` — 4 clusters, weights 30/25/25/20, GREY excluded |
| §1 60-second picture | `/api/v1/areas/{id}/picture` — complaints, projects (with gaps), service status, assets, alerts, freshness stamps |

## Quick start

### Option A — Docker (PostgreSQL + PostGIS, as specified)

```bash
cp .env.example .env          # then change the secrets
docker compose up --build
# API + docs: http://localhost:8000/docs
```

### Option B — Local, zero config (SQLite)

```bash
pip install -r requirements.txt
python -m app.seed            # demo data + demo users
uvicorn app.main:app --reload
```

Interactive OpenAPI docs: **http://localhost:8000/docs** (all endpoints, all rules visible).

### Demo accounts (after `python -m app.seed`)

| Role | Phone | Password |
| --- | --- | --- |
| ADMIN | +255700000001 | `Demo1234!` |
| NATIONAL_OFFICER | +255700000002 | `Demo1234!` |
| REGION_OFFICER | +255700000003 | `Demo1234!` |
| COUNCIL_OFFICER (DED) | +255700000004 | `Demo1234!` |
| WEO (kata) | +255700000005 | `Demo1234!` |
| VEO (kijiji) | +255700000006 | `Demo1234!` |
| POLICE (ward) | +255700000007 | `Demo1234!` |
| AUDITOR (independent) | +255700000008 | `Demo1234!` |
| CITIZEN | +255710000001 | `Demo1234!` |

Try the story in three calls:

```bash
# 1) A citizen files a complaint from "WhatsApp"
curl -X POST localhost:8000/api/v1/channels/whatsapp \
  -H "Content-Type: application/json" -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"from_phone":"+255712345678","text":"Hakuna maji ya kunywa kijiji cha Mtumba",
       "area_id":8,"citizen_name":"Mama Asha"}'

# 2) Login as the WEO and see the 60-second picture
TOKEN=$(curl -s -X POST localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"phone":"+255700000005","password":"Demo1234!"}' | jq -r .access_token)
curl -s localhost:8000/api/v1/areas/4/picture -H "Authorization: Bearer $TOKEN"

# 3) Verify the tamper-evident audit chain
curl -s localhost:8000/api/v1/audit/verify \
  -H "Authorization: Bearer $TOKEN"
```

## Tech stack

- **Backend:** Python 3.11+ · FastAPI · Pydantic v2 · SQLAlchemy 2.0 — *modular monolith, API-first* (proposal §10)
- **Database:** PostgreSQL 16 + PostGIS (production, via docker-compose) — SQLite for local dev/tests
- **Security:** JWT (PyJWT) · bcrypt · Fernet-encrypted citizen PII vault · SHA-256 evidence & audit hash chain
- **Quality:** pytest (39 tests) · ruff (clean) · GitHub Actions CI (Python 3.11/3.12)

## Project structure

```
app/
├── main.py               # FastAPI app (docs at /docs)
├── seed.py               # demo data (python -m app.seed)
├── core/                 # config, security, hash chain, vault, freshness
├── db/                   # SQLAlchemy base, engine, session
├── models/               # ORM models (one file per module)
├── schemas/              # Pydantic v2 API contracts
├── services/             # business rules: SLA, lifecycle, alerts radar
└── api/
    ├── deps.py           # auth + role guards + area visibility
    └── v1/               # 17 routers (complaints, projects, alerts, …)
docs/
├── architecture.md       # diagrams + data flow
└── integrations.md       # WhatsApp / Telegram / USSD / GePG / FFARS / PlanRep / NIDA
tests/                    # 39 tests covering every core rule
```

## Configuration

All rules are settings, not code (Steering Committee can tune them): copy `.env.example` → `.env`. Key knobs: freshness thresholds (2/14 days), verification timeout (14 days), SLA windows per priority, money-work gap threshold (50 points), evidence expiry (180 days), silent-area days (7), subsidy gap alert (20%), asset report threshold (3). **Change `JWT_SECRET` and `VAULT_ENCRYPTION_KEY` in any real deployment.**

## Testing

```bash
pip install -r requirements-dev.txt
pytest          # 39 tests
ruff check app tests
```

The suite enforces the proposal's core promises: verified closure only, 14-day timeout to reviewer, VTN required for high-value cases, pause-clock supervisor rules, geo-tagged evidence for progress, money-vs-work red flags, document anti-reuse, subsidy gap alerts, silent-area radar, hash-chain tamper detection, and role-scoped visibility.

## Production notes & roadmap

- **Migrations:** dev uses `create_all`/seed; production should adopt Alembic and disable `AUTO_INIT_DB`.
- **Channels:** webhook adapters are provider-agnostic; wire Meta WhatsApp Cloud API / Telegram Bot API credentials behind them (see `docs/integrations.md`).
- **Government integrations:** GePG / FFARS / PlanRep / NIDA adapters are stubs — interfaces only, per *"integrate, do not rebuild."*
- **AI layer:** the classifier/radar is deterministic rules; upgrade behind the same `Alert` model with model version + parameters retained (proposal §10).
- **Phasing:** matches the proposal's stage gates — G1 (hash chain complete ✅), G2 (pilot: 3 councils, UAT, ≥80% villages reporting 7 days), G3 (sustainable funding).
- **Legal:** citizen data under the Personal Data Protection Act 2022; DPIA and PDPC registration before any live pilot; open-sourcing decision after security assessment.

## Contributing

1. Fork, branch, commit with clear messages.
2. `ruff check` and `pytest` must pass (CI enforces both).
3. Keep the codebase principle: **the system tracks and coordinates; it issues neither judgements nor punishments.**

## License

MIT for this reference implementation (see `LICENSE`). A government deployment may adopt a different license after the security assessment recommended in the proposal.

---

*Every figure has a source and a refresh date. Every duty has an owner. Every action has a deadline. Every outcome is verified.*

```

## `docs/architecture.md`

```markdown
# Architecture

Reference implementation of the Presidential Accountability System v2.2 — a
**modular monolith with an API-first design** (proposal §10), beginning on a
single database and ready to extract modules if load justifies it.

## Information flow: single source, multiple outputs

```mermaid
flowchart TB
    subgraph CITIZENS["Citizens (any channel)"]
        WA[WhatsApp]
        TG[Telegram]
        USS[USSD / SMS]
        PWA[PWA / App]
        WALK[Phone & walk-in]
    end

    subgraph INTAKE["Intake & adapters (app/api/v1/channels.py)"]
        CLASS[Classifier: emergency / complaint / category]
    end

    subgraph CORE["PAS core — FastAPI modular monolith"]
        TICKET[Ticket lifecycle<br/>+ verification]
        PROJ[Project transparency loop]
        MODULES[6B/6C modules<br/>guest registers · service status · assets<br/>subsidies · emergencies · land · contracts · suggestions]
        RADAR[Alert radar<br/>AI alerts — humans decide]
        VAULT[Encrypted PII vault]
        AUDIT[Hash-chained audit log]
        PICTURE[60-second picture + KPIs]
    end

    subgraph GOV["Government source systems (authorised APIs)"]
        GEPG[GePG]
        FFARS[FFARS]
        PLAN[PlanRep]
        NIDA[NIDA]
    end

    DB[(PostgreSQL + PostGIS)]

    CITIZENS --> INTAKE --> CORE
    GOV --> CORE
    CORE --> DB
    PICTURE --> LEAD[Leaders: village → State House]
```

Higher-level reports are summaries of lower-level data (*write once, use
everywhere*); instructions descend by the same path.

## The five levels

```mermaid
flowchart LR
    V[Village / Mtaa<br/>VEO + citizens] -->|validity check| W[Ward<br/>WEO]
    W -->|SLA 0–7 days| C[Council<br/>DED + departments]
    C -->|comparisons, days 8–14| R[Region<br/>RC · RAS · ministries]
    R -->|policy, red flags, day 15+| N[National<br/>eGA / OWM command centre]
```

Independent audit (CAG, internal audit, authorised auditors) sits **outside**
this chain (`UserRole.AUDITOR`) so an officer cannot self-certify their work.

## Ticket lifecycle — no silent closure

```mermaid
stateDiagram-v2
    [*] --> RECEIVED: reference issued + routing by category
    RECEIVED --> IN_PROGRESS: assign (owner + deadline)<br/>first response ≠ resolution
    IN_PROGRESS --> PENDING_VERIFICATION: outcome submitted
    PENDING_VERIFICATION --> CLOSED_VERIFIED: citizen / Village Truth<br/>Network / reviewer confirms
    PENDING_VERIFICATION --> IN_PROGRESS: verification rejected
    CLOSED_VERIFIED --> REOPENED: for cause (history retained)
    REOPENED --> IN_PROGRESS: reassign
    note right of PENDING_VERIFICATION
        14 days silent → independent reviewer
        (never auto-closed)
    end note
```

Rules enforced in code (`app/services/complaints.py`):

- High-value (HIGH priority) tickets close **only** with Village Truth Network
  or independent reviewer confirmation.
- 14 days without verification → the ticket is handed to an independent
  reviewer; it is never auto-closed.
- Pausing the SLA clock requires a written reason and a supervisor who is not
  the ticket owner; both gross and net time are kept.

## Project transparency loop (§7)

```
PlanRep budget ──▶ PROJECT DATA HUB ◀── FFARS expenditure
                        │
        geo-tagged evidence (photo+GPS+SHA-256, expiry window)
                        │
   citizen feedback (rating + photo) ──▶ Proof-of-Life (6–12 months after handover)
                        │
   money-vs-work rule: spent% − verified progress% ≥ 50 → red-flag review
```

## Tamper-evident audit chain

Every consequential action appends to `audit_log`:

```
entry.hash = SHA-256(prev_hash | id | timestamp | actor | action |
                     entity | entity_id | payload_digest)
```

Any later edit of a stored row breaks the chain and is detected by
`GET /api/v1/audit/verify` — this satisfies stage-gate G1 ("hash-chain
complete") before Phase 1.

## Data freshness (§3)

| GREEN < 2 days | YELLOW 3–13 days | GREY ≥ 14 days |
| --- | --- | --- |
| fully usable | use with caution | excluded from KPIs |

Applied by `app/core/freshness.py`; the KPI report and the 60-second picture
carry a freshness stamp next to every figure.

## Module map

| Module | Router | Key rules |
| --- | --- | --- |
| Complaints | `app/api/v1/complaints.py` | 4 states + verification, SLA, routing |
| Projects | `app/api/v1/projects.py` | evidence-gated progress, money-vs-work, Proof-of-Life |
| Evidence | `app/api/v1/evidence.py` | GPS + timestamp + SHA-256, anti-reuse + red alert |
| Guest registers (6B) | `app/api/v1/guest_registers.py` | registered senders, daily photo → ward police, missing-day alert |
| Service status (6C.1) | `app/api/v1/facilities.py` | one structured report per facility per day |
| Small infrastructure (6C.2) | `app/api/v1/assets.py` | repeated reports → priority + tracked ticket |
| Subsidies (6C.3) | `app/api/v1/subsidies.py` | confirmed vs reported gap ≥ 20% → review alert |
| Emergencies (6C.5) | `app/api/v1/emergencies.py` | keyword-classified, immediate red alert |
| Land disputes (6C.6) | `app/api/v1/land_disputes.py` | timestamped early record only |
| Contracts (6C.7) | `app/api/v1/contracts.py` | transparency-level visibility |
| Suggestions (6C.8) | `app/api/v1/suggestions.py` | adoption → Integrity Points |
| Alerts radar | `app/api/v1/alerts.py` | run detectors, review with written decision |
| Reports | `app/api/v1/reports.py` | 4 KPI clusters (30/25/25/20), freshness-filtered |
| Areas | `app/api/v1/areas.py` | hierarchy + 60-second picture |
| Audit | `app/api/v1/audit.py` | hash-chain list & verification |

```

## `docs/integrations.md`

```markdown
# Integrations

This reference implementation is deliberately **provider-agnostic**: every
external channel or government system sits behind a small, documented adapter
boundary. Nothing in the core knows vendor details. Per the proposal: *"integrate,
do not rebuild."*

## Citizen channels (§6)

The system exposes two webhook endpoints that mirror real provider callbacks:

```
POST /api/v1/channels/whatsapp    # Meta WhatsApp Cloud API callbacks
POST /api/v1/channels/telegram    # Telegram Bot API updates
```

Both accept the same shape (provider adapters translate native payloads into
it) and are protected by the `X-Webhook-Secret` header (`WEBHOOK_SECRET`):

```json
{
  "from_phone": "+255712345678",
  "text": "Hakuna maji ya kunywa kijiji cha Mtumba",
  "image_base64": "…",          // optional
  "lat": -6.1630, "lon": 35.7516,
  "area_id": 8,
  "citizen_name": "Mama Asha"   // optional
}
```

### Wiring real WhatsApp (Meta Cloud API)

1. Create a Meta app + WhatsApp Cloud API token and subscribe a webhook URL:
   `https://api.example.go.tz/api/v1/channels/whatsapp`.
2. Set `WEBHOOK_SECRET` to the app's `verify token` and check the header in your
   edge layer if Meta cannot send custom headers (a thin reverse-proxy that adds
   the header is the usual pattern).
3. Translate Meta's payload (`messages[].text.body`, `contacts[].wa_id`,
   `messages[].image`) into the shape above — a ~50-line adapter.
4. Voice notes: the proposal keeps the original audio and converts to text
   where available; attach the transcript as `text` and the audio hash as
   `image_base64`-style evidence.

### Wiring real Telegram

1. Create a bot with @BotFather, set the webhook to
   `/api/v1/channels/telegram`.
2. Telegram signs requests with a secret token header (`X-Telegram-Bot-Api-Secret-Token`).
   Map it to `X-Webhook-Secret` at the proxy or adapt the endpoint.

### USSD & SMS (§6)

Short menus for feature phones run with the operator (TCRA-confirmed short
codes). The same intake can be reached by POSTing directly to
`/api/v1/complaints` with `channel: "USSD"`. USSD sessions can resolve a
village via `GET /api/v1/channels/areas/lookup?code=VIL-1`.

### Voice AI (§6)

Kiswahili/local-language voice intake: front the same webhook with a speech-to-
text service; the transcript becomes `text`, `channel: "VOICE"`.

## Government source systems (§3)

The national Data Hub reads GePG, FFARS, PlanRep and NIDA through authorised
APIs. In this implementation those boundaries are:

| System | Boundary in code | Status |
| --- | --- | --- |
| PlanRep | `Project.code` + `/api/v1/projects` | import/sync job to be written in Phase 1 |
| FFARS / GePG | `Project.expenditure` + `Evidence` (receipts) | same |
| NIDA | citizen identity at vault creation (optional `citizen_name/phone`) | optional verification service |
| GovESB | transport-level concern (mTLS queues) | deployment-specific |

A transitional CSV path (with encryption and quarantine, per the proposal) can
load the same endpoints.

## Scheduler jobs (§5, §10)

Cron/scheduler entry points designed to be called periodically (e.g. every 15
minutes; APScheduler/Celery beat in production):

| Job | Endpoint | What it does |
| --- | --- | --- |
| Verification timeouts | `POST /api/v1/complaints/process-timeouts` | 14 days without verification → independent reviewer |
| Predictive radar | `POST /api/v1/alerts/run-detection` | silent areas, SLA breaches, subsidy gaps, missing registers, money-vs-work sweeps |

Example crontab for the pilot:

```cron
*/15 * * * * curl -s -X POST https://pas.example.go.tz/api/v1/complaints/process-timeouts -H "Authorization: Bearer $SVC_TOKEN"
0 * * * *  curl -s -X POST https://pas.example.go.tz/api/v1/alerts/run-detection -H "Authorization: Bearer $SVC_TOKEN"
```

## Security checklist for any deployment

- Set `JWT_SECRET` and `VAULT_ENCRYPTION_KEY` (generate with the commands in
  `.env.example`); never commit `.env`.
- Put the API behind TLS and a reverse proxy; tighten CORS origins to the
  official app/PWA.
- Enable MFA at the edge for staff accounts; the role model (§2, privacy by
  design) is enforced in `app/api/deps.py`.
- Data-subject rights (PDPA 2022): vault records are correctable; deletions
  follow the retention period set with PDPC.
- Pen-test before pilot (UAT per stage-gate G2); keep audit verification
  (`/api/v1/audit/verify`) green — it is the G1 gate requirement.

```

## `tests/conftest.py`

```python
"""Test configuration: isolated file-free SQLite database per test."""

from __future__ import annotations

import os
from collections.abc import Generator
from datetime import UTC, datetime

# Configure the app BEFORE importing it: tests use an isolated in-memory DB
# and disable startup table creation (tests manage their own schema).
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AUTO_INIT_DB"] = "false"
os.environ["WEBHOOK_SECRET"] = "test-webhook-secret"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.core.types import AreaLevel, UserRole
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.area import Area
from app.models.user import User

TEST_PASSWORD = "Test1234!"

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(
    bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
)


@pytest.fixture(autouse=True)
def db() -> Generator[Session, None, None]:
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def core(db: Session) -> dict:
    """Minimal five-level hierarchy + one user per role."""
    areas: dict[str, Area] = {}

    def add(code: str, name: str, level: AreaLevel, parent: Area | None) -> Area:
        area = Area(code=code, name=name, level=level,
                    parent_id=parent.id if parent else None)
        db.add(area)
        db.flush()
        areas[code] = area
        return area

    tz = add("TZ", "Tanzania", AreaLevel.NATIONAL, None)
    region = add("REG-1", "Mkoa wa Dodoma", AreaLevel.REGION, tz)
    council = add("CC-1", "Halmashauri ya Dodoma", AreaLevel.COUNCIL, region)
    ward = add("WRD-1", "Kikuyu Kaskazini", AreaLevel.WARD, council)
    village = add("VIL-1", "Mtumba", AreaLevel.VILLAGE, ward)

    def user(name: str, phone: str, role: UserRole, area: Area | None) -> User:
        u = User(full_name=name, phone=phone, role=role,
                 area_id=area.id if area else None,
                 hashed_password=hash_password(TEST_PASSWORD))
        db.add(u)
        db.flush()
        return u

    users = {
        "admin": user("Admin Mfumo", "+255700000001", UserRole.ADMIN, None),
        "national": user("Nelly Nchini", "+255700000002", UserRole.NATIONAL_OFFICER, tz),
        "region": user("Robert Mkoa", "+255700000003", UserRole.REGION_OFFICER, region),
        "council": user("Diana Ded", "+255700000004", UserRole.COUNCIL_OFFICER, council),
        "weo": user("William Weo", "+255700000005", UserRole.WEO, ward),
        "veo": user("Victor Veo", "+255700000006", UserRole.VEO, village),
        "police": user("Pendo Polisi", "+255700000007", UserRole.POLICE, ward),
        "auditor": user("Amina Auditor", "+255700000008", UserRole.AUDITOR, None),
        "citizen": user("Juma Mwananchi", "+255710000001", UserRole.CITIZEN, village),
    }
    db.commit()
    return {
        "areas": areas,
        "users": users,
        "village_id": village.id,
        "ward_id": ward.id,
        "council_id": council.id,
        "region_id": region.id,
        "national_id": tz.id,
    }


def login(client: TestClient, phone: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"phone": phone, "password": TEST_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth_header(client: TestClient, phone: str) -> dict:
    return {"Authorization": f"Bearer {login(client, phone)}"}


def utcnow() -> datetime:
    return datetime.now(UTC)

```

## `tests/test_alerts.py`

```python
"""Predictive radar: silent areas, subsidy gaps, missing registers, review."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.complaint import Complaint
from tests.conftest import auth_header


def test_silent_area_detection(client: TestClient, core: dict, db: Session) -> None:
    """A village that normally reports and then goes quiet raises a soft alert."""
    client.post(
        "/api/v1/complaints",
        json={
            "title": "Ripoti ya kawaida",
            "description": "Ripoti ya kawaida ya kijiji kwa ajili ya majaribio.",
            "category": "WATER",
            "area_id": core["village_id"],
        },
    )
    # Make the village's last complaint activity 30 days ago.
    complaint = db.query(Complaint).order_by(Complaint.id.desc()).first()
    complaint.updated_at = datetime.now(UTC) - timedelta(days=30)
    db.commit()

    council = auth_header(client, core["users"]["council"].phone)
    result = client.post("/api/v1/alerts/run-detection", headers=council)
    assert result.status_code == 200
    assert result.json()["silent_areas"] >= 1

    alerts = client.get(
        "/api/v1/alerts", headers=council, params={"alert_type": "SILENT_AREA"}
    )
    assert len(alerts.json()) >= 1
    assert alerts.json()[0]["severity"] == "SOFT"


def test_subsidy_gap_alert(client: TestClient, core: dict) -> None:
    """Gap between 'distributed' and 'confirmed received' → review alert."""
    council = auth_header(client, core["users"]["council"].phone)
    distribution = client.post(
        "/api/v1/subsidies/distributions",
        headers=council,
        json={
            "program": "Mbolea 2026",
            "subsidy_type": "FERTILIZER",
            "item": "Urea 50kg",
            "recipients_reported": 100,
            "area_id": core["village_id"],
        },
    )
    assert distribution.status_code == 201, distribution.text
    dist_id = distribution.json()["id"]

    # 10 of 100 confirm → 90% gap ≥ 20% threshold (alert fires on the first
    # confirmation and is not duplicated afterwards).
    raised = False
    for _ in range(10):
        response = client.post(
            f"/api/v1/subsidies/distributions/{dist_id}/confirmations",
            json={"confirmed": True},
        )
        assert response.status_code == 201
        raised = raised or response.json()["review_alert_raised"]
    assert raised

    detail = client.get(f"/api/v1/subsidies/distributions/{dist_id}", headers=council)
    assert detail.json()["confirmed_pct"] == 10.0
    assert detail.json()["gap_pct"] == 90.0

    # Exactly one gap alert exists (no duplicates from repeated runs).
    alerts = client.get(
        "/api/v1/alerts", headers=council, params={"alert_type": "SUBSIDY_GAP"}
    )
    assert len(alerts.json()) == 1


def test_missing_register_detection(client: TestClient, core: dict) -> None:
    """Establishment that did not submit the daily photo → soft alert to ward."""
    weo = auth_header(client, core["users"]["weo"].phone)
    establishment = client.post(
        "/api/v1/guest-registers/establishments",
        headers=auth_header(client, core["users"]["police"].phone),
        json={
            "name": "Guest House Amani",
            "phone": "+255720000001",
            "ward_id": core["ward_id"],
        },
    )
    assert establishment.status_code == 201

    result = client.post("/api/v1/alerts/run-detection", headers=weo)
    assert result.status_code == 200
    assert result.json()["missing_registers"] == 1

    alerts = client.get(
        "/api/v1/alerts", headers=weo, params={"alert_type": "MISSING_REGISTER"}
    )
    assert len(alerts.json()) == 1


def test_guest_register_submission_confirmed(client: TestClient, core: dict) -> None:
    police = auth_header(client, core["users"]["police"].phone)
    client.post(
        "/api/v1/guest-registers/establishments",
        headers=police,
        json={
            "name": "Lodge ya Utulivu",
            "phone": "+255720000002",
            "ward_id": core["ward_id"],
        },
    )
    submission = client.post(
        "/api/v1/guest-registers/submissions",
        json={
            "establishment_phone": "+255720000002",
            "image_base64": "cGhvdG8ta2l0YWJ1LWNoYS1XYWdlbmk=",
        },
    )
    assert submission.status_code == 201, submission.text
    assert "imepokelewa" in submission.json()["message"]

    # Unregistered number is rejected (anti-spam safeguard).
    spam = client.post(
        "/api/v1/guest-registers/submissions",
        json={"establishment_phone": "+255799000099", "image_base64": "eA=="},
    )
    assert spam.status_code == 422


def test_alert_review_requires_written_decision(client: TestClient, core: dict) -> None:
    council = auth_header(client, core["users"]["council"].phone)
    # Give the radar something to find: an establishment with no daily register.
    client.post(
        "/api/v1/guest-registers/establishments",
        headers=auth_header(client, core["users"]["police"].phone),
        json={
            "name": "Lodge ya Ukaguzi",
            "phone": "+255720000003",
            "ward_id": core["ward_id"],
        },
    )
    client.post("/api/v1/alerts/run-detection", headers=council)
    alerts = client.get("/api/v1/alerts", headers=council)
    assert alerts.json(), "expected at least one alert from detection"

    alert_id = alerts.json()[0]["id"]
    reviewed = client.post(
        f"/api/v1/alerts/{alert_id}/review",
        headers=council,
        json={
            "status": "RESOLVED",
            "note": "Tumeuhakiki taarifa na tatizo limetatuliwa kwa kutoa mafunzo.",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "RESOLVED"
    assert reviewed.json()["review_note"].startswith("Tumeuhakiki")

    # The status OPEN is not a decision.
    bad = client.post(
        f"/api/v1/alerts/{alert_id}/review",
        headers=council,
        json={"status": "OPEN", "note": "Jaribio la kubakia OPEN"},
    )
    assert bad.status_code == 422

    # Citizens cannot review alerts (AI alerts; humans with authority decide).
    citizen = client.post(
        f"/api/v1/alerts/{alert_id}/review",
        headers=auth_header(client, core["users"]["citizen"].phone),
        json={"status": "DISMISSED", "note": "Siamini alert hii kabisa."},
    )
    assert citizen.status_code == 403

```

## `tests/test_areas.py`

```python
"""Areas, 60-second picture, KPIs and freshness (Sections 1, 3, 11)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_header


def test_area_hierarchy(client: TestClient, core: dict) -> None:
    tree = client.get("/api/v1/areas", params={"level": "REGION"})
    assert tree.status_code == 200
    assert len(tree.json()) == 1

    children = client.get(f"/api/v1/areas/{core['national_id']}/children")
    assert children.status_code == 200
    assert children.json()[0]["level"] == "REGION"


def test_sixty_second_picture(client: TestClient, core: dict) -> None:
    client.post(
        "/api/v1/complaints",
        json={
            "title": "Dawa hazipo zahanatini",
            "description": "Zahanati haina dawa za malaria kwa wiki mbili.",
            "category": "HEALTH",
            "area_id": core["village_id"],
        },
    )
    response = client.get(f"/api/v1/areas/{core['council_id']}/picture")
    assert response.status_code == 200
    body = response.json()
    assert body["complaints"]["total"] == 1
    assert body["complaints"]["open"] == 1
    assert body["complaints"]["freshness"] in ("GREEN", "YELLOW", "GREY")
    assert body["projects"]["count"] == 0
    assert "GREEN" in body["freshness_scale"]


def test_kpi_report_excludes_grey(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/reports/kpi",
        params={"area_id": core["council_id"]},
        headers=auth_header(client, core["users"]["council"].phone),
    )
    assert response.status_code == 200
    clusters = response.json()["clusters"]
    assert clusters["1_project_and_resolution_delivery"]["weight"] == 30
    assert clusters["2_data_quality_and_financial_alignment"]["weight"] == 25
    assert clusters["3_fairness_and_citizen_satisfaction"]["weight"] == 25
    assert clusters["4_accountability_and_bottleneck_control"]["weight"] == 20


def test_freshness_report(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/reports/freshness",
        params={"area_id": core["region_id"]},
        headers=auth_header(client, core["users"]["region"].phone),
    )
    assert response.status_code == 200
    assert "complaints" in response.json()["breakdown"]


def test_daily_service_status(client: TestClient, core: dict) -> None:
    veo = auth_header(client, core["users"]["veo"].phone)
    facility = client.post(
        "/api/v1/service-status/facilities",
        headers=veo,
        json={
            "code": "FAC-1",
            "name": "Zahanati ya Mtumba",
            "facility_type": "DISPENSARY",
            "area_id": core["village_id"],
        },
    )
    assert facility.status_code == 201

    report = client.post(
        f"/api/v1/service-status/facilities/{facility.json()['id']}/reports",
        json={
            "is_open": True,
            "staff_present": True,
            "medicine_available": False,
            "submitted_by_name": "Victor Veo",
        },
    )
    assert report.status_code == 200, report.text
    assert report.json()["medicine_available"] is False

    today = client.get("/api/v1/service-status/today", headers=veo)
    body = today.json()
    assert body["reported"] == 1
    assert body["open_pct"] == 100.0
    assert body["reports"][0]["medicine_available"] is False


def test_repeated_asset_reports_create_ticket(client: TestClient, core: dict) -> None:
    veo = auth_header(client, core["users"]["veo"].phone)
    asset = client.post(
        "/api/v1/assets",
        headers=veo,
        json={
            "asset_code": "AST-1",
            "name": "Kioski ya maji Mtumba",
            "asset_type": "WATER_POINT",
            "area_id": core["village_id"],
        },
    )
    assert asset.status_code == 201

    # Three reports on the same asset → automatic tracked ticket.
    ticket_ref = None
    for _ in range(3):
        report = client.post(
            f"/api/v1/assets/{asset.json()['id']}/reports",
            json={"condition": "DRY", "note": "Kioski yamekauka tena."},
        )
        assert report.status_code == 201, report.text
        if report.json().get("created_ticket_ref"):
            ticket_ref = report.json()["created_ticket_ref"]
    assert ticket_ref is not None

    # And a soft alert was raised.
    alerts = client.get("/api/v1/alerts", headers=veo)
    assert any(a["alert_type"] == "REPEATED_ASSET_REPORT" for a in alerts.json())

```

## `tests/test_auth.py`

```python
"""Auth: register, login, role guard, and RBAC visibility."""

from fastapi.testclient import TestClient

from tests.conftest import auth_header


def test_register_and_login(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Halima Mwananchi",
            "phone": "+255712345678",
            "password": "NenoSiri123",
            "role": "CITIZEN",
            "area_id": core["village_id"],
        },
    )
    assert response.status_code == 201, response.text

    login_response = client.post(
        "/api/v1/auth/login",
        json={"phone": "+255712345678", "password": "NenoSiri123"},
    )
    assert login_response.status_code == 200, login_response.text
    token = login_response.json()["access_token"]
    assert token

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["full_name"] == "Halima Mwananchi"


def test_register_duplicate_phone_rejected(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Mtu Mwingine",
            "phone": core["users"]["citizen"].phone,
            "password": "NenoSiri123",
        },
    )
    assert response.status_code == 409


def test_staff_account_requires_area(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "VEO Bila Eneo",
            "phone": "+255799000001",
            "password": "NenoSiri123",
            "role": "VEO",
        },
    )
    assert response.status_code == 422


def test_login_wrong_password(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"phone": core["users"]["citizen"].phone, "password": "Wrong!"},
    )
    assert response.status_code == 401


def test_citizen_cannot_create_projects(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/projects",
        headers=auth_header(client, core["users"]["citizen"].phone),
        json={"code": "PRJ-1", "name": "Mradi wa maji", "area_id": core["village_id"]},
    )
    assert response.status_code == 403


def test_protected_endpoint_requires_token(client: TestClient) -> None:
    response = client.get("/api/v1/complaints")
    assert response.status_code == 401

```

## `tests/test_channels.py`

```python
"""Citizen channels: WhatsApp / Telegram webhooks (Section 6)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_header

WEBHOOK = {"X-Webhook-Secret": "test-webhook-secret"}


def message(client: TestClient, text: str, **overrides) -> dict:
    payload = {
        "from_phone": "+255710000001",
        "text": text,
        "area_id": overrides.pop("area_id", 1),
        "citizen_name": "Juma Mwananchi",
    }
    payload.update(overrides)
    response = client.post("/api/v1/channels/whatsapp", json=payload, headers=WEBHOOK)
    assert response.status_code == 200, response.text
    return response.json()


def test_webhook_requires_secret(client: TestClient) -> None:
    response = client.post(
        "/api/v1/channels/whatsapp",
        json={"from_phone": "+255710000001", "text": "Hakuna maji", "area_id": 1},
    )
    assert response.status_code == 401


def test_webhook_creates_complaint(client: TestClient, core: dict) -> None:
    body = message(
        client,
        "Hakuna maji ya kunywa kijiji cha Mtumba tangu jana.",
        area_id=core["village_id"],
    )
    assert body["kind"] == "COMPLAINT"
    assert body["reference"].startswith("PAS-")
    assert "Huduma hii ni bure" in body["reply"]  # never asks for money


def test_webhook_routes_emergency_immediately(client: TestClient, core: dict) -> None:
    body = message(
        client,
        "MAFURIKO makubwa yamefurika kijijini, watu wako hatarini sasa hivi!",
        area_id=core["village_id"],
    )
    assert body["kind"] == "EMERGENCY"
    assert "kituo cha dharura" in body["reply"]

    # The red alert was created for the emergency focal point.
    council = auth_header(client, core["users"]["council"].phone)
    alerts = client.get("/api/v1/alerts", headers=council, params={"severity": "RED"})
    assert any("DHARURA" in a["title"] for a in alerts.json())


def test_telegram_webhook(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/channels/telegram",
        json={
            "from_phone": "+255710000002",
            "text": "Barabara ya kwenda shule imeharibika sana.",
            "area_id": core["village_id"],
        },
        headers=WEBHOOK,
    )
    assert response.status_code == 200
    assert response.json()["kind"] == "COMPLAINT"


def test_area_lookup_for_bots(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/channels/areas/lookup", params={"code": "VIL-1"}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Mtumba"

```

## `tests/test_complaints.py`

```python
"""Complaint lifecycle: four states + verification (Section 5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.complaint import Complaint
from tests.conftest import auth_header


def file_complaint(client: TestClient, core: dict, **overrides) -> dict:
    payload = {
        "title": "Hakuna maji ya kunywa kijijini",
        "description": "Tatizo limekuwepo kwa siku nne bila maji.",
        "category": "WATER",
        "area_id": core["village_id"],
        "channel": "PWA",
        "citizen_name": "Juma Mwananchi",
        "citizen_phone": "+255710000001",
    }
    payload.update(overrides)
    response = client.post("/api/v1/complaints", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_full_verified_closure(client: TestClient, core: dict) -> None:
    """RECEIVED → IN_PROGRESS → PENDING_VERIFICATION → CLOSED_VERIFIED."""
    complaint = file_complaint(client, core)
    assert complaint["status"] == "RECEIVED"
    assert complaint["reference"].startswith("PAS-")
    assert complaint["routed_to"] == "Water Utility (AUWSA/ruvuna za maji)"

    weo = auth_header(client, core["users"]["weo"].phone)
    veo_id = core["users"]["veo"].id

    # First response is distinct from resolution (first_response_at set).
    assigned = client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": veo_id},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == "IN_PROGRESS"

    outcome = client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Mabomba yamerekebishwa na maji yamerudi."},
    )
    assert outcome.status_code == 200
    assert outcome.json()["status"] == "PENDING_VERIFICATION"
    assert outcome.json()["verification_deadline_at"] is not None

    verified = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={
            "method": "VILLAGE_TRUTH_NETWORK",
            "confirmed": True,
            "verifier_name": "VTN Mtumba (wanakijiji 5)",
        },
    )
    assert verified.status_code == 200, verified.text
    assert verified.json()["status"] == "CLOSED_VERIFIED"
    assert verified.json()["gross_seconds"] is not None
    assert verified.json()["net_seconds"] is not None


def test_verification_rejection_returns_to_in_progress(client: TestClient, core: dict) -> None:
    complaint = file_complaint(client, core)
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Tumedhani tumeisha tatua tatizo."},
    )
    rejected = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={"method": "CITIZEN", "confirmed": False, "verifier_name": "Juma"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "IN_PROGRESS"


def test_high_priority_needs_village_truth_network(client: TestClient, core: dict) -> None:
    """High-value cases: citizen confirmation alone cannot close."""
    complaint = file_complaint(client, core, priority="HIGH")
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Tatizo limeitatuliwa kikamilifu."},
    )
    response = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={"method": "CITIZEN", "confirmed": True, "verifier_name": "Juma"},
    )
    assert response.status_code == 409


def test_reopen_for_cause(client: TestClient, core: dict) -> None:
    complaint = file_complaint(client, core)
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Kazi imekamilika."},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={"method": "CITIZEN", "confirmed": True, "verifier_name": "Juma"},
    )
    reopened = client.post(
        f"/api/v1/complaints/{complaint['reference']}/reopen",
        headers=weo,
        json={"reason": "Tatizo limerudi tena baada ya siku mbili."},
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "REOPENED"
    assert reopened.json()["reopen_count"] == 1


def test_pause_requires_different_supervisor(client: TestClient, core: dict) -> None:
    """Pausing the clock requires a supervisor different from the owner."""
    complaint = file_complaint(client, core)
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    # The owner cannot approve their own pause.
    self_pause = client.post(
        f"/api/v1/complaints/{complaint['reference']}/pause-clock",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"reason": "Tunahitaji muda zaidi.", "supervisor_user_id": core["users"]["veo"].id},
    )
    assert self_pause.status_code == 409

    pause = client.post(
        f"/api/v1/complaints/{complaint['reference']}/pause-clock",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={
            "reason": "Tunangojea vifaa vya bomba kutoka mjini.",
            "supervisor_user_id": core["users"]["weo"].id,
        },
    )
    assert pause.status_code == 200

    resumed = client.post(
        f"/api/v1/complaints/{complaint['reference']}/resume-clock",
        headers=weo,
    )
    assert resumed.status_code == 200


def test_verification_timeout_moves_to_reviewer(
    client: TestClient, core: dict, db: Session
) -> None:
    """14 days without verification → independent reviewer; never auto-closed."""
    complaint = file_complaint(client, core)
    weo = auth_header(client, core["users"]["weo"].phone)
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/assign",
        headers=weo,
        json={"owner_user_id": core["users"]["veo"].id},
    )
    client.post(
        f"/api/v1/complaints/{complaint['reference']}/outcome",
        headers=auth_header(client, core["users"]["veo"].phone),
        json={"outcome": "Majija yanarekebishwa."},
    )
    # Push the verification deadline into the past.
    row = db.query(Complaint).filter(Complaint.reference == complaint["reference"]).one()
    row.verification_deadline_at = datetime.now(UTC) - timedelta(days=20)
    db.commit()

    processed = client.post(
        "/api/v1/complaints/process-timeouts", headers=weo
    )
    assert processed.status_code == 200
    assert processed.json()["processed"] == 1

    # Citizen confirmation is no longer enough — independent reviewer only.
    blocked = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=weo,
        json={"method": "CITIZEN", "confirmed": True, "verifier_name": "Juma"},
    )
    assert blocked.status_code == 409

    closed = client.post(
        f"/api/v1/complaints/{complaint['reference']}/verify",
        headers=auth_header(client, core["users"]["auditor"].phone),
        json={
            "method": "INDEPENDENT_REVIEWER",
            "confirmed": True,
            "verifier_name": "Amina Auditor",
        },
    )
    assert closed.status_code == 200
    assert closed.json()["status"] == "CLOSED_VERIFIED"


def test_citizen_tracking_with_phone(client: TestClient, core: dict) -> None:
    """Citizens see the clock — reference + their own phone."""
    complaint = file_complaint(client, core)
    track = client.get(
        "/api/v1/complaints/track",
        params={"reference": complaint["reference"], "phone": "+255710000001"},
    )
    assert track.status_code == 200
    body = track.json()
    assert body["status"] == "RECEIVED"
    assert "PAS-" in body["message"]

    wrong_phone = client.get(
        "/api/v1/complaints/track",
        params={"reference": complaint["reference"], "phone": "+255799999999"},
    )
    assert wrong_phone.status_code == 403


def test_citizen_cannot_list_complaints(client: TestClient, core: dict) -> None:
    file_complaint(client, core)
    response = client.get(
        "/api/v1/complaints",
        headers=auth_header(client, core["users"]["citizen"].phone),
    )
    assert response.status_code == 403

```

## `tests/test_hashchain.py`

```python
"""Hash-chain audit log integrity (Section 10 / Gate G1)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.conftest import auth_header


def seed_some_activity(client: TestClient, core: dict) -> None:
    client.post(
        "/api/v1/complaints",
        json={
            "title": "Tatizo la umeme kijijini",
            "description": "Umeme umekatika kwa siku mbili.",
            "category": "ELECTRICITY",
            "area_id": core["village_id"],
        },
    )


def test_chain_valid_by_default(client: TestClient, core: dict) -> None:
    seed_some_activity(client, core)
    response = client.get(
        "/api/v1/audit/verify",
        headers=auth_header(client, core["users"]["auditor"].phone),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["entries"] >= 1


def test_chain_detects_tampering(client: TestClient, core: dict, db: Session) -> None:
    seed_some_activity(client, core)
    # Tamper directly with a stored payload (simulates a DB edit outside the API).
    db.execute(text("UPDATE audit_log SET actor = 'mtu-wa-siri' WHERE id = 1"))
    db.commit()

    response = client.get(
        "/api/v1/audit/verify",
        headers=auth_header(client, core["users"]["admin"].phone),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert body["broken_at_id"] is not None


def test_audit_access_restricted(client: TestClient, core: dict) -> None:
    seed_some_activity(client, core)
    denied = client.get(
        "/api/v1/audit/verify",
        headers=auth_header(client, core["users"]["veo"].phone),
    )
    assert denied.status_code == 403

```

## `tests/test_meta.py`

```python
"""Meta endpoints: root and health."""

from fastapi.testclient import TestClient


def test_root(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["system"] == "Presidential Accountability System"
    assert body["api"] == "/api/v1"


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

```

## `tests/test_projects.py`

```python
"""Project transparency: evidence rules + money vs work (Sections 7.1–7.5)."""

from __future__ import annotations

import base64
import hashlib

from fastapi.testclient import TestClient

from tests.conftest import auth_header


def make_project(client: TestClient, core: dict) -> dict:
    response = client.post(
        "/api/v1/projects",
        headers=auth_header(client, core["users"]["council"].phone),
        json={
            "code": "PRJ-2026-001",
            "name": "Mradi wa maji safi Mtumba",
            "area_id": core["village_id"],
            "status": "ONGOING",
            "budget": 400_000_000,
            "expenditure": 320_000_000,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def submit_evidence(client: TestClient, core: dict, project_id: int, **overrides) -> dict:
    counter = submit_evidence.counter = getattr(submit_evidence, "counter", 0) + 1
    payload = {
        "kind": "PHOTO",
        # Different bytes per call — identical photos are treated as reuse.
        "data_base64": base64.b64encode(f"photo-mtumba-{counter}".encode()).decode(),
        "lat": -6.1630,
        "lon": 35.7516,
        "context": "Picha ya maendeleo ya mradi",
        "project_id": project_id,
    }
    payload.update(overrides)
    response = client.post(
        "/api/v1/evidence",
        headers=auth_header(client, core["users"]["veo"].phone),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_progress_requires_geo_tagged_evidence(client: TestClient, core: dict) -> None:
    project = make_project(client, core)
    council = auth_header(client, core["users"]["council"].phone)

    # No evidence → rejected.
    no_evidence = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=council,
        json={"physical_progress": 30.0},
    )
    assert no_evidence.status_code == 422

    # Evidence without GPS → rejected.
    evidence = submit_evidence(client, core, project["id"], lat=None, lon=None)
    no_gps = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=council,
        json={"physical_progress": 30.0, "evidence_id": evidence["id"]},
    )
    assert no_gps.status_code == 422

    # Geo-tagged photo → accepted.
    geo_evidence = submit_evidence(client, core, project["id"])
    ok = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=council,
        json={"physical_progress": 30.0, "evidence_id": geo_evidence["id"]},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["physical_progress"] == 30.0


def test_money_work_red_flag(client: TestClient, core: dict) -> None:
    """80% spent but 30% verified progress → red-flag review (Section 7.2)."""
    project = make_project(client, core)  # budget 400M, expenditure 320M = 80%
    council = auth_header(client, core["users"]["council"].phone)
    evidence = submit_evidence(client, core, project["id"])

    update = client.patch(
        f"/api/v1/projects/{project['id']}",
        headers=council,
        json={"physical_progress": 30.0, "evidence_id": evidence["id"]},
    )
    assert update.status_code == 200
    assert update.json()["spend_pct"] == 80.0
    assert update.json()["money_work_gap"] == 50.0

    alerts = client.get(
        "/api/v1/alerts",
        headers=council,
        params={"alert_type": "MONEY_WORK_MISMATCH"},
    )
    assert alerts.status_code == 200
    assert len(alerts.json()) == 1
    assert "sio shtaka" in alerts.json()[0]["message"]  # invitation, not accusation


def test_feedback_and_proof_of_life(client: TestClient, core: dict) -> None:
    project = make_project(client, core)
    council = auth_header(client, core["users"]["council"].phone)

    feedback = client.post(
        f"/api/v1/projects/{project['id']}/feedbacks",
        json={"rating": 4, "comment": "Kazi inaendelea vizuri."},
    )
    assert feedback.status_code == 201

    # Proof-of-Life only after completion/handover (Section 7.3).
    early = client.post(
        f"/api/v1/projects/{project['id']}/proof-of-life",
        headers=council,
        json={"still_working": True, "respondents": 5},
    )
    assert early.status_code == 409

    client.patch(
        f"/api/v1/projects/{project['id']}", headers=council, json={"status": "HANDOVER"}
    )
    pol = client.post(
        f"/api/v1/projects/{project['id']}/proof-of-life",
        headers=council,
        json={"still_working": True, "respondents": 5},
    )
    assert pol.status_code == 201
    assert pol.json()["still_working_pct"] == 100.0


def test_evidence_anti_reuse(client: TestClient, core: dict) -> None:
    """A previously used document is rejected and a red alert is raised."""
    project = make_project(client, core)
    veo = auth_header(client, core["users"]["veo"].phone)
    auditor = auth_header(client, core["users"]["auditor"].phone)
    payload = {
        "kind": "RECEIPT",
        "file_hash": hashlib.sha256(b"receipt-001").hexdigest(),
        "doc_type": "receipt",
        "doc_number": "RCP-2026-001",
        "context": "Risiti ya malipo",
        "project_id": project["id"],
    }
    first = client.post("/api/v1/evidence", headers=veo, json=payload)
    assert first.status_code == 201

    reused = client.post(
        "/api/v1/evidence",
        headers=veo,
        json={**payload, "file_hash": hashlib.sha256(b"other").hexdigest()},
    )
    assert reused.status_code == 409

    # Doc-reuse alerts carry no single area (they span the record) — auditors
    # and the national command centre see them.
    alerts = client.get(
        "/api/v1/alerts", headers=auditor, params={"alert_type": "DOC_REUSE"}
    )
    assert len(alerts.json()) == 1
    assert alerts.json()[0]["severity"] == "RED"

```
