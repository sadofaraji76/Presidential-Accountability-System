# PAS Step 3 quick reference / Mwongozo mfupi wa Hatua ya 3

Database migration order:

```sh
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/migrations/001_pas_v2_schema.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/migrations/002_step3_business_engines.sql
```

Run deterministic engine unit tests:

```sh
python -m pip install -r requirements-dev.txt
pytest -q tests/test_step3_domain.py
```

Run all repository tests:

```sh
pytest -q
```

The Step 3 API router is `app.step3.api.router`. Bind the existing SQLAlchemy
session and authenticated actor dependencies with
`configure_router(database_dependency=get_db, actor_dependency=current_user)`,
then mount at `/api/v1/step3`. Use the host application's ABAC scope check in
addition to the included role checks.

Freshness uses GREEN <=48 hours, YELLOW 48 hours–<14 days, GREY >=14 days, and
MISSING for absent records. GREY and MISSING are never current KPI inputs.
SLA pauses count only after independent supervisor approval. Alerts are
requests for human review, never automated determinations of guilt.
