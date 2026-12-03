# PostgreSQL/PostGIS data layer

For the PAS business-engine migration details, initialization and safe test
procedure, see `docs/STEP3_BUSINESS_LOGIC.md` and the migration notes below.

## Migrations / Uhamisho

1. Apply `database/migrations/001_pas_v2_schema.sql` to a new PostgreSQL 16
   database with PostGIS and pgcrypto available.
2. Apply `database/migrations/002_step3_business_engines.sql` next.
3. Run SQL verification scripts only on disposable databases.

Step 3 adds provenance snapshots, configurable engine settings, case SLA and
pause history, escalation history, immutable project observations, review
alerts/events, and document submission/reuse-review records. It preserves the
constraints in migration 001.

Use a least-privilege runtime DB role. The runtime role should not own schema
objects or have ALTER, TRUNCATE, or unrestricted audit access. Schedule SLA
sweeps through a trusted worker identity.
