"""Tests for core metrics and scoring."""

from datetime import datetime, timedelta, timezone

import pytest

from oss_pulse.metrics import (
    analyze_snapshot, bus_factor, contribution_shares, gini_coefficient,
    grade_for, herfindahl_index, issue_metrics, latency_stats, parse_ts,
    percentile, pull_request_metrics, release_metrics,
)
from oss_pulse.sample import sample_snapshot

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def test_parse_ts_zulu():
    assert parse_ts("2026-01-01T00:00:00Z") == datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_parse_ts_invalid_and_none():
    assert parse_ts(None) is None
    assert parse_ts("not-a-date") is None


def test_percentile_median_and_edges():
    assert percentile([1, 2, 3, 4], 50) == 2.5
    assert percentile([5], 90) == 5
    assert percentile([], 50) is None


def test_latency_stats_empty():
    stats = latency_stats([])
    assert stats["count"] == 0 and stats["median_hours"] is None


def test_latency_stats_values():
    stats = latency_stats([1.0, 2.0, 3.0, 100.0])
    assert stats["median_hours"] == 2.5
    assert stats["p90_hours"] > 3.0


def test_contribution_shares_sorted_and_normalised():
    shares = contribution_shares(
        [{"contributions": 10}, {"contributions": 30}, {"contributions": 60}])
    assert shares == [0.6, 0.3, 0.1]
    assert sum(shares) == pytest.approx(1.0)


def test_contribution_shares_empty():
    assert contribution_shares([]) == []
    assert contribution_shares([{"contributions": 0}]) == []


def test_hhi_single_contributor_is_one():
    assert herfindahl_index([1.0]) == 1.0


def test_hhi_equal_split():
    assert herfindahl_index([0.25] * 4) == pytest.approx(0.25)


def test_gini_perfect_equality():
    assert gini_coefficient([10, 10, 10, 10]) == 0.0


def test_gini_high_inequality():
    assert gini_coefficient([0, 0, 0, 100]) > 0.7


def test_gini_empty():
    assert gini_coefficient([]) == 0.0


def test_bus_factor_one_dominant():
    assert bus_factor([0.8, 0.1, 0.1]) == 1


def test_bus_factor_even_split():
    assert bus_factor([0.2] * 5) == 3  # 0.2+0.2+0.2 >= 0.5


def test_bus_factor_empty():
    assert bus_factor([]) == 0


def test_grade_boundaries():
    assert grade_for(95) == "A"
    assert grade_for(80) == "B"
    assert grade_for(50) == "E"
    assert grade_for(10) == "F"


def test_issue_metrics_stale_detection():
    snap = {"issues": [
        {"number": 1, "state": "open", "created_at": "2026-01-01T00:00:00Z",
         "updated_at": "2026-01-02T00:00:00Z"},
        {"number": 2, "state": "closed", "created_at": "2026-12-01T00:00:00Z",
         "closed_at": "2026-12-03T00:00:00Z", "updated_at": "2026-12-03T00:00:00Z"},
        {"number": 3, "state": "open", "created_at": "2026-12-20T00:00:00Z",
         "updated_at": "2026-12-22T00:00:00Z", "is_pull_request": True},
    ]}
    m = issue_metrics(snap, now=NOW)
    assert m["total"] == 2  # PR excluded
    assert m["stale_open"] == 1 and m["stale_issue_numbers"] == [1]
    assert m["close_latency"]["median_hours"] == 48.0


def test_pull_request_metrics():
    snap = {"pull_requests": [
        {"state": "closed", "created_at": "2026-12-01T00:00:00Z",
         "merged_at": "2026-12-02T00:00:00Z", "first_review_at": "2026-12-01T06:00:00Z"},
        {"state": "closed", "created_at": "2026-12-01T00:00:00Z",
         "merged_at": None, "first_review_at": None},
        {"state": "open", "created_at": "2026-12-20T00:00:00Z",
         "merged_at": None, "first_review_at": "2026-12-21T00:00:00Z"},
    ]}
    m = pull_request_metrics(snap)
    assert m["merged"] == 1 and m["merge_rate"] == 0.5
    assert m["reviewed_ratio"] == pytest.approx(2 / 3, abs=1e-3)


def test_release_metrics_cadence():
    snap = {"releases": [
        {"published_at": (NOW - timedelta(days=d)).isoformat()}
        for d in (180, 120, 60, 10)]}
    m = release_metrics(snap, now=NOW)
    assert m["total"] == 4
    assert m["median_gap_days"] == 60.0
    assert m["days_since_latest"] == 10


def test_release_metrics_none():
    m = release_metrics({"releases": []}, now=NOW)
    assert m["total"] == 0 and m["days_since_latest"] is None


def test_analyze_sample_snapshot():
    analysis = analyze_snapshot(sample_snapshot(NOW), now=NOW)
    assert 0 <= analysis["composite_score"] <= 100
    assert analysis["grade"] in "ABCDEF"
    assert set(analysis["breakdown"]) == {
        "contributor_diversity", "review_responsiveness", "issue_health",
        "pr_throughput", "release_cadence", "license_security", "activity"}
    total_weight = sum(p["weight"] for p in analysis["breakdown"].values())
    assert total_weight == pytest.approx(1.0)
    for part in analysis["breakdown"].values():
        assert part["explanation"]


def test_analyze_empty_snapshot_does_not_crash():
    analysis = analyze_snapshot({}, now=NOW)
    assert analysis["composite_score"] < 60
    assert analysis["recommendations"]


def test_single_maintainer_scores_low_on_diversity():
    snap = sample_snapshot(NOW)
    snap["contributors"] = [{"login": "solo", "contributions": 1000}]
    analysis = analyze_snapshot(snap, now=NOW)
    assert analysis["metrics"]["contributors"]["bus_factor"] == 1
    assert analysis["breakdown"]["contributor_diversity"]["score"] < 20
    assert any("co-maintainer" in tip for tip in analysis["recommendations"])
