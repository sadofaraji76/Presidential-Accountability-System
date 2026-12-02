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
