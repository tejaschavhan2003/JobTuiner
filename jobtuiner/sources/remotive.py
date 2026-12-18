"""Remotive public remote-jobs API."""
from __future__ import annotations

from ..models import FetchResult, RawJob
from ..net import FetchError, Http
from ..textutil import clean_html, parse_date_loose, parse_salary_text


def fetch(cfg_src: dict, http: Http) -> FetchResult:
    res = FetchResult()
    url = cfg_src.get("url") or "https://remotive.com/api/remote-jobs"
    try:
        data = http.get_json(url)
    except FetchError as exc:
        res.errors.append(str(exc))
        return res
    jobs = data.get("jobs", []) if isinstance(data, dict) else []
    for j in jobs:
        try:
            jid = j.get("id")
            title = j.get("title") or ""
            if not jid or not title:
                continue
            sal_text = str(j.get("salary") or "")
            mn, mx, cur, iv = parse_salary_text(sal_text)
            tags = list(j.get("tags") or [])
            if j.get("category"):
                tags.append(str(j.get("category")))
            if j.get("job_type"):
                tags.append(str(j.get("job_type")))
            loc = str(j.get("candidate_required_location") or "").strip() or "Worldwide"
            res.jobs.append(
                RawJob(
                    source="remotive",
                    source_job_id=str(jid),
                    company=str(j.get("company_name") or "").strip() or "Unknown",
                    title=title.strip(),
                    location=loc,
                    remote=True,
                    url=str(j.get("url") or ""),
                    apply_url=str(j.get("url") or ""),
                    description=clean_html(j.get("description") or ""),
                    salary_text=sal_text,
                    salary_min=mn,
                    salary_max=mx,
                    salary_currency=cur,
                    salary_interval=iv,
                    posted_at=parse_date_loose(j.get("publication_date")),
                    tags=", ".join(str(t) for t in tags if t),
                )
            )
        except Exception as exc:
            res.errors.append(f"remotive row: {exc}")
    return res
