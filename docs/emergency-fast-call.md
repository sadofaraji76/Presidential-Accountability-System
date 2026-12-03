# PAS Emergency Fast Call / Mwito wa Dharura wa PAS

PAS includes a dedicated suspected-kidnapping Fast Call at `/emergency-fast-call` and API routes under `/api/v1/emergency-fast-call`.

## Configure contact number

Set `PAS_KIDNAPPING_EMERGENCY_NUMBER` only after the responsible authority has provided and verified the official number. It is intentionally empty by default. The Fast Call page then displays an unconfigured status and no `tel:` link; it does not substitute a guessed number.

```sh
PAS_KIDNAPPING_EMERGENCY_NUMBER="<official-number-supplied-by-authority>"
```

The API can record an alert without an account. Phone and optional consented GPS are encrypted at application level. GPS absence never blocks reporting. Public activation responses contain only incident reference/status and do not reveal reporter number, location, or responder details.

## Response workflow

Authorized personnel use the restricted incident endpoints to acknowledge, assign, respond, resolve, mark false alarm, or mark unable to locate. Each accepted transition has an actor/timestamp event. A brief accidental-cancellation window applies only to the authenticated reporter and does not delay initial alert recording. Duplicate alerts are recorded and linked, not discarded. Rate limiting is configurable and returns an error rather than silently dropping an alert.

Delivery status is `NOT_CONFIGURED` until an authenticated provider callback confirms delivery. This repository does not currently integrate an SMS/telephony delivery provider or trace mobile-network location. Telecom assistance is an auditable legal-request boundary only; an authorized provider integration and legal process are required for any network-level assistance.

Apply `database/migrations/003_emergency_fast_call.sql` after the PAS schema migrations for PostgreSQL. SQLite development can create the ORM tables, but it does not exercise migration or provider-specific Step 3 SQL. Sensitive emergency data is restricted to authorized response roles; follow the configured retention schedule and local legal process before production use.
