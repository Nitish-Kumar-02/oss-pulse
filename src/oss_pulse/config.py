"""Configuration file support (TOML via stdlib ``tomllib``, JSON fallback).

Example ``oss-pulse.toml``::

    [oss-pulse]
    format = "html"
    stale_days = 60
    cache_dir = ".oss-pulse-cache"
    fail_under = 60
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "format": "markdown",
    "stale_days": 90,
    "cache_dir": None,
    "cache_ttl": 3600,
    "fail_under": None,
    "output": None,
}


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Load config from ``path`` or auto-discover ``oss-pulse.toml``/``.json``."""
    candidates = [Path(path)] if path else [
        Path("oss-pulse.toml"), Path("oss-pulse.json"),
        Path(".oss-pulse.toml"), Path(".oss-pulse.json"),
    ]
    config = dict(DEFAULTS)
    for candidate in candidates:
        if not candidate.is_file():
            continue
        if candidate.suffix == ".toml":
            import tomllib
            data = tomllib.loads(candidate.read_text(encoding="utf-8"))
            section = data.get("oss-pulse") or data.get("tool", {}).get("oss-pulse") or data
        else:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            section = data.get("oss-pulse", data)
        for key, value in section.items():
            config[key.replace("-", "_")] = value
        break
    return config
