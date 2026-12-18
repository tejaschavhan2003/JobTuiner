"""Greenhouse public Job Board API (no auth for GET)."""
from __future__ import annotations

from ..filters import is_remote_location
from ..models import FetchResult, RawJob
from ..net import FetchError, Http
from ..textutil import clean_html, parse_date_loose, parse_salary_text

API = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true&pay_transparency=true"


def _parse_salary(job: dict) -> tuple[str, float | None, float | None, str | None, str | None]:
    ranges = job.get("pay_input_ranges") or []
    for r in ranges:
        if not isinstance(r, dict):
            continue
        try:
            mn = float(r["min_cents"]) / 100.0 if r.get("min_cents") is not None else None
            mx = float(r["max_cents"]) / 100.0 if r.get("max_cents") is not None else None
        except (TypeError, ValueError, KeyError):
            continue
        cur = r.get("currency_type") or r.get("currency") or None
        raw_iv = str(r.get("interval") or "").lower()
        if "hour" in raw_iv:
            interval = "hour"
        elif "month" in raw_iv:
            interval = "month"
        elif "day" in raw_iv:
            interval = "day"
        elif "year" in raw_iv or raw_iv in ("annual", "annually", "yr"):
            interval = "year"
        else:
            interval = "year"
        parts = []
        if mn is not None:
            parts.append(f"{mn:,.0f}")
        if mx is not None and mx != mn:
            parts.append(f"{mx:,.0f}")
        text = f"{cur or ''} {' - '.join(parts)} / {interval}".strip()
        return text, mn, mx, cur, interval
    return "", None, None, None, None


def _parse(job: dict, company: str) -> RawJob | None:
    jid = job.get("id")
    title = job.get("title") or ""
    if jid is None or not title:
        return None
    loc = ((job.get("location") or {}).get("name") or "").strip()
    content = job.get("content") or ""
    posted = parse_date_loose(job.get("updated_at")) or parse_date_loose(job.get("first_published"))
    sal_text, sal_min, sal_max, sal_cur, sal_int = _parse_salary(job)
    depts = [d.get("name", "") for d in (job.get("departments") or []) if isinstance(d, dict)]
    offices = [o.get("name", "") for o in (job.get("offices") or []) if isinstance(o, dict)]
    tags = ", ".join([x for x in depts + offices if x])
    remote = is_remote_location(loc)
    absolute = job.get("absolute_url") or ""
    return RawJob(
        source="greenhouse",
        source_job_id=str(jid),
        company=company,
        title=title.strip(),
        location=loc,
        remote=remote,
        url=absolute,
        apply_url=absolute,
        description=clean_html(content),
        salary_text=sal_text,
        salary_min=sal_min,
        salary_max=sal_max,
        salary_currency=sal_cur,
        salary_interval=sal_int,
        posted_at=posted,
        tags=tags,
    )


def fetch(cfg_src: dict, http: Http) -> FetchResult:
    res = FetchResult()
    boards = cfg_src.get("boards", {})
    for company, token in boards.items():
        url = API.format(token=token)
        try:
            data = http.get_json(url)
        except FetchError as exc:
            res.errors.append(f"{token}: {exc}")
            continue
        for job in data.get("jobs", []) if isinstance(data, dict) else []:
            try:
                parsed = _parse(job, company)
            except Exception as exc:  # defensive: one bad row must not kill a board
                res.errors.append(f"{token}: parse error {exc}")
                continue
            if parsed:
                res.jobs.append(parsed)
    return res
