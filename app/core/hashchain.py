"""Hash-chained audit append and verification helpers."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog

GENESIS = "GENESIS"


def _hash(prev_hash: str, entry_id: int, timestamp: datetime, actor: str, action: str,
          entity: str, entity_id: int | None, payload: str) -> str:
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    material = "|".join((prev_hash, str(entry_id), timestamp.isoformat(), actor, action,
                         entity, str(entity_id), digest))
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def record_audit(db: Session, *, actor: str, action: str, entity: str,
                 entity_id: int | None = None, payload: dict[str, Any] | None = None) -> AuditLog:
    """Append to the chain; the caller controls commit/rollback."""
    previous = db.scalar(select(AuditLog).order_by(AuditLog.id.desc()).limit(1))
    prev_hash = previous.hash if previous else GENESIS
    timestamp = datetime.now(UTC)
    serialized = json.dumps(payload or {}, sort_keys=True, ensure_ascii=False, default=str)
    entry = AuditLog(timestamp=timestamp, actor=actor, action=action, entity=entity,
                     entity_id=entity_id, payload=serialized, prev_hash=prev_hash, hash="pending")
    db.add(entry)
    db.flush()
    entry.hash = _hash(prev_hash, entry.id, timestamp, actor, action, entity, entity_id, serialized)
    db.flush()
    return entry


def verify_chain(db: Session) -> dict[str, Any]:
    entries = db.scalars(select(AuditLog).order_by(AuditLog.id.asc())).all()
    previous = GENESIS
    for entry in entries:
        expected = _hash(previous, entry.id, entry.timestamp, entry.actor, entry.action,
                         entry.entity, entry.entity_id, entry.payload)
        if entry.prev_hash != previous or entry.hash != expected:
            return {"valid": False, "entries": len(entries), "broken_at_id": entry.id}
        previous = entry.hash
    return {"valid": True, "entries": len(entries), "broken_at_id": None}
