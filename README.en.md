# Presidential Accountability System (PAS) - English summary

PAS is a Swahili-language **demo** linking citizens and government through project, service and grievance data.
**This is a pilot demo, not an official government system.** All demo data is sample data.

## Stack
FastAPI, PostgreSQL/PostGIS (Docker), single-file static HTML demo (browser `localStorage`).

## Goals (not yet claims)
- 60-second response capability and AI-assisted analysis are goals, not current achievements.

## Privacy note
The WhatsApp channel avoids account creation but is **not anonymous**: the sender's number reaches our webhook via Meta.
A web channel that collects no phone number is provided for users who need stronger privacy. See `docs/PRIVACY_WHATSAPP.md`.

## Remaining work
Phone-number hashing and retention policy, production PostgreSQL, real-site pilots, GePG/NeST integration.

Tests: see the badge/status in `README.md`.
