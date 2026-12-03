# Environment variables

Development may use SQLite and `AUTO_INIT_DB=true` for local feature work. Production must use PostgreSQL/PostGIS, `AUTO_INIT_DB=false`, migration-managed schema, unique secrets, and explicit CORS origins. See `.env.example` for supported settings.

`PAS_KIDNAPPING_EMERGENCY_NUMBER` is optional and intentionally has no default. Until the responsible authority supplies and verifies a number, the emergency page reports that no number is configured and suppresses the call link. Never enter an unverified emergency number.

Emergency controls include `EMERGENCY_CANCEL_WINDOW_SECONDS`, `EMERGENCY_DUPLICATE_WINDOW_SECONDS`, `EMERGENCY_RATE_LIMIT_COUNT`, and `EMERGENCY_RATE_LIMIT_WINDOW_SECONDS`. Provider delivery must remain `NOT_CONFIGURED` until a delivery adapter confirms an outcome. PAS does not perform live carrier tracing; telecom assistance requests require an authorized actor and legal-authority reference.
