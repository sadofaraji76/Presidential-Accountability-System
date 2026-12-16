#!/usr/bin/env bash
# PAS improve script - Termux
# Matumizi:  bash scripts/pas-improve.sh [folda-ya-repo]
# Hiari:     LICENSE_TYPE=MIT bash scripts/pas-improve.sh
# Ni salama kuendesha tena (idempotent). Haipush; inacommit tu.

set -u
REPO="${1:-$HOME/PAS-website-upgrade}"
cd "$REPO" 2>/dev/null || { echo "Folda haipo: $REPO"; exit 1; }
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || { echo "Hii si repo ya git"; exit 1; }

DATE="$(date +%Y-%m-%d)"
export DATE
echo "== Repo: $(pwd)"

# 0. Backup kamili kabla ya mabadiliko
mkdir -p "$HOME/PAS-backups"
BK="$HOME/PAS-backups/PAS-$(date +%Y%m%d-%H%M).tgz"
tar czf "$BK" . 2>/dev/null && echo "== Backup: $BK"

# 2. Namba moja ya majaribio
N=""; F="0"
if python3 -m pytest --version >/dev/null 2>&1; then
  echo "== Naendesha majaribio..."
  OUT="$(python3 -m pytest -q 2>&1 | tail -n 15)"
  echo "$OUT"
  N="$(echo "$OUT" | grep -Eo '[0-9]+ passed' | grep -Eo '[0-9]+' | head -1)"
  F="$(echo "$OUT" | grep -Eo '[0-9]+ failed' | grep -Eo '[0-9]+' | head -1)"
  [ -z "$F" ] && F="0"
else
  echo "!! pytest haipo. Sakinisha: pip install pytest  kisha endesha tena."
fi
export N F

# 4. Toa zip ya backend na uiweke kama faili za kawaida
ZIP="$(find . -maxdepth 1 -iname '*backend*.zip' | head -1)"
if [ -n "$ZIP" ]; then
  if [ -d backend ] && [ -n "$(ls -A backend 2>/dev/null)" ]; then
    echo "!! folda backend/ ipo na ina vitu. Sijagusa zip: $ZIP"
  else
    command -v unzip >/dev/null 2>&1 || pkg install -y unzip
    mkdir -p backend && unzip -q "$ZIP" -d backend
    if [ "$(ls -A backend | wc -l)" = "1" ] && [ -d "backend/$(ls backend)" ]; then
      d="$(ls backend)"
      mv backend/"$d"/* backend/ 2>/dev/null
      mv backend/"$d"/.[!.]* backend/ 2>/dev/null
      rmdir backend/"$d" 2>/dev/null
    fi
    git rm -q --cached "$ZIP" 2>/dev/null
    mv "$ZIP" "$HOME/PAS-backups/"
    echo "== Backend imetolewa kwenye backend/ ; zip iko $HOME/PAS-backups/"
  fi
else
  echo "== Hakuna zip ya backend."
fi

# 5. PAS_codes_PART_* kwenda docs/code-parts
mkdir -p docs/code-parts
for f in PAS_codes_PART_*.md; do
  [ -e "$f" ] || continue
  git mv "$f" docs/code-parts/ 2>/dev/null || mv "$f" docs/code-parts/
  echo "== Nimehamisha $f"
done

# 6 + 1 + 2. README, maneno ya faragha, bango la demo
python3 - <<'PY'
import os, re, glob

date = os.environ.get("DATE", "")
n = os.environ.get("N", "")
f = os.environ.get("F", "0")
REPO = "sadofaraji76/Presidential-Accountability-System"

# ---- README notice block ----
tests_line = (f"- **Majaribio:** {n} yamepita, {f} yameshindwa (imepimwa {date})."
              if n else f"- **Majaribio:** endesha `python3 -m pytest -q` (haijapimwa {date}).")
block = f"""<!-- PAS-NOTICE:START -->
> **Demo ya majaribio, si mfumo rasmi wa serikali.** Data zote kwenye demo ni za mfano.

{tests_line}
- **CI:** [![tests](https://github.com/{REPO}/actions/workflows/tests.yml/badge.svg)](https://github.com/{REPO}/actions/workflows/tests.yml)
- **Faragha:** WhatsApp ni njia ya kutotumia akaunti, si ya kutojulikana. Meta hupeleka namba ya mtumaji kwenye webhook. Kwa usiri zaidi tumia njia ya wavuti isiyochukua namba. Soma `docs/PRIVACY_WHATSAPP.md`.
- **Hali ya malengo:** jibu la sekunde 60 na AI ya uchambuzi ni **malengo**, si mafanikio ya sasa.
- **Kazi zilizobaki:** faragha ya namba, PostgreSQL ya uzalishaji, majaribio ya maeneo halisi, muunganiko wa GePG/NeST.
<!-- PAS-NOTICE:END -->
"""

p = "README.md"
txt = open(p, encoding="utf-8").read() if os.path.exists(p) else "# Presidential Accountability System (PAS)\n"
txt = re.sub(r"<!-- PAS-NOTICE:START -->.*?<!-- PAS-NOTICE:END -->\n?", "", txt, flags=re.S)
if n:
    txt = re.sub(r"(?i)\b(tests?|majaribio)(\s*[:=]?\s*)\d+", lambda m: f"{m.group(1)}{m.group(2)}{n}", txt)
lines = txt.split("\n")
if lines and lines[0].startswith("#"):
    txt = lines[0] + "\n\n" + block + "\n" + "\n".join(lines[1:]).lstrip("\n")
else:
    txt = block + "\n" + txt
open(p, "w", encoding="utf-8").write(txt)
print("== README.md imesasishwa")

# ---- Marekebisho ya "bila namba ya simu" ----
targets = ["README.md", "index.html"]
for pat in ("app/**/*.html", "docs/**/*.md", "docs/**/*.html", "*.md"):
    targets += glob.glob(pat, recursive=True)
targets = sorted(set(t for t in targets if os.path.isfile(t) and not t.startswith("backend")))
long_re = re.compile(r"(?i)bila\s+akaunti\s+wala\s+namba\s+ya\s+simu")
short_re = re.compile(r"(?i)bila\s+namba\s+ya\s+simu")
for t in targets:
    try:
        s = open(t, encoding="utf-8").read()
    except Exception:
        continue
    new = long_re.sub("bila kufungua akaunti (WhatsApp hubeba namba ya mtumaji; kwa usiri zaidi tumia njia ya wavuti)", s)
    new = short_re.sub("bila kufungua akaunti", new)
    if new != s:
        open(t, "w", encoding="utf-8").write(new)
        print(f"== Faragha: nimerekebisha {t}")

# ---- Bango la demo ----
banner = ('<!-- PAS-DEMO-BANNER --><div style="position:sticky;top:0;z-index:9999;background:#b45309;'
          'color:#fff;text-align:center;padding:6px 10px;font:600 13px system-ui,sans-serif">'
          'DEMO YA MAJARIBIO - si mfumo rasmi wa serikali. Data zote ni za mfano.</div>')
pages = ["index.html"] + glob.glob("app/*.html") + glob.glob("app.html")
for t in sorted(set(pages)):
    if not os.path.isfile(t):
        continue
    s = open(t, encoding="utf-8").read()
    if "PAS-DEMO-BANNER" in s:
        continue
    new, k = re.subn(r"(<body[^>]*>)", lambda m: m.group(1) + banner, s, count=1, flags=re.I)
    if k:
        open(t, "w", encoding="utf-8").write(new)
        print(f"== Bango la demo: {t}")
PY

# Nyaraka mpya (hazifutwi kama zipo)
mkdir -p docs .github/workflows

cat > docs/PRIVACY_WHATSAPP.md <<'EOF'
# Faragha ya njia ya WhatsApp

**WhatsApp ni njia ya kutotumia akaunti ya PAS, si njia ya kutojulikana.**

- Meta hupeleka namba ya mtumaji kwenye webhook yetu, na namba inaonekana ndani ya WhatsApp yenyewe.
- Kwa mwananchi anayehitaji usiri kamili: atumie njia ya wavuti isiyochukua namba.

## Tunachofanya
- Hatuandiki namba kwenye logi.
- Namba ikihifadhiwa, ihifadhiwe kama hash yenye chumvi (salt) au ndani ya PII vault, si wazi.
- Namba zifutwe baada ya muda uliowekwa kwenye sera (weka idadi ya siku hapa: ___).

## Tusichofanya
- Hatuuzi wala kushiriki namba na taasisi inayolalamikiwa.
- Hatudai kuwa WhatsApp haitambulishi mtumaji.

## Kazi zilizobaki
- [ ] Hash yenye chumvi kwa namba kwenye webhook
- [ ] Sera ya muda wa kufuta
- [ ] Njia ya wavuti isiyochukua namba (kamili)
EOF

cat > SECURITY.md <<'EOF'
# Usalama

PAS ni demo ya majaribio. Usitumie data halisi ya raia kwenye toleo la demo (linatumia `localStorage` ya kivinjari).

## Kuripoti udhaifu
Tuma maelezo kwa mmiliki wa repo kupitia GitHub: *Security > Report a vulnerability*, au fungua issue isiyo na taarifa nyeti.
Tafadhali usichapishe udhaifu hadharani kabla hatujapata nafasi ya kuurekebisha.

## Kabla ya uzalishaji
- Badilisha funguo zote za JWT na Fernet.
- Tumia PostgreSQL ya uzalishaji, HTTPS na nakala rudufu zilizosimbwa.
- Kamilisha sera ya faragha ya namba za WhatsApp (`docs/PRIVACY_WHATSAPP.md`).
EOF

if [ ! -f README.en.md ]; then
cat > README.en.md <<'EOF'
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
EOF
fi

# 7. LICENSE (kwa idhini yako tu)
if [ ! -f LICENSE ]; then
  if [ "${LICENSE_TYPE:-}" = "MIT" ]; then
    cat > LICENSE <<EOF
MIT License

Copyright (c) 2026 Sado Faraji

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
EOF
    echo "== LICENSE (MIT) imeundwa"
  else
    echo "== LICENSE haijaundwa. Chagua leseni kisha: LICENSE_TYPE=MIT bash scripts/pas-improve.sh"
  fi
fi

# 9. CI ya pytest
REQ="$(find . -maxdepth 3 -name 'requirements*.txt' -not -path './.git/*' | head -1)"
if [ -n "$REQ" ]; then INSTALL="pip install -r ${REQ#./} pytest"; else INSTALL="pip install pytest"; fi
cat > .github/workflows/tests.yml <<EOF
name: tests
on: [push, pull_request]
jobs:
  pytest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: $INSTALL
      - run: python -m pytest -q
EOF
echo "== CI imeandikwa (requirements: ${REQ:-hakuna})"

# 1. Onyesha msimbo wa webhook ya WhatsApp ili tuurekebishe hatua inayofuata
echo
echo "== Faili zenye 'webhook' (nitumie hivi kwa hatua ya hash ya namba):"
grep -rIl -i "webhook" --include=*.py . 2>/dev/null | grep -v '^./.git/' | head -10

# Commit
echo "== Hakiki: git status; kisha ongeza faili kwa jina (git add <faili>) na commit mwenyewe."
if git commit -q -m "Faragha ya WhatsApp, namba moja ya majaribio, backend kama faili, nyaraka, CI, bango la demo"; then
  echo "== Commit imefanyika."
else
  echo "== Hakuna cha ku-commit (au weka: git config user.name/email)."
fi
echo
git status --short | head -20
echo
echo "Ukiridhika: git push"
