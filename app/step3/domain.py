"""Pure Step 3 domain rules shared by APIs, jobs, and tests.

Rules are deterministic and bilingual: missing data is not zero, grey records
are historical-only, and alerts invite human review rather than allege wrongdoing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import StrEnum
from hashlib import sha256
from typing import Any


class FreshnessCode(StrEnum):
    GREEN = "GREEN"
    YELLOW = "YELLOW"
    GREY = "GREY"
    MISSING = "MISSING"


FRESHNESS_LABELS = {
    FreshnessCode.GREEN: ("Current", "Taarifa mpya"),
    FreshnessCode.YELLOW: ("Caution", "Tahadhari"),
    FreshnessCode.GREY: ("Stale", "Taarifa iliyopitwa na wakati"),
    FreshnessCode.MISSING: ("Missing", "Taarifa haipo"),
}


@dataclass(frozen=True)
class Freshness:
    code: FreshnessCode
    age_seconds: float | None
    last_updated_at: datetime | None
    eligible_for_current: bool
    caution: bool
    label_en: str
    label_sw: str


def classify_freshness(
    last_updated_at: datetime | None,
    *,
    now: datetime | None = None,
    green_hours: float = 48,
    yellow_days: float = 14,
) -> Freshness:
    """Classify timestamps: <=48h green, then through <14d yellow, >=14d grey.

    A missing timestamp is deliberately distinct from a stale value and never
    included in active comparisons. Times must be timezone aware / UTC-aware.
    """
    if green_hours <= 0 or yellow_days <= green_hours / 24:
        raise ValueError("Freshness thresholds are inconsistent / Vizingiti vya upya havilingani")
    if last_updated_at is None:
        code, age = FreshnessCode.MISSING, None
    else:
        now = now or datetime.now(timezone.utc)
        if last_updated_at.tzinfo is None or now.tzinfo is None:
            raise ValueError("Timestamps must include timezone / Muda lazima uwe na timezone")
        age = max((now - last_updated_at).total_seconds(), 0.0)
        age_days = age / 86400
        if age <= green_hours * 3600:
            code = FreshnessCode.GREEN
        elif age_days < yellow_days:
            code = FreshnessCode.YELLOW
        else:
            code = FreshnessCode.GREY
    en, sw = FRESHNESS_LABELS[code]
    return Freshness(
        code=code,
        age_seconds=age,
        last_updated_at=last_updated_at,
        eligible_for_current=code in (FreshnessCode.GREEN, FreshnessCode.YELLOW),
        caution=code == FreshnessCode.YELLOW,
        label_en=en,
        label_sw=sw,
    )


def gross_seconds(created_at: datetime, now: datetime) -> float:
    _aware(created_at, now)
    return max(0.0, (now - created_at).total_seconds())


def net_sla_seconds(created_at: datetime, now: datetime, approved_pauses: list[tuple[datetime, datetime | None]]) -> float:
    """Elapsed seconds less only formally approved, elapsed pause intervals."""
    _aware(created_at, now)
    gross = gross_seconds(created_at, now)
    paused = 0.0
    for start, end in approved_pauses:
        _aware(start, end or now)
        stop = min(end or now, now)
        begin = max(start, created_at)
        if stop > begin:
            paused += (stop - begin).total_seconds()
    return max(0.0, gross - paused)


def escalation_level(net_seconds: float, *, emergency: bool = False) -> str:
    """Return council/region/national based on accountable days."""
    if emergency:
        return "EMERGENCY_IMMEDIATE"
    days = max(0.0, net_seconds) / 86400
    if days >= 15:
        return "NATIONAL"
    if days >= 8:
        return "REGION"
    return "COUNCIL"


def financial_physical_anomalies(
    *,
    budget: float | None,
    expenditure: float | None,
    reported_financial_pct: float | None,
    reported_physical_pct: float | None,
    verified_physical_pct: float | None,
    gap_threshold: float = 30.0,
    spend_threshold_pct: float = 50.0,
    evidence_refs: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Return explainable review findings; never infer culpability.

    None means unknown. It is not converted to zero. Missing evidence is a
    separate finding from an expenditure/progress discrepancy.
    """
    if gap_threshold < 0 or not 0 <= spend_threshold_pct <= 100:
        raise ValueError("Invalid anomaly thresholds / Vizingiti si sahihi")
    findings: list[dict[str, Any]] = []
    comparable = [budget, expenditure, reported_financial_pct, verified_physical_pct]
    if all(value is not None for value in comparable) and budget and budget > 0:
        spend_pct = float(expenditure) / float(budget) * 100
        gap = spend_pct - float(verified_physical_pct)
        if spend_pct >= spend_threshold_pct and gap >= gap_threshold:
            findings.append({"code": "SPEND_PROGRESS_GAP", "spend_pct": round(spend_pct, 2),
                             "gap_points": round(gap, 2), "severity": "REVIEW"})
        if abs(float(reported_financial_pct) - spend_pct) >= gap_threshold:
            findings.append({"code": "FINANCIAL_REPORT_MISMATCH", "actual_spend_pct": round(spend_pct, 2),
                             "reported_financial_pct": float(reported_financial_pct), "severity": "REVIEW"})
    if reported_physical_pct is not None and verified_physical_pct is not None:
        if abs(float(reported_physical_pct) - float(verified_physical_pct)) >= gap_threshold:
            findings.append({"code": "PHYSICAL_VERIFICATION_GAP", "reported_physical_pct": float(reported_physical_pct),
                             "verified_physical_pct": float(verified_physical_pct), "severity": "REVIEW"})
    if not evidence_refs:
        findings.append({"code": "MISSING_SUPPORTING_EVIDENCE", "severity": "REVIEW"})
    return findings


def sha256_hex(data: bytes) -> str:
    """Hash bytes in memory; callers should stream large uploads in chunks."""
    return sha256(data).hexdigest()


def _aware(start: datetime, end: datetime) -> None:
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("Timestamps must include timezone / Muda lazima uwe na timezone")
