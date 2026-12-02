"""Citizen channels: WhatsApp / Telegram webhooks (Section 6)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_header

WEBHOOK = {"X-Webhook-Secret": "test-webhook-secret"}


def message(client: TestClient, text: str, **overrides) -> dict:
    payload = {
        "from_phone": "+255710000001",
        "text": text,
        "area_id": overrides.pop("area_id", 1),
        "citizen_name": "Juma Mwananchi",
    }
    payload.update(overrides)
    response = client.post("/api/v1/channels/whatsapp", json=payload, headers=WEBHOOK)
    assert response.status_code == 200, response.text
    return response.json()


def test_webhook_requires_secret(client: TestClient) -> None:
    response = client.post(
        "/api/v1/channels/whatsapp",
        json={"from_phone": "+255710000001", "text": "Hakuna maji", "area_id": 1},
    )
    assert response.status_code == 401


def test_webhook_creates_complaint(client: TestClient, core: dict) -> None:
    body = message(
        client,
        "Hakuna maji ya kunywa kijiji cha Mtumba tangu jana.",
        area_id=core["village_id"],
    )
    assert body["kind"] == "COMPLAINT"
    assert body["reference"].startswith("PAS-")
    assert "Huduma hii ni bure" in body["reply"]  # never asks for money


def test_webhook_routes_emergency_immediately(client: TestClient, core: dict) -> None:
    body = message(
        client,
        "MAFURIKO makubwa yamefurika kijijini, watu wako hatarini sasa hivi!",
        area_id=core["village_id"],
    )
    assert body["kind"] == "EMERGENCY"
    assert "kituo cha dharura" in body["reply"]

    # The red alert was created for the emergency focal point.
    council = auth_header(client, core["users"]["council"].phone)
    alerts = client.get("/api/v1/alerts", headers=council, params={"severity": "RED"})
    assert any("DHARURA" in a["title"] for a in alerts.json())


def test_telegram_webhook(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/channels/telegram",
        json={
            "from_phone": "+255710000002",
            "text": "Barabara ya kwenda shule imeharibika sana.",
            "area_id": core["village_id"],
        },
        headers=WEBHOOK,
    )
    assert response.status_code == 200
    assert response.json()["kind"] == "COMPLAINT"


def test_area_lookup_for_bots(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/channels/areas/lookup", params={"code": "VIL-1"}
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Mtumba"
