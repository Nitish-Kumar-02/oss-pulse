"""Advanced analysis: statistics, risk, burnout, simulation, benchmarks.

Everything here is pure and offline.  The goal is not more numbers for their
own sake; it is to answer the questions a maintainer actually asks:

* Is this getting better or worse?            -> trend slope, outliers
* What could kill this project?               -> risk flags + playbooks
* Am I burning out?                           -> workload concentration signals
* What happens if I fix X?                    -> what-if simulator
* How do I compare to similar projects?       -> sample-cohort benchmark
* Can my team add its own checks?             -> plugin architecture
"""

from __future__ import annotations

import copy
import statistics
from datetime import datetime, timezone
from typing import Any, Callable, Optional, Sequence

from .metrics import analyze_snapshot, percentile

# --------------------------------------------------------------------------- #
# Statistical rigor
# --------------------------------------------------------------------------- #
def mad(values: Sequence[float]) -> float:
    """Median absolute deviation — a robust spread measure resistant to outliers."""
    if not values:
        return 0.0
    med = statistics.median(values)
    return round(statistics.median([abs(v - med) for v in values]), 4)


def modified_zscores(values: Sequence[float]) -> list[float]:
    """Iglewicz-Hoaglin modified z-scores (0.6745 * (x - median) / MAD)."""
    if not values:
        return []
    med = statistics.median(values)
    spread = mad(values)
    if spread == 0:
        return [0.0 for _ in values]
    return [round(0.6745 * (v - med) / spread, 3) for v in values]


def find_outliers(values: Sequence[float], threshold: float = 3.5) -> list[dict[str, Any]]:
    """Return values whose modified z-score exceeds ``threshold``."""
    scores = modified_zscores(values)
    return [
        {"index": i, "value": v, "modified_z": z}
        for i, (v, z) in enumerate(zip(values, scores)) if abs(z) > threshold
    ]


def distribution(values: Sequence[float]) -> dict[str, Any]:
    """Full distributional summary: percentiles, MAD, IQR, outliers."""
    if not values:
        return {"count": 0}
    q1, q3 = percentile(values, 25) or 0.0, percentile(values, 75) or 0.0
    return {
        "count": len(values),
        "min": min(values), "max": max(values),
        "mean": round(statistics.fmean(values), 3),
        "median": round(statistics.median(values), 3),
        "p25": round(q1, 3), "p75": round(q3, 3),
        "p90": round(percentile(values, 90) or 0.0, 3),
        "p95": round(percentile(values, 95) or 0.0, 3),
        "p99": round(percentile(values, 99) or 0.0, 3),
        "iqr": round(q3 - q1, 3),
        "mad": mad(values),
        "stdev": round(statistics.pstdev(values), 3) if len(values) > 1 else 0.0,
        "outliers": find_outliers(values),
    }


def linear_trend(values: Sequence[float]) -> dict[str, Any]:
    """Least-squares trend: slope per step, intercept, R², direction."""
    n = len(values)
    if n < 2:
        return {"slope": 0.0, "intercept": float(values[0]) if values else 0.0,
                "r_squared": 0.0, "direction": "flat", "points": n}
    xs = list(range(n))
    mean_x, mean_y = statistics.fmean(xs), statistics.fmean(values)
    denom = sum((x - mean_x) ** 2 for x in xs)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, values)) / denom if denom else 0.0
    intercept = mean_y - slope * mean_x
    ss_tot = sum((y - mean_y) ** 2 for y in values)
    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, values))
    r2 = 1 - ss_res / ss_tot if ss_tot else 0.0
    direction = "rising" if slope > 0.01 * (abs(mean_y) or 1) else \
        "falling" if slope < -0.01 * (abs(mean_y) or 1) else "flat"
    return {"slope": round(slope, 4), "intercept": round(intercept, 4),
            "r_squared": round(r2, 4), "direction": direction, "points": n}


def activity_trends(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Trend analysis over the monthly activity series, when present."""
    series = snapshot.get("activity_series") or []
    trends: dict[str, Any] = {}
    for key in ("commits", "issues_opened", "prs_merged"):
        values = [float(row.get(key, 0) or 0) for row in series]
        if len(values) >= 2:
            trends[key] = {**linear_trend(values), "distribution": distribution(values)}
    return trends


# --------------------------------------------------------------------------- #
# Risk flags with severity + remediation playbooks
# --------------------------------------------------------------------------- #
PLAYBOOKS: dict[str, dict[str, str]] = {
    "single_point_of_failure": {
        "title": "Single point of failure",
        "playbook": "1) Name a co-maintainer with merge + release rights. "
                    "2) Document release, triage and security processes in MAINTAINERS.md. "
                    "3) Share credentials via an org account, never a personal one. "
                    "4) Run a 'bus factor drill': co-maintainer ships one release solo.",
    },
    "review_bottleneck": {
        "title": "Review bottleneck",
        "playbook": "1) Add CODEOWNERS per area. 2) Set a review rota with a 48h SLA. "
                    "3) Use draft PRs + CI so review time goes to design, not style. "
                    "4) Grant merge rights to trusted repeat contributors.",
    },
    "stale_backlog": {
        "title": "Stale issue backlog",
        "playbook": "1) Label stale issues needs-info / wontfix / help-wanted. "
                    "2) Close duplicates with links. 3) Add a stale-bot with a "
                    "30-day warning and an easy reopen path. 4) Hold a monthly triage hour.",
    },
    "release_stagnation": {
        "title": "Release stagnation",
        "playbook": "1) Adopt a fixed cadence (e.g. monthly) even for small fixes. "
                    "2) Automate changelog + tagging in CI. 3) If unmaintained, "
                    "say so in the README and invite adopters.",
    },
    "license_risk": {
        "title": "License risk",
        "playbook": "1) Add an OSI-approved LICENSE (MIT/Apache-2.0 for libraries). "
                    "2) Check dependency licenses for copyleft conflicts. "
                    "3) Add SPDX headers or a REUSE.toml for clarity.",
    },
    "security_posture": {
        "title": "Weak security posture",
        "playbook": "1) Add SECURITY.md with private reporting. 2) Enable Dependabot "
                    "and secret scanning. 3) Protect the default branch (required "
                    "reviews + status checks). 4) Pin CI actions by SHA.",
    },
    "maintainer_overload": {
        "title": "Maintainer overload / burnout risk",
        "playbook": "1) Publish office hours and response-time expectations. "
                    "2) Automate triage labels and first responses. 3) Recruit "
                    "triage helpers — no code rights needed. 4) Take a planned "
                    "break and announce it; projects survive announced pauses.",
    },
    "dependency_risk": {
        "title": "Dependency risk",
        "playbook": "1) Update or replace outdated dependencies. 2) Review copyleft "
                    "dependencies against your license. 3) Add an SBOM / lockfile "
                    "and Dependabot version updates.",
    },
}


def _flag(code: str, severity: str, evidence: str) -> dict[str, Any]:
    book = PLAYBOOKS[code]
    return {"code": code, "title": book["title"], "severity": severity,
            "evidence": evidence, "playbook": book["playbook"]}


def dependency_risk(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Summarise dependency license/outdated risk from snapshot data."""
    deps = snapshot.get("dependencies") or []
    copyleft = [d["name"] for d in deps
                if str(d.get("license", "")).startswith(("GPL", "AGPL", "LGPL"))]
    unknown = [d["name"] for d in deps if not d.get("license")]
    outdated = [d["name"] for d in deps if d.get("outdated")]
    score = 100.0
    if deps:
        score -= 40 * len(outdated) / len(deps)
        score -= 15 if copyleft else 0
        score -= 20 * len(unknown) / len(deps)
    return {"total": len(deps), "outdated": outdated, "copyleft": copyleft,
            "unknown_license": unknown, "score": round(max(score, 0.0), 1)}


def burnout_signals(snapshot: dict[str, Any], analysis: dict[str, Any]) -> dict[str, Any]:
    """Heuristic maintainer-load signals.  A prompt for reflection, not a diagnosis."""
    contributors = analysis["metrics"]["contributors"]
    issues = analysis["metrics"]["issues"]
    pulls = analysis["metrics"]["pull_requests"]
    signals: list[str] = []
    load = 0
    if contributors["top_contributor_share"] > 0.6:
        load += 35
        signals.append("Top contributor carries over 60% of all contributions.")
    if contributors["bus_factor"] <= 1:
        load += 25
        signals.append("Bus factor of 1: everything depends on one person.")
    if issues["open"] > 50:
        load += 20
        signals.append(f"{issues['open']} open issues awaiting triage.")
    if pulls["open"] > 20:
        load += 20
        signals.append(f"{pulls['open']} open PRs awaiting review.")
    median_review = pulls["first_review_latency"]["median_hours"]
    if median_review is not None and median_review > 168:
        load += 15
        signals.append("Median first review over a week suggests review fatigue or absence.")
    level = "high" if load >= 60 else "moderate" if load >= 30 else "low"
    return {"load_score": min(load, 100), "level": level, "signals": signals,
            "note": "Heuristic only — use it to start a conversation, not to label people."}


def risk_flags(snapshot: dict[str, Any], analysis: dict[str, Any]) -> list[dict[str, Any]]:
    """Evaluate all risk rules; return flags sorted by severity."""
    m = analysis["metrics"]
    flags: list[dict[str, Any]] = []
    if m["contributors"]["bus_factor"] <= 1:
        flags.append(_flag("single_point_of_failure", "critical",
                           f"Bus factor {m['contributors']['bus_factor']}; top share "
                           f"{m['contributors']['top_contributor_share']:.0%}."))
    median_review = m["pull_requests"]["first_review_latency"]["median_hours"]
    if median_review is not None and median_review > 72:
        flags.append(_flag("review_bottleneck",
                           "high" if median_review > 168 else "medium",
                           f"Median first review {median_review:.0f}h."))
    if m["issues"]["stale_ratio"] > 0.3 and m["issues"]["open"]:
        flags.append(_flag("stale_backlog", "medium",
                           f"{m['issues']['stale_open']}/{m['issues']['open']} open issues stale."))
    if m["releases"]["total"] == 0 or (m["releases"]["days_since_latest"] or 0) > 365:
        flags.append(_flag("release_stagnation", "medium",
                           f"{m['releases']['total']} releases; latest "
                           f"{m['releases']['days_since_latest']} days ago."))
    if not m["license_security"]["signals"]["has_oss_license"]:
        flags.append(_flag("license_risk", "high",
                           f"License detected: {m['license_security']['license_spdx'] or 'none'}."))
    if m["license_security"]["signals_present"] <= 2:
        flags.append(_flag("security_posture", "high",
                           f"Only {m['license_security']['signals_present']}/"
                           f"{m['license_security']['signals_total']} hygiene signals present."))
    burnout = burnout_signals(snapshot, analysis)
    if burnout["level"] in ("moderate", "high"):
        flags.append(_flag("maintainer_overload",
                           "high" if burnout["level"] == "high" else "medium",
                           "; ".join(burnout["signals"])))
    deps = dependency_risk(snapshot)
    if deps["total"] and deps["score"] < 70:
        flags.append(_flag("dependency_risk", "medium",
                           f"Outdated: {deps['outdated'] or 'none'}; copyleft: "
                           f"{deps['copyleft'] or 'none'}; unknown license: "
                           f"{deps['unknown_license'] or 'none'}."))
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    return sorted(flags, key=lambda f: order.get(f["severity"], 9))


# --------------------------------------------------------------------------- #
# Benchmark vs sample cohort (illustrative, clearly labelled)
# --------------------------------------------------------------------------- #
# Synthetic reference distribution for demonstration.  Real deployments should
# replace this with a measured cohort; the report labels it as a sample.
SAMPLE_COHORT_SCORES = [28, 35, 41, 44, 47, 50, 52, 55, 57, 59, 61, 63, 65,
                        67, 69, 71, 73, 75, 77, 79, 81, 83, 86, 89, 93]


def benchmark(score: float, cohort: Sequence[float] = SAMPLE_COHORT_SCORES) -> dict[str, Any]:
    """Percentile of ``score`` within a cohort, with cohort summary stats."""
    if not cohort:
        return {"percentile": None}
    below = sum(1 for s in cohort if s < score)
    equal = sum(1 for s in cohort if s == score)
    pct = round(100 * (below + 0.5 * equal) / len(cohort), 1)
    return {
        "percentile": pct,
        "cohort_size": len(cohort),
        "cohort_median": statistics.median(cohort),
        "cohort_p25": percentile(cohort, 25),
        "cohort_p75": percentile(cohort, 75),
        "cohort": "synthetic sample cohort (illustrative, not measured ecosystem data)",
        "interpretation": f"Healthier than ~{pct:.0f}% of the sample cohort.",
    }


# --------------------------------------------------------------------------- #
# What-if simulator
# --------------------------------------------------------------------------- #
SCENARIOS: dict[str, str] = {
    "add_co_maintainer": "Add a co-maintainer doing 30% of current top-contributor work",
    "triage_stale_issues": "Close/triage all stale open issues",
    "halve_review_time": "Halve median time to first review",
    "ship_release": "Ship a release today",
    "add_security_basics": "Add LICENSE, SECURITY.md, CODEOWNERS, Dependabot, branch protection",
    "grow_contributors": "Add five new contributors with 5% share each",
}


def apply_scenario(snapshot: dict[str, Any], scenario: str,
                   now: Optional[datetime] = None) -> dict[str, Any]:
    """Return a modified copy of ``snapshot`` with ``scenario`` applied."""
    now = now or datetime.now(timezone.utc)
    snap = copy.deepcopy(snapshot)
    if scenario == "add_co_maintainer":
        top = max((c.get("contributions", 0) for c in snap.get("contributors") or []),
                  default=100)
        snap.setdefault("contributors", []).append(
            {"login": "new-co-maintainer", "contributions": int(top * 0.6)})
    elif scenario == "grow_contributors":
        total = sum(c.get("contributions", 0) for c in snap.get("contributors") or []) or 100
        for i in range(5):
            snap.setdefault("contributors", []).append(
                {"login": f"new-contributor-{i+1}", "contributions": int(total * 0.05)})
    elif scenario == "triage_stale_issues":
        for issue in snap.get("issues") or []:
            if issue.get("state") == "open":
                issue["updated_at"] = now.isoformat()
    elif scenario == "halve_review_time":
        from .metrics import parse_ts
        for pr in snap.get("pull_requests") or []:
            created, review = parse_ts(pr.get("created_at")), parse_ts(pr.get("first_review_at"))
            if created and review:
                pr["first_review_at"] = (created + (review - created) / 2).isoformat()
    elif scenario == "ship_release":
        snap.setdefault("releases", []).append(
            {"tag_name": "vNext", "published_at": now.isoformat()})
    elif scenario == "add_security_basics":
        snap.setdefault("security", {}).update({
            "has_security_policy": True, "has_codeowners": True,
            "has_dependabot": True, "branch_protection": True,
            "has_contributing_guide": True, "has_code_of_conduct": True,
        })
        repo = snap.setdefault("repository", {})
        if not repo.get("license_spdx"):
            repo["license_spdx"] = "MIT"
    else:
        raise ValueError(f"Unknown scenario {scenario!r}. Known: {sorted(SCENARIOS)}")
    return snap


def simulate(snapshot: dict[str, Any], scenarios: Optional[Sequence[str]] = None,
             now: Optional[datetime] = None) -> list[dict[str, Any]]:
    """Score each what-if scenario against the current baseline."""
    now = now or datetime.now(timezone.utc)
    baseline = analyze_snapshot(snapshot, now=now)["composite_score"]
    results = []
    for name in scenarios or list(SCENARIOS):
        modified = apply_scenario(snapshot, name, now=now)
        score = analyze_snapshot(modified, now=now)["composite_score"]
        results.append({"scenario": name, "description": SCENARIOS[name],
                        "baseline_score": baseline, "projected_score": score,
                        "delta": round(score - baseline, 1)})
    return sorted(results, key=lambda r: r["delta"], reverse=True)


# --------------------------------------------------------------------------- #
# Plugin architecture
# --------------------------------------------------------------------------- #
CheckFn = Callable[[dict[str, Any], dict[str, Any]], Optional[dict[str, Any]]]
_REGISTRY: dict[str, CheckFn] = {}


def register_check(name: str) -> Callable[[CheckFn], CheckFn]:
    """Decorator registering a custom check.

    A check receives ``(snapshot, analysis)`` and returns ``None`` (pass) or a
    dict with at least ``severity`` and ``message``.
    """
    def decorator(fn: CheckFn) -> CheckFn:
        _REGISTRY[name] = fn
        return fn
    return decorator


def registered_checks() -> list[str]:
    """Names of all registered plugin checks."""
    return sorted(_REGISTRY)


def run_plugins(snapshot: dict[str, Any], analysis: dict[str, Any],
                names: Optional[Sequence[str]] = None) -> list[dict[str, Any]]:
    """Run registered checks; a crashing plugin is reported, never fatal."""
    findings = []
    for name in names or registered_checks():
        fn = _REGISTRY.get(name)
        if fn is None:
            findings.append({"check": name, "severity": "low",
                             "message": "Plugin not found."})
            continue
        try:
            result = fn(snapshot, analysis)
        except Exception as exc:  # plugin isolation is the point
            findings.append({"check": name, "severity": "low",
                             "message": f"Plugin error: {exc}"})
            continue
        if result:
            findings.append({"check": name, **result})
    return findings


@register_check("readme_presence")
def _readme_check(snapshot: dict[str, Any], analysis: dict[str, Any]) -> Optional[dict[str, Any]]:
    if not (snapshot.get("repository") or {}).get("description"):
        return {"severity": "medium",
                "message": "Repository has no description; add one for discoverability."}
    return None


@register_check("archived_check")
def _archived_check(snapshot: dict[str, Any], analysis: dict[str, Any]) -> Optional[dict[str, Any]]:
    if analysis["metrics"]["activity"]["archived"]:
        return {"severity": "critical", "message": "Repository is archived."}
    return None


# --------------------------------------------------------------------------- #
# Extended analysis + JSON schema
# --------------------------------------------------------------------------- #
def analyze_extended(snapshot: dict[str, Any],
                     now: Optional[datetime] = None) -> dict[str, Any]:
    """Full analysis: core score plus statistics, risk, burnout, benchmark."""
    now = now or datetime.now(timezone.utc)
    analysis = analyze_snapshot(snapshot, now=now)
    contributors = [float(c.get("contributions", 0) or 0)
                    for c in snapshot.get("contributors") or []]
    analysis["statistics"] = {
        "contributions_distribution": distribution(contributors),
        "activity_trends": activity_trends(snapshot),
    }
    analysis["risk_flags"] = risk_flags(snapshot, analysis)
    analysis["burnout"] = burnout_signals(snapshot, analysis)
    analysis["dependency_risk"] = dependency_risk(snapshot)
    analysis["benchmark"] = benchmark(analysis["composite_score"])
    analysis["plugin_findings"] = run_plugins(snapshot, analysis)
    return analysis


def report_schema() -> dict[str, Any]:
    """JSON Schema (draft 2020-12 subset) describing the JSON report."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "oss-pulse report",
        "type": "object",
        "required": ["repository", "generated_at", "composite_score", "grade",
                     "breakdown", "metrics", "recommendations"],
        "properties": {
            "repository": {"type": "object",
                           "required": ["full_name"],
                           "properties": {"full_name": {"type": "string"}}},
            "generated_at": {"type": "string", "format": "date-time"},
            "composite_score": {"type": "number", "minimum": 0, "maximum": 100},
            "grade": {"type": "string", "enum": ["A", "B", "C", "D", "E", "F"]},
            "breakdown": {"type": "object",
                          "additionalProperties": {
                              "type": "object",
                              "required": ["score", "weight", "contribution", "explanation"],
                              "properties": {
                                  "score": {"type": "number", "minimum": 0, "maximum": 100},
                                  "weight": {"type": "number"},
                                  "contribution": {"type": "number"},
                                  "explanation": {"type": "string"},
                              }}},
            "metrics": {"type": "object"},
            "recommendations": {"type": "array", "items": {"type": "string"}},
            "risk_flags": {"type": "array", "items": {"type": "object"}},
            "benchmark": {"type": "object"},
        },
    }
