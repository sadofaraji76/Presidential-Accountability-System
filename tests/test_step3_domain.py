from datetime import UTC, datetime, timedelta

import pytest

from app.step3.domain import classify_freshness, escalation_level, financial_physical_anomalies, gross_seconds, net_sla_seconds, sha256_hex


def test_freshness_boundaries_and_missing_are_distinct():
    now = datetime(2026, 1, 15, tzinfo=UTC)
    assert classify_freshness(now - timedelta(hours=48), now=now).code == "GREEN"
    assert classify_freshness(now - timedelta(days=3), now=now).code == "YELLOW"
    assert classify_freshness(now - timedelta(days=13, hours=23), now=now).code == "YELLOW"
    grey = classify_freshness(now - timedelta(days=14), now=now)
    assert grey.code == "GREY" and not grey.eligible_for_current
    missing = classify_freshness(None, now=now)
    assert missing.code == "MISSING" and missing.age_seconds is None and not missing.eligible_for_current


def test_yellow_is_caution_and_grey_is_excluded_but_historical():
    now = datetime(2026, 1, 15, tzinfo=UTC)
    yellow = classify_freshness(now - timedelta(days=4), now=now)
    grey = classify_freshness(now - timedelta(days=15), now=now)
    assert yellow.eligible_for_current and yellow.caution
    assert not grey.eligible_for_current
    assert grey.last_updated_at is not None  # historical timestamp retained


def test_gross_net_paused_and_escalation_thresholds():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    now = start + timedelta(days=15)
    pause = (start + timedelta(days=2), start + timedelta(days=4))
    assert gross_seconds(start, now) == 15 * 86400
    assert net_sla_seconds(start, now, [pause]) == 13 * 86400
    assert escalation_level(7 * 86400) == "COUNCIL"
    assert escalation_level(8 * 86400) == "REGION"
    assert escalation_level(14 * 86400) == "REGION"
    assert escalation_level(15 * 86400) == "NATIONAL"
    assert escalation_level(0, emergency=True) == "EMERGENCY_IMMEDIATE"


def test_red_flag_rules_missing_values_and_evidence_are_explicit():
    findings = financial_physical_anomalies(budget=100, expenditure=80, reported_financial_pct=80,
      reported_physical_pct=90, verified_physical_pct=20, evidence_refs=[], gap_threshold=30)
    codes = {finding["code"] for finding in findings}
    assert "SPEND_PROGRESS_GAP" in codes
    assert "PHYSICAL_VERIFICATION_GAP" in codes
    assert "MISSING_SUPPORTING_EVIDENCE" in codes
    assert financial_physical_anomalies(budget=None, expenditure=None, reported_financial_pct=None,
      reported_physical_pct=None, verified_physical_pct=None, evidence_refs=["evidence:1"]) == []


def test_configurable_gap_threshold_changes_detection():
    args = dict(budget=100, expenditure=80, reported_financial_pct=80,
                reported_physical_pct=40, verified_physical_pct=40, evidence_refs=["e1"])
    assert any(f["code"] == "SPEND_PROGRESS_GAP" for f in financial_physical_anomalies(**args, gap_threshold=30))
    assert not any(f["code"] == "SPEND_PROGRESS_GAP" for f in financial_physical_anomalies(**args, gap_threshold=50))


def test_document_sha256_is_deterministic():
    assert sha256_hex(b"PAS evidence") == sha256_hex(b"PAS evidence")
    assert sha256_hex(b"PAS evidence") != sha256_hex(b"different evidence")


def test_naive_datetime_is_rejected():
    with pytest.raises(ValueError, match="timezone"):
        classify_freshness(datetime(2026, 1, 1), now=datetime(2026, 1, 2, tzinfo=UTC))
