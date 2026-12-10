"""Project transparency rules (Section 7): money vs work, evidence standards,
anti-gaming controls."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hashchain import record_audit
from app.core.types import AlertSeverity, AlertType, EvidenceKind
from app.models.alert import Alert
from app.models.evidence import Evidence
from app.models.project import Project


def utcnow() -> datetime:
    return datetime.now(UTC)


def spend_pct(project: Project) -> float:
    if project.budget <= 0:
        return 0.0
    return round(project.expenditure / project.budget * 100.0, 2)


def money_work_gap(project: Project) -> float:
    """Positive gap = money ahead of verified work (Section 7.2)."""
    return round(spend_pct(project) - project.physical_progress, 2)


def check_money_work(db: Session, project: Project) -> Alert | None:
    """E.g. 80% spent but 30% verified progress → red-flag review.

    This is an invitation to review, not an accusation (principle 7).
    """
    gap = money_work_gap(project)
    if gap >= settings.money_work_gap_threshold and spend_pct(project) >= 50:
        alert = Alert(
            alert_type=AlertType.MONEY_WORK_MISMATCH,
            severity=AlertSeverity.RED,
            title=f"-fedha zikitangulia kazi: {project.name}",
            message=(
                f"Mradi {project.code}: {spend_pct(project)}% ya fedha imetumika "
                f"lakini {project.physical_progress}% pekee ya kazi imethibitishwa "
                f"(tofauti {gap} points). Huu ni mwaliko wa ukaguzi, sio shtaka — "
                "jukumu la wataalamu husika."
            ),
            entity="project",
            entity_id=project.id,
            area_id=project.area_id,
            detected_at=utcnow(),
        )
        db.add(alert)
        db.flush()
        record_audit(db, actor="system:rules", action="MONEY_WORK_ALERT",
                     entity="project", entity_id=project.id,
                     payload={"gap": gap, "spent_pct": spend_pct(project),
                              "progress": project.physical_progress})
        db.commit()
        return alert
    return None


def validate_evidence_fresh(evidence: Evidence) -> None:
    """Anti-gaming: evidence older than the window cannot support new claims."""
    if evidence.usable_until is None:
        return
    until = evidence.usable_until
    if until.tzinfo is None:
        until = until.replace(tzinfo=UTC)
    if until < utcnow():
        raise ValueError(
            f"Uthibitisho umepita muda (muda wa matumizi ulikuwa "
            f"{until.date().isoformat()}). Tuma picha mpya."
        )


def evidence_is_geo_tagged(evidence: Evidence) -> bool:
    return evidence.lat is not None and evidence.lon is not None


def require_progress_evidence(project: Project, evidence: Evidence) -> None:
    """Geo-tagged photo/video is mandatory for physical progress updates."""
    if evidence.kind not in (EvidenceKind.PHOTO, EvidenceKind.VIDEO):
        raise ValueError("Maendeleo ya kimwili yanahitaji picha/video.")
    if not evidence_is_geo_tagged(evidence):
        raise ValueError("Picha/video lazima iwe na GPS (lat/lon).")
    validate_evidence_fresh(evidence)


def set_new_evidence_window(evidence: Evidence) -> Evidence:
    evidence.usable_until = utcnow() + timedelta(days=settings.evidence_expiry_days)
    return evidence
