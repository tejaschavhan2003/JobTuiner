"""Configuration loading and path helpers."""
from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any


def default_config_path() -> Path:
    """Config resolution: --config flag > JT_CONFIG env > project folder > ~/.JobTuiner."""
    env = os.environ.get("JT_CONFIG", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    p = Path(__file__).resolve().parent.parent / "config.toml"
    if p.is_file():
        return p
    home = Path.home() / "JobTuiner" / "config.toml"
    return home


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    p = Path(path).resolve() if path else default_config_path()
    with open(p, "rb") as f:
        cfg = tomllib.load(f)
    cfg["_path"] = str(p)
    cfg["_root"] = str(p.parent)
    return cfg


def root_dir(cfg: dict[str, Any]) -> Path:
    return Path(cfg["_root"])


def path_for(cfg: dict[str, Any], key: str) -> Path:
    base = root_dir(cfg)
    raw = cfg.get("paths", {}).get(key, key)
    p = Path(raw)
    return p if p.is_absolute() else base / p


def db_path(cfg: dict[str, Any]) -> Path:
    return path_for(cfg, "db")


def resume_dir(cfg: dict[str, Any]) -> Path:
    return path_for(cfg, "resume_dir")


def out_dir(cfg: dict[str, Any]) -> Path:
    return path_for(cfg, "out_dir")


def fx_rates(cfg: dict[str, Any]) -> dict[str, float]:
    rates = {k.upper(): float(v) for k, v in cfg.get("fx", {}).items()}
    rates.setdefault("INR", 1.0)
    return rates
