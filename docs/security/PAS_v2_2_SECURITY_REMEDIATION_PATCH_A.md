# PAS v2.2 — Security Remediation Patch Set A

- **Branch:** `security/remediation-patch-a` (base: `main` @ `dea1c27`)
- **Scope:** authorization and access-control remediation only. No
  architecture migration, no PAS v3.0 work, no production deployment.
- **Status:** implemented and tested. Full suite: **80 passed** (baseline on
  `main` was 59 passed; 21 tests added, 1 updated for the new secure
  semantics).

## 1. Vulnerabilities addressed

The audit traced each endpoint through its service, model, schema and
authorization dependencies before any change was made. Findings:

| # | Endpoint(s) | Vulnerability |
| --- | --- | --- |
| V1 | `GET /api/v1/reports/kpi`, `GET /api/v1/reports/freshness` | Authenticated the caller but never validated the requested `area_id`: any account (including `CITIZEN`) could pull aggregate statistics for **any** area; nonexistent `area_id` returned `200` with empty data (silent enumeration). |
| V2 | `GET /api/v1/areas/{area_id}/picture` | Same class as V1 but worse: the 60-second aggregate picture was **fully unauthenticated**. |
| V3 | `GET /api/v1/complaints/{reference}`, `GET .../timeline` | Role check only, no area check: any staff account could read complaints (including internal notes, verification records, pause reasons) from **any** area in the country. |
| V4 | `POST /api/v1/complaints/{reference}/verify` | Used `get_optional_user`: **anonymous users could close or reopen tickets**. Verifier identity was taken from the client-supplied `verifier_name` field (spoofable audit identity). `TIMEOUT_AUTO` was callable by clients. |
| V5 | `POST /api/v1/complaints/{reference}/assign` | Assignee validated only for existence: a `CITIZEN`, an inactive account, an out-of-area officer, or an `AUDITOR` (read-only role) could be made ticket owner; assigners were not checked against their own scope. |
| V6 | `POST .../outcome`, `POST .../reopen`, `POST .../resume-clock` | No area-scope check on the ticket; only role + (for outcome) owner identity were checked. |
| V7 | `POST .../pause-clock` | **Trusted a client-supplied `supervisor_user_id` as proof of supervisor authorization** — any manager could impersonate any user (≠ owner) as pause approver, including on tickets outside their area. |
| V8 | `GET /api/v1/complaints/track` | The intentionally public tracking endpoint returned full internal action records: staff actor names ("Owner: Victor Veo"), internal notes, and pause reasons. |

## 2. Files changed

| File | Change |
| --- | --- |
| `app/api/v1/reports.py` | Added `REPORT_STAFF` role gate + `_authorized_report_area()`: area existence (404), subtree-scope validation via `require_area_access` (403). Applied to `/kpi` and `/freshness`. |
| `app/api/v1/areas.py` | `GET /areas/{area_id}/picture` now requires authentication and area scope (`require_area_access`). |
| `app/api/v1/complaints.py` | New `_get_authorized()` resource-level guard (staff + area scope, 403) used by detail, timeline, assign, outcome, verify, reopen, pause, resume; verification switched to `get_current_user` with staff/role/method checks and server-side identity; assignment validation (active, role, institutional/area compatibility both ways); pause-clock no longer trusts `supervisor_user_id` (requester is the accountable approver; owner cannot pause; unassigned tickets cannot be paused); `/track` returns a safe public projection. |
| `app/schemas/complaint.py` | `VerifyIn.verifier_name` removed (extra fields are ignored, so old clients still work). `PauseIn.supervisor_user_id` deprecated — accepted but never trusted. |
| `app/services/complaints.py` | `pause_clock()` now takes the authenticated requester as the recorded, accountable approver (same supervisor-≠-owner rule); `verify()` documents that identity must be supplied by the API layer from the authenticated user. |
| `tests/test_areas.py` | Updated for authenticated `/picture`. |
| `tests/test_complaints.py` | Updated pause/verify tests to the new secure semantics. |
| `tests/test_security_patch_a.py` | NEW: 21 security regression tests (all ten required scenarios). |

## 3. Endpoints secured

- `GET /api/v1/reports/kpi` (V1)
- `GET /api/v1/reports/freshness` (V1)
- `GET /api/v1/areas/{area_id}/picture` (V2)
- `GET /api/v1/complaints/{reference}` (V3)
- `GET /api/v1/complaints/{reference}/timeline` (V3)
- `POST /api/v1/complaints/{reference}/verify` (V4)
- `POST /api/v1/complaints/{reference}/assign` (V5)
- `POST /api/v1/complaints/{reference}/outcome` (V6)
- `POST /api/v1/complaints/{reference}/reopen` (V6)
- `POST /api/v1/complaints/{reference}/pause-clock` (V7)
- `POST /api/v1/complaints/{reference}/resume-clock` (V6)
- `GET /api/v1/complaints/track` (V8 — public by design, now a safe projection)

`POST /api/v1/complaints` (public intake) and `GET /api/v1/complaints`
(listing, already scoped by `visible_area_ids`) were audited and are
intentionally unchanged.

## 4. Authorization rules introduced

1. **Deny by default.** Every previously missing check now fails closed
   (missing role → 403; missing token → 401; unknown area → 404; invalid
   assignment → 422).
2. **Reports and aggregates are staff-only.** `REPORT_STAFF` = VEO, WEO,
   COUNCIL_OFFICER, REGION_OFFICER, NATIONAL_OFFICER, POLICE, AUDITOR,
   ADMIN. Citizens track their own tickets through `/complaints/track`.
3. **Area scope.** For area-bound roles (`visible_area_ids(db, user)` is a
   set), a resource is accessible only if its `area_id` is inside the
   caller's subtree. `None` (ADMIN / NATIONAL_OFFICER / AUDITOR) means
   unrestricted national access — preserved, not a bypass. An empty set
   (staff account with no area) denies everything.
4. **Verification identity is server-side.** `verified_by_name` is now
   `"ROLE:Full Name"` derived from the authenticated token. It is never
   taken from the request. Anonymous → 401; citizens → 403. Additionally:
   `INDEPENDENT_REVIEWER` is reserved to AUDITOR; `TIMEOUT_AUTO` is
   system-only (422 for clients).
5. **Assignment rules.** Assignee must exist (422), be active (422), hold a
   complaint-manager role — never CITIZEN or AUDITOR (422) — and have a
   scope that covers the complaint's area (422). The assigner must have a
   scope covering both the complaint and (for area-bound assigners) the
   assignee's area (403).
6. **Pause accountability.** The approver recorded on `sla_pauses.approved_by_id`,
   in the action log and in the hash-chained audit entry is the authenticated
   requester. The ticket owner can never pause their own clock, and an
   unassigned ticket cannot be paused. A client-supplied
   `supervisor_user_id` is ignored entirely.
7. **Public tracking is a limited projection.** `/track` keeps its
   reference + complainant-phone credential model, but returns only the
   action type and timestamp — never actor names, internal notes or pause
   reasons. Anonymous complaints (no vault record) still cannot be
   phone-matched; this is unchanged v2.2 behavior (see limitations).
8. **Existing audit logging preserved.** All record_audit calls are kept;
   pause/verify audit entries now carry trustworthy actor strings.

## 5. Tests added and their actual results

`tests/test_security_patch_a.py` (run with the real app, real DB session
and real auth token flow from `conftest.py` — the security logic is never
mocked):

| Required scenario | Test | Result |
| --- | --- | --- |
| 1. Anonymous cannot verify | `test_anonymous_cannot_verify` | PASS (401) |
| 2. Citizen cannot verify | `test_citizen_cannot_verify` | PASS (403; status unchanged) |
| 3. Cross-area complaint detail denied | `test_out_of_area_user_cannot_get_complaint` | PASS (403) |
| 4. Cross-area timeline denied | `test_out_of_area_user_cannot_access_timeline` | PASS (403) |
| — | `test_staff_cannot_verify_out_of_area_complaint` | PASS (403; still PENDING_VERIFICATION) |
| 5. Cross-area KPI denied | `test_kpi_denied_for_out_of_scope_area` | PASS (403 in-scope 200, missing area 404) |
| 6. Cross-area freshness denied | `test_freshness_denied_for_out_of_scope_area` | PASS (403/200/404) |
| — | `test_kpi_denied_for_citizen_and_anonymous` | PASS (403/401) |
| — | `test_national_and_auditor_retain_report_access` | PASS (200) |
| 7. Forged verifier name ignored | `test_forged_verifier_name_is_ignored` | PASS (stored identity `WEO:William Weo`) |
| 8. Forged supervisor ID cannot authorize pause | `test_forged_supervisor_id_cannot_authorize_pause`, `test_owner_cannot_pause_with_any_supervisor_id` | PASS (409; `approved_by_id` = requester) |
| 9. Invalid/unauthorized assignment rejected | `test_assignment_to_unknown_user_rejected`, `..._to_citizen_rejected`, `..._to_auditor_rejected`, `..._to_inactive_user_rejected`, `..._to_out_of_area_staff_rejected`, `test_out_of_area_manager_cannot_assign` | PASS (422/403; ticket stays unowned) |
| 10. Legitimate functionality retained | `test_authorized_lifecycle_still_works`, `test_public_tracking_projection_is_safe`, `test_admin_and_national_retain_full_access` | PASS |

**Execution record (honest):** `python -m pytest -q` → **80 passed in
157.52s**, no failures, no skips. Baseline on `main` before changes: 59
passed. No existing test had to be deleted; `test_areas.py` /
`test_complaints.py` were updated because the endpoints' contract changed
(deliberately): `/picture` now requires a token, and pause/verify now use
server-side identities.

## 6. Known limitations

1. **Pause approval is still one-step.** The authenticated manager both
   requests and records the pause. This removes the impersonation
   vulnerability but not the single-actor trust; the written reason and the
   accountable audit entry are the compensating controls. See §7.
2. **`/track` for anonymous complaints.** A complaint filed
   `is_anonymous=True` has no vault record, so the phone match cannot
   perform ownership verification; anyone holding the reference can track
   it. This is pre-existing v2.2 behavior; the projection is now safe (no
   PII, no internal fields), but reference numbers remain the only secret.
   Follow-up: rate-limit `/track` and add per-complaint tracking codes.
3. **`GET /api/v1/complaints` (list)** already scopes by area, but
   cross-area **filtering** is not separately validated; it inherits the
   scope from `visible_area_ids`, which is correct, but no explicit test
   covered the `area_id` filter until this patch set.
4. **Area hierarchy reads** (`GET /areas`, `/areas/{id}`, `/areas/{id}/children`,
   `/guest-registers/ward/{id}/subtree`) remain unauthenticated; they expose
   the hierarchy only (no case data). Kept out of scope to avoid breaking
   the public frontend; flagged below.
5. **`TIMEOUT_AUTO`** remains a valid `VerificationMethod` enum value for
   the system scheduler; clients sending it now get 422.

## 7. Deferred: SLA supervisor approval (two-step architecture)

PAS v2.2 cannot safely support true supervisor approval: there is no
persistent approval-request entity, and the current model
(`sla_pauses.approved_by_id` + `complaint_actions`) has no state machine for
a pending request. Patch A therefore **does not fake it**. The required
architecture, to be designed in PAS v3.0 (tracked as a follow-up task, not
started here):

1. `POST /complaints/{ref}/pause-clock` creates a `PauseRequest` with
   status `REQUESTED` (reason, evidence reference, requester identity from
   the token). The clock is **not** paused yet.
2. A separate authenticated supervisor (role/area-qualified, ≠ owner,
   ≠ requester) calls `POST /complaints/{ref}/pause-clock/{request_id}/decide`
   to `APPROVE`/`REJECT` with a written decision note. Only on approval is
   the clock paused and the SLA pause row created with
   `approved_by_id = deciding supervisor`.
3. Constraints: advisory locking per case, one active request per case,
   request expiry, and hash-chained audit entries for both steps.
   (The Postgres step3 engine in `database/migrations/002` already models
   this: `sla_pauses` with `REQUESTED/​APPROVED/REJECTED/ENDED` and a
   `guard_sla_pause_update` trigger — reuse that design.)

No migration was added for this in Patch A because no schema change was
needed for the remediation itself (see next section).

## 8. Migration implications

- **No schema changes. No new migrations.** The patch deliberately avoids
  schema changes: no `verified_by_user_id` column was added. The server-side
  verifier identity is stored in the existing `complaint_verifications.verified_by_name`
  column as `"ROLE:Full Name"`, which is backward compatible with readers
  expecting a display string. Old rows keep whatever they had.
- The repo has **no Alembic**; production schema is managed by the raw SQL
  files under `database/migrations/` (001–003), and tests create tables via
  `Base.metadata.create_all` in `conftest.py`. Since Patch A adds no
  columns, constraints or indexes, nothing to backfill or migrate exists.
- Wire compatibility: `VerifyIn` no longer declares `verifier_name` and
  `PauseIn.supervisor_user_id` is optional/deprecated — Pydantic ignores
  unknown fields, so **old clients keep working** (they simply stop having
  their forged fields honored).
- `AUTO_INIT_DB` (`Base.metadata.create_all` at startup) remains the
  development bootstrap it already was; it is not a substitute for
  production migrations and Patch A does not change that posture.

## 9. Remaining security risks (not addressed by Patch A)

1. **Unauthenticated hierarchy reads** (`/areas`, `/areas/{id}`,
   `/areas/{id}/children`, `/guest-registers/ward/{id}/subtree`) — expose
   only the area tree, but should eventually be authenticated or cached
   publicly by design.
2. **No rate limiting** on auth login, public complaint intake or
   `/complaints/track` (brute-force of reference numbers is plausible;
   references are `PAS-YYYY-000001`-style sequential).
3. **`/track` ownership for anonymous complaints** rests on the reference
   number alone (see §6.2).
4. **JWT revocation** — no logout/blacklist; access tokens are valid until
   expiry (`access_token_expire_minutes`, default 480).
5. **`process-timeouts`** is a manual staff trigger; moving it to a
   privileged cron identity would match the least-privilege posture the
   database README already requires.
6. **Step3 API surface** (`/api/v1/step3/*`) has its own role checks but was
   not in Patch A scope; audit it before v3.0.
7. **Other aggregate endpoints** (alerts, assets, facilities, subsidies,
   guest registers, projects, contracts, land disputes, suggestions) were
   spot-checked (all list endpoints already scope by `visible_area_ids`);
   a systematic per-endpoint review is recommended for Patch Set B.

## 10. Verification performed

- Baseline suite on `main`: 59 passed (before any change).
- Full suite on the branch: **80 passed, 0 failed, 0 skipped**.
- `ruff check` on changed files: no new errors introduced (pre-existing
  repo-wide B008 FastAPI-idiom warnings unchanged).
- `python -m py_compile` on every changed file: clean.
