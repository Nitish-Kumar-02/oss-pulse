"""GitHub REST client using only the standard library.

Supports an optional token from the ``GITHUB_TOKEN`` environment variable
(never required for public repositories, but it raises rate limits), on-disk
JSON caching with a TTL, and pagination caps so a huge repository cannot make
the tool run forever.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

API_ROOT = "https://api.github.com"
USER_AGENT = "oss-pulse/0.1.0 (+https://github.com/Nitish-Kumar-02/oss-pulse)"


class GitHubError(RuntimeError):
    """Raised when the GitHub API cannot be read."""


class DiskCache:
    """Tiny JSON file cache keyed by URL hash, with a time-to-live."""

    def __init__(self, directory: str | Path, ttl_seconds: int = 3600) -> None:
        self.directory = Path(directory)
        self.ttl = ttl_seconds

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode()).hexdigest()[:24]
        return self.directory / f"{digest}.json"

    def get(self, key: str) -> Optional[Any]:
        """Return cached value if present and fresh, else ``None``."""
        path = self._path(key)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if time.time() - float(payload.get("cached_at", 0)) > self.ttl:
            return None
        return payload.get("value")

    def put(self, key: str, value: Any) -> None:
        """Store ``value`` under ``key`` (best effort; cache failures are ignored)."""
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            self._path(key).write_text(
                json.dumps({"cached_at": time.time(), "value": value}),
                encoding="utf-8",
            )
        except OSError:
            pass


class GitHubClient:
    """Minimal read-only GitHub REST client."""

    def __init__(self, token: Optional[str] = None,
                 cache: Optional[DiskCache] = None,
                 opener: Optional[Callable[..., Any]] = None,
                 timeout: float = 20.0) -> None:
        self.token = token if token is not None else os.environ.get("GITHUB_TOKEN")
        self.cache = cache
        self._opener = opener or urllib.request.urlopen
        self.timeout = timeout

    def get_json(self, path: str) -> Any:
        """GET ``path`` (relative to the API root) and return parsed JSON."""
        url = path if path.startswith("http") else f"{API_ROOT}{path}"
        if self.cache is not None:
            hit = self.cache.get(url)
            if hit is not None:
                return hit
        headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(url, headers=headers)
        try:
            with self._opener(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            hint = " (rate limit? set GITHUB_TOKEN)" if exc.code in (403, 429) else ""
            raise GitHubError(f"GitHub API {exc.code} for {url}{hint}") from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise GitHubError(f"Could not read {url}: {exc}") from exc
        if self.cache is not None:
            self.cache.put(url, data)
        return data

    def _paged(self, path: str, max_pages: int = 3) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        sep = "&" if "?" in path else "?"
        for page in range(1, max_pages + 1):
            batch = self.get_json(f"{path}{sep}per_page=100&page={page}")
            if not isinstance(batch, list) or not batch:
                break
            items.extend(batch)
            if len(batch) < 100:
                break
        return items

    def fetch_snapshot(self, owner: str, repo: str) -> dict[str, Any]:
        """Fetch and normalise everything the metrics engine needs."""
        base = f"/repos/{owner}/{repo}"
        repository = self.get_json(base)
        contributors = self._paged(f"{base}/contributors")
        raw_issues = self._paged(f"{base}/issues?state=all")
        raw_pulls = self._paged(f"{base}/pulls?state=all")
        releases = self._paged(f"{base}/releases", max_pages=2)

        issues = [{
            "number": i.get("number"), "state": i.get("state"),
            "created_at": i.get("created_at"), "closed_at": i.get("closed_at"),
            "updated_at": i.get("updated_at"),
            "labels": [lbl.get("name") for lbl in i.get("labels") or []],
            "comments": i.get("comments", 0),
            "is_pull_request": "pull_request" in i,
        } for i in raw_issues]
        pulls = [{
            "number": p.get("number"), "state": p.get("state"),
            "created_at": p.get("created_at"), "merged_at": p.get("merged_at"),
            # The list endpoint has no review timestamps; responsiveness is
            # scored neutrally unless a richer snapshot supplies them.
            "first_review_at": None,
            "author": (p.get("user") or {}).get("login"),
        } for p in raw_pulls]
        return {
            "repository": {
                "full_name": repository.get("full_name"),
                "name": repository.get("name"),
                "description": repository.get("description"),
                "html_url": repository.get("html_url"),
                "language": repository.get("language"),
                "stargazers_count": repository.get("stargazers_count", 0),
                "forks_count": repository.get("forks_count", 0),
                "open_issues_count": repository.get("open_issues_count"),
                "created_at": repository.get("created_at"),
                "pushed_at": repository.get("pushed_at"),
                "archived": repository.get("archived", False),
                "default_branch": repository.get("default_branch"),
                "license_spdx": (repository.get("license") or {}).get("spdx_id"),
            },
            "contributors": [
                {"login": c.get("login"), "contributions": c.get("contributions", 0)}
                for c in contributors
            ],
            "issues": issues,
            "pull_requests": pulls,
            "releases": [
                {"tag_name": r.get("tag_name"), "published_at": r.get("published_at")}
                for r in releases
            ],
            # Hygiene files need extra API calls; unknown is reported as absent
            # rather than guessed.  Offline snapshots can supply real values.
            "security": {},
            "dependencies": [],
            "activity_series": [],
        }
