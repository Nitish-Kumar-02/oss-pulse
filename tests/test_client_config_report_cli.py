"""Tests for the GitHub client, cache, config, reports, and CLI."""

import io
import json
from datetime import datetime, timezone

import pytest

from oss_pulse.advanced import analyze_extended
from oss_pulse.cli import build_parser, main
from oss_pulse.client import DiskCache, GitHubClient, GitHubError
from oss_pulse.config import load_config
from oss_pulse.report import to_html, to_json, to_markdown
from oss_pulse.sample import sample_snapshot

NOW = datetime(2026, 12, 23, tzinfo=timezone.utc)


class FakeResponse:
    def __init__(self, payload):
        self._data = json.dumps(payload).encode()

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_disk_cache_roundtrip_and_expiry(tmp_path):
    cache = DiskCache(tmp_path, ttl_seconds=3600)
    cache.put("https://api.github.com/x", {"a": 1})
    assert cache.get("https://api.github.com/x") == {"a": 1}
    expired = DiskCache(tmp_path, ttl_seconds=-1)
    assert expired.get("https://api.github.com/x") is None
    assert cache.get("https://api.github.com/missing") is None


def test_client_uses_cache_and_token_header(tmp_path):
    seen = {}

    def opener(request, timeout=None):
        seen["auth"] = request.headers.get("Authorization")
        return FakeResponse({"ok": True})

    cache = DiskCache(tmp_path)
    client = GitHubClient(token="secret", cache=cache, opener=opener)
    assert client.get_json("/repos/a/b") == {"ok": True}
    assert seen["auth"] == "Bearer secret"
    # Second call served from cache even if opener would fail.
    client2 = GitHubClient(cache=cache, opener=lambda *a, **k: (_ for _ in ()).throw(OSError()))
    assert client2.get_json("/repos/a/b") == {"ok": True}


def test_client_http_error_wrapped():
    import urllib.error

    def opener(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, 404, "not found", {}, None)

    with pytest.raises(GitHubError):
        GitHubClient(token=None, opener=opener).get_json("/repos/no/no")


def test_client_fetch_snapshot_normalises():
    payloads = {
        "/repos/o/r": {"full_name": "o/r", "name": "r", "license": {"spdx_id": "MIT"},
                       "stargazers_count": 3, "forks_count": 1},
        "/repos/o/r/contributors": [{"login": "a", "contributions": 5}],
        "/repos/o/r/issues": [{"number": 1, "state": "open", "labels": [{"name": "bug"}]}],
        "/repos/o/r/pulls": [{"number": 2, "state": "open", "user": {"login": "a"}}],
        "/repos/o/r/releases": [{"tag_name": "v1", "published_at": "2026-01-01T00:00:00Z"}],
    }

    def opener(request, timeout=None):
        path = request.full_url.replace("https://api.github.com", "").split("?")[0]
        return FakeResponse(payloads[path])

    snap = GitHubClient(token=None, opener=opener).fetch_snapshot("o", "r")
    assert snap["repository"]["license_spdx"] == "MIT"
    assert snap["contributors"][0]["login"] == "a"
    assert snap["issues"][0]["labels"] == ["bug"]
    assert snap["releases"][0]["tag_name"] == "v1"


def test_config_toml(tmp_path, monkeypatch):
    cfg = tmp_path / "oss-pulse.toml"
    cfg.write_text('[oss-pulse]\nformat = "html"\nfail-under = 55\n', encoding="utf-8")
    config = load_config(cfg)
    assert config["format"] == "html"
    assert config["fail_under"] == 55
    assert config["stale_days"] == 90  # default preserved


def test_config_json_and_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert load_config()["format"] == "markdown"
    (tmp_path / "oss-pulse.json").write_text('{"format": "json"}', encoding="utf-8")
    assert load_config()["format"] == "json"


def test_markdown_report_contents():
    snap = sample_snapshot(NOW)
    md = to_markdown(analyze_extended(snap, now=NOW), snap)
    assert "Composite score" in md
    assert "bus factor" in md.lower()
    assert "What-if simulator" in md
    assert "Recommendations" in md


def test_html_dashboard_self_contained():
    snap = sample_snapshot(NOW)
    page = to_html(analyze_extended(snap, now=NOW), snap)
    assert page.startswith("<!DOCTYPE html>")
    assert "<svg" in page
    assert "http://" not in page.replace("https://github.com/example", "")
    assert "<script" not in page  # no JS needed


def test_html_escapes_repo_text():
    snap = sample_snapshot(NOW)
    snap["repository"]["description"] = "<script>alert(1)</script>"
    page = to_html(analyze_extended(snap, now=NOW), snap)
    assert "<script>alert" not in page
    assert "&lt;script&gt;" in page


def test_json_report_roundtrip():
    snap = sample_snapshot(NOW)
    data = json.loads(to_json(analyze_extended(snap, now=NOW)))
    assert data["repository"]["full_name"] == "example/oss-pulse-demo"
    assert 0 <= data["composite_score"] <= 100


def test_cli_demo_markdown(capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "OSS Pulse" in out and "Composite score" in out


def test_cli_demo_json_and_fail_under(capsys):
    assert main(["demo", "--format", "json"]) == 0
    json.loads(capsys.readouterr().out)
    assert main(["demo", "--fail-under", "101"]) == 1
    assert main(["demo", "--fail-under", "0"]) == 0


def test_cli_simulate_demo(capsys):
    assert main(["simulate", "--demo"]) == 0
    assert "add_co_maintainer" in capsys.readouterr().out


def test_cli_schema(capsys):
    assert main(["schema"]) == 0
    schema = json.loads(capsys.readouterr().out)
    assert schema["title"] == "oss-pulse report"


def test_cli_output_file(tmp_path):
    target = tmp_path / "report.html"
    assert main(["demo", "--format", "html", "-o", str(target)]) == 0
    assert "<svg" in target.read_text(encoding="utf-8")


def test_cli_bad_repository_name(capsys):
    assert main(["analyze", "no-slash"]) == 2


def test_parser_requires_command():
    with pytest.raises(SystemExit):
        build_parser().parse_args([])
