# PAS v2.0 database migrations / Uhamishaji wa hifadhidata

This directory contains the first PostgreSQL 16 + PostGIS migration and a
transactional verification suite. It is designed for a fresh development or
CI database. The test file deliberately corrupts one audit row only inside a
transaction and rolls everything back.

```sh
export DATABASE_URL='postgresql://pas:pas_dev_only@localhost:5432/pas'
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/migrations/001_pas_v2_schema.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/tests/verify_schema.sql
```

Migration includes Ngazi tano (five area levels), Nguzo sita za kila siku (six
daily reporting pillars), ticket state and verification guards, 14-day
independent-review routing, identity-vault RLS hooks, immutable records,
document anti-reuse constraints, and the append-only SHA-256 audit chain.

**Important / Muhimu:** Run the verification script as the schema owner on a
disposable database. Its controlled chain-tampering test temporarily disables
one trigger and needs table-owner privileges. Never run that test against
production data. Application roles should not own tables, should not have
TRUNCATE/ALTER privileges, and should set `pas.actor_role`,
`pas.actor_subject`, and `pas.identity_access` transaction-locally only after
application authorization.
