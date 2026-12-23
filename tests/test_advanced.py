"""Tests for statistics, risk, burnout, simulation, benchmark, plugins."""

from datetime import datetime, timezone

import pytest

from oss_pulse.advanced import (
    analyze_extended, apply_scenario, benchmark, burnout_signals,
    dependency_risk, distribution, find_outliers, linear_trend, mad,
    modified_zscores, register_check, registered_checks, report_schema,
    risk_flags, run_plugins, simulate,
)
from oss_pulse.metrics import analyze_snapshot
from oss_pulse.sample import sample_snapshot

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


def test_mad_and_modified_zscores():
    values = [10, 11, 10, 12, 11, 10, 500]
    assert mad(values) > 0
    assert modified_zscores(values)[-1] > 3.5


def test_find_outliers():
    outliers = find_outliers([10, 11, 10, 12, 11, 10, 500])
    assert [o["value"] for o in outliers] == [500]
    assert find_outliers([5, 5, 5]) == []


def test_distribution_summary():
    d = distribution([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    assert d["median"] == 5.5 and d["p90"] == pytest.approx(9.1)
    assert d["count"] == 10 and "mad" in d and "iqr" in d


def test_distribution_empty():
    assert distribution([]) == {"count": 0}


def test_linear_trend_rising():
    trend = linear_trend([1, 2, 3, 4, 5])
    assert trend["slope"] == pytest.approx(1.0)
    assert trend["r_squared"] == pytest.approx(1.0)
    assert trend["direction"] == "rising"


def test_linear_trend_falling_and_flat():
    assert linear_trend([10, 8, 6, 4])["direction"] == "falling"
    assert linear_trend([5, 5, 5])["direction"] == "flat"
    assert linear_trend([7])["points"] == 1


def test_benchmark_percentile():
    result = benchmark(100)
    assert result["percentile"] > 95
    assert "synthetic" in result["cohort"]
    assert benchmark(0)["percentile"] < 5


def test_dependency_risk():
    snap = {"dependencies": [
        {"name": "a", "license": "MIT", "outdated": True},
        {"name": "b", "license": "GPL-3.0", "outdated": False},
        {"name": "c", "license": None, "outdated": False},
    ]}
    risk = dependency_risk(snap)
    assert risk["outdated"] == ["a"]
    assert risk["copyleft"] == ["b"]
    assert risk["unknown_license"] == ["c"]
    assert risk["score"] < 70


def test_dependency_risk_none():
    assert dependency_risk({})["score"] == 100.0


def test_burnout_high_for_solo_maintainer():
    snap = sample_snapshot(NOW)
    snap["contributors"] = [{"login": "solo", "contributions": 1000}]
    analysis = analyze_snapshot(snap, now=NOW)
    burnout = burnout_signals(snap, analysis)
    assert burnout["level"] == "high"
    assert burnout["signals"]


def test_risk_flags_include_playbooks():
    snap = sample_snapshot(NOW)
    snap["contributors"] = [{"login": "solo", "contributions": 1000}]
    snap["repository"]["license_spdx"] = None
    snap["security"] = {}
    analysis = analyze_snapshot(snap, now=NOW)
    flags = risk_flags(snap, analysis)
    codes = {f["code"] for f in flags}
    assert "single_point_of_failure" in codes
    assert "license_risk" in codes
    assert flags[0]["severity"] == "critical"
    assert all(f["playbook"] and f["evidence"] for f in flags)


def test_simulate_all_scenarios_ranked():
    rows = simulate(sample_snapshot(NOW), now=NOW)
    assert len(rows) == 6
    deltas = [r["delta"] for r in rows]
    assert deltas == sorted(deltas, reverse=True)


def test_simulate_security_basics_helps_unlicensed():
    snap = sample_snapshot(NOW)
    snap["repository"]["license_spdx"] = None
    snap["security"] = {}
    rows = simulate(snap, ["add_security_basics"], now=NOW)
    assert rows[0]["delta"] > 0


def test_apply_scenario_unknown_raises():
    with pytest.raises(ValueError):
        apply_scenario(sample_snapshot(NOW), "nope", now=NOW)


def test_apply_scenario_does_not_mutate_original():
    snap = sample_snapshot(NOW)
    before = len(snap["contributors"])
    apply_scenario(snap, "grow_contributors", now=NOW)
    assert len(snap["contributors"]) == before


def test_plugin_registration_and_isolation():
    @register_check("test_always_flags")
    def _check(snapshot, analysis):
        return {"severity": "low", "message": "flagged"}

    @register_check("test_crashes")
    def _crash(snapshot, analysis):
        raise RuntimeError("boom")

    assert "test_always_flags" in registered_checks()
    snap = sample_snapshot(NOW)
    findings = run_plugins(snap, analyze_snapshot(snap, now=NOW),
                           ["test_always_flags", "test_crashes", "missing_plugin"])
    messages = [f["message"] for f in findings]
    assert "flagged" in messages
    assert any("Plugin error" in m for m in messages)
    assert any("not found" in m for m in messages)


def test_analyze_extended_shape():
    analysis = analyze_extended(sample_snapshot(NOW), now=NOW)
    for key in ("statistics", "risk_flags", "burnout", "dependency_risk",
                "benchmark", "plugin_findings"):
        assert key in analysis
    assert analysis["statistics"]["activity_trends"]["commits"]["direction"] == "rising"


def test_report_schema_shape():
    schema = report_schema()
    assert schema["type"] == "object"
    assert "composite_score" in schema["required"]
    assert schema["properties"]["composite_score"]["maximum"] == 100
