# OSS Pulse 🩺

**Is your open-source project healthy — or one maintainer's bad month away from
abandonment?**

[![CI](https://github.com/Nitish-Kumar-02/oss-pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/Nitish-Kumar-02/oss-pulse/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen.svg)](pyproject.toml)

OSS Pulse is a zero-dependency Python tool that gives maintainers an
**explainable health report** for any GitHub repository: bus factor,
contributor concentration, review responsiveness, stale backlogs, release
cadence, license/security posture, burnout signals — plus risk flags with
step-by-step remediation playbooks and a what-if simulator that shows which
fix moves the needle most.

```bash
pip install oss-pulse          # once published; today: pip install -e .
oss-pulse demo                 # offline, synthetic data, no token needed
oss-pulse analyze psf/requests --format html -o report.html
```

## Why this exists (the ecosystem problem)

The open-source ecosystem runs on maintainers, and maintainers burn out
quietly. The warning signs are measurable long before a project is archived:
one person holding 80% of contributions (bus factor 1), first reviews taking
weeks, issues going stale, releases stopping, no SECURITY.md when a
vulnerability lands. Existing dashboards tend to be heavyweight, hosted, or
focused on popularity (stars) rather than sustainability.

OSS Pulse is deliberately the opposite:

- **Runs anywhere, instantly.** Pure Python standard library. No accounts, no
  hosted service, no telemetry, works offline in demo mode.
- **Explainable, never a black box.** Every sub-score ships with its weight,
  its contribution, and a plain-language "why". A maintainer can disagree
  with a number and see exactly how it was produced.
- **Actionable, not judgemental.** Weak signals become risk flags with
  severity and concrete playbooks ("add CODEOWNERS, set a review rota…"),
  and the what-if simulator ranks fixes by projected impact.
- **Honest about its limits.** Burnout signals are labelled heuristics.
  The benchmark cohort is a clearly-labelled synthetic sample, not invented
  ecosystem statistics. Demo data is fictional and says so.

If it helps even a few maintainers spot overload early, recruit a
co-maintainer, or clear a stale backlog before giving up, it has done its job.

## What it measures

| Dimension | Weight | Signals |
|---|---:|---|
| Contributor diversity | 20% | Bus factor, Herfindahl index (HHI), Gini coefficient, top-contributor share |
| Review responsiveness | 20% | Median/p90 time to first review, % PRs reviewed |
| Issue health | 15% | Close rate, stale issues (90+ days), close latency |
| PR throughput | 15% | Merge rate, median merge time |
| Release cadence | 10% | Releases/year, median gap, recency |
| License & security | 10% | OSI license, SECURITY.md, CODEOWNERS, Dependabot, branch protection, contributing guide, code of conduct |
| Activity | 10% | Days since last push, archived status |

Plus, in every report:

- **Statistics**: percentiles (p25–p99), MAD-based outlier detection, IQR,
  least-squares activity trends with R².
- **Risk flags** (critical → low) with remediation playbooks: single point of
  failure, review bottleneck, stale backlog, release stagnation, license
  risk, weak security posture, maintainer overload, dependency risk.
- **Maintainer load / burnout signals** — a heuristic prompt for reflection.
- **Dependency & license risk**: outdated, copyleft, unknown-license deps.
- **Benchmark percentile** vs a synthetic sample cohort (labelled as such).
- **What-if simulator**: projected score if you add a co-maintainer, triage
  stale issues, halve review time, ship a release, add security basics, or
  grow contributors.
- **Plugin checks**: register your own with a decorator; crashes are isolated.

## Usage

```bash
# Offline demo (synthetic data)
oss-pulse demo
oss-pulse demo --format html --output report.html
oss-pulse demo --format json

# Real repository (public; GITHUB_TOKEN optional, raises rate limits)
export GITHUB_TOKEN=ghp_...        # optional
oss-pulse analyze owner/repo
oss-pulse analyze owner/repo --cache-dir .oss-pulse-cache

# What-if simulation
oss-pulse simulate --demo
oss-pulse simulate owner/repo --scenario add_co_maintainer

# CI gate: fail the build if health drops below 60
oss-pulse analyze owner/repo --fail-under 60

# JSON Schema for the JSON report
oss-pulse schema
```

### Config file

`oss-pulse.toml` in the working directory (or `--config path`):

```toml
[oss-pulse]
format = "html"
stale-days = 60
cache-dir = ".oss-pulse-cache"
fail-under = 60
```

### As a library

```python
from oss_pulse.advanced import analyze_extended, simulate
from oss_pulse.sample import sample_snapshot
from oss_pulse.report import to_markdown, to_html, to_json

snapshot = sample_snapshot()               # or GitHubClient().fetch_snapshot(o, r)
analysis = analyze_extended(snapshot)
print(analysis["composite_score"], analysis["grade"])
print(to_markdown(analysis, snapshot))
print(simulate(snapshot))                  # ranked what-if deltas
```

### Custom plugin check

```python
from oss_pulse.advanced import register_check

@register_check("needs_changelog")
def needs_changelog(snapshot, analysis):
    if not snapshot.get("has_changelog"):
        return {"severity": "low", "message": "Add a CHANGELOG.md."}
    return None
```

## Architecture

```
src/oss_pulse/
├── metrics.py    Pure metric functions + explainable composite score
├── advanced.py   Statistics, risk playbooks, burnout, simulator,
│                 benchmark, plugins, JSON schema
├── client.py     Stdlib GitHub REST client (token optional, disk cache)
├── sample.py     Bundled synthetic demo snapshot (offline)
├── report.py     Markdown / JSON / self-contained HTML dashboard (inline SVG)
├── config.py     TOML/JSON config discovery
└── cli.py        argparse CLI: analyze / demo / simulate / schema
```

Design principles: pure functions over plain-dict snapshots (everything is
testable offline), zero runtime dependencies, deterministic scoring, and
reports that explain themselves.

## Examples

See [`examples/`](examples/) for a generated demo report in Markdown, HTML,
and JSON.

## Development

```bash
pip install -e ".[dev]"
pytest -q
```

## Roadmap

- Measured benchmark cohort (opt-in, anonymised) to replace the sample cohort
- Review timestamps via the GraphQL API for live responsiveness scoring
- CODEOWNERS / SECURITY.md detection via the contents API
- Trend tracking across runs (score history file)

## License

[MIT](LICENSE) © Nitish Kumar. Built for the maintainers who keep the
ecosystem alive.
