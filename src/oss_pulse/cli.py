"""Command-line interface for oss-pulse.

Examples::

    oss-pulse demo --format html --output report.html
    oss-pulse analyze psf/requests --format markdown
    oss-pulse analyze owner/repo --format json --fail-under 60
    oss-pulse simulate --demo
    oss-pulse schema
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

from . import __version__
from .advanced import SCENARIOS, analyze_extended, report_schema, simulate
from .client import DiskCache, GitHubClient, GitHubError
from .config import load_config
from .report import to_html, to_json, to_markdown
from .sample import sample_snapshot

FORMATS = ("markdown", "html", "json")


def build_parser() -> argparse.ArgumentParser:
    """Build the argparse parser (kept separate for testing)."""
    parser = argparse.ArgumentParser(
        prog="oss-pulse",
        description="Explainable GitHub repository health analysis for maintainers.")
    parser.add_argument("--version", action="version", version=f"oss-pulse {__version__}")
    parser.add_argument("--config", help="Path to oss-pulse.toml/.json config file")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--format", choices=FORMATS, default=None,
                       help="Report format (default: markdown, or config value)")
        p.add_argument("--output", "-o", help="Write report to this file instead of stdout")
        p.add_argument("--fail-under", type=float, default=None,
                       help="Exit 1 if composite score is below this (CI gate)")

    analyze = sub.add_parser("analyze", help="Analyse a GitHub repository (owner/repo)")
    analyze.add_argument("repository", help="Repository as owner/name")
    analyze.add_argument("--cache-dir", help="Cache API responses in this directory")
    common(analyze)

    demo = sub.add_parser("demo", help="Analyse bundled synthetic demo data (offline)")
    common(demo)

    sim = sub.add_parser("simulate", help="Run what-if scenarios")
    sim.add_argument("repository", nargs="?", help="Repository as owner/name")
    sim.add_argument("--demo", action="store_true", help="Simulate on demo data")
    sim.add_argument("--scenario", choices=sorted(SCENARIOS),
                     help="Run only this scenario (default: all)")

    sub.add_parser("schema", help="Print the JSON Schema for JSON reports")
    return parser


def _render(analysis: dict, snapshot: dict, fmt: str) -> str:
    if fmt == "json":
        return to_json(analysis)
    if fmt == "html":
        return to_html(analysis, snapshot)
    return to_markdown(analysis, snapshot)


def _emit(text: str, output: Optional[str]) -> None:
    if output:
        Path(output).write_text(text, encoding="utf-8")
        print(f"Wrote {output}", file=sys.stderr)
    else:
        print(text)


def _fetch(repository: str, cache_dir: Optional[str], ttl: int) -> dict:
    if "/" not in repository:
        raise GitHubError(f"Repository must be owner/name, got {repository!r}")
    owner, repo = repository.split("/", 1)
    cache = DiskCache(cache_dir, ttl_seconds=ttl) if cache_dir else None
    return GitHubClient(cache=cache).fetch_snapshot(owner, repo)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point. Returns a process exit code."""
    args = build_parser().parse_args(argv)
    config = load_config(getattr(args, "config", None))

    if args.command == "schema":
        import json
        print(json.dumps(report_schema(), indent=2))
        return 0

    try:
        if args.command == "demo" or getattr(args, "demo", False):
            snapshot = sample_snapshot()
        else:
            snapshot = _fetch(args.repository,
                              getattr(args, "cache_dir", None) or config.get("cache_dir"),
                              int(config.get("cache_ttl", 3600)))
    except GitHubError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.command == "simulate":
        rows = simulate(snapshot, [args.scenario] if args.scenario else None)
        print(f"{'Scenario':<28} {'Projected':>9} {'Delta':>7}")
        for row in rows:
            print(f"{row['scenario']:<28} {row['projected_score']:>9} {row['delta']:>+7.1f}")
        return 0

    analysis = analyze_extended(snapshot)
    fmt = args.format or config.get("format") or "markdown"
    _emit(_render(analysis, snapshot, fmt), args.output or config.get("output"))
    fail_under = args.fail_under if args.fail_under is not None else config.get("fail_under")
    if fail_under is not None and analysis["composite_score"] < float(fail_under):
        print(f"score {analysis['composite_score']} is below --fail-under {fail_under}",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
