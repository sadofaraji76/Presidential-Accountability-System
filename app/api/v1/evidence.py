"""Evidence endpoints: GPS + photo + timestamp + SHA-256 (Sections 7.3, 8)."""

from __future__ import annotations

import base64
import binascii
import hashlib
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.types import AlertSeverity, AlertType
from app.db.session import get_db
from app.models.alert import Alert
from app.models.evidence import Evidence
from app.models.user import User
from app.schemas.evidence import EvidenceIn, EvidenceOut
from app.services import projects as psvc

router = APIRouter(prefix="/evidence", tags=["evidence"])


def _hash_of(payload: EvidenceIn) -> str:
    if payload.file_hash:
        return payload.file_hash.lower()
    if payload.data_base64:
        try:
            raw = base64.b64decode(payload.data_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "data_base64 si sahihi.") from None
        return hashlib.sha256(raw).hexdigest()
    raise HTTPException(422, "Tuma file_hash au data_base64.")


def _anti_reuse_check(db: Session, payload: EvidenceIn, file_hash: str) -> None:
    """Document anti-reuse (Section 8): type + number + file hash.

    A previously used document is rejected and a red alert is raised.
    """
    reused = None
    if payload.doc_number and payload.doc_type:
        reused = db.scalars(
            select(Evidence).where(
                Evidence.doc_number == payload.doc_number,
                Evidence.doc_type == payload.doc_type,
            )
        ).first()
    else:
        reused = db.scalars(
            select(Evidence).where(Evidence.file_hash == file_hash)
        ).first()
    if reused is not None:
        db.add(
            Alert(
                alert_type=AlertType.DOC_REUSE,
                severity=AlertSeverity.RED,
                title="Jaribio la kutumia hati iliyotumika",
                message=(
                    f"Hati (hash {file_hash[:16]}…, doc {payload.doc_number}) "
                    f"ilitumika tayari kwenye uthibitisho #{reused.id}. "
                    "Hu ni mwaliko wa ukaguzi — sio shtaka."
                ),
                entity="evidence",
                entity_id=reused.id,
                detected_at=datetime.now(UTC),
            )
        )
        db.commit()
        raise HTTPException(
            409,
            "Hati hii imetumika tayari. Alert nyekundu imetolewa kwa ukaguzi.",
        )


@router.post("", response_model=EvidenceOut, status_code=201)
def submit_evidence(
    payload: EvidenceIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Evidence:
    """Attach geo-tagged evidence with an integrity hash and expiry window."""
    file_hash = _hash_of(payload)
    _anti_reuse_check(db, payload, file_hash)
    captured_at = payload.captured_at or datetime.now(UTC)
    evidence = Evidence(
        kind=payload.kind,
        file_hash=file_hash,
        doc_type=payload.doc_type,
        doc_number=payload.doc_number,
        lat=payload.lat,
        lon=payload.lon,
        captured_at=captured_at,
        usable_until=None,
        context=payload.context,
        submitted_by_name=payload.submitted_by_name
        or (current.full_name if current else "Mwananchi"),
        project_id=payload.project_id,
        complaint_id=payload.complaint_id,
    )
    psvc.set_new_evidence_window(evidence)
    db.add(evidence)
    db.commit()
    db.refresh(evidence)
    return evidence


@router.get("", response_model=list[EvidenceOut])
def list_evidence(
    project_id: int | None = None,
    complaint_id: int | None = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Evidence]:
    q = select(Evidence)
    if project_id is not None:
        q = q.where(Evidence.project_id == project_id)
    if complaint_id is not None:
        q = q.where(Evidence.complaint_id == complaint_id)
    return list(db.scalars(q.order_by(Evidence.id.desc()).offset(offset).limit(limit)))


@router.get("/{evidence_id}", response_model=EvidenceOut)
def get_evidence(
    evidence_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)
) -> Evidence:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise HTTPException(404, "Uthibitisho haupo.")
    return evidence
