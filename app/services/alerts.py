"""Predictive radar (Section 10): rule-based detectors that generate alerts.

"AI issues alerts; humans decide." Detectors here are deterministic rules;
an ML layer can be plugged in later behind the same Alert model. Every alert
carries entity, date and confidence and must be reviewed by a human before it
drives any action.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.hashchain import record_audit
from app.core.types import AlertSeverity, AlertStatus, AlertType, AreaLevel
from app.models.alert import Alert
from app.models.area import Area
from app.models.complaint import Complaint, ComplaintStatus
from app.models.guest_register import Establishment, GuestRegisterSubmission
from app.models.project import Project
from app.models.subsidy import SubsidyDistribution
from app.services.complaints import utcnow


def _exists(db: Session, alert_type: AlertType, entity: str, entity_id: int | None) -> bool:
    q = select(Alert.id).where(
        Alert.alert_type == alert_type,
        Alert.entity == entity,
        Alert.entity_id == entity_id,
        Alert.status != AlertStatus.DISMISSED,
    )
    return db.scalar(q) is not None


def detect_money_work_mismatches(db: Session, now: datetime | None = None) -> list[Alert]:
    """Sweep all ongoing projects for money-vs-work gaps (Section 7.2).

    The same rule also runs immediately on every progress/expenditure update;
    this sweep catches projects created by imports (PlanRep/FFARS sync).
    """
    from app.services.projects import money_work_gap, spend_pct

    now = now or utcnow()
    created: list[Alert] = []
    projects = db.scalars(select(Project)).all()
    for project in projects:
        gap = money_work_gap(project)
        if gap < settings.money_work_gap_threshold or spend_pct(project) < 50:
            continue
        if _exists(db, AlertType.MONEY_WORK_MISMATCH, "project", project.id):
            continue
        alert = Alert(
            alert_type=AlertType.MONEY_WORK_MISMATCH,
            severity=AlertSeverity.RED,
            title=f"Fedha zikitangulia kazi: {project.name}",
            message=(
                f"Mradi {project.code}: {spend_pct(project)}% ya fedha imetumika "
                f"lakini {project.physical_progress}% pekee ya kazi imethibitishwa "
                f"(tofauti {gap} points). Huu ni mwaliko wa ukaguzi, sio shtaka — "
                "jukumu la wataalamu husika."
            ),
            entity="project",
            entity_id=project.id,
            area_id=project.area_id,
            detected_at=now,
        )
        db.add(alert)
        created.append(alert)
    return created


def detect_silent_areas(db: Session, now: datetime | None = None) -> list[Alert]:
    """Silent Period Detection (7.5): villages that normally report go quiet."""
    now = now or utcnow()
    cutoff = now - timedelta(days=settings.silent_area_days)
    created: list[Alert] = []
    villages = db.scalars(select(Area).where(Area.level == AreaLevel.VILLAGE)).all()
    for village in villages:
        last_activity = db.scalar(
            select(func.max(Complaint.updated_at)).where(Complaint.area_id == village.id)
        )
        if last_activity is None:
            continue  # never reported — not "gone quiet"
        if last_activity.tzinfo is None:
            last_activity = last_activity.replace(tzinfo=UTC)
        if last_activity < cutoff and not _exists(
            db, AlertType.SILENT_AREA, "area", village.id
        ):
            alert = Alert(
                alert_type=AlertType.SILENT_AREA,
                severity=AlertSeverity.SOFT,
                title=f"Kijiji {village.name} kimenyama",
                message=(
                    f"Kijiji {village.name} hakijaripoti tangu "
                    f"{last_activity.date().isoformat()} (zaidi ya siku "
                    f"{settings.silent_area_days}). Inahitaji kuangaliwa kwa ukarimu — "
                    "labda kuna tatizo la uwezo (data bundles, mafunzo)."
                ),
                entity="area",
                entity_id=village.id,
                area_id=village.id,
                detected_at=now,
            )
            db.add(alert)
            created.append(alert)
    return created


def detect_sla_breaches(db: Session, now: datetime | None = None) -> list[Alert]:
    """Open tickets past their SLA window (day 15+ → national bottleneck)."""
    now = now or utcnow()
    created: list[Alert] = []
    open_states = [ComplaintStatus.RECEIVED, ComplaintStatus.IN_PROGRESS,
                   ComplaintStatus.PENDING_VERIFICATION, ComplaintStatus.REOPENED]
    tickets = db.scalars(
        select(Complaint).where(Complaint.status.in_(open_states),
                                Complaint.deadline_at.is_not(None),
                                Complaint.deadline_at < now)
    ).all()
    for c in tickets:
        overdue_days = (now - c.deadline_at).days if c.deadline_at else 0
        if overdue_days < 1:
            continue
        if _exists(db, AlertType.SLA_BREACH, "complaint", c.id):
            continue
        severity = AlertSeverity.RED if overdue_days >= 15 else AlertSeverity.SOFT
        alert = Alert(
            alert_type=AlertType.SLA_BREACH,
            severity=severity,
            title=f"Tiketi {c.reference} imepita SLA (siku {overdue_days})",
            message=(
                f"Tiketi {c.reference} ({c.title[:80]}) imepitwa deadline "
                f"{c.deadline_at.date().isoformat()} kwa siku {overdue_days}. "
                "Bottleneck radar: tathmini uwezo na njia ya ufumbuzi."
            ),
            entity="complaint",
            entity_id=c.id,
            area_id=c.area_id,
            detected_at=now,
        )
        db.add(alert)
        created.append(alert)
    return created


def detect_subsidy_gaps(db: Session, now: datetime | None = None) -> list[Alert]:
    """Distribution vs confirmed receipt gap ≥ threshold (Section 6C.3)."""
    now = now or utcnow()
    created: list[Alert] = []
    distributions = db.scalars(select(SubsidyDistribution)).all()
    for d in distributions:
        if d.recipients_reported <= 0:
            continue
        confirmed = sum(1 for c in d.confirmations if c.confirmed)
        confirmed_pct = round(confirmed / d.recipients_reported * 100.0, 1)
        gap_pct = round(100.0 - confirmed_pct, 1)
        if gap_pct >= settings.subsidy_gap_alert_pct and not _exists(
            db, AlertType.SUBSIDY_GAP, "subsidy_distribution", d.id
        ):
            alert = Alert(
                alert_type=AlertType.SUBSIDY_GAP,
                severity=AlertSeverity.RED,
                title=f"Tofauti kubwa kwenye {d.program}",
                message=(
                    f"{d.program}: walioripotiwa {d.recipients_reported} "
                    f"wakati waliyathibitisha ni {confirmed} "
                    f"(tofauti {gap_pct}% ≥ {settings.subsidy_gap_alert_pct}%). "
                    "Mwaliko wa ukaguzi — sio shtaka."
                ),
                entity="subsidy_distribution",
                entity_id=d.id,
                area_id=d.area_id,
                detected_at=now,
            )
            db.add(alert)
            created.append(alert)
    return created


def detect_missing_registers(db: Session, on_date: date | None = None) -> list[Alert]:
    """Guest houses that did not submit the daily register photo (Section 6B)."""
    on_date = on_date or utcnow().date()
    created: list[Alert] = []
    establishments = db.scalars(select(Establishment)).all()
    submitted_ids = set(
        db.scalars(
            select(GuestRegisterSubmission.establishment_id).where(
                GuestRegisterSubmission.register_date == on_date
            )
        ).all()
    )
    for est in establishments:
        if est.id in submitted_ids:
            continue
        if _exists(db, AlertType.MISSING_REGISTER, "establishment", est.id):
            continue
        ward = db.get(Area, est.ward_id)
        alert = Alert(
            alert_type=AlertType.MISSING_REGISTER,
            severity=AlertSeverity.SOFT,
            title=f"Kitabu cha wageni hajatumizi: {est.name}",
            message=(
                f"{est.name} (simu {est.phone}) hawajatuma picha ya kitabu cha wageni "
                f"ya tarehe {on_date.isoformat()}. Kituo cha polisi "
                f"{ward.name if ward else ''} kiangalie kwa upole — soft alert."
            ),
            entity="establishment",
            entity_id=est.id,
            area_id=est.ward_id,
            detected_at=utcnow(),
        )
        db.add(alert)
        created.append(alert)
    return created


def run_detection(db: Session) -> dict[str, int]:
    """Run all detectors. Designed to be called by a scheduler/cron job."""
    created: list[Alert] = []
    created += detect_silent_areas(db)
    created += detect_sla_breaches(db)
    created += detect_subsidy_gaps(db)
    created += detect_missing_registers(db)
    created += detect_money_work_mismatches(db)
    if created:
        record_audit(
            db,
            actor="system:radar",
            action="DETECTION_RUN",
            entity="alert",
            payload={"created": len(created)},
        )
        db.commit()
    return {
        "silent_areas": sum(1 for a in created if a.alert_type == AlertType.SILENT_AREA),
        "sla_breaches": sum(1 for a in created if a.alert_type == AlertType.SLA_BREACH),
        "subsidy_gaps": sum(1 for a in created if a.alert_type == AlertType.SUBSIDY_GAP),
        "missing_registers": sum(
            1 for a in created if a.alert_type == AlertType.MISSING_REGISTER
        ),
        "money_work_mismatches": sum(
            1 for a in created if a.alert_type == AlertType.MONEY_WORK_MISMATCH
        ),
        "total_created": len(created),
    }
