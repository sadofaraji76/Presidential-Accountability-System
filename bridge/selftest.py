#!/usr/bin/env python3
"""Jaribio la bridge: PAS ya bandia + Graph/Telegram za bandia. Haitumii mtandao."""
import hashlib
import hmac
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pas_channel_bridge as B  # noqa: E402

PAS_SECRET, APP_SECRET, VERIFY, TG_SECRET = "pas-s3", "app-s3", "ver-tok", "tg-s3"
MOCK = {"pas": [], "out": [], "pas_status": 200}


class Mock(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.startswith("/api/v1/channels/"):
            MOCK["pas"].append((self.path, self.headers.get("X-Webhook-Secret"), body))
            code = MOCK["pas_status"]
            out = {"reference": "PAS-2026-0001"} if code == 200 else {"detail": "x"}
        else:
            MOCK["out"].append((self.path, self.headers.get("Authorization"), body))
            code, out = 200, {"ok": True}
        data = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def serve(handler_or_server):
    t = threading.Thread(target=handler_or_server.serve_forever, daemon=True)
    t.start()


def req(base, method, path, body=None, headers=None):
    r = urllib.request.Request(base + path, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def wa_body(mid, kind="text", text="Barabara ya Kijiji X imeharibika"):
    msg = {"from": "255712345678", "id": mid, "type": kind}
    if kind == "text":
        msg["text"] = {"body": text}
    return json.dumps({"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}).encode()


def sign(raw):
    return "sha256=" + hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()


def wait(cond, secs=3):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def main():
    mock = ThreadingHTTPServer(("127.0.0.1", 0), Mock)
    serve(mock)
    mb = f"http://127.0.0.1:{mock.server_address[1]}"
    cfg = B.Cfg.from_env({
        "PAS_API_BASE": mb + "/api/v1", "PAS_WEBHOOK_SECRET": PAS_SECRET,
        "WA_VERIFY_TOKEN": VERIFY, "WA_APP_SECRET": APP_SECRET, "WA_ACCESS_TOKEN": "wa-tok",
        "WA_PHONE_NUMBER_ID": "PID", "WA_GRAPH_BASE": mb,
        "TG_BOT_TOKEN": "TGTOK", "TG_WEBHOOK_SECRET": TG_SECRET, "TG_API_BASE": mb,
        "BRIDGE_PORT": "0"})
    srv = B.make_server(cfg)
    serve(srv)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    fails = []

    def check(name, ok):
        print(("PASS  " if ok else "FAIL  ") + name)
        if not ok:
            fails.append(name)

    check("healthz", req(base, "GET", "/healthz") == (200, "ok"))
    check("verify sahihi", req(base, "GET", f"/webhook/whatsapp?hub.mode=subscribe&hub.verify_token={VERIFY}&hub.challenge=12345") == (200, "12345"))
    check("verify token mbaya -> 403", req(base, "GET", "/webhook/whatsapp?hub.mode=subscribe&hub.verify_token=x&hub.challenge=1")[0] == 403)

    raw = wa_body("wamid.1")
    check("WA saini mbaya -> 403", req(base, "POST", "/webhook/whatsapp", raw, {"X-Hub-Signature-256": "sha256=00"})[0] == 403)
    check("WA bila saini -> 403", req(base, "POST", "/webhook/whatsapp", raw)[0] == 403)
    check("saini mbaya haitumwi PAS", len(MOCK["pas"]) == 0)

    check("WA sahihi -> 200", req(base, "POST", "/webhook/whatsapp", raw, {"X-Hub-Signature-256": sign(raw)})[0] == 200)
    path, sec, body = MOCK["pas"][0]
    check("PAS ilipata /channels/whatsapp + secret", path.endswith("/channels/whatsapp") and sec == PAS_SECRET)
    check("PAS ilipata from_phone E.164 + text + message_id", body.get("from_phone") == "+255712345678" and "Barabara" in body.get("text", "") and body.get("message_id") == "wamid.1")
    check("jibu la WhatsApp limetumwa na namba ya kumbukumbu", wait(lambda: any("/PID/messages" in o[0] and "PAS-2026-0001" in json.dumps(o[2]) and o[1] == "Bearer wa-tok" and o[2]["to"] == "255712345678" for o in MOCK["out"])))

    n = len(MOCK["pas"])
    check("ujumbe uliorudiwa -> 200 bila kutuma PAS tena", req(base, "POST", "/webhook/whatsapp", raw, {"X-Hub-Signature-256": sign(raw)})[0] == 200 and len(MOCK["pas"]) == n)

    st = json.dumps({"entry": [{"changes": [{"value": {"statuses": [{"id": "x"}]}}]}]}).encode()
    check("statuses hazitumwi PAS", req(base, "POST", "/webhook/whatsapp", st, {"X-Hub-Signature-256": sign(st)})[0] == 200 and len(MOCK["pas"]) == n)

    au = wa_body("wamid.2", kind="audio")
    check("audio -> 200, haitumwi PAS, jibu la maelekezo", req(base, "POST", "/webhook/whatsapp", au, {"X-Hub-Signature-256": sign(au)})[0] == 200 and len(MOCK["pas"]) == n and wait(lambda: any("maandishi" in json.dumps(o[2], ensure_ascii=False) for o in MOCK["out"])))

    MOCK["pas_status"] = 500
    r3 = wa_body("wamid.3")
    check("PAS 500 -> bridge 502 (Meta itarudia)", req(base, "POST", "/webhook/whatsapp", r3, {"X-Hub-Signature-256": sign(r3)})[0] == 502)
    MOCK["pas_status"] = 200
    check("marudio baada ya PAS kurudi -> 200 na imesajiliwa", req(base, "POST", "/webhook/whatsapp", r3, {"X-Hub-Signature-256": sign(r3)})[0] == 200 and MOCK["pas"][-1][2]["message_id"] == "wamid.3")

    MOCK["pas_status"] = 422
    r4 = wa_body("wamid.4")
    check("PAS 422 -> 200 (hakuna marudio) + jibu la kukataliwa", req(base, "POST", "/webhook/whatsapp", r4, {"X-Hub-Signature-256": sign(r4)})[0] == 200 and wait(lambda: any("hatukuweza" in json.dumps(o[2], ensure_ascii=False) for o in MOCK["out"])))
    MOCK["pas_status"] = 200

    upd = json.dumps({"message": {"message_id": 7, "chat": {"id": 555, "type": "private"}, "text": "Maji hayatoki kata Y"}}).encode()
    check("Telegram secret mbaya -> 403", req(base, "POST", "/webhook/telegram", upd, {"X-Telegram-Bot-Api-Secret-Token": "bad"})[0] == 403)
    n = len(MOCK["pas"])
    check("Telegram sahihi -> 200", req(base, "POST", "/webhook/telegram", upd, {"X-Telegram-Bot-Api-Secret-Token": TG_SECRET})[0] == 200)
    check("PAS ilipata /channels/telegram", MOCK["pas"][-1][0].endswith("/channels/telegram") and MOCK["pas"][-1][2]["from_phone"] == "555" and len(MOCK["pas"]) == n + 1)
    check("jibu la Telegram limetumwa", wait(lambda: any("/botTGTOK/sendMessage" in o[0] and o[2]["chat_id"] == "555" and "PAS-2026-0001" in o[2]["text"] for o in MOCK["out"])))

    st2 = json.dumps({"message": {"message_id": 8, "chat": {"id": 555, "type": "private"}, "text": "/start"}}).encode()
    n = len(MOCK["pas"])
    check("/start -> karibu, haitumwi PAS", req(base, "POST", "/webhook/telegram", st2, {"X-Telegram-Bot-Api-Secret-Token": TG_SECRET})[0] == 200 and len(MOCK["pas"]) == n and wait(lambda: any("Karibu PAS" in o[2].get("text", "") for o in MOCK["out"])))

    grp = json.dumps({"message": {"message_id": 9, "chat": {"id": -100, "type": "group"}, "text": "hi"}}).encode()
    check("kundi la Telegram linapuuzwa", req(base, "POST", "/webhook/telegram", grp, {"X-Telegram-Bot-Api-Secret-Token": TG_SECRET})[0] == 200 and len(MOCK["pas"]) == n)

    try:
        B.Cfg.from_env({"PAS_API_BASE": "x", "PAS_WEBHOOK_SECRET": "y"})
        check("bila chaneli -> inakataa kuanza", False)
    except ValueError:
        check("bila chaneli -> inakataa kuanza", True)

    print("\nMATOKEO:", "YOTE YAMEPITA" if not fails else f"{len(fails)} YAMESHINDWA: {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
