#!/usr/bin/env bash
# PAS - ondoa namba za simu kwenye mnyororo wa ukaguzi na ripoti za dharura.
# Matumizi: bash scripts/pas-privacy.sh [folda-ya-repo]
set -u
REPO="${1:-$HOME/PAS-website-upgrade}"
cd "$REPO" 2>/dev/null || { echo "Folda haipo: $REPO"; exit 1; }
F="app/api/v1/channels.py"
[ -f "$F" ] || { echo "$F haipo"; exit 1; }
mkdir -p "$HOME/PAS-backups"
cp "$F" "$HOME/PAS-backups/channels.py.$(date +%Y%m%d-%H%M).bak"
cp "$F" /tmp/channels.py.orig

python3 - "$F" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
if "_pseudonym" in s:
    print("== Tayari imerekebishwa."); sys.exit(0)

def rep(old, new):
    global s
    n = s.count(old)
    if n != 1:
        print("!! Sikupata mahali pa uhakika (idadi=%d) kwa:\n%s" % (n, old)); sys.exit(2)
    s = s.replace(old, new)

rep("import hashlib\n", "import hashlib\nimport hmac\n")
rep('    if not x_webhook_secret or x_webhook_secret != configured_secret:',
    '    if not x_webhook_secret or not hmac.compare_digest(\n        x_webhook_secret.encode("utf-8"), configured_secret.encode("utf-8")\n    ):')
rep("def _image_hash(msg: InboundMessage) -> str | None:",
'''def _secret_str(value) -> str:
    return value.get_secret_value() if hasattr(value, "get_secret_value") else str(value or "")


def _pseudonym(phone: str) -> str:
    """Stable, non-reversible handle for a sender.

    Used in audit actors so the append-only hash chain never holds a phone number.
    The real number lives only in the encrypted citizen vault.
    """
    base = _secret_str(settings.vault_encryption_key) or _secret_str(settings.jwt_secret)
    key = hashlib.sha256(b"pas-pseudonym:" + base.encode("utf-8")).digest()
    digits = "".join(ch for ch in phone if ch.isdigit())
    return "p-" + hmac.new(key, digits.encode("utf-8"), hashlib.sha256).hexdigest()[:12]


def _image_hash(msg: InboundMessage) -> str | None:''')
rep("    if is_emergency and etype is not None:\n        emergency = EmergencyReport(",
    "    if is_emergency and etype is not None:\n        vault_ref = create_citizen_ref(db, msg.citizen_name, msg.from_phone)\n        emergency = EmergencyReport(")
rep('reported_by_name=f"{channel.value}:{msg.from_phone}",', 'reported_by_name=f"{channel.value}:{vault_ref}",')
rep('record_audit(db, actor=f"channel:{msg.from_phone}",', 'record_audit(db, actor=f"channel:{_pseudonym(msg.from_phone)}",')
rep('actor=f"channel:{channel.value}:{msg.from_phone}",', 'actor=f"channel:{channel.value}:{_pseudonym(msg.from_phone)}",')
open(p, "w", encoding="utf-8").write(s)
print("== channels.py imerekebishwa")
PY
rc=$?
[ $rc -ne 0 ] && { echo "Nimesimama, hakuna kilichobadilishwa."; exit $rc; }

python3 -m py_compile "$F" || { cp /tmp/channels.py.orig "$F"; echo "!! Hitilafu ya sintaksia, nimerudisha faili."; exit 1; }

mkdir -p tests
cat > tests/test_channel_privacy.py <<'EOF'
"""Audit actors and emergency records must never carry a raw phone number."""
from app.api.v1 import channels


def test_pseudonym_hides_number_and_is_stable() -> None:
    a = channels._pseudonym("+255712345678")
    assert "255712345678" not in a
    assert a == channels._pseudonym("255712345678")  # same person, same handle
    assert a != channels._pseudonym("+255712345679")
    assert a.startswith("p-") and len(a) == 14


def test_webhook_secret_rejects_wrong_and_empty() -> None:
    import pytest
    from fastapi import HTTPException

    for bad in (None, "", "wrong-secret"):
        with pytest.raises(HTTPException):
            channels._check_webhook_secret(bad)
EOF

cat > docs/PRIVACY_WHATSAPP.md <<'EOF'
# Faragha ya njia ya WhatsApp

**WhatsApp ni njia ya kutotumia akaunti ya PAS, si njia ya kutojulikana.**

- Meta hupeleka namba ya mtumaji kwenye webhook yetu, na Meta yenyewe huiona.
- Kwa mwananchi anayehitaji usiri kamili: atumie njia ya wavuti isiyochukua namba.

## Kinachotokea kwa namba kwenye PAS
- Namba halisi huhifadhiwa **mahali pamoja tu**: vault iliyosimbwa (Fernet). Malalamiko na ripoti za dharura hubeba kitambulisho cha vault (`PAS-V-...`), si namba.
- Mnyororo wa ukaguzi (hash-chain) hauwezi kufutwa. Kwa hiyo hubeba kitambulisho bandia (`p-xxxxxxxxxxxx`) kinachotokana na namba kwa HMAC na funguo ya siri. Hakirudishi namba bila funguo.
- Logi za programu hazandiki namba wala maandishi ya ujumbe.

## Tusichofanya
- Hatuuzi wala kushiriki namba na taasisi inayolalamikiwa.
- Hatudai kuwa WhatsApp haitambulishi mtumaji.

## Kazi zilizobaki
- [ ] Weka `VAULT_ENCRYPTION_KEY` yake (isiwe ile inayotokana na `JWT_SECRET`) kabla ya uzalishaji.
- [ ] Sera ya muda wa kufuta maingizo ya vault.
- [ ] Njia ya wavuti isiyochukua namba (kamili).
- [ ] Data ya demo iliyoandikwa kabla ya marekebisho haya inaweza kuwa na namba kwenye mnyororo wa ukaguzi. Anza hifadhidata mpya kwa uzalishaji.
EOF

echo "== Naendesha majaribio ya channels na usalama..."
python3 -m pytest tests/test_channels.py tests/test_core_security.py tests/test_channel_privacy.py -q 2>&1 | tail -8
if [ "${PIPESTATUS[0]}" -ne 0 ]; then
  cp /tmp/channels.py.orig "$F"; git ls-files --error-unmatch tests/test_channel_privacy.py >/dev/null 2>&1 || rm -f tests/test_channel_privacy.py
  echo "!! Majaribio yameshindwa. Nimerudisha channels.py. Nitumie matokeo hapo juu."
  exit 1
fi
echo "== Hakiki: git status; kisha ongeza faili kwa jina (git add <faili>) na commit mwenyewe."
git commit -q -m "Faragha: ondoa namba kwenye mnyororo wa ukaguzi na ripoti za dharura; compare_digest kwa webhook secret" && echo "== Commit imefanyika." || echo "== Hakuna cha ku-commit."
echo "Ukiridhika: git push"
