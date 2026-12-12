# PAS v2.2 — Government System Operations Runbook

Operational instructions for activating and running the Government
Accountability & Reporting System. Everything here was executed and verified
against a real PostgreSQL staging instance during the final operational
validation (2026-12-12): migration 004 applied verbatim, the app started,
and a full VEO→NATIONAL reporting lifecycle completed with 74/74 checks
passing and the test suite green (99 passed / 1 pre-existing warning).

---

## 1. Database engine and connection

The application layer is engine-agnostic (SQLAlchemy); the migration files
are written for **PostgreSQL 16** (`database/README.md` documents the
PostGIS requirement for migration 001).

* Connection is configured through `DATABASE_URL` (read by
  `app/core/config.py`; default `sqlite:///./pas.db` for local dev).
* Production requirements: PostgreSQL 16 with PostGIS and pgcrypto
  available (needed by migration 001), a least-privilege runtime role,
  and secrets provided via environment — never committed.
* The app can create missing tables on startup when `AUTO_INIT_DB=true`,
  but the supported path for staging/production is: apply migrations
  001→004 in order, then run with `AUTO_INIT_DB=false`.

Example environment (staging):

```bash
export DATABASE_URL="postgresql://pas_user:PASSWORD@db-host:5432/pas_staging"
export AUTO_INIT_DB=false
export WEBHOOK_SECRET="<unique-value>"
# production additionally requires:
export JWT_SECRET="<unique-64+-char-secret>"
export VAULT_ENCRYPTION_KEY="<unique-key>"
export ENV=production
```

## 2. Applying migration 004 (government tables)

Migration state must be checked first — never re-apply blindly:

```bash
# Is 004 already applied? (any output row = yes)
psql "$DATABASE_URL" -tAc \
  "SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='gov_reports';"
```

If not applied: back up first, then apply verbatim with stop-on-error:

```bash
# 1. Backup (checksum it and keep it until the change is signed off)
pg_dump "$DATABASE_URL" --no-owner --no-privileges -f pas_pre004_$(date +%Y%m%d_%H%M%S).sql
sha256sum pas_pre004_*.sql

# 2. Apply 004 verbatim
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -X -f database/migrations/004_gov_accountability.sql

# 3. Verify the six tables exist
psql "$DATABASE_URL" -tAc \
  "SELECT table_name FROM information_schema.tables WHERE table_schema='public'
   AND table_name IN ('gov_reports','gov_report_events','gov_reviews','gov_responses',
                      'gov_corrective_actions','gov_escalations') ORDER BY 1;"
```

Expected result (verified on staging): 6 tables, 19 indexes, 24 foreign
keys, 6 CHECK constraints, 1 unique constraint (`gov_reports.reference`).
Migration 004 is additive only — `CREATE TABLE IF NOT EXISTS`, no existing
table altered, no data touched.

Production note: apply 001→004 **in order** on a database that already has
PostGIS/pgcrypto (see `database/README.md`). The verified staging bootstrap
was: ORM `create_all` (26 non-gov tables) + migration 004 verbatim; a fresh
production database instead applies 001–004 in order.

## 3. Starting the Government System

```bash
# install dependencies (once)
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

# start the app (verified command)
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Verify activation:

| Check | Command | Expected |
| --- | --- | --- |
| Health | `curl -s http://localhost:8000/health` | `{"status":"ok","version":"2.2.0"}` |
| Docs | open `http://localhost:8000/docs` | OpenAPI UI (105 paths) |
| Gov routes | `curl -s http://localhost:8000/openapi.json \| jq '[.paths | to_entries[] | select(.key \| startswith("/api/v1/gov"))] \| length'` | 19 paths / 22 operations |
| Auth wall | `curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/api/v1/gov/dashboard` | 401 |

## 4. Test users and the reporting chain (staging fixtures only)

The chain roles are VEO → WEO → COUNCIL_OFFICER → REGION_OFFICER →
NATIONAL_OFFICER, each assigned to the matching level of the five-level area
hierarchy (`areas` table with `parent_id` links). `visible_area_ids()`
derives each officer's scope from their area's subtree; NATIONAL/AUDITOR/ADMIN
see everything.

Do not modify real government accounts. For staging validation, create
clearly-identified test fixtures (the E2E run used `E2E Test *` users with
phones `+2558800000xx`); remove them after the validation exercise.

Login (all roles):

```bash
curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"phone":"+255880000001","password":"<staging-password>"}'
```

## 5. How VEO prepares and submits a report

```bash
TOKEN=<access_token from login>
# prepare (DRAFT) — area_id must be the VEO's own area
curl -s -X POST http://localhost:8000/api/v1/gov/reports \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title":"Ripoti ya mwezi","summary":"...","category":"PERIODIC_PERFORMANCE",
       "area_id":<village_id>,"period_start":"2026-11-01T00:00:00Z",
       "period_end":"2026-11-30T23:59:59Z","review_deadline_days":7}'
# submit — the system derives the receiving authority (parent area level);
# a village report is automatically addressed to the ward's WEO.
curl -s -X POST http://localhost:8000/api/v1/gov/reports/<id>/submit -H "Authorization: Bearer $TOKEN"
```

## 6. How WEO receives and reviews

```bash
# inbox (reports awaiting my action)
curl -s http://localhost:8000/api/v1/gov/reports/inbox -H "Authorization: Bearer $WEO_TOKEN"
# acknowledge receipt (distinct from approval) → RECEIVED
curl -s -X POST .../api/v1/gov/reports/<id>/acknowledge -H "Authorization: Bearer $WEO_TOKEN"
# request corrections → RETURNED_FOR_CORRECTION (report returns to the VEO)
curl -s -X POST .../api/v1/gov/reports/<id>/review -H ... \
  -d '{"decision":"REQUEST_CORRECTION","observations":"...","instructions":"..."}'
# after the VEO answers (respond endpoint) and the report is back: APPROVE
curl -s -X POST .../api/v1/gov/reports/<id>/review -H ... -d '{"decision":"APPROVE",...}'
```

## 7. Upward movement to Council, Region and National

The implemented upward path rides the escalation primitive hop by hop:
the current receiving authority escalates ("matter exceeds my authority"),
and the **next level** records `RESUME_REVIEW` — the report then sits with
that level for review. Verified sequence (staging):

```
WEO escalate → COUNCIL decides RESUME_REVIEW → RECEIVED
COUNCIL escalate → REGION decides RESUME_REVIEW → RECEIVED
REGION escalate → NATIONAL decides RESUME_REVIEW → RECEIVED → NATIONAL reviews (APPROVE)
```

Escalating above national level is rejected (409) — by design.

## 8. Corrective actions

```bash
# create on an approved/received report (traceable to the report)
curl -s -X POST .../api/v1/gov/reports/<id>/actions -H ... \
  -d '{"issue":"...","responsible_office":"...","owner_user_id":<veo_id>,
       "due_days":14,"evidence_required":true,"requires_independent_verification":true}'
# assign → ASSIGNED; owner posts progress → IN_PROGRESS
curl -s -X POST .../api/v1/gov/actions/<aid>/assign?owner_user_id=<veo_id> -H ...
curl -s -X POST .../api/v1/gov/actions/<aid>/progress -d '{"note":"..."}' -H ...
# evidence (required before verification), then verification by AUDITOR
curl -s -X POST .../api/v1/gov/actions/<aid>/evidence -d '{"note":"..."}' -H ...
curl -s -X POST .../api/v1/gov/actions/<aid>/verify -d '{"confirmed":true,"note":"..."}' -H <AUDITOR_TOKEN>
```

Enforced (all verified live): unassigned officers cannot impersonate the
owner (403); evidence cannot be bypassed (409); the owner can never verify
their own work (403); independent verification requires AUDITOR/ADMIN (403
otherwise); an unverified action blocks closure.

## 9. Escalation of unresolved matters

```bash
curl -s -X POST .../api/v1/gov/reports/<id>/escalate -H ... \
  -d '{"escalation_type":"UNREVIEWED_OVERDUE","reason":"...","evidence_hash":"<sha256>"}'
# the next level (one above the current recipient) records its decision:
curl -s -X POST .../api/v1/gov/escalations/<esc_id>/decide -H ... \
  -d '{"decision":"RESUME_REVIEW","note":"..."}'   # or RETURN_FOR_CORRECTION / CLOSE
```

Unauthorized users cannot decide (403, verified). The full original history
is preserved — escalation never rewrites events.

## 10. Closure

```bash
curl -s -X POST .../api/v1/gov/reports/<id>/close -H ... \
  -d '{"note":"Kazi zote zimekamilika na kuthibitishwa."}'
```

Closure is rejected (409) unless the report is APPROVED/ESCALATED with
every corrective action VERIFIED, corrections answered, and no pending
escalation. The closing officer/timestamp/note are recorded and the
complete history stays retrievable.

## 11. Inspecting audit history

```bash
# full report history (events + reviews + responses + actions + escalations)
curl -s http://localhost:8000/api/v1/gov/reports/<id>/history -H "Authorization: Bearer $TOKEN"
# hash-chain integrity (authoritative check)
curl -s http://localhost:8000/api/v1/audit/verify -H "Authorization: Bearer $AUDITOR_TOKEN"
# → {"valid":true,"entries":23,"broken_at_id":null}
```

## 12. Dashboards and notifications

`GET /api/v1/gov/dashboard` — every figure is computed from live rows in
the caller's subtree (verified against direct SQL on staging). Alerts are
recorded as area-scoped `alerts` rows (12 recorded during the E2E run);
**no SMS/email/push delivery is claimed** — none is configured in this
environment.

## 13. Scheduler sweep

`POST /api/v1/gov/sweep` (NATIONAL_OFFICER/ADMIN) detects overdue reviews
and actions. In production schedule it with cron:

```
*/30 * * * * curl -s -X POST http://localhost:8000/api/v1/gov/sweep -H "Authorization: Bearer $NATIONAL_TOKEN"
```

## 14. Verified test results (final regression)

* Full suite: `PYTHONPATH=. python -m pytest -q` →
  **99 passed, 0 failed, 0 skipped, 1 warning** (226.87s).
  The warning is the pre-existing Starlette/httpx deprecation notice.
* Gov workflow targeted: `PYTHONPATH=. python -m pytest tests/test_gov_workflow.py -q`
  → **17 passed, 1 warning** (includes the new inbox regression test).
* Previous confirmed baseline: 98 passed, 1 warning. The +1 is the new
  regression test for the inbox pagination defect found and fixed during
  live activation (`app/api/v1/gov.py` — `.offset/.limit` were applied to
  the query result instead of the query itself).
