# Integrations

This reference implementation is deliberately **provider-agnostic**: every
external channel or government system sits behind a small, documented adapter
boundary. Nothing in the core knows vendor details. Per the proposal: *"integrate,
do not rebuild."*

## Citizen channels (§6)

The system exposes two webhook endpoints that mirror real provider callbacks:

```
POST /api/v1/channels/whatsapp    # Meta WhatsApp Cloud API callbacks
POST /api/v1/channels/telegram    # Telegram Bot API updates
```

Both accept the same shape (provider adapters translate native payloads into
it) and are protected by the `X-Webhook-Secret` header (`WEBHOOK_SECRET`):

```json
{
  "from_phone": "+255712345678",
  "text": "Hakuna maji ya kunywa kijiji cha Mtumba",
  "image_base64": "…",          // optional
  "lat": -6.1630, "lon": 35.7516,
  "area_id": 8,
  "citizen_name": "Mama Asha"   // optional
}
```

### Wiring real WhatsApp (Meta Cloud API)

1. Create a Meta app + WhatsApp Cloud API token and subscribe a webhook URL:
   `https://api.example.go.tz/api/v1/channels/whatsapp`.
2. Set `WEBHOOK_SECRET` to the app's `verify token` and check the header in your
   edge layer if Meta cannot send custom headers (a thin reverse-proxy that adds
   the header is the usual pattern).
3. Translate Meta's payload (`messages[].text.body`, `contacts[].wa_id`,
   `messages[].image`) into the shape above — a ~50-line adapter.
4. Voice notes: the proposal keeps the original audio and converts to text
   where available; attach the transcript as `text` and the audio hash as
   `image_base64`-style evidence.

### Wiring real Telegram

1. Create a bot with @BotFather, set the webhook to
   `/api/v1/channels/telegram`.
2. Telegram signs requests with a secret token header (`X-Telegram-Bot-Api-Secret-Token`).
   Map it to `X-Webhook-Secret` at the proxy or adapt the endpoint.

### USSD & SMS (§6)

Short menus for feature phones run with the operator (TCRA-confirmed short
codes). The same intake can be reached by POSTing directly to
`/api/v1/complaints` with `channel: "USSD"`. USSD sessions can resolve a
village via `GET /api/v1/channels/areas/lookup?code=VIL-1`.

### Voice AI (§6)

Kiswahili/local-language voice intake: front the same webhook with a speech-to-
text service; the transcript becomes `text`, `channel: "VOICE"`.

## Government source systems (§3)

The national Data Hub reads GePG, FFARS, PlanRep and NIDA through authorised
APIs. In this implementation those boundaries are:

| System | Boundary in code | Status |
| --- | --- | --- |
| PlanRep | `Project.code` + `/api/v1/projects` | import/sync job to be written in Phase 1 |
| FFARS / GePG | `Project.expenditure` + `Evidence` (receipts) | same |
| NIDA | citizen identity at vault creation (optional `citizen_name/phone`) | optional verification service |
| GovESB | transport-level concern (mTLS queues) | deployment-specific |

A transitional CSV path (with encryption and quarantine, per the proposal) can
load the same endpoints.

## Scheduler jobs (§5, §10)

Cron/scheduler entry points designed to be called periodically (e.g. every 15
minutes; APScheduler/Celery beat in production):

| Job | Endpoint | What it does |
| --- | --- | --- |
| Verification timeouts | `POST /api/v1/complaints/process-timeouts` | 14 days without verification → independent reviewer |
| Predictive radar | `POST /api/v1/alerts/run-detection` | silent areas, SLA breaches, subsidy gaps, missing registers, money-vs-work sweeps |

Example crontab for the pilot:

```cron
*/15 * * * * curl -s -X POST https://pas.example.go.tz/api/v1/complaints/process-timeouts -H "Authorization: Bearer $SVC_TOKEN"
0 * * * *  curl -s -X POST https://pas.example.go.tz/api/v1/alerts/run-detection -H "Authorization: Bearer $SVC_TOKEN"
```

## Security checklist for any deployment

- Set `JWT_SECRET` and `VAULT_ENCRYPTION_KEY` (generate with the commands in
  `.env.example`); never commit `.env`.
- Put the API behind TLS and a reverse proxy; tighten CORS origins to the
  official app/PWA.
- Enable MFA at the edge for staff accounts; the role model (§2, privacy by
  design) is enforced in `app/api/deps.py`.
- Data-subject rights (PDPA 2022): vault records are correctable; deletions
  follow the retention period set with PDPC.
- Pen-test before pilot (UAT per stage-gate G2); keep audit verification
  (`/api/v1/audit/verify`) green — it is the G1 gate requirement.
