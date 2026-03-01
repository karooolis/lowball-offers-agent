"""TOML config at ~/.lowball/config.toml."""

from __future__ import annotations

import sys
from pathlib import Path

import tomli_w

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

CONFIG_DIR = Path.home() / ".lowball"
CONFIG_PATH = CONFIG_DIR / "config.toml"

DEFAULTS: dict[str, int | float] = {
    "daily_send_cap": 20,
    "offer_percentage": 30,
    "send_delay_seconds": 5,
}

VALID_KEYS = set(DEFAULTS)


def _ensure_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def load() -> dict[str, int | float]:
    _ensure_dir()
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH, "rb") as f:
            data = tomllib.load(f)
        return {**DEFAULTS, **data}
    return dict(DEFAULTS)


def save(cfg: dict[str, int | float]) -> None:
    _ensure_dir()
    with open(CONFIG_PATH, "wb") as f:
        tomli_w.dump(cfg, f)


def get(key: str) -> int | float:
    cfg = load()
    return cfg[key]


def set_value(key: str, value: str) -> int | float:
    if key not in VALID_KEYS:
        raise KeyError(f"Unknown config key: {key}. Valid keys: {', '.join(sorted(VALID_KEYS))}")
    cfg = load()
    # Try int first, then float
    try:
        parsed: int | float = int(value)
    except ValueError:
        parsed = float(value)
    cfg[key] = parsed
    save(cfg)
    return parsed
