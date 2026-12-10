"""Versioned PAS Step 3 endpoints backed by the host application's auth/DB deps.

The router deliberately imports stable named dependencies. This allows standard
FastAPI dependency overrides in tests and avoids anonymous ``Depends(lambda)``
markers or post-registration mutation of router internals.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.step3 import services
from app.step3.schemas import (
    DocumentIn,
    FreshnessRecordIn,
    PauseDecisionIn,
    PauseRequestIn,
    ProjectObservationIn,
    ReviewIn,
)

router = APIRouter(tags=["PAS Step 3 / Hatua ya 3"])

FRESHNESS_WRITERS = {
    "ADMIN", "VEO", "WEO", "COUNCIL_OFFICER", "REGION_OFFICER", "NATIONAL_OFFICER"
}
FRESHNESS_READERS = FRESHNESS_WRITERS | {"AUDITOR"}
SUPERVISORS = {"WEO", "COUNCIL_OFFICER", "REGION_OFFICER", "NATIONAL_OFFICER", "ADMIN"}
REVIEWERS = {"AUDITOR", "NATIONAL_OFFICER", "ADMIN"}


def _actor(user: User) -> tuple[str, str]:
    role = getattr(user.role, "value", user.role)
    return str(user.id), str(role)


def _require(user: User, roles: set[str]) -> tuple[str, str]:
    subject, role = _actor(user)
    if role not in roles:
        raise HTTPException(status_code=403, detail="Not authorized / Huna ruhusa")
    return subject, role


def _business(call):
    try:
        return call()
    except services.BusinessRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail="Conflicting or invalid database state") from exc


@router.post("/freshness", status_code=status.HTTP_201_CREATED)
def create_freshness(
    payload: FreshnessRecordIn,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> dict[str, Any]:
    subject, role = _require(actor, FRESHNESS_WRITERS)
    return _business(lambda: services.record_freshness(db, payload.model_dump(), actor=subject, role=role))


@router.get("/freshness")
def list_freshness(
    code: str | None = Query(default=None, pattern="^(GREEN|YELLOW|GREY|MISSING)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _require(actor, FRESHNESS_READERS)
    return _business(lambda: services.freshness_list(db, code=code, limit=limit, offset=offset))


@router.get("/freshness/stats")
def freshness_statistics(
    db: Session = Depends(get_db), actor: User = Depends(get_current_user)
) -> dict[str, int]:
    _require(actor, {"ADMIN", "COUNCIL_OFFICER", "REGION_OFFICER", "NATIONAL_OFFICER", "AUDITOR"})
    return _business(lambda: services.freshness_stats(db))


@router.post("/sla/pauses/{complaint_id}", status_code=status.HTTP_201_CREATED)
def request_pause(
    complaint_id: int,
    payload: PauseRequestIn,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> dict[str, Any]:
    subject, role = _require(actor, {"VEO", "WEO", "COUNCIL_OFFICER", "REGION_OFFICER", "NATIONAL_OFFICER"})
    return _business(lambda: services.submit_pause(
        db, complaint_id, actor=subject, role=role, reason=payload.reason,
        evidence_reference=payload.evidence_reference,
    ))


@router.post("/sla/pauses/{pause_id}/decision")
def decide_pause(
    pause_id: int,
    payload: PauseDecisionIn,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> dict[str, Any]:
    subject, role = _require(actor, SUPERVISORS)
    return _business(lambda: services.decide_pause(
        db, pause_id, actor=subject, role=role, approved=payload.approved,
        note=payload.decision_note,
    ))


@router.get("/sla/{complaint_id}")
def get_sla_clock(
    complaint_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> dict[str, Any]:
    _require(actor, FRESHNESS_READERS)
    return _business(lambda: services.sla_clock(db, complaint_id))


@router.post("/sla/escalations/run")
def run_sla_escalations(
    db: Session = Depends(get_db), actor: User = Depends(get_current_user)
) -> dict[str, Any]:
    _require(actor, {"ADMIN", "NATIONAL_OFFICER"})
    return _business(lambda: {"created": services.run_escalations(db)})


@router.get("/sla/{complaint_id}/escalations")
def list_escalations(
    complaint_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _require(actor, FRESHNESS_READERS)
    rows = db.execute(text(
        "SELECT * FROM pas.escalation_history WHERE complaint_id=:id "
        "ORDER BY escalated_at DESC LIMIT :limit OFFSET :offset"
    ), {"id": complaint_id, "limit": limit, "offset": offset}).mappings().all()
    return [dict(row) for row in rows]


@router.post("/red-flags/detect", status_code=status.HTTP_201_CREATED)
def detect_red_flags(
    payload: ProjectObservationIn,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> dict[str, Any]:
    subject, role = _require(actor, FRESHNESS_READERS | {"SYSTEM"})
    alerts = _business(lambda: services.detect_project(
        db, payload.model_dump(), actor=subject, role=role
    ))
    return {"alerts": alerts}


@router.get("/red-flags")
def list_red_flags(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _require(actor, REVIEWERS)
    if status_filter not in (None, "OPEN", "EVIDENCE_SUBMITTED", "EXPLANATION", "DISPUTED", "IN_REVIEW", "CONFIRMED", "RESOLVED", "LEGITIMATE_SHARED_REFERENCE"):
        raise HTTPException(status_code=422, detail="Unsupported review status")
    rows = db.execute(text(
        "SELECT * FROM pas.review_alerts WHERE (:status IS NULL OR status::text=:status) "
        "ORDER BY detected_at DESC LIMIT :limit OFFSET :offset"
    ), {"status": status_filter, "limit": limit, "offset": offset}).mappings().all()
    return [dict(row) for row in rows]


@router.post("/red-flags/{alert_id}/review")
def review_red_flag(
    alert_id: int,
    payload: ReviewIn,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> dict[str, Any]:
    subject, role = _require(actor, REVIEWERS)
    return _business(lambda: services.review_alert(
        db, alert_id, actor=subject, role=role, outcome=payload.outcome,
        note=payload.note, evidence_reference=payload.evidence_reference,
    ))


@router.post("/documents", status_code=status.HTTP_201_CREATED)
def register_document(
    payload: DocumentIn,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> dict[str, Any]:
    subject, role = _require(actor, FRESHNESS_READERS)
    return _business(lambda: services.submit_document(
        db, payload.model_dump(), actor=subject, role=role
    ))


@router.get("/documents/detections")
def list_document_detections(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    _require(actor, REVIEWERS)
    rows = db.execute(text(
        "SELECT d.*,s.doc_type,s.doc_no,s.sha256,s.source_institution,s.project_ref,s.transaction_ref "
        "FROM pas.document_detections d JOIN pas.document_submissions s ON s.id=d.submission_id "
        "ORDER BY d.detected_at DESC LIMIT :limit OFFSET :offset"
    ), {"limit": limit, "offset": offset}).mappings().all()
    return [dict(row) for row in rows]


@router.post("/documents/detections/{detection_id}/review")
def review_document(
    detection_id: int,
    payload: ReviewIn,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_user),
) -> dict[str, Any]:
    subject, role = _require(actor, REVIEWERS)
    try:
        result = db.execute(text(
            "SELECT id FROM pas.document_detections WHERE id=:id FOR UPDATE"
        ), {"id": detection_id}).first()
        if result is None:
            raise HTTPException(status_code=404, detail="Detection not found / Ugunduzi haupo")
        db.execute(text(
            "INSERT INTO pas.document_reviews(detection_id,actor_ref,actor_role,outcome,note,evidence_reference) "
            "VALUES(:id,:actor,:role,CAST(:outcome AS pas.review_status),:note,:evidence)"
        ), {"id": detection_id, "actor": subject, "role": role,
            "outcome": payload.outcome, "note": payload.note,
            "evidence": payload.evidence_reference})
        db.execute(text(
            "UPDATE pas.document_detections SET status=CAST(:status AS pas.review_status) WHERE id=:id"
        ), {"status": payload.outcome, "id": detection_id})
        db.execute(text(
            "SELECT pas.append_audit_log(:actor,:role,'DOCUMENT_REUSE_REVIEW'," 
            "'document_detection',:id,CAST(:payload AS jsonb))"
        ), {"actor": subject, "role": role, "id": detection_id,
            "payload": json.dumps({"outcome": payload.outcome, "note": payload.note})})
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Conflicting review state") from exc
    return {"id": detection_id, "status": payload.outcome}


def mount_step3(
    application,
    *,
    database_dependency=get_db,
    actor_dependency=get_current_user,
    prefix="/api/v1/step3",
) -> None:
    """Mount Step 3 once and bind its host database/auth dependencies."""
    if getattr(application.state, "pas_step3_mounted", False):
        raise RuntimeError("Step 3 routes are already mounted on this application")

    application.dependency_overrides[get_db] = database_dependency
    application.dependency_overrides[get_current_user] = actor_dependency
    application.include_router(router, prefix=prefix)
    application.state.pas_step3_mounted = True
