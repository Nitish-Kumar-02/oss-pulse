# Changelog

All notable changes to OSS Pulse are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-23

### Added

- Core health metrics: bus factor, contributor concentration (HHI, Gini),
  issue/PR latency (median + p90), stale issues, review responsiveness,
  release cadence, license/security signals, activity recency.
- Explainable composite score (0-100, letter grade) with per-dimension
  weights, contributions, and plain-language explanations.
- Statistical rigor: percentiles, MAD-based outlier detection, IQR,
  least-squares activity trends with R².
- Risk flags with severity and step-by-step remediation playbooks.
- Maintainer burnout/load signals (heuristic, clearly labelled).
- Dependency and license risk summary.
- What-if simulator: projected score delta for six maintainer actions.
- Benchmark percentile against a clearly-labelled synthetic sample cohort.
- Beautiful self-contained HTML dashboard (inline SVG charts, dark mode,
  zero external assets), Markdown and JSON reports, JSON Schema output.
- Plugin architecture for custom checks with crash isolation.
- Config file support (`oss-pulse.toml` / `oss-pulse.json`), disk caching,
  optional `GITHUB_TOKEN`, `--fail-under` CI gate.
- Offline demo mode with bundled synthetic data; zero runtime dependencies.
