<!-- PAS-NOTICE:START -->
> **Demo ya majaribio, si mfumo rasmi wa serikali.** Data zote kwenye demo ni za mfano.

- **Majaribio:** 124 yamepita, 0 yameshindwa (imepimwa 2026-12-16).
- **CI:** [![tests](https://github.com/sadofaraji76/Presidential-Accountability-System/actions/workflows/tests.yml/badge.svg)](https://github.com/sadofaraji76/Presidential-Accountability-System/actions/workflows/tests.yml)
- **Faragha:** WhatsApp ni njia ya kutotumia akaunti, si ya kutojulikana. Meta hupeleka namba ya mtumaji kwenye webhook. Kwa usiri zaidi tumia njia ya wavuti isiyochukua namba. Soma `docs/PRIVACY_WHATSAPP.md`.
- **Hali ya malengo:** jibu la sekunde 60 na AI ya uchambuzi ni **malengo**, si mafanikio ya sasa.
- **Kazi zilizobaki:** faragha ya namba, PostgreSQL ya uzalishaji, majaribio ya maeneo halisi, muunganiko wa GePG/NeST.
<!-- PAS-NOTICE:END -->




<!-- PAS-LANDING-NOTE -->
> **Muhimu (Des 2026):** Website sasa ina faili mbili za static. `index.html` ni landing page (ukurasa wa kwanza) na `app.html` ni demo ya mfumo. Popote hapa panaposema "upload `index.html`", upload **faili zote mbili** pamoja: `index.html` na `app.html`.

# PAS v2.2 — Jinsi ya Ku-upload na Ku-deploy (Hatua kwa Hatua)

**Presidential Accountability System v2.2 — Jamhuri ya Muungano wa Tanzania**

> Mfumo mmoja. Ngazi tano. Uwajibikaji uthibitishwa.

Hii README inakuelekeza jinsi ya ku-upload **demo (index.html)** kwenye internet, na jinsi ya ku-deploy **backend kamili** (kutoka kwenye zip). Demo ni faili moja tu ya static — hakuna server, hakuna build, hakuna database inayohitajika.

---

## 0. Unachokuwa nacho

| Faili / Folda | Ni nini | Inatumika kwa nini |
|---|---|---|
| `index.html` | **Demo kamili** (faili moja: HTML + CSS + JS vyote ndani) | Ku-upload kwenye static hosting — ndiyo inayojibu "nazi upload wapi" |
| `presidential-accountability-system.zip` | **Backend kamili** (FastAPI + PostgreSQL/PostGIS, Docker, tests 124) | Utekelezaji halisi wa production (server yenye Docker) |
| `presidential-accountability-system/` | Folda ya repo (ile ile ya ndani ya zip, na `.git`) | Kuisoma / kuisoma upload kwenye GitHub |
| `PAS_codes_PART_1_core.md` / `PART_2_api.md` / `PART_3_tests_docs.md` | Source code yote imeandikwa kama documents | Kusoma code, docs za API na tests bila kufungua zip |

**Demo inajitosheleza:** unaweza kuifungua moja kwa moja kwa kubonyeza mara mbili (`file://`) — inafanya kazi hata bila internet. Data za demo zinahifadhiwa kwenye `localStorage` ya browser yako.

---

## 1. Chaguo la haraka: Netlify Drop — dakika 2 ✅

1. Fungua **https://app.netlify.com/drop** (browser yoyote, simu au kompyuta).
2. Unda folda mpya (mf. `pas-demo`) na uweke `index.html` ndani yake.
3. Buruta folda hiyo kwenye box la Netlify Drop.
4. Inakupa URL ya https mara moja (mf. `pas-demo.netlify.app`). **Umekwisha.**

Kuingiza subdomain: angalia Sehemu ya 6 hapa chini.

## 2. GitHub Pages — bure, na version history

1. Ingia **https://github.com** → **New repository** (mf. `pas-demo`, umweke *Public*).
2. Bonyeza **Add file → Upload files** → buruta `index.html` → **Commit changes**.
3. Nenda **Settings → Pages** → chini ya *Build and deployment*: **Source: Deploy from a branch**, **Branch: main**, **Folder: /(root)** → **Save**.
4. Baada ya dakika moja URL inapatikana: `https://JINA-LAKO.github.io/pas-demo/`

Kwa terminal (badala ya hatua ya 2):

```bash
git clone https://github.com/JINA-LAKO/pas-demo.git
cp index.html pas-demo/
cd pas-demo
git add . && git commit -m "Add PAS v2.2 demo" && git push
```

Faida: kila ukibadilisha `index.html` na ku-push, site inajisasisha yenyewe.

## 3. Cloudflare Pages — ya haraka kwa watumiaji wa Afrika Mashariki

1. Fungua **https://dash.cloudflare.com** → **Workers & Pages** → **Create** → **Pages** → **Upload assets** (Direct Upload).
2. Buruta folda yenye `index.html` → **Deploy site**.
3. URL inapatikana mara moja (mf. `pas-demo.pages.dev`) na https inawashwa yenyewe.

Faida: Cloudflare ina points nyingi karibu na Afrika Mashariki — site inafunguka haraka Tanzania, na hosting ya static ni bure.

## 4. cPanel (hosting ya kawaida unayoimiliki)

1. Ingia cPanel yako (mf. `mfano.co.tz/cpanel`).
2. Fungua **File Manager** → ingia kwenye **`public_html`**.
3. Bonyeza **Upload** → chagua `index.html` → rudisha.
4. Fungua `https://dominio-yako.co.tz` — demo ipo.

Kama dominio kuu ina tovuti nyingine: unda subdomain kwanza — **cPanel → Domains → Create A New Domain** (mf. `pas.mfano.co.tz`) — kisha weka `index.html` ndani ya folda mpya iliyoundwa (mf. `public_html/pas`).

## 5. VPS + Nginx + HTTPS (udhibiti kamili)

Kwa server yako (Ubuntu mf.):

```bash
# 1) Pakia Nginx na folda ya site
sudo apt update && sudo apt install -y nginx
sudo mkdir -p /var/www/pas
sudo cp index.html /var/www/pas/          # au: scp index.html user@SERVER_IP:/tmp/ kwanza

# 2) Configuration ya site
sudo tee /etc/nginx/sites-available/pas > /dev/null <<'EOF'
server {
    listen 80;
    server_name pas.taasisi.go.tz;        # ← badilisha na subdomain yako
    root /var/www/pas;
    index index.html;
    location / { try_files $uri $uri/ =404; }
}
EOF
sudo ln -s /etc/nginx/sites-available/pas /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx

# 3) HTTPS (Let's Encrypt — bure)
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d pas.taasisi.go.tz
```

Certbot inawasha HTTPS na inajirekebisha yenyewe kila baada ya siku 90 (auto-renew).

---

## 6. Kuweka kwenye subdomain (mf. `pas.taasisi.go.tz`)

> **Kumbuka:** niafasi ya serikali ya Tanzania ni **`.go.tz`** (mf. `tanzania.go.tz`). Kuweka subdomain ya `.go.tz` kunafanywa na msimamizi wa ICT / mtaalamu wa domain wa taasisi yako — mwombe aongaze **record moja tu** kwenye DNS kama vile jedwali hapa chini. Kama hauko kwenye `.go.tz`, kanuni ni ile ile kwa kila domain.

**Hatua ya 1 — Ongeza record ya DNS:**

| Ukweka kwenye | Chaguo la 1: VPS / cPanel yako | Chaguo la 2: Netlify | Chaguo la 3: GitHub Pages | Chaguo la 4: Cloudflare Pages |
|---|---|---|---|---|
| **Aina ya record** | `A` | `CNAME` | `CNAME` | `CNAME` |
| **Jina (Host)** | `pas` | `pas` | `pas` | `pas` |
| **Thamani** | IP ya server (mf. `203.0.113.10`) | `jina-site.netlify.app` | `JINA-LAKO.github.io` | `pas-demo.pages.dev` |

**Hatua ya 2 — Mwambie platform juu ya domain:**

- **Netlify:** Site configuration → **Domain management** → **Add a domain** → andika `pas.taasisi.go.tz` → fuata maagizo (inathibitisha DNS, kisha inawasha https).
- **GitHub Pages:** Settings → Pages → **Custom domain** → andika `pas.taasisi.go.tz` → Save → subiri dakika 10 → washwa **Enforce HTTPS**.
- **Cloudflare Pages:** Project yako → **Custom domains** → **Set up a Custom Domain** → inaongeza record na inawasha https yenyewe.
- **VPS:** hakuna kitu kingine — `server_name` kwenye Nginx (Sehemu ya 5) inatosha, kisha `certbot`.
- **cPanel:** subdomain iliundwa na cPanel yenyewe (Sehemu ya 4) — inaweka DNS na folda peke yake.

DNS zinachukua dakika 10 hadi saa chache kuchipa (propagate). Baada ya hapo `https://pas.taasisi.go.tz` inafungua demo yako.

---

## 7. Demo — mambo muhimu ya kukumbuka

- **Data zinaishi kwenye browser ya kila mtumiaji** (`localStorage`). Ni demo ya mfumo mzima — si server ya pamoja. Kila anayefungua site ana data zake mwenyewe.
- **Kubadilisha mtumiaji (majukumu 9):** kuna dropdown juu-kulia ya topbar — Admin, Afisa Kitaifa (eGA/OWM), Afisa Mkoa (RC/RAS), Afisa Halmashauri (DED), WEO, VEO, Polisi wa Kata, Mkaguzi Huru, na Wananchi. Badilisha uone jinsi ruhusa zinavyobadilika.
- **Kuzerisha demo:** nenda **Mipangilio → ♻️ Anza Upya (seed mpya)** — inafuta kila kitu na kuanza upya na seed ya demo.
- **HTTPS inahitajika** kwa baadhi ya vitu (mf. kunakili hash kwenye clipboard). Chaguo 1–5 hapo juu zote zina https kwa default; kufungua faili moja kwa moja (`file://`) kinafanya kazi kwa kila kitu kingine, hata bila internet.

## 8. Backend kamili — production (kutoka kwenye zip)

Demo inathibitisha mfumo; utekelezaji halisi (watumiaji wengi, data moja, vault ya PII) ni backend iliyo ndani ya `presidential-accountability-system.zip`:

```bash
unzip presidential-accountability-system.zip -d pas
cd pas
cp .env.example .env

# LAZIMA: badilisha secrets (usitumie "change-me" production!)
python3 -c "import secrets; print(secrets.token_hex(32))"                 # → JWT_SECRET
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # → VAULT_ENCRYPTION_KEY

docker compose up -d --build
```

- API inapakia kwenye **`http://SERVER_IP:8000`** (documentation ya API: `/docs`).
- Database: **PostgreSQL + PostGIS** (inawaka ndani ya Docker; hakuna kazi ya ziada).
- Kwa majaribio ya local bila Docker: `DATABASE_URL="sqlite:///./pas.db"` (kama `.env.example` inavyoeleza) — angalia `README.md` na `Makefile` zilizo ndani ya repo.
- **Muhimu kabla ya production:** badilisha `JWT_SECRET`, `VAULT_ENCRYPTION_KEY` na nenosiri la Postgres; washwa `AUTO_INIT_DB=false` na tumia migrations; weka server nyuma ya reverse proxy yenye HTTPS (mf. Nginx + certbot, Sehemu ya 5).

## 9. Checklist kabla ya go-live

- [ ] HTTPS imewashwa (bonyeza padlock kwenye browser — iseme "Secure")
- [ ] Subdomain imesawasishwa (mf. `pas.taasisi.go.tz`) na DNS imechapa
- [ ] Demo inafunguka kwenye simu (375px) bila kuvuka ukurasa
- [ ] Mipangilio ya demo (`Mipangilio`) zimekaguliwa — SLA, siku za uthibitisho, vizingiti
- [ ] Backend (kama unatumia): `.env` yenye secrets halisi; `AUTO_INIT_DB=false`; backups za database zimewekwa
- [ ] Ukaguzi wa hash-chain (Ukaguzi → Angalia chain) unathibitisha ✔ baada ya kila jaribio

---

*PAS v2.2 — utekelezaji wa proposal ya "Presidential Accountability System v2.2 (Enhanced for Project Transparency)". Kila takwimu ina chanzo na tarehe.*

<!-- MNYORORO-README -->
## Mnyororo wa Fedha (demo)
Ukurasa unaofuatilia njia ya fedha kuanzia bajeti hadi mrejesho wa wananchi, na kutoa tahadhari pale malipo yanapozidi kazi iliyothibitishwa. Maelezo: `docs/MNYORORO_WA_FEDHA.md`.
