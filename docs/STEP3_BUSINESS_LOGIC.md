# Step 3: Business engines / Hatua ya 3: Injini za biashara

This work adds modular FastAPI endpoints and database-backed services for data
freshness, SLA pauses/escalation, project discrepancy review alerts, and
SHA-256 document reuse detection. These are review and accountability aids,
not findings of misconduct. Grey data are retained as history but marked
ineligible for current operational comparisons; yellow data carry a caution.

## Architecture

- `app/step3/domain.py`: pure deterministic rules for freshness, SLA timing,
  escalation levels, red-flag comparisons and file hashing.
- `app/step3/services.py`: SQLAlchemy session services. The caller manages the
  host session; public write operations commit only after related audit writes.
- `app/step3/schemas.py`: validated Pydantic contracts.
- `app/step3/api.py`: versioned router, injectable database and actor hooks.
- `database/migrations/002_step3_business_engines.sql`: additive migration after
  `001_pas_v2_schema.sql`; does not remove existing uniqueness or integrity
  constraints.

The host application must mount the router using its established DB and
identity dependencies. Expected actor attributes are `id` and `role`. Endpoint
role checks are a minimum defense; an integrating application must also apply
its existing area-level ABAC policy before returning case/project/evidence data.

## Freshness methodology / Mbinu ya upya

`GREEN` means up to and including 48 hours; `YELLOW` means 48 hours to less than
14 days; `GREY` means 14 days or more; `MISSING` means no record exists. Source,
institution, officer, original report timestamp, update timestamp and payload
are preserved in append-only `freshness_records`. Current results come from
`pas.freshness_current`; historical snapshots remain queryable. Do not coalesce
missing values to zero. Consumers must exclude GREY and MISSING from current
KPIs and may use YELLOW only with its caution field visible. Threshold defaults
are in `pas.engine_settings`; the pure classifier accepts threshold overrides.

## SLA and escalation / Muda na upandishaji

Gross time is calendar seconds since complaint creation. Net SLA time subtracts
only approved pause intervals; pending/rejected pauses have no clock effect.
An approver may not be the requester or case owner. Approval requires written
reason, evidence reference and a recorded decision. Seven days remains Council;
8–14 days routes Region; day 15+ routes National; emergencies use
`EMERGENCY_IMMEDIATE`. `case_sla` must be initialized by the intake/integration
workflow with category, institution, owner and emergency flag. The
`/sla/escalations/run` operation is idempotent by database unique constraint.

## Red flags / Viashiria vya mapitio

Submitted observations are immutable. Rules compare actual spend against
budget and verified physical progress, report-vs-actual financial progress,
and reported-vs-verified physical progress. Missing evidence is its own review
finding. Missing numeric inputs remain unknown, not zero. Each finding opens a
bilingual review alert; authorized human review records evidence, explanation,
dispute, confirmation, resolution or legitimate reference outcome. No alert
creates automatic punishment, guilt, or a criminal finding.

## Document anti-reuse / Kuzuia matumizi ya hati mara mbili

The API decodes base64 content and computes SHA-256 server-side. It first
searches the existing canonical `pas.evidence_documents` registry using hash
and normalized document type/number. Potential matches are stored in
`document_submissions` and `document_detections` for review. Existing schema
uniqueness constraints remain in place. A repeat is not automatically
wrongdoing; a reviewer can mark a legitimate shared reference. Production
uploads should use a bounded streaming/object-storage adapter rather than
keeping large payloads in request memory.

## API endpoints

Mounted under `/api/v1/step3`:

| Method | Path | Purpose |
| --- | --- | --- |
| POST / GET | `/freshness` | Add provenance snapshot / list current records, filter by GREEN/YELLOW/GREY/MISSING |
| GET | `/freshness/stats` | Current freshness counts |
| GET | `/sla/{complaint_id}` | Gross/net clock and current escalation level |
| POST | `/sla/pauses/{complaint_id}` | Request evidenced pause |
| POST | `/sla/pauses/{pause_id}/decision` | Independent supervisor decision |
| POST | `/sla/escalations/run` | Idempotent scheduled escalation sweep |
| GET | `/sla/{complaint_id}/escalations` | Paginated history |
| POST | `/red-flags/detect` | Record observation and generate review alerts |
| GET | `/red-flags` | Filter/paginate review alerts |
| POST | `/red-flags/{alert_id}/review` | Evidence/dispute/review/resolution workflow |
| POST | `/documents` | Register bytes, calculate hash, detect potential reuse |
| GET | `/documents/detections` | Paginated reuse detections |
| POST | `/documents/detections/{detection_id}/review` | Authorized human decision |

Example freshness snapshot:

```json
{
  "record_type": "project",
  "record_id": "PRJ-2026-004",
  "original_reported_at": "2026-06-01T10:00:00Z",
  "last_updated_at": "2026-06-02T10:00:00Z",
  "source_reference": "planrep:sync:abc",
  "institution": "Halmashauri ya mfano",
  "officer_ref": "staff-123",
  "payload": {"status": "ONGOING"}
}
```

## Database and tests / Hifadhidata na majaribio

Apply migration 001, then migration 002. Run domain tests with
`pytest -q tests/test_step3_domain.py`; run the complete repository suite with
`pytest -q`. Run SQL checks only against a disposable PostgreSQL 16 + PostGIS
database. Production requires separate least-privilege app roles, migrations
run by deployment tooling, protected secrets, database backups, rate limits,
and review of the host app's authentication and ABAC integration.

**Known integration prerequisite / Sharti la kuunganisha:** The branch database
schema has `complaints`, but no project API/model package or host `app.main` /
`app.db` modules are present in its tracked tree. This step therefore accepts
project observations explicitly and exposes a router factory rather than
silently creating a parallel project domain. The host must initialize `case_sla`
when complaints are routed and bind `configure_router` to real dependencies.
