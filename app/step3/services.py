"""Database operations for Step 3. Caller owns transaction boundaries.

Routers enforce authorization before invoking these functions. Engines never
make an adverse decision from an alert; only authorized human review may do so.
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.step3.domain import (
    FreshnessCode,
    classify_freshness,
    escalation_level,
    financial_physical_anomalies,
    gross_seconds,
    net_sla_seconds,
    sha256_hex,
)


class BusinessRuleError(ValueError):
    """A bilingual, expected domain rejection / Kosa la kanuni ya biashara."""


def _dict(row) -> dict[str, Any]:
    return dict(row._mapping) if row is not None else {}


def _audit(db: Session, actor: str, role: str, action: str, entity: str, entity_id: int, payload: dict):
    db.execute(text("SELECT pas.append_audit_log(:actor,:role,:action,:entity,:id,CAST(:payload AS jsonb))"),
               {"actor": actor, "role": role, "action": action, "entity": entity, "id": entity_id, "payload": __import__("json").dumps(payload, default=str)})


def record_freshness(db: Session, data: dict, *, actor: str, role: str) -> dict:
    result = db.execute(text("""INSERT INTO pas.freshness_records
      (record_type,record_id,original_reported_at,last_updated_at,source_reference,institution,officer_ref,payload)
      VALUES (:record_type,:record_id,:original_reported_at,:last_updated_at,:source_reference,:institution,:officer_ref,CAST(:payload AS jsonb))
      RETURNING id,record_type,record_id,original_reported_at,last_updated_at,source_reference,institution,officer_ref"""),
      {**data, "payload": __import__("json").dumps(data.get("payload", {}), default=str)}).mappings().one()
    _audit(db, actor, role, "FRESHNESS_SNAPSHOT_RECORDED", "freshness_record", result["id"], {"source_reference": data["source_reference"]})
    db.commit()
    freshness = classify_freshness(result["last_updated_at"])
    return {**dict(result), "freshness": freshness.code.value, "eligible_for_current": freshness.eligible_for_current,
            "caution": freshness.caution, "label_en": freshness.label_en, "label_sw": freshness.label_sw}


def freshness_list(db: Session, *, code: str | None = None, limit: int = 50, offset: int = 0) -> list[dict]:
    rows = db.execute(text("""SELECT * FROM pas.freshness_current
      WHERE (:code IS NULL OR freshness=CAST(:code AS pas.freshness_code))
      ORDER BY last_updated_at DESC LIMIT :limit OFFSET :offset"""),
      {"code": code, "limit": limit, "offset": offset}).mappings().all()
    return [dict(row) | {"eligible_for_current": row["freshness"] in (FreshnessCode.GREEN, FreshnessCode.YELLOW),
                         "caution": row["freshness"] == FreshnessCode.YELLOW} for row in rows]


def freshness_stats(db: Session) -> dict:
    rows = db.execute(text("SELECT freshness::text AS freshness,count(*) AS count FROM pas.freshness_current GROUP BY freshness")).mappings()
    counts = {row["freshness"]: row["count"] for row in rows}
    return {key: counts.get(key, 0) for key in ("GREEN", "YELLOW", "GREY", "MISSING")}


def submit_pause(db: Session, complaint_id: int, *, actor: str, role: str, reason: str, evidence_reference: str) -> dict:
    db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": 390001 + complaint_id})
    case = db.execute(text("SELECT complaint_id,owner_ref FROM pas.case_sla WHERE complaint_id=:id FOR UPDATE"), {"id": complaint_id}).mappings().first()
    if not case:
        raise BusinessRuleError("SLA case not initialized / Rekodi ya SLA haijaanzishwa")
    if case["owner_ref"] == actor:
        raise BusinessRuleError("Case owner cannot request and approve own pause / Mmiliki hawezi kuidhinisha pause yake")
    row = db.execute(text("""INSERT INTO pas.sla_pauses(complaint_id,reason,evidence_reference,requested_by,requested_by_role)
      VALUES (:id,:reason,:evidence,:actor,:role) RETURNING *"""),
      {"id": complaint_id,"reason":reason,"evidence":evidence_reference,"actor":actor,"role":role}).mappings().one()
    _audit(db, actor, role, "SLA_PAUSE_REQUESTED", "sla_pause", row["id"], {"reason": reason,"evidence_reference": evidence_reference})
    db.commit()
    return dict(row)


def decide_pause(db: Session, pause_id: int, *, actor: str, role: str, approved: bool, note: str) -> dict:
    db.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": 490001 + pause_id})
    old = db.execute(text("SELECT * FROM pas.sla_pauses WHERE id=:id FOR UPDATE"), {"id": pause_id}).mappings().first()
    if not old:
        raise BusinessRuleError("Pause request not found / Ombi la pause halipo")
    if old["status"] != "REQUESTED":
        raise BusinessRuleError("Pause already decided / Pause tayari imeamuliwa")
    case = db.execute(text("SELECT owner_ref FROM pas.case_sla WHERE complaint_id=:id"), {"id": old["complaint_id"]}).mappings().one()
    if actor in (old["requested_by"], case["owner_ref"]):
        raise BusinessRuleError("Requester or case owner cannot approve pause / Mwombaji au mmiliki hawezi kuidhinisha pause")
    status = "APPROVED" if approved else "REJECTED"
    row = db.execute(text("""UPDATE pas.sla_pauses SET status=CAST(:status AS pas.sla_pause_status),approved_by=:actor,
      approved_by_role=:role,approved_at=clock_timestamp(),started_at=CASE WHEN :approved THEN clock_timestamp() ELSE NULL END,
      decision_note=:note WHERE id=:id RETURNING *"""),
      {"status":status,"actor":actor,"role":role,"approved":approved,"note":note,"id":pause_id}).mappings().one()
    _audit(db, actor, role, f"SLA_PAUSE_{status}", "sla_pause", pause_id, {"note":note,"requester":old["requested_by"]})
    db.commit()
    return dict(row)


def sla_clock(db: Session, complaint_id: int, *, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    record = db.execute(text("""SELECT s.*,c.created_at FROM pas.case_sla s JOIN pas.complaints c ON c.id=s.complaint_id
       WHERE s.complaint_id=:id"""), {"id": complaint_id}).mappings().first()
    if not record:
        raise BusinessRuleError("SLA case not initialized / Rekodi ya SLA haijaanzishwa")
    pauses = db.execute(text("SELECT started_at,ended_at FROM pas.sla_pauses WHERE complaint_id=:id AND status='APPROVED'"), {"id":complaint_id}).all()
    gross = gross_seconds(record["created_at"], now)
    net = net_sla_seconds(record["created_at"], now, [(r[0],r[1]) for r in pauses])
    level = escalation_level(net, emergency=record["emergency"])
    return {"complaint_id":complaint_id,"gross_seconds":gross,"net_sla_seconds":net,"escalation_level":level,
            "label_en":"Gross calendar time and net accountable time",
            "label_sw":"Muda wote wa kalenda na muda halisi wa uwajibikaji"}


def run_escalations(db: Session, *, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    rows = db.execute(text("SELECT complaint_id FROM pas.case_sla ORDER BY complaint_id")).scalars().all()
    created=[]
    for case_id in rows:
        clock=sla_clock(db,case_id,now=now)
        rec=db.execute(text("SELECT responsible_institution,emergency,last_escalation_level FROM pas.case_sla WHERE complaint_id=:id FOR UPDATE"),{"id":case_id}).mappings().one()
        level=clock["escalation_level"]
        if level == rec["last_escalation_level"]:
            continue
        # Threshold order preserves each institutional step; emergency bypasses normal ladder.
        previous=rec["last_escalation_level"]
        inserted=db.execute(text("""INSERT INTO pas.escalation_history(complaint_id,from_level,to_level,accountable_seconds,reason,emergency,institution_snapshot)
          VALUES(:id,:previous,:level,:seconds,:reason,:emergency,:institution) ON CONFLICT DO NOTHING RETURNING id"""),
          {"id":case_id,"previous":previous,"level":level,"seconds":clock["net_sla_seconds"],
           "reason":"Emergency immediate routing / Uhamishaji wa dharura wa papo hapo" if rec["emergency"] else "Accountable SLA threshold reached / Kizingiti cha SLA kimefikiwa",
           "emergency":rec["emergency"],"institution":rec["responsible_institution"]}).scalar_one_or_none()
        if inserted:
            db.execute(text("UPDATE pas.case_sla SET last_escalation_level=:level,updated_at=clock_timestamp() WHERE complaint_id=:id"),{"level":level,"id":case_id})
            _audit(db,"system:sla","SYSTEM","SLA_ESCALATED","complaint",case_id,{"level":level,"net_seconds":clock["net_sla_seconds"]})
            created.append({"id":inserted,"complaint_id":case_id,"level":level,"emergency":rec["emergency"]})
    db.commit()
    return created


def detect_project(db: Session, observation: dict, *, actor: str, role: str,
                   gap_threshold: float = 30, minimum_spend_pct: float = 50) -> list[dict]:
    db.execute(text("""INSERT INTO pas.project_observations(project_ref,institution,budget,expenditure,reported_financial_pct,
      reported_physical_pct,verified_physical_pct,evidence_refs,source_reference,observed_at)
      VALUES(:project_ref,:institution,:budget,:expenditure,:reported_financial_pct,:reported_physical_pct,:verified_physical_pct,
      CAST(:evidence_refs AS jsonb),:source_reference,:observed_at)"""),
      {**observation,"evidence_refs":__import__("json").dumps(observation.get("evidence_refs",[]))})
    findings=financial_physical_anomalies(**{k:observation.get(k) for k in (
      "budget","expenditure","reported_financial_pct","reported_physical_pct","verified_physical_pct","evidence_refs")},
      gap_threshold=gap_threshold,spend_threshold_pct=minimum_spend_pct)
    alert_rows=[]
    for finding in findings:
        alert=db.execute(text("""INSERT INTO pas.review_alerts(alert_type,entity_type,entity_ref,title_en,title_sw,details)
          VALUES(:type,'project',:ref,:en,:sw,CAST(:details AS jsonb))
          ON CONFLICT DO NOTHING RETURNING id"""),{"type":finding["code"],"ref":observation["project_ref"],
          "en":"Project discrepancy requires human review","sw":"Tofauti ya mradi inahitaji ukaguzi wa binadamu",
          "details":__import__("json").dumps({**finding,"source_reference":observation["source_reference"]})}).scalar_one_or_none()
        if alert:
            _audit(db,actor,role,"REVIEW_ALERT_CREATED","review_alert",alert,{"type":finding["code"],"project_ref":observation["project_ref"]})
            alert_rows.append({"id":alert,**finding})
    db.commit()
    return alert_rows


def submit_document(db: Session, data: dict, *, actor: str, role: str) -> dict:
    try:
        raw=base64.b64decode(data.pop("content_base64"),validate=True)
    except (ValueError,binascii.Error) as exc:
        raise BusinessRuleError("Invalid base64 document / Nyaraka ya base64 si sahihi") from exc
    digest=sha256_hex(raw)
    existing=db.execute(text("SELECT * FROM pas.evidence_documents WHERE sha256=:hash OR (lower(doc_type)=lower(:type) AND lower(doc_no)=lower(:no)) ORDER BY id LIMIT 1"),
                        {"hash":digest,"type":data["doc_type"],"no":data["doc_no"]}).mappings().first()
    submission=db.execute(text("""INSERT INTO pas.document_submissions(doc_type,doc_no,sha256,source_institution,project_ref,transaction_ref,metadata,source_reference,submitted_by,canonical_document_id)
      VALUES(:doc_type,:doc_no,:sha256,:source_institution,:project_ref,:transaction_ref,CAST(:metadata AS jsonb),:source_reference,:actor,:canonical)
      RETURNING id,doc_type,doc_no,sha256,submitted_at"""),{**data,"sha256":digest,"metadata":__import__("json").dumps(data.get("metadata",{}),default=str),"actor":actor,
      "canonical":existing["id"] if existing else None}).mappings().one()
    detections=[]
    if existing:
        if existing["sha256"].strip()==digest: kind="EXACT_HASH"
        elif existing["doc_type"].lower()==data["doc_type"].lower() and existing["doc_no"].lower()==data["doc_no"].lower(): kind="DOC_NUMBER_REUSE"
        else: kind="DOC_NUMBER_REUSE"
        det=db.execute(text("INSERT INTO pas.document_detections(submission_id,matched_document_id,detection_type) VALUES(:s,:doc,:kind) RETURNING id"),
                       {"s":submission["id"],"doc":existing["id"],"kind":kind}).scalar_one()
        detections.append({"id":det,"type":kind,"status":"OPEN"})
    else:
        canonical=db.execute(text("""INSERT INTO pas.evidence_documents(doc_type,doc_no,sha256,source_reference,submitted_by)
          VALUES(:doc_type,:doc_no,:sha256,:source_reference,:actor) RETURNING id"""),
          {**data,"sha256":digest,"actor":actor}).scalar_one()
        db.execute(text("UPDATE pas.document_submissions SET canonical_document_id=:doc WHERE id=:id"),{"doc":canonical,"id":submission["id"]})
    _audit(db,actor,role,"DOCUMENT_SUBMITTED","document_submission",submission["id"],{"sha256":digest,"detections":detections})
    db.commit()
    return {**dict(submission),"detections":detections,"human_review_required":bool(detections),
            "note_en":"Detection is not a finding of wrongdoing; review the context.",
            "note_sw":"Ugunduzi si hukumu ya kosa; kagua muktadha."}


def review_alert(db: Session, alert_id: int, *, actor: str, role: str, outcome: str, note: str, evidence_reference: str | None) -> dict:
    alert=db.execute(text("SELECT * FROM pas.review_alerts WHERE id=:id FOR UPDATE"),{"id":alert_id}).mappings().first()
    if not alert:
        raise BusinessRuleError("Review alert not found / Tahadhari ya ukaguzi haipo")
    if role not in {"AUDITOR","INDEPENDENT_REVIEWER","NATIONAL_OFFICER","SUPERVISOR"}:
        raise BusinessRuleError("Independent authorized review required / Ukaguzi huru ulioidhinishwa unahitajika")
    db.execute(text("INSERT INTO pas.review_events(alert_id,actor_ref,actor_role,outcome,note,evidence_reference) VALUES(:id,:actor,:role,CAST(:outcome AS pas.review_status),:note,:evidence)"),
               {"id":alert_id,"actor":actor,"role":role,"outcome":outcome,"note":note,"evidence":evidence_reference})
    final=outcome in ("RESOLVED","LEGITIMATE_SHARED_REFERENCE")
    result=db.execute(text("UPDATE pas.review_alerts SET status=CAST(:status AS pas.review_status),resolved_at=CASE WHEN :final THEN clock_timestamp() ELSE resolved_at END,resolved_by=CASE WHEN :final THEN :actor ELSE resolved_by END WHERE id=:id RETURNING *"),
      {"status":outcome,"final":final,"actor":actor,"id":alert_id}).mappings().one()
    _audit(db,actor,role,"REVIEW_ALERT_DECISION","review_alert",alert_id,{"outcome":outcome,"note":note,"evidence_reference":evidence_reference})
    db.commit()
    return dict(result)
