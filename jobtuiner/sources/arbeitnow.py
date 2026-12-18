"""Arbeitnow public job board API (first page, ~300 jobs)."""
from __future__ import annotations

from ..filters import is_remote_location
from ..models import FetchResult, RawJob
from ..net import FetchError, Http
from ..textutil import clean_html, parse_date_loose


def fetch(cfg_src: dict, http: Http) -> FetchResult:
    res = FetchResult()
    url = cfg_src.get("url") or "https://www.arbeitnow.com/api/job-board-api"
    try:
        data = http.get_json(url)
    except FetchError as exc:
        res.errors.append(str(exc))
        return res
    jobs = data.get("data", []) if isinstance(data, dict) else []
    for j in jobs:
        try:
            slug = j.get("slug")
            title = j.get("title") or ""
            if not slug or not title:
                continue
            loc = str(j.get("location") or "").strip()
            remote = bool(j.get("remote")) or is_remote_location(loc)
            tags = list(j.get("tags") or []) + list(j.get("job_types") or [])
            link = str(j.get("url") or "")
            res.jobs.append(
                RawJob(
                    source="arbeitnow",
                    source_job_id=str(slug),
                    company=str(j.get("company_name") or "").strip() or "Unknown",
                    title=title.strip(),
                    location=loc or ("Remote" if remote else ""),
                    remote=remote,
                    url=link,
                    apply_url=link,
                    description=clean_html(j.get("description") or ""),
                    posted_at=parse_date_loose(j.get("created_at")),
                    tags=", ".join(str(t) for t in tags if t),
                )
            )
        except Exception as exc:
            res.errors.append(f"arbeitnow row: {exc}")
    return res
