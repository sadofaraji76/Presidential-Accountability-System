#!/usr/bin/env python3
"""PAS channel bridge.

Meta WhatsApp Cloud API na Telegram Bot API  ->  PAS  POST /channels/{whatsapp|telegram}

Haigusi app/. Inatafsiri muundo wa Meta/Telegram kuwa ujumbe wa PAS, inahakiki saini,
inazuia marudio, na inamjibu mwananchi. Inatumia Python stdlib tu (inafanya kazi Termux).
"""
import collections
import dataclasses
import hashlib
import hmac
import json
import logging
import os
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

log = logging.getLogger("pas-bridge")
MAX_BODY = 1_000_000

MSG_WELCOME = ("Karibu PAS (Mfumo wa Uwajibikaji wa Rais). Tuma ujumbe wa maandishi wenye eneo "
               "(kijiji/kata), aina ya tatizo na maelezo, nawe utapewa namba ya kumbukumbu. "
               "Kwa dharura, eleza hali yako wazi.")
MSG_UNSUPPORTED = ("Samahani, kwa sasa PAS inapokea ujumbe wa maandishi au eneo (location) tu. "
                   "Tafadhali andika tatizo lako.")
MSG_REJECTED = ("Samahani, hatukuweza kusajili ujumbe huu. Tafadhali tuma tena ukiwa na maelezo "
                "kamili (eneo na tatizo).")


@dataclasses.dataclass
class Cfg:
    pas_base: str
    pas_secret: str
    wa_verify: str = ""
    wa_app_secret: str = ""
    wa_token: str = ""
    wa_phone_id: str = ""
    wa_graph_base: str = "https://graph.facebook.com"
    wa_graph_ver: str = "v21.0"
    tg_token: str = ""
    tg_secret: str = ""
    tg_api_base: str = "https://api.telegram.org"
    reply: bool = True
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8090
    timeout: float = 10.0

    def wa_enabled(self):
        return bool(self.wa_verify and self.wa_app_secret)

    def tg_enabled(self):
        return bool(self.tg_secret)

    @classmethod
    def from_env(cls, env):
        def g(k, d=""):
            return (env.get(k) or d).strip()

        cfg = cls(
            pas_base=g("PAS_API_BASE"), pas_secret=g("PAS_WEBHOOK_SECRET"),
            wa_verify=g("WA_VERIFY_TOKEN"), wa_app_secret=g("WA_APP_SECRET"),
            wa_token=g("WA_ACCESS_TOKEN"), wa_phone_id=g("WA_PHONE_NUMBER_ID"),
            wa_graph_base=g("WA_GRAPH_BASE", "https://graph.facebook.com").rstrip("/"),
            wa_graph_ver=g("WA_GRAPH_VERSION", "v21.0"),
            tg_token=g("TG_BOT_TOKEN"), tg_secret=g("TG_WEBHOOK_SECRET"),
            tg_api_base=g("TG_API_BASE", "https://api.telegram.org").rstrip("/"),
            reply=g("BRIDGE_REPLY", "1") != "0", debug=g("BRIDGE_DEBUG") == "1",
            host=g("BRIDGE_HOST", "127.0.0.1"), port=int(g("BRIDGE_PORT", "8090")),
        )
        if not cfg.pas_base or not cfg.pas_secret:
            raise ValueError("PAS_API_BASE na PAS_WEBHOOK_SECRET vinahitajika.")
        if not (cfg.wa_enabled() or cfg.tg_enabled()):
            raise ValueError("Washa angalau chaneli moja: (WA_VERIFY_TOKEN + WA_APP_SECRET) au TG_WEBHOOK_SECRET.")
        return cfg


# ---------- vitu vidogo ----------
def mask(s):
    s = str(s)
    return "***" + s[-3:] if len(s) > 3 else "***"


def verify_meta_signature(raw, header, app_secret):
    if not header.startswith("sha256=") or not app_secret:
        return False
    expected = hmac.new(app_secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[7:])


def http_json(url, payload, headers, timeout):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, body = r.status, r.read(MAX_BODY)
    except urllib.error.HTTPError as e:
        status, body = e.code, e.read(MAX_BODY)
    try:
        parsed = json.loads(body.decode("utf-8") or "{}")
    except ValueError:
        parsed = {}
    return status, parsed


def find_reference(resp):
    if not isinstance(resp, dict):
        return None
    for k in ("reference", "ref", "complaint_reference", "reference_number", "tracking_code"):
        v = resp.get(k)
        if isinstance(v, (str, int)) and str(v):
            return str(v)
    for k in ("complaint", "emergency", "data", "result"):
        if isinstance(resp.get(k), dict):
            r = find_reference(resp[k])
            if r:
                return r
    return None


def is_emergency(resp):
    if not isinstance(resp, dict):
        return False
    return bool(resp.get("emergency")) or "emergency" in str(resp.get("type", resp.get("kind", ""))).lower()


def build_reply(resp):
    ref = find_reference(resp)
    if is_emergency(resp):
        base = ("Taarifa ya DHARURA imepokelewa. Kama uko hatarini sasa hivi, "
                "wasiliana na polisi au huduma za dharura za eneo lako.")
    else:
        base = "Asante. Taarifa yako imepokelewa na kusajiliwa."
    return f"{base} Namba ya kumbukumbu: {ref}. Hifadhi namba hii kufuatilia." if ref else base


# ---------- kutafsiri muundo wa chaneli ----------
def parse_whatsapp(payload):
    out = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            for m in (change.get("value") or {}).get("messages") or []:
                sender = str(m.get("from") or "").lstrip("+")
                if not sender:
                    continue
                kind, text, lat, lon = m.get("type"), "", None, None
                if kind == "text":
                    text = (m.get("text") or {}).get("body", "")
                elif kind in ("image", "video", "document"):
                    text = (m.get(kind) or {}).get("caption", "")
                elif kind == "location":
                    loc = m.get("location") or {}
                    lat, lon = loc.get("latitude"), loc.get("longitude")
                    text = loc.get("name") or loc.get("address") or ""
                elif kind == "button":
                    text = (m.get("button") or {}).get("text", "")
                text = (text or "").strip()
                out.append({"channel": "WHATSAPP", "reply_to": sender, "from_phone": "+" + sender,
                            "message_id": m.get("id"), "text": text, "latitude": lat, "longitude": lon,
                            "supported": bool(text) or lat is not None})
    return out


def parse_telegram(update):
    m = update.get("message")
    if not isinstance(m, dict):
        return None
    chat = m.get("chat") or {}
    if chat.get("type") != "private" or chat.get("id") is None:
        return None
    text = (m.get("text") or m.get("caption") or "").strip()
    loc = m.get("location") or {}
    lat, lon = loc.get("latitude"), loc.get("longitude")
    cid = str(chat["id"])
    return {"channel": "TELEGRAM", "reply_to": cid, "from_phone": cid,
            "message_id": f"{cid}:{m.get('message_id')}", "text": text, "latitude": lat, "longitude": lon,
            "welcome": text.lower().startswith("/start"),
            "supported": bool(text) or lat is not None}


def to_pas_payload(n):
    p = {"from_phone": n["from_phone"], "text": n["text"]}
    if n.get("message_id"):
        p["message_id"] = n["message_id"]
    if n.get("latitude") is not None and n.get("longitude") is not None:
        p["latitude"], p["longitude"] = n["latitude"], n["longitude"]
    return p


# ---------- kiini ----------
class Bridge:
    def __init__(self, cfg):
        self.cfg = cfg
        self.seen = collections.OrderedDict()
        self.lock = threading.Lock()

    def reserve(self, key):
        with self.lock:
            if key in self.seen:
                return False
            self.seen[key] = True
            while len(self.seen) > 5000:
                self.seen.popitem(last=False)
            return True

    def release(self, key):
        with self.lock:
            self.seen.pop(key, None)

    def send_reply(self, n, text):
        c = self.cfg
        if not c.reply:
            return
        try:
            if n["channel"] == "WHATSAPP" and c.wa_token and c.wa_phone_id:
                url = f"{c.wa_graph_base}/{c.wa_graph_ver}/{c.wa_phone_id}/messages"
                body = {"messaging_product": "whatsapp", "recipient_type": "individual",
                        "to": n["reply_to"], "type": "text", "text": {"preview_url": False, "body": text}}
                status, _ = http_json(url, body, {"Authorization": "Bearer " + c.wa_token}, c.timeout)
            elif n["channel"] == "TELEGRAM" and c.tg_token:
                url = f"{c.tg_api_base}/bot{c.tg_token}/sendMessage"
                status, _ = http_json(url, {"chat_id": n["reply_to"], "text": text}, {}, c.timeout)
            else:
                return
            if status >= 300:
                log.warning("Kutuma jibu kumeshindwa (%s) kwa %s", status, mask(n["reply_to"]))
        except Exception as e:  # jibu likishindwa, usajili haubatiliki
            log.warning("Hitilafu ya kutuma jibu: %s", type(e).__name__)

    def reply_async(self, n, text):
        threading.Thread(target=self.send_reply, args=(n, text), daemon=True).start()

    def handle(self, n):
        if n.get("welcome"):
            self.reply_async(n, MSG_WELCOME)
            return "ok"
        if not n["supported"]:
            self.reply_async(n, MSG_UNSUPPORTED)
            return "ok"
        key = f"{n['channel']}:{n['message_id']}" if n.get("message_id") else None
        if key and not self.reserve(key):
            log.info("Ujumbe uliorudiwa umepuuzwa (%s)", mask(n["reply_to"]))
            return "ok"
        url = f"{self.cfg.pas_base.rstrip('/')}/channels/{n['channel'].lower()}"
        try:
            status, resp = http_json(url, to_pas_payload(n), {"X-Webhook-Secret": self.cfg.pas_secret},
                                     self.cfg.timeout)
        except (urllib.error.URLError, OSError) as e:
            if key:
                self.release(key)
            log.error("PAS haipatikani (%s). Meta/Telegram watarudia.", type(e).__name__)
            return "retry"
        if 200 <= status < 300:
            log.info("Imesajiliwa: %s kutoka %s", n["channel"], mask(n["reply_to"]))
            self.reply_async(n, build_reply(resp))
            return "ok"
        if status in (401, 403, 404) or status >= 500:
            if key:
                self.release(key)
            log.error("PAS imejibu %s. Hakiki PAS_API_BASE na PAS_WEBHOOK_SECRET.", status)
            return "retry"
        log.warning("PAS imekataa ujumbe (%s). Hakiki sehemu za InboundMessage.", status)
        if self.cfg.debug:
            log.warning("Jibu la PAS: %s", json.dumps(resp)[:300])
        self.reply_async(n, MSG_REJECTED)
        return "ok"

    def process(self, msgs):
        retry = False
        for n in msgs:
            try:
                if self.handle(n) == "retry":
                    retry = True
            except Exception:
                log.exception("Hitilafu isiyotarajiwa")
                retry = True
        return 502 if retry else 200


def make_handler(bridge):
    cfg = bridge.cfg

    class H(BaseHTTPRequestHandler):
        server_version = "PASBridge/1.0"

        def log_message(self, fmt, *args):
            pass

        def _send(self, code, body=b""):
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(u.query)
            if u.path == "/healthz":
                return self._send(200, b"ok")
            if u.path == "/webhook/whatsapp" and cfg.wa_enabled():
                mode = q.get("hub.mode", [""])[0]
                tok = q.get("hub.verify_token", [""])[0]
                challenge = q.get("hub.challenge", [""])[0]
                if mode == "subscribe" and hmac.compare_digest(tok.encode(), cfg.wa_verify.encode()):
                    return self._send(200, challenge.encode())
                return self._send(403, b"forbidden")
            self._send(404, b"not found")

        def do_POST(self):
            path = urllib.parse.urlsplit(self.path).path
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0:
                return self._send(400, b"empty")
            if length > MAX_BODY:
                return self._send(413, b"too large")
            raw = self.rfile.read(length)
            if path == "/webhook/whatsapp" and cfg.wa_enabled():
                if not verify_meta_signature(raw, self.headers.get("X-Hub-Signature-256", ""), cfg.wa_app_secret):
                    return self._send(403, b"bad signature")
                try:
                    msgs = parse_whatsapp(json.loads(raw))
                except ValueError:
                    return self._send(400, b"bad json")
            elif path == "/webhook/telegram" and cfg.tg_enabled():
                tok = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
                if not hmac.compare_digest(tok.encode(), cfg.tg_secret.encode()):
                    return self._send(403, b"forbidden")
                try:
                    n = parse_telegram(json.loads(raw))
                except ValueError:
                    return self._send(400, b"bad json")
                msgs = [n] if n else []
            else:
                return self._send(404, b"not found")
            code = bridge.process(msgs)
            self._send(code, b"ok" if code == 200 else b"retry")

    return H


def make_server(cfg):
    return ThreadingHTTPServer((cfg.host, cfg.port), make_handler(Bridge(cfg)))


def load_env_file(path):
    env = {}
    if os.path.isfile(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def set_telegram_webhook(cfg, url):
    if not cfg.tg_token:
        raise SystemExit("STOP: TG_BOT_TOKEN haipo.")
    status, resp = http_json(f"{cfg.tg_api_base}/bot{cfg.tg_token}/setWebhook",
                             {"url": url, "secret_token": cfg.tg_secret, "allowed_updates": ["message"]},
                             {}, cfg.timeout)
    print("Telegram setWebhook:", status, resp.get("description", resp.get("ok")))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    here = os.path.dirname(os.path.abspath(__file__))
    env = {**load_env_file(os.path.join(here, ".env")), **os.environ}
    try:
        cfg = Cfg.from_env(env)
    except ValueError as e:
        print("STOP:", e)
        return 2
    if len(argv) == 2 and argv[0] == "--set-telegram-webhook":
        set_telegram_webhook(cfg, argv[1])
        return 0
    srv = make_server(cfg)
    log.info("PAS bridge inasikiliza %s:%s | WhatsApp=%s Telegram=%s | jibu=%s",
             cfg.host, cfg.port, cfg.wa_enabled(), cfg.tg_enabled(), cfg.reply)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log.info("Imesimamishwa.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
