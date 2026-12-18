"""RemoteOK public API (returns the latest ~100 jobs; first element is a legal notice)."""
from __future__ import annotations

from ..models import FetchResult, RawJob
from ..net import FetchError, Http
from ..textutil import clean_html, parse_date_loose


def _num(v) -> float | None:
    if v in (None, "", 0, "0"):
        return None
    try:
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def fetch(cfg_src: dict, http: Http) -> FetchResult:
    res = FetchResult()
    url = cfg_src.get("url") or "https://remoteok.com/api"
    try:
        data = http.get_json(url)
    except FetchError as exc:
        res.errors.append(str(exc))
        return res
    if not isinstance(data, list):
        res.errors.append("remoteok: unexpected response shape")
        return res
    for j in data:
        try:
            if not isinstance(j, dict) or not j.get("id") or not (j.get("position") or j.get("title")):
                continue
            mins = _num(j.get("salary_min"))
            maxs = _num(j.get("salary_max"))
            cur = "USD" if (mins or maxs) else None
            sal_text = ""
            if mins or maxs:
                sal_text = f"USD {mins or ''} - {maxs or ''} / year".strip()
            loc = str(j.get("location") or "").strip() or "Remote"
            page_url = str(j.get("url") or "")
            apply_url = str(j.get("apply_url") or page_url)
            res.jobs.append(
                RawJob(
                    source="remoteok",
                    source_job_id=str(j.get("id")),
                    company=str(j.get("company") or "").strip() or "Unknown",
                    title=str(j.get("position") or j.get("title")).strip(),
                    location=loc,
                    remote=True,
                    url=page_url or apply_url,
                    apply_url=apply_url,
                    description=clean_html(j.get("description") or ""),
                    salary_text=sal_text,
                    salary_min=mins,
                    salary_max=maxs,
                    salary_currency=cur,
                    salary_interval="year" if cur else None,
                    posted_at=parse_date_loose(j.get("date") or j.get("epoch")),
                    tags=", ".join(str(t) for t in (j.get("tags") or []) if t),
                )
            )
        except Exception as exc:
            res.errors.append(f"remoteok row: {exc}")
    return res
