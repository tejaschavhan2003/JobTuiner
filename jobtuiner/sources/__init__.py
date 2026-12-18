"""Job source fetchers."""
from __future__ import annotations

from ..models import FetchResult
from ..net import Http
from . import arbeitnow, ashby, greenhouse, himalayas, lever, remoteok, remotive, wwr

FETCHERS = {
    "greenhouse": greenhouse.fetch,
    "lever": lever.fetch,
    "ashby": ashby.fetch,
    "remotive": remotive.fetch,
    "remoteok": remoteok.fetch,
    "arbeitnow": arbeitnow.fetch,
    "himalayas": himalayas.fetch,
    "wwr": wwr.fetch,
}

SOURCE_NAMES = list(FETCHERS.keys())


def enabled_sources(cfg: dict) -> list[str]:
    src = cfg.get("sources", {})
    return [name for name in SOURCE_NAMES if src.get(name, {}).get("enabled", False)]


def fetch_source(name: str, cfg: dict, http: Http) -> FetchResult:
    cfg_src = cfg.get("sources", {}).get(name, {})
    if name not in FETCHERS:
        return FetchResult(errors=[f"unknown source: {name}"])
    return FETCHERS[name](cfg_src, http)
