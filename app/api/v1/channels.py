"""Citizen channel webhooks: WhatsApp / Telegram adapters (Section 6).

These endpoints receive provider callbacks (Meta WhatsApp Cloud API, Telegram
Bot API) and route each message into the right module. The adapters here are
deliberately simple and provider-agnostic so the pilot can plug real
credentials in without touching the rest of the system. The service is always
free and never asks for money.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hashchain import record_audit
from app.core.types import (
    AlertSeverity,
    AlertType,
    Channel,
    ComplaintCategory,
    EmergencyType,
    Priority,
)
from app.core.vault import create_citizen_ref
from app.db.session import get_db
from app.models.alert import Alert
from app.models.area import Area
from app.models.emergency import EmergencyReport
from app.services import complaints as csvc

router = APIRouter(prefix="/channels", tags=["channels"])

# Simple keyword classifier — the production system upgrades this to the AI
# classification layer (Section 10) behind the same interface.
EMERGENCY_KEYWORDS = {
    "dharura": EmergencyType.OTHER,
    "mafuriko": EmergencyType.FLOOD,
    "moto ": EmergencyType.FIRE,
    "moto.": EmergencyType.FIRE,
    "ajali": EmergencyType.ACCIDENT,
    "mlipuko": EmergencyType.FIRE,
    "wagonjwa wengi": EmergencyType.OUTBREAK,
    "cholera": EmergencyType.OUTBREAK,
}

CATEGORY_KEYWORDS = {
    "maji": ComplaintCategory.WATER,
    "madini": ComplaintCategory.WATER,
    "barabara": ComplaintCategory.ROADS,
    "njia": ComplaintCategory.ROADS,
    "afya": ComplaintCategory.HEALTH,
    "hospitali": ComplaintCategory.HEALTH,
    "shule": ComplaintCategory.EDUCATION,
    "elimu": ComplaintCategory.EDUCATION,
    "umeme": ComplaintCategory.ELECTRICITY,
    "usalama": ComplaintCategory.SECURITY,
    "ardhi": ComplaintCategory.LAND,
    "rushwa": ComplaintCategory.CORRUPTION,
    "kilimo": ComplaintCategory.AGRICULTURE,
    "mazingira": ComplaintCategory.ENVIRONMENT,
}


class InboundMessage(BaseModel):
    from_phone: str = Field(min_length=9, max_length=32)
    text: str = Field(min_length=3, max_length=3000)
    image_base64: str | None = None
    image_hash: str | None = Field(default=None, min_length=64, max_length=64)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    area_id: int = Field(description="ID ya kijiji/mtaa kilipo tatizo")
    citizen_name: str | None = Field(default=None, max_length=160)


def _check_webhook_secret(x_webhook_secret: str | None) -> None:
    configured_secret = settings.webhook_secret.get_secret_value() if hasattr(settings.webhook_secret, "get_secret_value") else str(settings.webhook_secret)
    if not x_webhook_secret or not hmac.compare_digest(
        x_webhook_secret.encode("utf-8"), configured_secret.encode("utf-8")
    ):
        raise HTTPException(401, "Webhook secret si sahihi.")


def _secret_str(value) -> str:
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


def _image_hash(msg: InboundMessage) -> str | None:
    if msg.image_hash:
        return msg.image_hash.lower()
    if msg.image_base64:
        try:
            raw = base64.b64decode(msg.image_base64, validate=True)
        except (binascii.Error, ValueError):
            return None
        return hashlib.sha256(raw).hexdigest()
    return None


def _classify(text: str) -> tuple[bool, EmergencyType | None, ComplaintCategory]:
    lower = text.lower()
    for keyword, etype in EMERGENCY_KEYWORDS.items():
        if keyword in lower:
            return True, etype, ComplaintCategory.OTHER
    for keyword, category in CATEGORY_KEYWORDS.items():
        if keyword in lower:
            return False, None, category
    return False, None, ComplaintCategory.OTHER


def _handle_inbound(msg: InboundMessage, db: Session, channel: Channel) -> dict:
    is_emergency, etype, category = _classify(msg.text)
    image_hash = _image_hash(msg)

    if is_emergency and etype is not None:
        vault_ref = create_citizen_ref(db, msg.citizen_name, msg.from_phone)
        emergency = EmergencyReport(
            emergency_type=etype,
            description=msg.text,
            area_id=msg.area_id,
            lat=msg.lat,
            lon=msg.lon,
            reported_by_name=f"{channel.value}:{vault_ref}",
        )
        db.add(emergency)
        db.flush()
        db.add(
            Alert(
                alert_type=AlertType.SLA_BREACH,
                severity=AlertSeverity.RED,
                title=f"DHARURA ({etype.value}) imeingia kwa {channel.value}",
                message=msg.text[:500],
                entity="emergency_report",
                entity_id=emergency.id,
                area_id=msg.area_id,
                detected_at=datetime.now(UTC),
            )
        )
        record_audit(db, actor=f"channel:{_pseudonym(msg.from_phone)}", action="EMERGENCY_REPORTED",
                     entity="emergency_report", entity_id=emergency.id,
                     payload={"type": etype.value, "channel": channel.value})
        db.commit()
        return {
            "kind": "EMERGENCY",
            "reply": (
                "Ripoti yako ya dharura imepokelewa NA imerudishwa mara moja kwa "
                "kituo cha dharura cha eneo lako. Kama kuna hatari ya papo hapo, "
                "pia piga namba za dharura rasmi (112/114)."
            ),
        }

    vault_ref = create_citizen_ref(db, msg.citizen_name, msg.from_phone)
    complaint = csvc.create_complaint(
        db,
        title=msg.text[:80],
        description=msg.text + (f"\n[Picha: {image_hash[:16]}…]" if image_hash else ""),
        category=category,
        area_id=msg.area_id,
        channel=channel,
        priority=Priority.NORMAL,
        vault_ref=vault_ref,
        actor=f"channel:{channel.value}:{_pseudonym(msg.from_phone)}",
    )
    return {
        "kind": "COMPLAINT",
        "reference": complaint.reference,
        "reply": (
            f"Asante. Lalamiko lako limepokelewa. Namba yake ya rufaa ni "
            f"{complaint.reference}. Tutakufahamisha kila hatua. "
            "Huduma hii ni bure kabisa — hatuombi pesa."
        ),
    }


@router.post("/whatsapp")
def whatsapp_webhook(
    msg: InboundMessage,
    db: Session = Depends(get_db),
    x_webhook_secret: str | None = Header(default=None),
) -> dict:
    """Meta WhatsApp Cloud API callback → complaint or emergency."""
    _check_webhook_secret(x_webhook_secret)
    return _handle_inbound(msg, db, Channel.WHATSAPP)


@router.post("/telegram")
def telegram_webhook(
    msg: InboundMessage,
    db: Session = Depends(get_db),
    x_webhook_secret: str | None = Header(default=None),
) -> dict:
    """Telegram Bot API callback → complaint or emergency."""
    _check_webhook_secret(x_webhook_secret)
    return _handle_inbound(msg, db, Channel.TELEGRAM)


@router.get("/areas/lookup")
def lookup_village(code: str, db: Session = Depends(get_db)) -> dict:
    """Helper for bots: resolve a village code to an area id."""
    from sqlalchemy import select

    area = db.scalars(select(Area).where(Area.code == code)).first()
    if area is None:
        raise HTTPException(404, "Kodi ya eneo haipo.")
    return {"area_id": area.id, "name": area.name, "level": area.level}
