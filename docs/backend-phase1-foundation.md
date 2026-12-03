# PAS backend — Phase 1 foundation

This branch now has the first modular-monolith backend slice, based on the PAS v2.2 source documents: a FastAPI entry point, SQLAlchemy session/model foundation, citizen authentication, and a tamper-evident audit-chain helper.

## Run locally

```sh
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The development default uses SQLite and initializes the initial schema at startup. Set `DATABASE_URL` for PostgreSQL and `AUTO_INIT_DB=false` where schema migrations are managed separately. Configure a unique `JWT_SECRET` before deploying. Public registration creates citizen accounts only; staff roles must be provisioned through a controlled administrative process.

The remaining v2.2 modules described by `PAS_codes_PART_1_core.md`, `PAS_codes_PART_2_api.md`, and `PAS_codes_PART_3_tests_docs.md` are still to be migrated into this package in subsequent implementation work.
