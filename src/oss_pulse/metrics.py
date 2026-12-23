"""Pure, testable health metrics for a repository snapshot.

A *snapshot* is a plain ``dict`` (see :mod:`oss_pulse.sample` for the shape),
so every function here works offline and can be unit-tested without network
access.  All scores are on a 0-100 scale and every sub-score ships with a
human-readable explanation, because a number a maintainer cannot interrogate
is a number a maintainer will ignore.
"""

from __future__ import annotations

import math
import statistics
from datetime import datetime, timezone
from typing import Any, Iterable, Optional, Sequence

Snapshot = dict[str, Any]


# --------------------------------------------------------------------------- #
# Small numeric helpers
# --------------------------------------------------------------------------- #
def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    """Clamp ``value`` into ``[low, high]``."""
    return max(low, min(high, value))


def parse_ts(value: Optional[str]) -> Optional[datetime]:
    """Parse an ISO-8601 timestamp (GitHub style, trailing ``Z``) to aware UTC."""
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def percentile(values: Sequence[float], pct: float) -> Optional[float]:
    """Return the ``pct``-th percentile (linear interpolation), or ``None``."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[int(rank)]
    frac = rank - low
    return ordered[low] * (1 - frac) + ordered[high] * frac


def latency_stats(hours: Sequence[float]) -> dict[str, Optional[float]]:
    """Summarise a list of durations in hours: count/mean/median/p90."""
    if not hours:
        return {"count": 0, "mean_hours": None, "median_hours": None, "p90_hours": None}
    return {
        "count": len(hours),
        "mean_hours": round(statistics.fmean(hours), 2),
        "median_hours": round(statistics.median(hours), 2),
        "p90_hours": round(percentile(hours, 90) or 0.0, 2),
    }


def _hours_between(start: Optional[str], end: Optional[str]) -> Optional[float]:
    a, b = parse_ts(start), parse_ts(end)
    if a is None or b is None or b < a:
        return None
    return (b - a).total_seconds() / 3600.0


# --------------------------------------------------------------------------- #
# Contributor concentration
# --------------------------------------------------------------------------- #
def contribution_shares(contributors: Iterable[dict[str, Any]]) -> list[float]:
    """Return each contributor's share of total contributions, descending."""
    counts = sorted(
        (float(c.get("contributions", 0) or 0) for c in contributors), reverse=True
    )
    total = sum(counts)
    if total <= 0:
        return []
    return [c / total for c in counts if c > 0]


def herfindahl_index(shares: Sequence[float]) -> float:
    """Herfindahl-Hirschman Index of concentration, in ``[0, 1]``.

    1.0 means a single contributor did everything; values near 0 mean work is
    spread evenly across many people.
    """
    return round(sum(s * s for s in shares), 6)


def gini_coefficient(values: Sequence[float]) -> float:
    """Gini coefficient of inequality for non-negative ``values``, in ``[0, 1]``."""
    data = sorted(float(v) for v in values if v >= 0)
    n = len(data)
    total = sum(data)
    if n == 0 or total == 0:
        return 0.0
    cumulative = sum((i + 1) * v for i, v in enumerate(data))
    return round((2 * cumulative) / (n * total) - (n + 1) / n, 6)


def bus_factor(shares: Sequence[float], threshold: float = 0.5) -> int:
    """Smallest number of top contributors covering ``threshold`` of all work.

    This is the classic "how many people can disappear before the project
    stalls" estimate.  Returns 0 when there are no contributions.
    """
    running = 0.0
    for i, share in enumerate(sorted(shares, reverse=True), start=1):
        running += share
        if running >= threshold:
            return i
    return len(shares)


def contributor_metrics(snapshot: Snapshot) -> dict[str, Any]:
    """Concentration metrics: bus factor, HHI, Gini, top-contributor share."""
    contributors = snapshot.get("contributors") or []
    shares = contribution_shares(contributors)
    counts = [float(c.get("contributions", 0) or 0) for c in contributors]
    return {
        "contributor_count": len([c for c in counts if c > 0]),
        "total_contributions": int(sum(counts)),
        "bus_factor": bus_factor(shares),
        "hhi": herfindahl_index(shares),
        "gini": gini_coefficient(counts),
        "top_contributor_share": round(shares[0], 4) if shares else 0.0,
        "top_3_share": round(sum(shares[:3]), 4),
    }


# --------------------------------------------------------------------------- #
# Issues, pull requests, reviews
# --------------------------------------------------------------------------- #
def issue_metrics(snapshot: Snapshot, now: Optional[datetime] = None,
                  stale_days: int = 90) -> dict[str, Any]:
    """Open/closed counts, close latency, and stale-issue detection."""
    now = now or datetime.now(timezone.utc)
    issues = [i for i in (snapshot.get("issues") or []) if not i.get("is_pull_request")]
    open_issues = [i for i in issues if i.get("state") == "open"]
    closed = [i for i in issues if i.get("state") == "closed"]
    latencies = [
        h for i in closed
        if (h := _hours_between(i.get("created_at"), i.get("closed_at"))) is not None
    ]
    stale = []
    for issue in open_issues:
        updated = parse_ts(issue.get("updated_at") or issue.get("created_at"))
        if updated and (now - updated).days >= stale_days:
            stale.append(issue.get("number"))
    return {
        "total": len(issues),
        "open": len(open_issues),
        "closed": len(closed),
        "close_rate": round(len(closed) / len(issues), 4) if issues else None,
        "stale_open": len(stale),
        "stale_issue_numbers": stale,
        "stale_ratio": round(len(stale) / len(open_issues), 4) if open_issues else 0.0,
        "close_latency": latency_stats(latencies),
    }


def pull_request_metrics(snapshot: Snapshot) -> dict[str, Any]:
    """Merge rate, merge latency, and review responsiveness for PRs."""
    pulls = snapshot.get("pull_requests") or []
    merged = [p for p in pulls if p.get("merged_at")]
    closed_unmerged = [p for p in pulls if p.get("state") == "closed" and not p.get("merged_at")]
    open_prs = [p for p in pulls if p.get("state") == "open"]
    merge_latencies = [
        h for p in merged
        if (h := _hours_between(p.get("created_at"), p.get("merged_at"))) is not None
    ]
    review_latencies = [
        h for p in pulls
        if (h := _hours_between(p.get("created_at"), p.get("first_review_at"))) is not None
    ]
    decided = len(merged) + len(closed_unmerged)
    return {
        "total": len(pulls),
        "open": len(open_prs),
        "merged": len(merged),
        "closed_unmerged": len(closed_unmerged),
        "merge_rate": round(len(merged) / decided, 4) if decided else None,
        "merge_latency": latency_stats(merge_latencies),
        "reviewed_ratio": round(len(review_latencies) / len(pulls), 4) if pulls else None,
        "first_review_latency": latency_stats(review_latencies),
    }


# --------------------------------------------------------------------------- #
# Releases, license, security, activity
# --------------------------------------------------------------------------- #
def release_metrics(snapshot: Snapshot, now: Optional[datetime] = None) -> dict[str, Any]:
    """Release cadence: count, median gap between releases, recency."""
    now = now or datetime.now(timezone.utc)
    dates = sorted(
        d for r in (snapshot.get("releases") or [])
        if (d := parse_ts(r.get("published_at") or r.get("created_at"))) is not None
    )
    gaps = [
        (b - a).total_seconds() / 86400.0 for a, b in zip(dates, dates[1:])
    ]
    last_year = [d for d in dates if (now - d).days <= 365]
    return {
        "total": len(dates),
        "releases_last_365d": len(last_year),
        "median_gap_days": round(statistics.median(gaps), 2) if gaps else None,
        "days_since_latest": (now - dates[-1]).days if dates else None,
        "latest_release_at": dates[-1].isoformat() if dates else None,
    }


# Licenses that are OSI-approved and commonly recognised; absence of a license
# means "all rights reserved" by default, which blocks reuse.
KNOWN_OSS_LICENSES = {
    "MIT", "Apache-2.0", "GPL-2.0", "GPL-3.0", "LGPL-2.1", "LGPL-3.0",
    "BSD-2-Clause", "BSD-3-Clause", "MPL-2.0", "ISC", "Unlicense",
    "AGPL-3.0", "EPL-2.0", "0BSD",
}


def license_security_metrics(snapshot: Snapshot) -> dict[str, Any]:
    """License clarity plus basic repository hygiene / security signals."""
    repo = snapshot.get("repository") or {}
    security = snapshot.get("security") or {}
    license_id = repo.get("license_spdx") or (repo.get("license") or {}).get("spdx_id")
    signals = {
        "has_oss_license": license_id in KNOWN_OSS_LICENSES,
        "has_security_policy": bool(security.get("has_security_policy")),
        "has_codeowners": bool(security.get("has_codeowners")),
        "has_dependabot": bool(security.get("has_dependabot")),
        "branch_protection": bool(security.get("branch_protection")),
        "has_contributing_guide": bool(security.get("has_contributing_guide")),
        "has_code_of_conduct": bool(security.get("has_code_of_conduct")),
    }
    return {
        "license_spdx": license_id,
        "signals": signals,
        "signals_present": sum(signals.values()),
        "signals_total": len(signals),
    }


def activity_metrics(snapshot: Snapshot, now: Optional[datetime] = None) -> dict[str, Any]:
    """Recency of the last push and basic popularity context (not scored heavily)."""
    now = now or datetime.now(timezone.utc)
    repo = snapshot.get("repository") or {}
    pushed = parse_ts(repo.get("pushed_at"))
    created = parse_ts(repo.get("created_at"))
    return {
        "stars": repo.get("stargazers_count", 0),
        "forks": repo.get("forks_count", 0),
        "open_issues_count": repo.get("open_issues_count"),
        "age_days": (now - created).days if created else None,
        "days_since_push": (now - pushed).days if pushed else None,
        "archived": bool(repo.get("archived")),
        "default_branch": repo.get("default_branch"),
    }


# --------------------------------------------------------------------------- #
# Composite, explainable score
# --------------------------------------------------------------------------- #
def _score_contributors(m: dict[str, Any]) -> tuple[float, str]:
    if m["contributor_count"] == 0:
        return 0.0, "No contributor data: bus factor is effectively zero."
    # HHI 0.05 (very diffuse) -> 100; HHI 0.5+ (one dominant author) -> ~0.
    hhi_score = _clamp(100 * (0.5 - m["hhi"]) / 0.45)
    bf_score = _clamp(m["bus_factor"] / 5 * 100)
    score = round(0.6 * hhi_score + 0.4 * bf_score, 1)
    return score, (
        f"Bus factor {m['bus_factor']}, HHI {m['hhi']:.3f}, Gini {m['gini']:.3f}; "
        f"top contributor holds {m['top_contributor_share']:.0%} of contributions "
        f"across {m['contributor_count']} contributors."
    )


def _score_responsiveness(pr: dict[str, Any]) -> tuple[float, str]:
    median = pr["first_review_latency"]["median_hours"]
    reviewed = pr["reviewed_ratio"]
    if median is None or reviewed is None:
        return 40.0, "No review timestamps available; scored neutrally at 40."
    # Median first review <= 4h -> 100; >= 14 days -> 0 (log scale).
    latency_score = _clamp(100 * (1 - math.log10(max(median, 1) / 4) / math.log10(336 / 4))) \
        if median > 4 else 100.0
    score = round(0.7 * latency_score + 0.3 * reviewed * 100, 1)
    return score, (
        f"Median time to first review {median:.1f}h "
        f"(p90 {pr['first_review_latency']['p90_hours']}h); "
        f"{reviewed:.0%} of PRs received a review."
    )


def _score_issues(m: dict[str, Any]) -> tuple[float, str]:
    if m["total"] == 0:
        return 60.0, "No issues in snapshot; scored neutrally at 60."
    close = (m["close_rate"] or 0) * 100
    stale_penalty = m["stale_ratio"] * 60
    score = round(_clamp(0.7 * close + 30 - stale_penalty), 1)
    return score, (
        f"{m['closed']}/{m['total']} issues closed ({(m['close_rate'] or 0):.0%}); "
        f"{m['stale_open']} of {m['open']} open issues are stale (90+ days untouched)."
    )


def _score_pull_requests(pr: dict[str, Any]) -> tuple[float, str]:
    if pr["total"] == 0:
        return 50.0, "No pull requests in snapshot; scored neutrally at 50."
    merge_rate = (pr["merge_rate"] or 0) * 100
    median = pr["merge_latency"]["median_hours"]
    speed = 50.0 if median is None else _clamp(100 - math.log10(max(median, 1)) * 35)
    score = round(0.6 * merge_rate + 0.4 * speed, 1)
    return score, (
        f"{pr['merged']} merged, {pr['closed_unmerged']} closed unmerged, "
        f"{pr['open']} open; median merge time "
        f"{median if median is not None else 'n/a'}h."
    )


def _score_releases(m: dict[str, Any]) -> tuple[float, str]:
    if m["total"] == 0:
        return 20.0, "No releases found; users cannot pin a known-good version."
    recency = m["days_since_latest"]
    recency_score = 100.0 if recency is not None and recency <= 90 else \
        70.0 if recency is not None and recency <= 365 else 30.0
    cadence_score = _clamp(m["releases_last_365d"] / 6 * 100)
    score = round(0.5 * recency_score + 0.5 * cadence_score, 1)
    return score, (
        f"{m['total']} releases, {m['releases_last_365d']} in the last year, "
        f"median gap {m['median_gap_days']} days, latest {recency} days ago."
    )


def _score_security(m: dict[str, Any]) -> tuple[float, str]:
    score = round(m["signals_present"] / m["signals_total"] * 100, 1)
    present = [k.replace("has_", "").replace("_", " ")
               for k, v in m["signals"].items() if v]
    missing = [k.replace("has_", "").replace("_", " ")
               for k, v in m["signals"].items() if not v]
    return score, (
        f"License: {m['license_spdx'] or 'none detected'}. "
        f"Present: {', '.join(present) or 'none'}. "
        f"Missing: {', '.join(missing) or 'none'}."
    )


def _score_activity(m: dict[str, Any]) -> tuple[float, str]:
    if m["archived"]:
        return 0.0, "Repository is archived."
    days = m["days_since_push"]
    if days is None:
        return 40.0, "No push timestamp available; scored neutrally at 40."
    score = 100.0 if days <= 30 else 80.0 if days <= 90 else \
        55.0 if days <= 365 else 25.0 if days <= 730 else 10.0
    return score, f"Last push {days} days ago; {m['stars']} stars, {m['forks']} forks."


WEIGHTS = {
    "contributor_diversity": 0.20,
    "review_responsiveness": 0.20,
    "issue_health": 0.15,
    "pr_throughput": 0.15,
    "release_cadence": 0.10,
    "license_security": 0.10,
    "activity": 0.10,
}


def grade_for(score: float) -> str:
    """Letter grade for a composite score."""
    for cutoff, grade in [(90, "A"), (80, "B"), (70, "C"), (60, "D"), (50, "E")]:
        if score >= cutoff:
            return grade
    return "F"


def analyze_snapshot(snapshot: Snapshot, now: Optional[datetime] = None) -> dict[str, Any]:
    """Compute all metrics and the explainable composite score for a snapshot.

    Returns a JSON-serialisable dict with raw metrics, per-dimension scores
    (each with weight, contribution, and explanation), the composite score,
    a letter grade, and actionable recommendations.
    """
    now = now or datetime.now(timezone.utc)
    contributors = contributor_metrics(snapshot)
    issues = issue_metrics(snapshot, now=now)
    pulls = pull_request_metrics(snapshot)
    releases = release_metrics(snapshot, now=now)
    security = license_security_metrics(snapshot)
    activity = activity_metrics(snapshot, now=now)

    scored = {
        "contributor_diversity": _score_contributors(contributors),
        "review_responsiveness": _score_responsiveness(pulls),
        "issue_health": _score_issues(issues),
        "pr_throughput": _score_pull_requests(pulls),
        "release_cadence": _score_releases(releases),
        "license_security": _score_security(security),
        "activity": _score_activity(activity),
    }
    breakdown = {
        name: {
            "score": score,
            "weight": WEIGHTS[name],
            "contribution": round(score * WEIGHTS[name], 2),
            "explanation": explanation,
        }
        for name, (score, explanation) in scored.items()
    }
    composite = round(sum(b["contribution"] for b in breakdown.values()), 1)
    repo = snapshot.get("repository") or {}

    return {
        "repository": {
            "full_name": repo.get("full_name") or repo.get("name") or "unknown",
            "description": repo.get("description"),
            "html_url": repo.get("html_url"),
            "language": repo.get("language"),
        },
        "generated_at": now.isoformat(),
        "composite_score": composite,
        "grade": grade_for(composite),
        "breakdown": breakdown,
        "metrics": {
            "contributors": contributors,
            "issues": issues,
            "pull_requests": pulls,
            "releases": releases,
            "license_security": security,
            "activity": activity,
        },
        "recommendations": _recommendations(contributors, issues, pulls, releases, security),
    }


def _recommendations(contributors: dict[str, Any], issues: dict[str, Any],
                     pulls: dict[str, Any], releases: dict[str, Any],
                     security: dict[str, Any]) -> list[str]:
    """Turn weak signals into concrete next steps for the maintainer."""
    tips: list[str] = []
    if contributors["bus_factor"] <= 1:
        tips.append("Bus factor is 1: recruit a co-maintainer and document release "
                    "and triage processes so the project survives one absence.")
    if contributors["top_contributor_share"] > 0.6:
        tips.append("One contributor holds over 60% of contributions: label "
                    "good-first-issues and review external PRs promptly to spread ownership.")
    if issues["stale_open"]:
        tips.append(f"Triage {issues['stale_open']} stale open issue(s): close, "
                    "relabel, or comment with next steps.")
    median_review = pulls["first_review_latency"]["median_hours"]
    if median_review is not None and median_review > 72:
        tips.append("Median first review exceeds 3 days: add CODEOWNERS, a review "
                    "rota, or an auto-reply setting expectations.")
    if releases["total"] == 0:
        tips.append("Cut a first tagged release so users can pin a known-good version.")
    elif (releases["days_since_latest"] or 0) > 365:
        tips.append("No release in over a year: ship accumulated fixes or state "
                    "maintenance status in the README.")
    if not security["signals"]["has_oss_license"]:
        tips.append("Add an OSI-approved LICENSE file; without one the code is "
                    "all-rights-reserved by default.")
    if not security["signals"]["has_security_policy"]:
        tips.append("Add SECURITY.md so vulnerabilities are reported privately.")
    if not security["signals"]["has_contributing_guide"]:
        tips.append("Add CONTRIBUTING.md with setup and PR guidelines to lower "
                    "the barrier for new contributors.")
    if not tips:
        tips.append("No major risks detected. Keep review latency low and releases regular.")
    return tips
