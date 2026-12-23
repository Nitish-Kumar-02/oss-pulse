"""Bundled offline demo snapshot.

This is synthetic, illustrative data for a fictional project.  It exists so
anyone can run ``oss-pulse demo`` with no network and no token and see a full
report.  It does not describe a real repository or real users.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def sample_snapshot(now: datetime | None = None) -> dict[str, Any]:
    """Return a deterministic synthetic snapshot anchored at ``now``."""
    now = now or datetime.now(timezone.utc)

    def ts(days_ago: float) -> str:
        return (now - timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")

    contributors = [
        {"login": "maintainer-a", "contributions": 420},
        {"login": "maintainer-b", "contributions": 260},
        {"login": "contributor-c", "contributions": 140},
        {"login": "contributor-d", "contributions": 80},
        {"login": "contributor-e", "contributions": 45},
        {"login": "contributor-f", "contributions": 30},
        {"login": "contributor-g", "contributions": 18},
        {"login": "contributor-h", "contributions": 9},
    ]
    issues = []
    for i in range(1, 41):
        created = 200 - i * 4
        closed = i % 4 != 0
        issues.append({
            "number": i, "state": "closed" if closed else "open",
            "created_at": ts(created),
            "closed_at": ts(max(created - (i % 9 + 1), 1)) if closed else None,
            "updated_at": ts(120 if i in (4, 8) else max(created - 2, 1)),
            "labels": ["bug"] if i % 3 else ["enhancement"], "comments": i % 7,
        })
    pulls = []
    for i in range(1, 31):
        created = 180 - i * 5
        merged = i % 5 != 0
        pulls.append({
            "number": 100 + i, "state": "closed" if i < 28 else "open",
            "created_at": ts(created),
            "merged_at": ts(max(created - (i % 6 + 1) * 0.5, 1)) if merged and i < 28 else None,
            "first_review_at": ts(max(created - (i % 4 + 1) * 0.25, 1)),
            "reviews": 1 + i % 3, "author": contributors[i % len(contributors)]["login"],
        })
    releases = [{"tag_name": f"v0.{i}.0", "published_at": ts(360 - i * 45)}
                for i in range(1, 9)]
    return {
        "repository": {
            "full_name": "example/oss-pulse-demo", "name": "oss-pulse-demo",
            "description": "Synthetic demo repository (not a real project)",
            "html_url": "https://github.com/example/oss-pulse-demo",
            "language": "Python", "stargazers_count": 128, "forks_count": 17,
            "open_issues_count": 10, "created_at": ts(720), "pushed_at": ts(3),
            "archived": False, "default_branch": "main", "license_spdx": "MIT",
        },
        "contributors": contributors,
        "issues": issues,
        "pull_requests": pulls,
        "releases": releases,
        "security": {
            "has_security_policy": True, "has_codeowners": True,
            "has_dependabot": True, "branch_protection": True,
            "has_contributing_guide": True, "has_code_of_conduct": False,
        },
        "dependencies": [
            {"name": "requests", "license": "Apache-2.0", "outdated": False},
            {"name": "pyyaml", "license": "MIT", "outdated": True},
            {"name": "legacy-lib", "license": "GPL-3.0", "outdated": True},
        ],
        "activity_series": [
            {"month": f"2026-{m:02d}", "commits": 20 + m * 3, "issues_opened": 5 + m,
             "prs_merged": 4 + m} for m in range(1, 13)
        ],
    }
