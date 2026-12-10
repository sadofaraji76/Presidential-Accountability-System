"""Project transparency endpoints (Section 7)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_optional_user
from app.core.freshness import freshness
from app.core.types import ProjectStatus, UserRole
from app.db.session import get_db
from app.models.evidence import Evidence
from app.models.project import (
    Project,
    ProjectFeedback,
    ProjectMilestone,
    ProofOfLifeCheck,
)
from app.models.user import User
from app.schemas.project import (
    FeedbackIn,
    FeedbackOut,
    MilestoneCreate,
    MilestoneOut,
    ProjectCreate,
    ProjectDetailOut,
    ProjectOut,
    ProjectUpdate,
    ProofOfLifeIn,
)
from app.services import projects as psvc
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/projects", tags=["projects"])

MANAGEMENT = (
    UserRole.COUNCIL_OFFICER,
    UserRole.REGION_OFFICER,
    UserRole.NATIONAL_OFFICER,
    UserRole.ADMIN,
)


def _get_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Mradi haupo.")
    return project


def _detail(db: Session, project: Project) -> ProjectDetailOut:
    milestones = db.scalars(
        select(ProjectMilestone).where(ProjectMilestone.project_id == project.id)
    ).all()
    feedbacks = db.scalars(
        select(ProjectFeedback).where(ProjectFeedback.project_id == project.id)
    ).all()
    pol = db.scalars(
        select(ProofOfLifeCheck).where(ProofOfLifeCheck.project_id == project.id)
    ).all()
    ratings = [f.rating for f in feedbacks]
    pol_ok = [c.still_working for c in pol]
    base = ProjectOut.model_validate(project)
    return ProjectDetailOut(
        **base.model_dump(),
        spend_pct=psvc.spend_pct(project),
        money_work_gap=psvc.money_work_gap(project),
        milestone_count=len(milestones),
        milestones_done=len([m for m in milestones if m.completed_at is not None]),
        avg_rating=round(sum(ratings) / len(ratings), 2) if ratings else None,
        proof_of_life_ok_pct=(
            round(100 * sum(pol_ok) / len(pol_ok), 1) if pol_ok else None
        ),
    )


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> Project:
    """Every tracked project carries the mandatory minimum field set (7.1)."""
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ngazi ya halmashati (council) au juu zaidi inahitajika.")
    project = Project(
        **payload.model_dump(),
        responsible_officer_id=current.id,
    )
    db.add(project)
    db.flush()
    db.commit()
    db.refresh(project)
    return project


@router.get("", response_model=list[ProjectOut])
def list_projects(
    area_id: int | None = None,
    status: ProjectStatus | None = None,
    limit: int = Query(default=50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[Project]:
    q = select(Project)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(Project.area_id.in_(scope))
    if area_id is not None:
        q = q.where(Project.area_id == area_id)
    if status is not None:
        q = q.where(Project.status == status)
    return list(db.scalars(q.order_by(Project.id.desc()).offset(offset).limit(limit)))


@router.get("/{project_id}", response_model=ProjectDetailOut)
def get_project(
    project_id: int, db: Session = Depends(get_db), current: User = Depends(get_current_user)
) -> ProjectDetailOut:
    return _detail(db, _get_project(db, project_id))


@router.patch("/{project_id}", response_model=ProjectDetailOut)
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> ProjectDetailOut:
    """Money/progress update. Physical progress requires geo-tagged photo/video
    evidence; a large money-vs-work gap raises a red-flag review (7.2)."""
    if current.role not in MANAGEMENT and current.role != UserRole.AUDITOR:
        raise HTTPException(403, "Ruhusa hazitoshi.")
    project = _get_project(db, project_id)

    if payload.physical_progress is not None:
        if payload.evidence_id is None:
            raise HTTPException(
                422,
                "Maendeleo ya kimwili yanahitaji uthibitisho (picha/video na GPS).",
            )
        evidence = db.get(Evidence, payload.evidence_id)
        if evidence is None or evidence.project_id != project.id:
            raise HTTPException(422, "Uthibitisho haupo au hauhusiani na mradi huu.")
        try:
            psvc.require_progress_evidence(project, evidence)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        project.physical_progress = payload.physical_progress
        project.last_verification_at = datetime.now(UTC)

    if payload.expenditure is not None:
        project.expenditure = payload.expenditure
    if payload.status is not None:
        project.status = payload.status
    if payload.contractor is not None:
        project.contractor = payload.contractor
    if payload.planned_completion is not None:
        project.planned_completion = payload.planned_completion

    db.flush()
    psvc.check_money_work(db, project)  # red-flag review when gap ≥ threshold
    db.refresh(project)
    return _detail(db, project)


@router.post("/{project_id}/milestones", response_model=MilestoneOut, status_code=201)
def add_milestone(
    project_id: int,
    payload: MilestoneCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> ProjectMilestone:
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ruhusa hazitoshi.")
    project = _get_project(db, project_id)
    milestone = ProjectMilestone(project_id=project.id, **payload.model_dump())
    db.add(milestone)
    db.commit()
    db.refresh(milestone)
    return milestone


@router.post("/{project_id}/milestones/{milestone_id}/complete", response_model=MilestoneOut)
def complete_milestone(
    project_id: int,
    milestone_id: int,
    progress: float = Query(ge=0, le=100),
    evidence_id: int | None = None,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> ProjectMilestone:
    """Milestones achieved with evidence (Section 11, cluster 1)."""
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ruhusa hazitoshi.")
    _get_project(db, project_id)
    milestone = db.get(ProjectMilestone, milestone_id)
    if milestone is None or milestone.project_id != project_id:
        raise HTTPException(404, "Awamu (milestone) haipo.")
    milestone.completed_at = datetime.now(UTC)
    milestone.progress_at_completion = progress
    milestone.evidence_id = evidence_id
    db.commit()
    db.refresh(milestone)
    return milestone


@router.get("/{project_id}/feedbacks", response_model=list[FeedbackOut])
def list_feedbacks(
    project_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[ProjectFeedback]:
    _get_project(db, project_id)
    return list(
        db.scalars(
            select(ProjectFeedback)
            .where(ProjectFeedback.project_id == project_id)
            .order_by(ProjectFeedback.id.desc())
        )
    )


@router.post("/{project_id}/feedbacks", response_model=FeedbackOut, status_code=201)
def submit_feedback(
    project_id: int,
    payload: FeedbackIn,
    db: Session = Depends(get_db),
    current: User | None = Depends(get_optional_user),
) -> ProjectFeedback:
    """Structured citizen feedback linked to the project (7.4)."""
    project = _get_project(db, project_id)
    feedback = ProjectFeedback(
        project_id=project.id,
        rating=payload.rating,
        comment=payload.comment,
        submitted_by_name=payload.submitted_by_name
        or (current.full_name if current else "Mwananchi"),
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)
    return feedback


@router.post("/{project_id}/proof-of-life", status_code=201)
def proof_of_life(
    project_id: int,
    payload: ProofOfLifeIn,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> dict:
    """Random short citizen check 6–12 months after handover (7.3):
    "Is this facility still working?" """
    project = _get_project(db, project_id)
    if project.status not in (ProjectStatus.COMPLETED, ProjectStatus.HANDOVER):
        raise HTTPException(
            409, "Proof-of-Life inafanyika baada ya mradi kukamilika/kutambuliwa rasmi."
        )
    check = ProofOfLifeCheck(
        project_id=project.id,
        checked_at=datetime.now(UTC),
        still_working=payload.still_working,
        respondents=payload.respondents,
        note=payload.note,
    )
    db.add(check)
    db.commit()
    ok = db.scalar(
        select(func.count(ProofOfLifeCheck.id)).where(
            ProofOfLifeCheck.project_id == project.id, ProofOfLifeCheck.still_working.is_(True)
        )
    )
    total = db.scalar(
        select(func.count(ProofOfLifeCheck.id)).where(
            ProofOfLifeCheck.project_id == project.id
        )
    )
    return {
        "project_id": project.id,
        "still_working_pct": round(100.0 * ok / total, 1) if total else None,
        "freshness": freshness(project.updated_at),
    }
