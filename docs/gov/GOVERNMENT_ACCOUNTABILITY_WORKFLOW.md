# PAS v2.2 — Government Accountability & Reporting Workflow

This document describes the **implemented** institutional report lifecycle of
the PAS Government System: how reports originate at the appropriate
administrative level, move upward through the correct receiving authorities,
are acknowledged, reviewed, answered, generate traceable corrective actions,
escalate when necessary, and close only after verified conditions.

Everything described here exists in code and is covered by automated tests
(`tests/test_gov_workflow.py`, 17 tests; full suite 99 passing).

---

## A. Government reporting lifecycle (Stage A–I)

```
DRAFT ──submit──▶ SUBMITTED ──acknowledge──▶ RECEIVED ──review──▶ APPROVED ──close──▶ CLOSED
  │ (prepare)        (upward                 (receipt       │
  │                  transmission)            ≠ approval)   ├──REQUEST_CORRECTION──▶ RETURNED_FOR_CORRECTION
  │                                                             │            ▲ (answered)
  │                                                             │            │
  │                                                             └──respond───┘ (→ RECEIVED for re-review)
  │
  └── from RECEIVED: REJECT (terminal), REFER_SPECIALIZED → ESCALATED
                      escalate (any live state)  → ESCALATED (pending escalation)
                      decide escalation: RESUME_REVIEW → RECEIVED |
                                        RETURN_FOR_CORRECTION |
                                        CLOSE → CLOSED
```

## B. Administrative and institutional reporting flow

The receiving authority is **derived from the five-level area hierarchy** in
the database (never client-supplied):

| Report origin level | Upward receiving authority |
| --- | --- |
| VILLAGE (VEO) | WARD — WEO |
| WARD (WEO) | COUNCIL — COUNCIL_OFFICER |
| COUNCIL (COUNCIL_OFFICER) | REGION — REGION_OFFICER |
| REGION (REGION_OFFICER) | NATIONAL — NATIONAL_OFFICER |
| NATIONAL (NATIONAL_OFFICER) | terminal (no higher level) |

Escalation moves the report **one level above the current recipient**
(a report received at ward escalates to council). Specialized referral
(`REFER_SPECIALIZED`) routes to POLICE or AUDITOR — their specialized
oversight role is preserved; they do not sit in the reporting chain itself.

## C. Role and permission matrix (actual repository definitions)

Roles are as defined in `app/core/types.py` and the existing service layer:

| Role | Prepare | Submit own | Acknowledge/Review (as recipient) | Corrective actions | Escalate | Verify actions | Dashboard |
| --- | --- | --- | --- | --- | --- | --- | --- |
| VEO | own area | own drafts | — (chain: as WEO-recipient only when addressed) | progress+evidence (own) | — | own work: never | subtree |
| WEO | own area | own drafts | at WARD level (addressed reports) | assign/propose | yes | not own work | subtree |
| COUNCIL_OFFICER | own area | own drafts | at COUNCIL level | assign/propose | yes | not own work | subtree |
| REGION_OFFICER | own area | own drafts | at REGION level | assign/propose | yes | not own work | subtree |
| NATIONAL_OFFICER | any | own drafts | at NATIONAL level | assign/propose | yes (top) | not own work | national |
| POLICE | — | — | referral review only | — | — | — | referral area scope |
| AUDITOR | — | — | referral review only | — | — | independent verification | national |
| ADMIN | any | any draft | any | any | yes | yes (override) | national |
| CITIZEN | — | — | — | — | — | — | 403 (Citizen System only) |

Enforcement is server-side: the authenticated user is the actor; client
identity fields are never trusted (Patch A convention extended).

## D. Report status-transition table

Every transition is validated in `app/services/gov.py`; invalid ones raise
409. Each writes a `gov_report_events` row + hash-chained audit entry.

| From | Event (endpoint) | To | Authorized actor | Guard |
| --- | --- | --- | --- | --- |
| DRAFT | PREPARED (POST /gov/reports) | DRAFT | chain role | area scope covers report area |
| DRAFT | SUBMITTED (POST …/submit) | SUBMITTED | preparing officer only | no live duplicate fingerprint; recipient derived |
| SUBMITTED | RECEIPT_ACKNOWLEDGED (…/acknowledge) | RECEIVED | current recipient only | role+area match |
| RECEIVED | REVIEW_APPROVED (…/review) | APPROVED | recipient, ≠ author | decision recorded |
| RECEIVED | REVIEW_REJECTED | REJECTED (terminal) | recipient, ≠ author | observations required |
| RECEIVED | RETURNED_FOR_CORRECTION | RETURNED_FOR_CORRECTION | recipient | instructions required |
| RECEIVED | REFER_SPECIALIZED / escalate | ESCALATED | recipient/chain | referral target recorded |
| RETURNED_FOR_CORRECTION | CORRECTION_ANSWERED (…/respond) | RECEIVED | preparing officer | body recorded; goes back to recipient |
| APPROVED / ESCALATED (decided CLOSE) | CLOSED (…/close) | CLOSED | recipient/chain | no unverified actions, no pending escalations, corrections answered |
| live states | ES CALATED (…/escalate) | ESCALATED | chain in scope | new recipient above current |

## E. Corrective-action lifecycle

```
PROPOSED ──assign──▶ ASSIGNED ──progress──▶ IN_PROGRESS ──evidence (if required) ──verify──▶ VERIFIED
   ▲                    (re-verify rejected: stays IN_PROGRESS, note recorded)
   └ created against RECEIVED/APPROVED/ESCALATED reports, traceable via report_id
```

Rules:
* The action is always traceable to its generating report (`report_id`).
* Completion is **never a bare status flip**: when `evidence_required`, an
  evidence note must exist before verification; the owner can never verify
  their own work (`owner ≠ verifier` enforced server-side).
* `requires_independent_verification` reserves verification to AUDITOR/ADMIN.
* Progress history is append-only JSON (`progress_history`).

## F. Escalation and verification rules

Escalation types (`GovEscalationType`): UNREVIEWED_OVERDUE, RESPONSE_OVERDUE,
ACTION_OVERDUE, EVIDENCE_NOT_PROVIDED, EXCEEDS_AUTHORITY, SERIOUS_ISSUE,
SPECIALIST_REFERRAL. Every escalation records: originating report, reason,
initiator, previous recipient, new recipient, timestamp, evidence hash
(optional), and the decision (RESUME_REVIEW / RETURN_FOR_CORRECTION / CLOSE)
with its author and note. A pending escalation blocks closure.

Verification rules: verification is by the receiving authority in scope;
independent verification is AUDITOR/ADMIN-only; the verifier is never the
action owner. The audit chain stays verifiable via `GET /audit/verify`.

## G. API endpoint inventory (all implemented and tested)

| Method | Path | Purpose |
| --- | --- | --- |
| POST | /api/v1/gov/reports | Stage A prepare (draft) |
| GET | /api/v1/gov/reports | list (scope-filtered, status/area/officer filters) |
| GET | /api/v1/gov/reports/inbox | reports awaiting my receipt/review |
| GET | /api/v1/gov/reports/{id} | read (area-scope enforced) |
| PATCH | /api/v1/gov/reports/{id} | edit DRAFT only |
| POST | /api/v1/gov/reports/{id}/submit | Stage B/C submit + upward routing |
| POST | /api/v1/gov/reports/{id}/acknowledge | Stage D receipt |
| POST | /api/v1/gov/reports/{id}/review | Stage E review (4 decisions) |
| POST | /api/v1/gov/reports/{id}/respond | Stage F correction answer |
| POST | /api/v1/gov/reports/{id}/actions | create corrective action |
| GET | /api/v1/gov/reports/{id}/actions | list report's actions |
| POST | /api/v1/gov/actions/{id}/assign | assign to officer |
| POST | /api/v1/gov/actions/{id}/progress | Stage G progress update |
| POST | /api/v1/gov/actions/{id}/evidence | submit required evidence |
| POST | /api/v1/gov/actions/{id}/verify | authorized verification |
| POST | /api/v1/gov/reports/{id}/escalate | Stage H escalation |
| GET | /api/v1/gov/reports/{id}/escalations | list escalations |
| POST | /api/v1/gov/escalations/{id}/decide | higher-authority decision |
| POST | /api/v1/gov/reports/{id}/close | Stage I closure (conditions enforced) |
| GET | /api/v1/gov/reports/{id}/history | complete lifecycle history |
| GET | /api/v1/gov/dashboard | scope-filtered status counts |
| POST | /api/v1/gov/sweep | scheduler: overdue detection → alerts |

## H. Database models and migration

New tables (SQLAlchemy models in `app/models/institutional.py`):

* `gov_reports` — the report with workflow state, period, routing columns.
* `gov_report_events` — append-only transmission/state history.
* `gov_reviews` — review decisions (author, timestamp, instructions).
* `gov_responses` — originating level's answers to correction requests.
* `gov_corrective_actions` — traceable actions with evidence/verification.
* `gov_escalations` — escalation records with decisions.

Migration: `database/migrations/004_gov_accountability.sql` — additive
(`CREATE TABLE IF NOT EXISTS`, validated CHECK constraints); no existing
table is altered, no data touched. Existing models are reused: areas,
users, alerts (notifications), audit_log (hash chain), evidence (no
duplicates created).

## I. Notification behavior

Workflow events produce **recorded** alerts (the existing PAS notification
mechanism — `Alert` rows, area-scoped to the recipient area), never
interface-only toasts. Alert types: GOV_REPORT_SUBMITTED (→ recipient area),
GOV_REPORT_RECEIVED (→ origin area), GOV_REPORT_RETURNED (→ origin area),
GOV_REPORT_ESCALATED (RED, → new recipient area), GOV_REPORT_CLOSED,
GOV_ACTION_ASSIGNED, GOV_ACTION_DUE_SOON, GOV_ACTION_OVERDUE (RED),
GOV_REVIEW_OVERDUE (RED), GOV_VERIFICATION_REQUESTED. Alert bodies contain
the reference and the workflow fact only — no restricted content beyond it.

## J. Dashboard indicators and data sources

`GET /api/v1/gov/dashboard` computes every figure from live rows:

| Indicator | Source |
| --- | --- |
| reports.total / by_status (incl. awaiting_receipt, awaiting_review, returned, escalated, closed) | `gov_reports` filtered by caller subtree |
| corrective_actions.total / by_status / overdue | `gov_corrective_actions` (due_date < now, not VERIFIED) |
| escalations.total / pending | `gov_escalations` |
| notification_counts.total | `alerts` where entity='gov_report' |

Scope: lower-level officers see their subtree only; national-level roles see
everything (consistent with `visible_area_ids`).

## K. Test results

Executed with `PYTHONPATH=. python -m pytest -q`:

* Government workflow tests: **17 passed** (lifecycle steps 1–15, duplicates,
  security negatives, scope filtering, sweep, notifications, history,
  Citizen System compatibility, plus the gov-inbox regression test added
  during live activation).
* Full suite: **99 passed, 0 failed** (82 pre-existing — Citizen System and
  KPI reports intact — plus the 17 gov tests).
* One known harmless deprecation warning (Starlette/httpx) — pre-existing,
  not a failure.

## L. Known limitations

1. The inbox endpoint caps at 200 rows; deep pagination is via the list
   endpoint (limit ≤ 500 per call).
2. Escalation from national level is terminal — by design; there is no
   higher administrative authority.
3. The follow-up sweep (`POST /gov/sweep`) is manual/cron-triggered; no
   background scheduler is bundled (same as the existing radar detection).
4. Notifications are recorded alerts; no push/SMS delivery is wired in the
   sandbox (channels bridge exists separately) — same limitation as the rest
   of PAS.
5. The two-step escalation approval (request → separate decision) is a
   single decide call here; a full two-step flow is deferred with Patch A's
   v3.0 items.
