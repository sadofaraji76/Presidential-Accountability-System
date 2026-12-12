# PAS v2.2 — Government Reporting Console (frontend)

Maelezo ya usanifu, uunganishaji wa API, majaribio na ku-deploy kwa
console ya uripoti wa serikali (`app/static/gov.html`) — frontend inayofanya
kazi na backend halisi ya PAS (FASTAPI) moja kwa moja.

---

## 1. Muhtasari wa usanifu

| Kipengele | Uamuzi | Sababu |
|---|---|---|
| Faili | `app/static/gov.html` (faili moja: HTML + CSS + JS) | Inafuatia mtindo uliopo wa `app/static/emergency-fast-call.html`; hakuna build step, hakuna framework mpya, hakuna npm |
| Kutoweka build | Plain JS (ES2020), `fetch()` | Inabaki ndani ya usanifu wa PAS; inaruhusu kuhosti kama static file |
| Auth | `POST /api/v1/auth/login` (simu + nenosiri) → Bearer token → `sessionStorage` | Backend ndiye mamlaka; token haipitiki kwenye restart (mazingira ya ofisi) |
| Hali/ruhusa | Inasoma role + area_id kutoka `/auth/me`; **server ndiye anayethibitisha kila kitendo** | UI inaficha vitendo visivyoruhusiwa; ikiwa mtumiaji atajaribu, API inakataa (403) na UI inaonyesha kosa halisi |
| Data | Hakuna mock — kila kitu kinatoka kwenye API | Agizo: "Do not create fake success responses" |

### Kwa nini faili jipya, si kubadilisha `index.html`?

`index.html` (demo ya localStorage, views 18) **imehifadhiwa kamili bila kubadilishwa** —
agizo lilikuwa "preserve the existing Citizen System…". Console ya serikali
inaunganishwa kwa kiungo kwenye navigation ya "Utawala":
`<a href="static/gov.html">🏛️ Console ya Uripoti wa Serikali</a>`.
Kazi ya serikali inahitaji session halisi ya mtumiaji mmoja — tofauti na
demo ya localStorage inayobadilisha watumiaji kwa click.

---

## 2. Ramani ya API inayotumika (backend lilipo kabla ya kazi hii)

Console inatumia endpoints hizi zilizo **implement na kupimwa tayari**
(backend ya `ops/gov-activation`, PR #7 — hakuna kilichojengwa upya):

| Ui | Endpoint | Nafasi ya console |
|---|---|---|
| Login | `POST /api/v1/auth/login`, `GET /api/v1/auth/me` | Kuingia; kuhifadhi session |
| Dashibodi | `GET /api/v1/gov/dashboard` | Takwimu za hali zote (zisizo-pendant) |
| Inbox ya afisa | `GET /api/v1/gov/reports/inbox` | Ripoti zinazonisubiri mimi (RECEIPT/REVIEW) |
| Orodha | `GET /api/v1/gov/reports` (+filters) | "Ripoti zangu" (scope ya subtree) |
| Kuandika | `POST /api/v1/gov/reports` | Rasimu (DRAFT) — reference `GOV-…` inatoka server |
| Wasilisho | `POST /api/v1/gov/reports/{id}/submit` | Kupanda ngazi (mamlaka inayopokea inapatikana server-side) |
| Upokeaji | `POST …/acknowledge` | Receipt (si approval) |
| Ukaguzi | `POST …/review` | APPROVE / REQUEST_CORRECTION / REJECT / REFER_SPECIALIZED |
| Majibu ya makosa | `POST …/respond` | CLARIFICATION / EXPLANATION |
| Hatua za sahihisho | `POST …/actions`, `POST /api/v1/gov/actions/{id}/assign|progress|evidence|verify` | Mzunguko kamili wa hatua |
| Kurufushwa | `POST …/escalate`, `POST /api/v1/gov/escalations/{id}/decide` | Rufaa kwa ngazi ya juu + maamuzi |
| Kufunga | `POST …/close` | Inaruhusiwa baada ya verify zote (server inakataa vinginevyo) |
| Historia | `GET …/history` | Timeline kamili (events/reviews/responses/actions/escalations) |
| Ukaguzi | `GET /api/v1/audit`, `GET /api/v1/audit/verify` | Hash-chain console |
| Areas | `GET /api/v1/areas` | Majina ya maeneo |

### Vipengele vilivyoongezwa kwenye backend (gaps zilizo-ripotiwa kwanza)

1. **`GET /api/v1/gov/staff-directory`** — API ilikuwa **haina njia yoyote** ya
   kuorodhesha watumiaji (frontend inahitaji kujua mmiliki wa hatua na
   walio kwenye mamlaka). Imeongezwa kwenye `app/api/v1/gov.py`:
   inarudisha watumishi hai ndani ya scope ya mamlaka ya muulizaji,
   **bila simu/nywila**; raia hawaonekani.
2. **CORS** — app ilikuwa **haina CORSMiddleware**: console iliyohostiwa
   kwenye GitHub Pages ingezuiwa na browser. Imeongezwa kwenye `app/main.py`
   kama `configure_cors()`; inawashwa tu na `PAS_CORS_ORIGINS` (wildcard
   inakataliwa na validator ya production — imerithi).
3. **Serving ya `app/static/`** — folda ilikuwepo (`emergency-fast-call.html`)
   ila **haikuwa mounted**: uvicorn haikuifanya ipatikane. Sasa
   `app.mount("/static", StaticFiles(...))` ipo kwenye `app/main.py`;
   `/` na demo zote hazikuguswa.
4. **Seed ya NATIONAL_OFFICER** — alikuwa `area=None`, hivyo
   `_require_recipient` (role+area) ingemkatalia kupokea ripoti za mkoa:
   mguu wa REGION→NATIONAL usingefikika kwenye demo. Sasa yuko kwenye eneo
   la kitaifa (imegusa `seed.py` pekee — si migration wala DB ya uzalishaji).

### Mapungufu yaliyobaki (yanaripotiwa, hayakutafsiriwa bila idhini)

- **PostGIS/SQL migrations** haziwezi kuendeswa kwenye sandbox hii
  (pg_available_extensions haina postgis/pgcrypto) — uthibitisho wa E2E
  umetumia njia ya app yenyewe (`Base.metadata.create_all` + `seed.py`),
  ambayo ndiyo inayotumika development. Production inabaki na
  `psql -f database/migrations/00{1..4}.sql` (PostgreSQL 16 + PostGIS).
- `DEPLOYMENT.md` inataja `Dockerfile`, `docker-compose.yml`, `Makefile`,
  `.github/workflows/ci.yml` — **hazipo kwenye repo**. Hakuna kuzibadilisha
  (hazipatikani); mwongozo huu una maelekezo halisi ya kila moja.

---

## 3. Usalama

- Token imesainiwa na server (HS256, `access_token_expire_minutes=480`);
  console inaihifadhi `sessionStorage` tu — sio localStorage — hivyo
  haipitii restart na haishirikiwa na tab nyingine.
- Hakuna siri/sifa za server kwenye JS; nenosiri la demo linaonekana kwenye
  kadi ya login ya mazingira ya **development tu** (linathibitishwa na
  `/auth/login` halisi — halijawasilihwa kwenye header wala fetch).
- Kila kitendo kinathibitishwa na server (role + eneo + hali); UI inaonyesha
  makosa ya API kwa Kiswahili (banner + toast), bila kubadilisha hali ya
  mbele kuwa "imefanikiwa" ikiwa server imeshindwa.

---

## 4. Majaribio

| Ngazi | Matokeo |
|---|---|
| `tests/test_gov_frontend.py` (mpya) | **13/13** — serving, CORS on/off, staff-directory scoping, login contract, mnyororo kamili wa UI kwenye TestClient |
| Regression nzima (`pytest -q`) | **112/112** (99 zilizopo + 13 mpya) |
| E2E halisi (Playwright + pgserver + uvicorn) | **27/27** — mnyororo kamili VEO→WEO→COUNCIL→REGION→NATIONAL, correction, hatua na ushahidi, verify, escalation, closure, audit-chain, mobile 375px bila overflow |
| Screenshots | 22 (kila hatua muhimu, ikiwemo created/assigned mbili; `download/gov_frontend_screenshots/`) |

E2E inaweza kurudiwa: `.venv/bin/python scripts/e2e_gov_frontend.py`
(inaanza PostgreSQL yake, ina-seed, inainua uvicorn kwenye :8810, inaendesha
browser, inaandika `download/e2e_gov_frontend_results.json`).

---

## 5. Ku-deploy

### 5.1 Backend (lazima ianze kabla)

Mazingira ya majaribio (dev):

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
export DATABASE_URL="postgresql://user:pass@host/pas"
python seed.py                      # akaunti za demo (Desemba hii)
uvicorn app.main:app --host 0.0.0.0 --port 8000
# console: http://<host>:8000/static/gov.html
```

Production (PostgreSQL 16 + PostGIS + pgcrypto):

```bash
# 1. Migrations kwa mpangilio (hazipatikani kwenye sandbox; kwenye server halisi zipo):
for f in database/migrations/00{1,2,3,4}_*.sql; do psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f "$f"; done
# 2. Mipangilio ya lazima (validator ya production inakataa bila hizi):
export PAS_ENV=production
export PAS_JWT_SECRET='<thabitisha-128-bit random>'
export PAS_VAULT_ENCRYPTION_KEY='<random>'
export PAS_WEBHOOK_SECRET='<random>'
export PAS_AUTO_INIT_DB=false PAS_DEBUG=false
export PAS_CORS_ORIGINS='https://<user>.github.io'   # lazima explicit — wildcard inakataliwa
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
```

Mbinu za hosting za backend: VPS (Ubuntu + systemd unit ya uvicorn),
Render/Railway/Fly.io (Dockerfile haipo kwenye repo — unda
`Dockerfile` lenye `requirements.txt` + `CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]`),
au server ya taasisi (pas.taasisi.go.tz) nyuma ya TLS.

### 5.2 GitHub Pages (console + demo)

Repo hii tayari ni git repo yenye `index.html` na `app/static/gov.html`:

1. Push kwenye GitHub (branch yoyote; `gh-pages` itatumika kwa Pages).
2. Settings → Pages → **Deploy from a branch** → chagua `gh-pages` (au main).
3. Matokeo: `https://<user>.github.io/Presidential-Accountability-System/`
   — demo (`index.html`) na console (`.../app/static/gov.html`).
4. **Muhimu**: console inaita API ya backend; kwenye GitHub Pages (https)
   lazima backend iwitikie CORS. Kwenye server wa backend:

   ```bash
   export PAS_CORS_ORIGINS='https://<user>.github.io'
   ```

   Kisha kwenye console weka URL ya API (box la juu): `https://api.<host>:8000`
   (http page haitaweza kuita https API — hakuna mixed content; kwa hiyo
   backend iwake TLS, mf. nyuma ya Caddy/Nginx + Let's Encrypt).

### 5.3 Ulinzi wa uwajibikaji (hash-chain)

`GET /api/v1/audit/verify` inarudisha `{valid: true/false}` — console
inaonyesha hali hii kwenye "Historia/Ukaguzi". Ili kuhakiki kila siku:

```bash
0 7 * * * curl -H "Authorization: Bearer $TOKEN" https://<host>/api/v1/audit/verify
```

---

## 6. Vipengele vilivyo hifadhiwa bila kuguswa

- Demo nzima ya `index.html` (views 18: malalamiko, miradi, tahadhari,
  huduma, mali, mbolea, wageni, dharura, ardhi, makandarasi, mapendekezo,
  WhatsApp, AI, maeneo, ukaguzi, ripoti, watumiaji, uboreshaji, mipangilio).
- Backend yote ya awali (complaints, projects, evidence, assets…): regression
  112/112 inathibitisha.
- Migrations za production (001–004) hazikuguswa kabisa; DB ya staging
  haikubadilishwa (E2E inatumia database yake ya kipekee `pas_e2e_govfe`).
