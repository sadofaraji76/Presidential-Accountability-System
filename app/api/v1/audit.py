"""Audit log endpoints — tamper-evident hash chain (Section 10)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.hashchain import verify_chain
from app.core.types import UserRole
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.user import User

router = APIRouter(prefix="/audit", tags=["audit"])

READERS = (UserRole.NATIONAL_OFFICER, UserRole.AUDITOR, UserRole.ADMIN)


@router.get("")
def list_audit(
    entity: str | None = None,
    entity_id: int | None = None,
    limit: int = Query(default=100, le=1000),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[dict]:
    if current.role not in READERS:
        raise HTTPException(403, "Audit log ni ya ngazi ya kitaifa / wakaguzi.")
    q = select(AuditLog)
    if entity:
        q = q.where(AuditLog.entity == entity)
    if entity_id is not None:
        q = q.where(AuditLog.entity_id == entity_id)
    entries = list(db.scalars(q.order_by(AuditLog.id.desc()).offset(offset).limit(limit)))
    return [
        {
            "id": e.id,
            "timestamp": e.timestamp,
            "actor": e.actor,
            "action": e.action,
            "entity": e.entity,
            "entity_id": e.entity_id,
            "payload": e.payload,
            "hash": e.hash[:16] + "…",
        }
        for e in entries
    ]


@router.get("/verify")
def verify_audit_chain(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Integrity check of the whole chain — the G1 stage-gate requirement."""
    if current.role not in READERS:
        raise HTTPException(403, "Uthibitisho wa mnyororo ni wa wakaguzi.")
    return verify_chain(db)
