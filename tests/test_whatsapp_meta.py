"""Meta WhatsApp Cloud API adapter."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import whatsapp_meta
from app.core.config import settings
from pydantic import SecretStr

APP_SECRET = "meta-app-secret"


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(settings, "whatsapp_app_secret", SecretStr(APP_SECRET))
    monkeypatch.setattr(settings, "whatsapp_verify_token", SecretStr("verify-me"))
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(whatsapp_meta, "send_whatsapp_text", lambda to, body: sent.append((to, body)))
    return sent


def meta_payload(text: str, msg_id: str = "wamid.1", wa_id: str = "255693546400") -> dict:
    return {"entry": [{"changes": [{"value": {"messages": [
        {"from": wa_id, "id": msg_id, "type": "text", "text": {"body": text}}]}}]}]}


def post(client: TestClient, payload: dict, secret: str = APP_SECRET, sign: bool = True):
    raw = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"}
    if sign:
        headers["X-Hub-Signature-256"] = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/v1/channels/whatsapp/meta", content=raw, headers=headers)


def test_verification_handshake(client: TestClient) -> None:
    ok = client.get("/api/v1/channels/whatsapp/meta",
                    params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "12345"})
    assert ok.status_code == 200 and ok.text == "12345"
    bad = client.get("/api/v1/channels/whatsapp/meta",
                     params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"})
    assert bad.status_code == 403


def test_rejects_missing_or_bad_signature(client: TestClient, core: dict) -> None:
    assert post(client, meta_payload("VIL-1 hakuna maji"), sign=False).status_code == 401
    assert post(client, meta_payload("VIL-1 hakuna maji"), secret="other").status_code == 401


def test_refuses_when_not_configured(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "whatsapp_app_secret", SecretStr(""))
    assert post(client, meta_payload("VIL-1 hakuna maji")).status_code == 503


def test_village_code_creates_complaint_and_replies(client: TestClient, core: dict, configured) -> None:
    response = post(client, meta_payload("vil-1 Hakuna maji ya kunywa tangu jana"))
    assert response.status_code == 200 and response.json()["processed"] == 1
    to, body = configured[-1]
    assert to == "255693546400"
    assert "PAS-" in body and "Mtumba" in body and "bure" in body


def test_village_name_works_when_unambiguous(client: TestClient, core: dict, configured) -> None:
    post(client, meta_payload("Mtumba barabara imeharibika sana", msg_id="wamid.2"))
    assert "PAS-" in configured[-1][1]


def test_duplicate_delivery_is_not_processed_twice(client: TestClient, core: dict, configured) -> None:
    post(client, meta_payload("VIL-1 hakuna maji", msg_id="wamid.dup"))
    again = post(client, meta_payload("VIL-1 hakuna maji", msg_id="wamid.dup"))
    assert again.status_code == 200 and again.json()["processed"] == 0
    assert len(configured) == 1


def test_unknown_village_gets_help_not_complaint(client: TestClient, core: dict, configured) -> None:
    post(client, meta_payload("XYZ hakuna maji", msg_id="wamid.3"))
    assert "msimbo wa kijiji" in configured[-1][1] and "PAS-" not in configured[-1][1]


def test_emergency_via_meta(client: TestClient, core: dict, configured) -> None:
    post(client, meta_payload("VIL-1 MAFURIKO makubwa watu wako hatarini", msg_id="wamid.4"))
    assert "dharura" in configured[-1][1].lower()


def test_non_text_message_gets_guidance(client: TestClient, core: dict, configured) -> None:
    payload = {"entry": [{"changes": [{"value": {"messages": [
        {"from": "255693546400", "id": "wamid.5", "type": "audio", "audio": {"id": "x"}}]}}]}]}
    post(client, payload)
    assert "maandishi" in configured[-1][1]
