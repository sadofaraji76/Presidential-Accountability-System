"""Meta WhatsApp Cloud API adapter (Section 6).

Translates Meta's native webhook payloads into the provider-agnostic intake in
``channels.py``. Security properties:

* GET verification handshake uses ``WHATSAPP_VERIFY_TOKEN`` (constant-time compare).
* POST bodies must carry a valid ``X-Hub-Signature-256`` (HMAC-SHA256 of the raw
  body with ``WHATSAPP_APP_SECRET``); unsigned or badly signed calls get 401, and
  an unconfigured secret makes the endpoint refuse everything (503), never accept.
* Message ids are stored, so Meta's retries are acknowledged but never duplicated.
* The citizen's reply is sent after the response is returned; a failed send is
  logged without message text or phone number and never breaks intake.

Citizens write the village code first: ``MTU hakuna maji tangu jana``.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.v1.channels import InboundMessage, _handle_inbound
from app.core.config import settings
from app.core.types import AreaLevel, Channel
from app.db.session import get_db
from app.models.area import Area
from app.models.channel_message import ChannelMessage

logger = logging.getLogger("pas.whatsapp")
router = APIRouter(prefix="/channels/whatsapp/meta", tags=["channels"])

HELP_TEXT = (
    "Karibu PAS — huduma ya bure, hatuombi pesa.\n"
    "Andika msimbo wa kijiji kisha tatizo lako, mfano:\n"
    "MTU hakuna maji tangu jana\n"
    "Kwa dharura andika neno DHARURA pamoja na msimbo wa kijiji."
)


def _secret(value) -> str:
    return value.get_secret_value() if hasattr(value, "get_secret_value") else str(value)


def verify_signature(raw_body: bytes, header: str | None) -> bool:
    app_secret = _secret(settings.whatsapp_app_secret)
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def send_whatsapp_text(to_wa_id: str, body: str) -> None:
    """Send a text reply through the Graph API. Never raises."""
    token = _secret(settings.whatsapp_access_token)
    phone_id = settings.whatsapp_phone_number_id
    if not token or not phone_id:
        return
    url = f"https://graph.facebook.com/{settings.whatsapp_graph_version}/{phone_id}/messages"
    try:
        response = httpx.post(
            url,
            headers={"Authorization": f"Bearer {token}"},
            json={"messaging_product": "whatsapp", "to": to_wa_id, "type": "text", "text": {"body": body}},
            timeout=10,
        )
        if response.status_code >= 400:
            logger.warning("WhatsApp send failed: HTTP %s", response.status_code)
    except httpx.HTTPError as exc:
        logger.warning("WhatsApp send error: %s", type(exc).__name__)


def resolve_village(db: Session, text: str) -> tuple[Area | None, str, str | None]:
    """Return (village, remaining text, problem) from ``CODE rest of message``."""
    parts = text.strip().split(maxsplit=1)
    if not parts:
        return None, "", "missing"
    token = re.sub(r"[^\w\-]", "", parts[0]).upper()
    rest = parts[1].strip() if len(parts) > 1 else ""
    if not token:
        return None, text, "missing"
    codes = {token, f"VIL-{token}"}
    areas = db.scalars(
        select(Area).where(Area.level == AreaLevel.VILLAGE, func.upper(Area.code).in_(codes))
    ).all()
    if not areas:  # fall back to the village name (only if unambiguous)
        areas = db.scalars(
            select(Area).where(Area.level == AreaLevel.VILLAGE, func.upper(Area.name) == token)
        ).all()
    if len(areas) == 1:
        return areas[0], rest, None
    return None, text, "ambiguous" if len(areas) > 1 else "unknown"


def _first_seen(db: Session, message_id: str) -> bool:
    db.add(ChannelMessage(provider="whatsapp", message_id=message_id))
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def process_message(db: Session, message: dict) -> str | None:
    """Handle one Meta message object; return the reply text (or None)."""
    wa_id = str(message.get("from", ""))
    msg_id = str(message.get("id", ""))
    if not wa_id or not msg_id or not _first_seen(db, msg_id):
        return None

    mtype = message.get("type")
    lat = lon = None
    if mtype == "text":
        text = (message.get("text") or {}).get("body", "")
    elif mtype == "image":
        text = (message.get("image") or {}).get("caption", "")
    elif mtype == "location":
        return "Tafadhali andika msimbo wa kijiji na tatizo kwa maandishi. " + HELP_TEXT
    else:
        return "Kwa sasa tunapokea maandishi (na picha yenye maelezo) tu. " + HELP_TEXT

    village, rest, problem = resolve_village(db, text)
    if village is None:
        if problem == "ambiguous":
            return "Jina hilo linatumika na vijiji zaidi ya kimoja. Tumia msimbo kamili wa kijiji. " + HELP_TEXT
        return "Sijapata msimbo wa kijiji. " + HELP_TEXT
    if len(rest) < 3:
        return "Tafadhali eleza tatizo lako baada ya msimbo wa kijiji. " + HELP_TEXT
    if message.get("location"):
        lat, lon = message["location"].get("latitude"), message["location"].get("longitude")

    inbound = InboundMessage(
        from_phone="+" + wa_id.lstrip("+"), text=rest, area_id=village.id, lat=lat, lon=lon
    )
    result = _handle_inbound(inbound, db, Channel.WHATSAPP)
    return f"[{village.name}] {result['reply']}"


@router.get("")
def verify_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> PlainTextResponse:
    expected = _secret(settings.whatsapp_verify_token)
    if (
        hub_mode == "subscribe"
        and expected
        and hub_verify_token
        and hmac.compare_digest(hub_verify_token, expected)
        and hub_challenge is not None
    ):
        return PlainTextResponse(hub_challenge)
    raise HTTPException(403, "Verification failed.")


@router.post("")
async def receive_webhook(
    request: Request, background: BackgroundTasks, db: Session = Depends(get_db)
) -> dict:
    if not _secret(settings.whatsapp_app_secret):
        raise HTTPException(503, "WhatsApp integration is not configured.")
    raw = await request.body()
    if not verify_signature(raw, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(401, "Invalid signature.")
    try:
        payload = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Invalid JSON.") from None

    processed = 0
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            for message in (change.get("value") or {}).get("messages", []) or []:
                reply = process_message(db, message)
                if reply:
                    processed += 1
                    background.add_task(send_whatsapp_text, str(message.get("from", "")), reply)
    return {"status": "ok", "processed": processed}
