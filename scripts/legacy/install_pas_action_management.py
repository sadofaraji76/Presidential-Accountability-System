#!/usr/bin/env python3
"""Install PAS unified action deadlines/reminders. Run from repository root."""
from pathlib import Path
from datetime import datetime
import shutil

root = Path.cwd()
if not (root / 'app/main.py').exists():
    raise SystemExit('Run from ~/PAS-website-upgrade')
stamp = datetime.now().strftime('%Y%m%d-%H%M%S')

files = {
'app/models/action_management.py': '''"""Unified PAS action deadlines, reminder history and feedback."""
from __future__ import annotations
from datetime import datetime
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, Index
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, TimestampMixin

class ActionDeadline(TimestampMixin, Base):
    __tablename__ = "action_deadlines"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_type: Mapped[str] = mapped_column(String(48), index=True)
    source_id: Mapped[int] = mapped_column(Integer, index=True)
    source_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"), nullable=True, index=True)
    assigned_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(24), default="OPEN", index=True)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    last_escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reminder_policy: Mapped[str] = mapped_column(String(24), default="STANDARD")
    notes: Mapped[str] = mapped_column(Text, default="")

Index("ix_action_deadline_source", ActionDeadline.source_type, ActionDeadline.source_id)

class ReminderLog(TimestampMixin, Base):
    __tablename__ = "reminder_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    action_deadline_id: Mapped[int] = mapped_column(ForeignKey("action_deadlines.id"), index=True)
    dedupe_key: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    reminder_type: Mapped[str] = mapped_column(String(32))
    channel: Mapped[str] = mapped_column(String(24), default="IN_APP")
    recipient_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    delivery_status: Mapped[str] = mapped_column(String(32), default="QUEUED")
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

class ActionFeedback(TimestampMixin, Base):
    __tablename__ = "action_feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    action_deadline_id: Mapped[int] = mapped_column(ForeignKey("action_deadlines.id"), index=True)
    submitted_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    outcome: Mapped[str] = mapped_column(String(32))
    note: Mapped[str] = mapped_column(Text)
    evidence_reference: Mapped[str | None] = mapped_column(String(240), nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
''',
'app/schemas/action_management.py': '''from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class DeadlineCreate(BaseModel):
    source_type: str = Field(min_length=2, max_length=48)
    source_id: int = Field(gt=0)
    source_reference: str | None = Field(default=None, max_length=64)
    title: str = Field(min_length=4, max_length=240)
    description: str = Field(default="", max_length=5000)
    area_id: int | None = None
    assigned_to_id: int | None = None
    due_at: datetime
    reminder_policy: str = Field(default="STANDARD", pattern="^(STANDARD|URGENT)$")
    notes: str = Field(default="", max_length=5000)

class FeedbackCreate(BaseModel):
    outcome: str = Field(pattern="^(ACTION_TAKEN|IN_PROGRESS|BLOCKED|NO_ACTION)$")
    note: str = Field(min_length=3, max_length=5000)
    evidence_reference: str | None = Field(default=None, max_length=240)

class DeadlineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source_type: str
    source_id: int
    source_reference: str | None
    title: str
    description: str
    area_id: int | None
    assigned_to_id: int | None
    created_by_id: int
    due_at: datetime
    status: str
    escalation_level: int
    completed_at: datetime | None
    reminder_policy: str
    notes: str

class FeedbackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    action_deadline_id: int
    submitted_by_id: int
    outcome: str
    note: str
    evidence_reference: str | None
    submitted_at: datetime
''',
'app/services/action_management.py': '''"""Persistent and idempotent PAS reminder processing."""
from datetime import UTC, datetime, timedelta
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.hashchain import record_audit
from app.models.action_management import ActionDeadline, ReminderLog

def as_utc(value):
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

def create_deadline(db: Session, *, created_by_id: int, **data):
    source_type = data["source_type"].upper()
    duplicate = db.scalar(select(ActionDeadline.id).where(
        ActionDeadline.source_type == source_type,
        ActionDeadline.source_id == data["source_id"],
        ActionDeadline.status.in_(("OPEN", "OVERDUE", "AWAITING_FEEDBACK"))))
    if duplicate:
        raise ValueError("Tukio hili tayari lina deadline inayofanya kazi.")
    data = dict(data)
    data["source_type"] = source_type
    data["due_at"] = as_utc(data["due_at"])
    row = ActionDeadline(**data, created_by_id=created_by_id, status="OPEN")
    db.add(row); db.flush()
    record_audit(db, actor=f"user:{created_by_id}", action="ACTION_DEADLINE_CREATED",
                 entity="action_deadline", entity_id=row.id,
                 payload={"source_type": source_type, "source_id": row.source_id,
                          "due_at": row.due_at.isoformat()})
    db.commit(); db.refresh(row)
    return row

def process_due_reminders(db: Session, now=None):
    now = as_utc(now or datetime.now(UTC))
    rows = db.scalars(select(ActionDeadline).where(
        ActionDeadline.status.in_(("OPEN", "OVERDUE", "AWAITING_FEEDBACK"))
    ).order_by(ActionDeadline.due_at.asc()).limit(2000)).all()
    made = overdue = 0
    for row in rows:
        due = as_utc(row.due_at)
        if row.status == "OPEN" and due <= now:
            row.status = "OVERDUE"; overdue += 1
            record_audit(db, actor="system:deadline-worker", action="ACTION_DEADLINE_OVERDUE",
                         entity="action_deadline", entity_id=row.id,
                         payload={"due_at": due.isoformat()})
        stages = [("24H", due-timedelta(hours=24), f"Deadline ya '{row.title}' inakaribia ndani ya saa 24."),
                  ("1H", due-timedelta(hours=1), f"Deadline ya '{row.title}' inakaribia ndani ya saa moja."),
                  ("DUE", due, f"Muda wa '{row.title}' umefika. Tafadhali toa mrejesho.")]
        if row.status == "OVERDUE":
            stages.append(("OVERDUE_"+now.strftime("%Y%m%d"), due,
                           f"Tukio '{row.title}' limechelewa. Wasilisha mrejesho na sababu."))
        for stage, trigger, message in stages:
            if now < trigger: continue
            key = f"action:{row.id}:{stage}"
            if db.scalar(select(ReminderLog.id).where(ReminderLog.dedupe_key == key)): continue
            db.add(ReminderLog(action_deadline_id=row.id, dedupe_key=key,
                reminder_type=stage.split("_")[0], channel="IN_APP",
                recipient_user_id=row.assigned_to_id, message=message,
                delivery_status="QUEUED", sent_at=now))
            try:
                db.flush(); made += 1
            except IntegrityError:
                db.rollback()
    db.commit()
    return {"checked": len(rows), "reminders_created": made, "newly_overdue": overdue}

def sync_existing_deadlines(db: Session):
    """Import current source deadlines without modifying their source records."""
    from app.models.complaint import Complaint
    from app.models.project import Project, ProjectMilestone
    from app.models.contract import LocalContract
    from app.models.emergency_incident import EmergencyIncident
    from app.models.emergency import EmergencyReport
    from app.models.user import User
    from datetime import time
    items=[]; skipped=0
    for c in db.scalars(select(Complaint)).all():
        if c.deadline_at and str(c.status) not in ("CLOSED_VERIFIED", "CLOSED"):
            items.append(("COMPLAINT",c.id,c.reference,c.title,c.description,c.area_id,c.assigned_to_id,c.deadline_at))
        if c.verification_deadline_at:
            items.append(("COMPLAINT_VERIFICATION",c.id,c.reference,"Uthibitishaji wa lalamiko",c.title,c.area_id,None,c.verification_deadline_at))
    for p in db.scalars(select(Project)).all():
        if p.planned_completion:
            items.append(("PROJECT",p.id,p.code,p.name,"Mwisho wa utekelezaji wa mradi",p.area_id,p.responsible_officer_id,datetime.combine(p.planned_completion,time.min,tzinfo=UTC)))
    for m in db.scalars(select(ProjectMilestone)).all():
        p=db.get(Project,m.project_id)
        if p and m.due_date and not m.completed_at:
            items.append(("PROJECT_MILESTONE",m.id,str(m.id),m.name,"Hatua ya mradi",p.area_id,p.responsible_officer_id,datetime.combine(m.due_date,time.min,tzinfo=UTC)))
    for c in db.scalars(select(LocalContract)).all():
        if not c.is_completed:
            due=datetime.combine(c.awarded_at+timedelta(days=c.duration_days),time.min,tzinfo=UTC)
            items.append(("CONTRACT",c.id,str(c.id),c.title,c.scope,c.area_id,None,due))
    for e in db.scalars(select(EmergencyIncident)).all():
        if str(e.status) not in ("RESOLVED","CLOSED","CANCELLED"):
            items.append(("EMERGENCY_INCIDENT",e.id,e.reference,str(e.incident_type),"Deadline ya dharura",None,None,e.cancellation_deadline))
    for e in db.scalars(select(EmergencyReport)).all():
        if str(e.status) not in ("RESOLVED","CLOSED"):
            items.append(("EMERGENCY_REPORT",e.id,str(e.id),str(e.emergency_type),e.description,e.area_id,None,e.created_at+timedelta(hours=1)))
    fallback=db.scalar(select(User.id).where(User.is_active.is_(True)).order_by(User.id).limit(1))
    added=0
    for kind,sid,ref,title,desc,area,owner,due in items:
        exists=db.scalar(select(ActionDeadline.id).where(ActionDeadline.source_type==kind,ActionDeadline.source_id==sid,ActionDeadline.status.in_(("OPEN","OVERDUE","AWAITING_FEEDBACK"))))
        if exists: skipped+=1; continue
        creator=owner or fallback
        if creator is None: skipped+=1; continue
        db.add(ActionDeadline(source_type=kind,source_id=sid,source_reference=ref,title=str(title)[:240],description=str(desc or "")[:5000],area_id=area,assigned_to_id=owner,created_by_id=creator,due_at=as_utc(due),status="OPEN"))
        added+=1
    db.commit()
    return {"imported":added,"already_tracked_or_skipped":skipped}
''',
'app/api/v1/action_management.py': '''"""Unified PAS action deadline API."""
from datetime import UTC, datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, require_area_access
from app.core.hashchain import record_audit
from app.core.types import UserRole
from app.db.session import get_db
from app.models.action_management import ActionDeadline, ActionFeedback, ReminderLog
from app.models.user import User
from app.schemas.action_management import DeadlineCreate, DeadlineOut, FeedbackCreate, FeedbackOut
from app.services.areas import visible_area_ids
from app.services.action_management import as_utc, create_deadline, process_due_reminders, sync_existing_deadlines
router=APIRouter(prefix="/action-management",tags=["action-management"])
MANAGERS={UserRole.ADMIN,UserRole.NATIONAL_OFFICER,UserRole.REGION_OFFICER,UserRole.COUNCIL_OFFICER,UserRole.WEO}
READ_ALL={UserRole.ADMIN,UserRole.AUDITOR,UserRole.NATIONAL_OFFICER}
def can_read(db,user,row):
    if user.role in READ_ALL: return True
    if row.assigned_to_id==user.id or row.created_by_id==user.id: return True
    if row.area_id is None: return False
    scope=visible_area_ids(db,user)
    return scope is not None and row.area_id in scope
def can_manage(db,user,row):
    if user.role in {UserRole.ADMIN,UserRole.NATIONAL_OFFICER}: return True
    if user.role==UserRole.AUDITOR: return False
    if user.role not in MANAGERS: return row.assigned_to_id==user.id
    if row.area_id is None: return row.created_by_id==user.id
    try: require_area_access(db,user,row.area_id); return True
    except HTTPException: return False
@router.post("/deadlines",response_model=DeadlineOut,status_code=201)
def add_deadline(payload:DeadlineCreate,db:Session=Depends(get_db),current:User=Depends(get_current_user)):
    if current.role not in MANAGERS: raise HTTPException(403,"Ruhusa ya kusimamia deadlines inahitajika.")
    if payload.area_id is not None: require_area_access(db,current,payload.area_id)
    if payload.assigned_to_id is not None:
        owner=db.get(User,payload.assigned_to_id)
        if owner is None or not owner.is_active: raise HTTPException(404,"Afisa hapatikani.")
        if payload.area_id is not None and owner.area_id is not None:
            scope=visible_area_ids(db,current)
            if scope is not None and owner.area_id not in scope: raise HTTPException(403,"Afisa yuko nje ya mamlaka yako.")
    try: return create_deadline(db,created_by_id=current.id,**payload.model_dump())
    except ValueError as exc: raise HTTPException(409,str(exc)) from exc
@router.get("/deadlines",response_model=list[DeadlineOut])
def list_deadlines(status:str|None=None,area_id:int|None=None,limit:int=Query(100,ge=1,le=500),db:Session=Depends(get_db),current:User=Depends(get_current_user)):
    q=select(ActionDeadline)
    if current.role not in READ_ALL:
        scope=visible_area_ids(db,current)
        if scope is None: pass
        elif not scope: q=q.where((ActionDeadline.assigned_to_id==current.id)|(ActionDeadline.created_by_id==current.id))
        else: q=q.where((ActionDeadline.area_id.in_(scope))|(ActionDeadline.assigned_to_id==current.id)|(ActionDeadline.created_by_id==current.id))
    if status: q=q.where(ActionDeadline.status==status.upper())
    if area_id is not None:
        if current.role not in READ_ALL: require_area_access(db,current,area_id)
        q=q.where(ActionDeadline.area_id==area_id)
    return [r for r in db.scalars(q.order_by(ActionDeadline.due_at.asc()).limit(limit)).all() if can_read(db,current,r)]
@router.get("/deadlines/{deadline_id}",response_model=DeadlineOut)
def get_deadline(deadline_id:int,db:Session=Depends(get_db),current:User=Depends(get_current_user)):
    row=db.get(ActionDeadline,deadline_id)
    if row is None: raise HTTPException(404,"Tukio halipo.")
    if not can_read(db,current,row): raise HTTPException(403,"Huna ruhusa ya kuona tukio hili.")
    return row
@router.get("/deadlines/{deadline_id}/reminders")
def get_reminders(deadline_id:int,db:Session=Depends(get_db),current:User=Depends(get_current_user)):
    row=db.get(ActionDeadline,deadline_id)
    if row is None: raise HTTPException(404,"Tukio halipo.")
    if not can_read(db,current,row): raise HTTPException(403,"Huna ruhusa.")
    return db.scalars(select(ReminderLog).where(ReminderLog.action_deadline_id==deadline_id).order_by(ReminderLog.sent_at.desc())).all()
@router.post("/deadlines/{deadline_id}/feedback",response_model=FeedbackOut,status_code=201)
def feedback(deadline_id:int,payload:FeedbackCreate,db:Session=Depends(get_db),current:User=Depends(get_current_user)):
    row=db.get(ActionDeadline,deadline_id)
    if row is None: raise HTTPException(404,"Tukio halipo.")
    if not can_manage(db,current,row): raise HTTPException(403,"Huna ruhusa ya kuwasilisha mrejesho.")
    item=ActionFeedback(action_deadline_id=row.id,submitted_by_id=current.id,outcome=payload.outcome,note=payload.note,evidence_reference=payload.evidence_reference,submitted_at=datetime.now(UTC))
    db.add(item)
    if payload.outcome=="ACTION_TAKEN": row.status="AWAITING_FEEDBACK"
    elif payload.outcome=="IN_PROGRESS": row.status="OPEN"
    elif payload.outcome=="BLOCKED": row.status="OVERDUE" if as_utc(row.due_at)<=datetime.now(UTC) else "OPEN"
    record_audit(db,actor=f"{current.role}:{current.full_name}",action="ACTION_FEEDBACK_SUBMITTED",entity="action_deadline",entity_id=row.id,payload={"outcome":payload.outcome,"evidence_reference":payload.evidence_reference})
    db.commit(); db.refresh(item); return item
@router.post("/deadlines/{deadline_id}/complete",response_model=DeadlineOut)
def complete(deadline_id:int,db:Session=Depends(get_db),current:User=Depends(get_current_user)):
    row=db.get(ActionDeadline,deadline_id)
    if row is None: raise HTTPException(404,"Tukio halipo.")
    if not can_manage(db,current,row): raise HTTPException(403,"Huna ruhusa.")
    proof=db.scalar(select(ActionFeedback.id).where(ActionFeedback.action_deadline_id==row.id,ActionFeedback.outcome=="ACTION_TAKEN"))
    if not proof: raise HTTPException(409,"Wasilisha mrejesho wa ACTION_TAKEN kabla ya kufunga.")
    row.status="COMPLETED"; row.completed_at=datetime.now(UTC); row.completed_by_id=current.id
    record_audit(db,actor=f"{current.role}:{current.full_name}",action="ACTION_DEADLINE_COMPLETED",entity="action_deadline",entity_id=row.id)
    db.commit(); db.refresh(row); return row
@router.post("/worker/run")
def worker_run(db:Session=Depends(get_db),current:User=Depends(get_current_user)):
    if current.role not in {UserRole.ADMIN,UserRole.NATIONAL_OFFICER}: raise HTTPException(403,"Ruhusa ya msimamizi wa kitaifa inahitajika.")
    imported=sync_existing_deadlines(db); processed=process_due_reminders(db)
    return {"sync":imported,"reminders":processed}
''',
'scripts/migrate_action_management.py': r'''"""Create only the new PAS Action Management tables; safe for existing data."""
import app.models  # register all ORM models
from app.db.base import Base
from app.db.session import engine
from app.models.action_management import ActionDeadline, ReminderLog, ActionFeedback  # noqa: F401
Base.metadata.create_all(bind=engine, tables=[ActionDeadline.__table__, ReminderLog.__table__, ActionFeedback.__table__])
print("PAS Action Management tables are ready.")
''',
'tests/test_action_management.py': r'''from datetime import UTC, datetime, timedelta
import pytest
from sqlalchemy import select
from app.models.action_management import ActionDeadline, ReminderLog
from app.services.action_management import create_deadline, process_due_reminders

def test_worker_creates_overdue_reminder_once(db, core):
    owner=core["users"]["council"]
    row=create_deadline(db,created_by_id=owner.id,source_type="TEST",source_id=991,
        source_reference="TEST-991",title="Jaribio la deadline",description="",
        area_id=core["council_id"],assigned_to_id=owner.id,
        due_at=datetime.now(UTC)-timedelta(minutes=2),reminder_policy="STANDARD",notes="")
    first=process_due_reminders(db)
    second=process_due_reminders(db)
    db.refresh(row)
    assert row.status=="OVERDUE"
    assert first["reminders_created"]>=1
    assert second["reminders_created"]==0
    assert len(db.scalars(select(ReminderLog).where(ReminderLog.action_deadline_id==row.id)).all())>=1

def test_duplicate_active_deadline_is_rejected(db, core):
    owner=core["users"]["council"]
    data=dict(created_by_id=owner.id,source_type="TEST",source_id=992,source_reference=None,
        title="Tukio la majaribio",description="",area_id=core["council_id"],
        assigned_to_id=owner.id,due_at=datetime.now(UTC)+timedelta(days=1),
        reminder_policy="STANDARD",notes="")
    create_deadline(db,**data)
    with pytest.raises(ValueError): create_deadline(db,**data)
''',
'app/services/action_deadlines_worker.py': '''"""Persistent worker: python -m app.services.action_deadlines_worker"""
import logging, os, time
from sqlalchemy.orm import Session
from app.db.session import engine
from app.services.action_management import process_due_reminders, sync_existing_deadlines
logging.basicConfig(level=os.getenv("PAS_REMINDER_LOG_LEVEL","INFO"))
log=logging.getLogger("pas.reminders")
def main():
    interval=max(15,int(os.getenv("PAS_REMINDER_INTERVAL_SECONDS","60")))
    log.info("PAS reminder worker started; interval=%s",interval)
    while True:
        db=Session(bind=engine)
        try:
            imported=sync_existing_deadlines(db); result=process_due_reminders(db)
            log.info("sync=%s reminders=%s",imported,result)
        except Exception:
            db.rollback(); log.exception("Reminder cycle failed")
        finally: db.close()
        time.sleep(interval)
if __name__=="__main__": main()
''',
}

for rel, content in files.items():
    p=root/rel; p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists(): shutil.copy2(p,p.with_name(p.name+f'.backup-{stamp}'))
    p.write_text(content+'\n',encoding='utf-8')
    print('WROTE',rel)

def append_once(rel, marker, addition):
    p=root/rel; text=p.read_text(encoding='utf-8')
    if marker in text:
        print('ALREADY REGISTERED',rel); return
    shutil.copy2(p,p.with_name(p.name+f'.backup-{stamp}'))
    p.write_text(text.rstrip()+'\n'+addition+'\n',encoding='utf-8')
    print('PATCHED',rel)

append_once('app/models/__init__.py','from app.models.action_management import',
            'from app.models.action_management import ActionDeadline, ReminderLog, ActionFeedback')
append_once('app/api/v1/__init__.py','action_management.router',
            'from app.api.v1 import action_management\napi_router.include_router(action_management.router)')
print('INSTALLATION FILES WRITTEN. No database migration, external delivery, commit or deployment performed.')
