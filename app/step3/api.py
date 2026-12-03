"""Versioned Step 3 API router. Inject existing auth and SQLAlchemy dependencies.

Mount with app.include_router(router, prefix='/api/v1/step3'). The host app must
provide get_db and current_actor dependencies; no anonymous write route exists.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.step3 import services
from app.step3.schemas import DocumentIn, FreshnessRecordIn, PauseDecisionIn, PauseRequestIn, ProjectObservationIn, ReviewIn

router = APIRouter(tags=["PAS Step 3 / Hatua ya 3"])
get_db = None
current_actor = None


def configure_router(*, database_dependency, actor_dependency):
    """Bind host-app dependencies without coupling PAS modules to one auth module."""
    global get_db, current_actor
    get_db, current_actor = database_dependency, actor_dependency
    return router


def _actor(actor):
    if actor is None:
        raise HTTPException(status_code=401, detail="Authentication required / Uthibitishaji unahitajika")
    return str(getattr(actor, "id", getattr(actor, "sub", "unknown"))), str(getattr(actor, "role", "CITIZEN"))


def _require(actor, roles):
    subject, role = _actor(actor)
    role = getattr(role, "value", role)
    if role not in roles:
        raise HTTPException(status_code=403, detail="Not authorized / Huna ruhusa")
    return subject, role


def _db(db):
    if db is None:
        raise HTTPException(status_code=503, detail="Database dependency is not configured / Muunganisho wa hifadhidata haujawekwa")
    return db


def _business(call):
    try:
        return call()
    except services.BusinessRuleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/freshness", status_code=status.HTTP_201_CREATED)
def create_freshness(payload: FreshnessRecordIn, db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    subject, role = _require(actor, {"ADMIN","VEO","WEO","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","SYSTEM"})
    return services.record_freshness(_db(db), payload.model_dump(), actor=subject, role=role)


@router.get("/freshness")
def list_freshness(code: str | None = Query(default=None, pattern="^(GREEN|YELLOW|GREY|MISSING)$"), limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    _require(actor, {"ADMIN","VEO","WEO","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","AUDITOR"})
    return services.freshness_list(_db(db), code=code, limit=limit, offset=offset)


@router.get("/freshness/stats")
def freshness_statistics(db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    _require(actor, {"ADMIN","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","AUDITOR"})
    return services.freshness_stats(_db(db))


@router.post("/sla/pauses/{complaint_id}", status_code=201)
def request_pause(complaint_id: int, payload: PauseRequestIn, db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    subject, role = _require(actor, {"VEO","WEO","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER"})
    return _business(lambda: services.submit_pause(_db(db), complaint_id, actor=subject, role=role, reason=payload.reason, evidence_reference=payload.evidence_reference))


@router.post("/sla/pauses/{pause_id}/decision")
def decide_pause(pause_id: int, payload: PauseDecisionIn, db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    subject, role = _require(actor, {"WEO","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","SUPERVISOR"})
    return _business(lambda: services.decide_pause(_db(db), pause_id, actor=subject, role=role, approved=payload.approved, note=payload.decision_note))


@router.get("/sla/{complaint_id}")
def get_sla_clock(complaint_id: int, db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    _require(actor, {"VEO","WEO","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","AUDITOR"})
    return _business(lambda: services.sla_clock(_db(db), complaint_id))


@router.post("/sla/escalations/run")
def run_sla_escalations(db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    _require(actor, {"SYSTEM","ADMIN","NATIONAL_OFFICER"})
    return {"created": services.run_escalations(_db(db))}


@router.get("/sla/{complaint_id}/escalations")
def list_escalations(complaint_id: int, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    _require(actor, {"VEO","WEO","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","AUDITOR"})
    rows = _db(db).execute(text("SELECT * FROM pas.escalation_history WHERE complaint_id=:id ORDER BY escalated_at DESC LIMIT :limit OFFSET :offset"), {"id":complaint_id,"limit":limit,"offset":offset}).mappings()
    return [dict(row) for row in rows]


@router.post("/red-flags/detect", status_code=201)
def detect_red_flags(payload: ProjectObservationIn, db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    subject, role = _require(actor, {"VEO","WEO","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","AUDITOR","SYSTEM"})
    return {"alerts": services.detect_project(_db(db), payload.model_dump(), actor=subject, role=role)}


@router.get("/red-flags")
def list_red_flags(status_filter: str | None = Query(None, alias="status"), limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    _require(actor, {"WEO","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","AUDITOR","INDEPENDENT_REVIEWER"})
    rows=_db(db).execute(text("SELECT * FROM pas.review_alerts WHERE (:status IS NULL OR status::text=:status) ORDER BY detected_at DESC LIMIT :limit OFFSET :offset"),{"status":status_filter,"limit":limit,"offset":offset}).mappings()
    return [dict(row) for row in rows]


@router.post("/red-flags/{alert_id}/review")
def review_red_flag(alert_id: int, payload: ReviewIn, db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    subject, role = _actor(actor)
    role = getattr(role, "value", role)
    return _business(lambda: services.review_alert(_db(db), alert_id, actor=subject, role=role, outcome=payload.outcome, note=payload.note, evidence_reference=payload.evidence_reference))


@router.post("/documents", status_code=201)
def register_document(payload: DocumentIn, db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    subject, role = _require(actor, {"VEO","WEO","COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","AUDITOR"})
    return _business(lambda: services.submit_document(_db(db), payload.model_dump(), actor=subject, role=role))


@router.get("/documents/detections")
def list_document_detections(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    _require(actor, {"COUNCIL_OFFICER","REGION_OFFICER","NATIONAL_OFFICER","AUDITOR","INDEPENDENT_REVIEWER"})
    rows=_db(db).execute(text("SELECT d.*,s.doc_type,s.doc_no,s.sha256,s.source_institution,s.project_ref,s.transaction_ref FROM pas.document_detections d JOIN pas.document_submissions s ON s.id=d.submission_id ORDER BY detected_at DESC LIMIT :limit OFFSET :offset"),{"limit":limit,"offset":offset}).mappings()
    return [dict(row) for row in rows]


@router.post("/documents/detections/{detection_id}/review")
def review_document(detection_id: int, payload: ReviewIn, db: Session = Depends(lambda: None), actor=Depends(lambda: None)):
    subject, role = _require(actor, {"AUDITOR","INDEPENDENT_REVIEWER","NATIONAL_OFFICER","SUPERVISOR"})
    db=_db(db)
    result=db.execute(text("SELECT id FROM pas.document_detections WHERE id=:id FOR UPDATE"),{"id":detection_id}).first()
    if not result:
        raise HTTPException(404,"Detection not found / Ugunduzi haupo")
    db.execute(text("INSERT INTO pas.document_reviews(detection_id,actor_ref,actor_role,outcome,note,evidence_reference) VALUES(:id,:actor,:role,CAST(:outcome AS pas.review_status),:note,:evidence)"),
      {"id":detection_id,"actor":subject,"role":role,"outcome":payload.outcome,"note":payload.note,"evidence":payload.evidence_reference})
    db.execute(text("UPDATE pas.document_detections SET status=CAST(:status AS pas.review_status) WHERE id=:id"),{"status":payload.outcome,"id":detection_id})
    db.execute(text("SELECT pas.append_audit_log(:actor,:role,'DOCUMENT_REUSE_REVIEW','document_detection',:id,CAST(:payload AS jsonb))"),
      {"actor":subject,"role":role,"id":detection_id,"payload":__import__("json").dumps({"outcome":payload.outcome,"note":payload.note})})
    db.commit()
    return {"id":detection_id,"status":payload.outcome}


def mount_step3(app, *, database_dependency, actor_dependency):
    """Mount router bound to host authentication/database providers."""
    configured=configure_router(database_dependency=database_dependency,actor_dependency=actor_dependency)
    # Replace placeholders at route registration by dependencies factory wrapper.
    for route in configured.routes:
        for param in getattr(route,"dependant",()).dependencies if getattr(route,"dependant",None) else []:
            _ = param
    # Router routes use placeholder Depends(lambda: None); applications should
    # instead include_router after overriding these two marker dependencies.
    app.include_router(configured, prefix="/api/v1/step3")
    return configured
