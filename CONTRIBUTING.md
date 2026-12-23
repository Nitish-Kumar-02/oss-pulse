# Contributing to OSS Pulse

Thank you for helping maintainers keep their projects alive. Every kind of
contribution counts: bug reports, documentation, new checks, and code.

## Quick start

```bash
git clone https://github.com/Nitish-Kumar-02/oss-pulse
cd oss-pulse
pip install -e ".[dev]"
pytest -q
oss-pulse demo
```

Runtime code uses **only the Python standard library** — please keep it that
way. A tool for exhausted maintainers must install anywhere, instantly, with
nothing to break.

## Adding a custom check (plugin)

```python
from oss_pulse.advanced import register_check

@register_check("my_check")
def my_check(snapshot, analysis):
    if some_problem:
        return {"severity": "medium", "message": "What is wrong and how to fix it."}
    return None  # pass
```

Checks must be pure, offline, and explainable: every finding needs evidence
and a remediation, never just a red number.

## Guidelines

- Add tests for every behaviour change; keep the suite fast and offline.
- Type hints and docstrings on public functions.
- Scores must stay explainable — if a maintainer asks "why?", the report
  must already answer.
- Be kind in reviews. Many contributors are first-timers; that is the point.

## Reporting bugs

Open an issue with the command you ran, what you expected, and what happened.
Never paste tokens (`GITHUB_TOKEN`) into issues.
