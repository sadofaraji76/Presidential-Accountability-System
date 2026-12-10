"""Data freshness rules (proposal Section 3).

GREEN  (< 2 days)  → fully usable
YELLOW (3–13 days) → use with caution
GREY   (≥ 14 days) → stale data is not information: excluded from KPIs
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.config import settings

GREEN = "GREEN"
YELLOW = "YELLOW"
GREY = "GREY"


def as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; normalise them to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def freshness(updated_at: datetime | None, now: datetime | None = None) -> str:
    """Classify a timestamp as GREEN / YELLOW / GREY."""
    if updated_at is None:
        return GREY
    now = now or datetime.now(UTC)
    age_days = (as_utc(now) - as_utc(updated_at)).days
    if age_days < settings.freshness_green_days:
        return GREEN
    if age_days < settings.freshness_grey_days:
        return YELLOW
    return GREY


def usable_in_kpi(status: str) -> bool:
    """Out-of-date data is never used in comparisons or KPIs (principle 8)."""
    return status != GREY


def freshness_note() -> str:
    return (
        f"GREEN < {settings.freshness_green_days} days, "
        f"YELLOW {settings.freshness_green_days}–{settings.freshness_grey_days - 1} days, "
        f"GREY ≥ {settings.freshness_grey_days} days (excluded from KPIs)"
    )


def stale_before(days: int, now: datetime | None = None) -> datetime:
    """Timestamp cutoff: anything older than `days` is considered stale."""
    return (now or datetime.now(UTC)) - timedelta(days=days)
