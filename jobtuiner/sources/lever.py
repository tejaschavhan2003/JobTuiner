"""Lever public Postings API (no auth for GET)."""
from __future__ import annotations

from ..filters import is_remote_location
from ..models import FetchResult, RawJob
from ..net import FetchError, Http
from ..textutil import clean_html, parse_date_loose

API = "https://api.lever.co/v0/postings/{token}?mode=json"


def _interval(raw: str | None) -> str | None:
    iv = (raw or "").lower()
    if not iv:
        return None
    if "hour" in iv:
        return "hour"
    if "day" in iv:
        return "day"
    if "month" in iv:
        return "month"
    if "year" in iv or "annual" in iv:
        return "year"
    return None


def _parse(job: dict, company: str) -> RawJob | None:
    jid = job.get("id")
    title = job.get("text") or ""
    if not jid or not title:
        return None
    cats = job.get("categories") or {}
    loc = str(cats.get("location") or "").strip()
    workplace = job.get("workplaceType") or cats.get("workplaceType")
    remote = is_remote_location(loc, remote_flag=False, workplace=workplace)
    desc_parts = [job.get("descriptionPlain") or ""]
    if not desc_parts[0] and job.get("description"):
        desc_parts = [clean_html(job.get("description"))]
    for lst in job.get("lists") or []:
        if isinstance(lst, dict):
            head = lst.get("text") or ""
            body = clean_html(lst.get("content") or "")
            if head or body:
                desc_parts.append(f"{head}\n{body}".strip())
    description = "\n\n".join(p for p in desc_parts if p)[:30000]
    sal_text = ""
    sal_min = sal_max = None
    sal_cur = sal_interval = None
    sr = job.get("salaryRange")
    if isinstance(sr, dict) and (sr.get("min") is not None or sr.get("max") is not None):
        try:
            sal_min = float(sr["min"]) if sr.get("min") is not None else None
            sal_max = float(sr["max"]) if sr.get("max") is not None else None
        except (TypeError, ValueError):
            sal_min = sal_max = None
        sal_cur = sr.get("currency") or None
        sal_interval = _interval(sr.get("interval")) or "year"
        if sal_min is not None or sal_max is not None:
            sal_text = f"{sal_cur or ''} {sal_min or ''} - {sal_max or ''} / {sal_interval}".strip()
    posted = parse_date_loose(job.get("createdAt"))
    hosted = job.get("hostedUrl") or ""
    apply_url = job.get("applyUrl") or hosted
    return RawJob(
        source="lever",
        source_job_id=str(jid),
        company=company,
        title=title.strip(),
        location=loc,
        remote=remote,
        url=hosted,
        apply_url=apply_url,
        description=description,
        salary_text=sal_text,
        salary_min=sal_min,
        salary_max=sal_max,
        salary_currency=sal_cur,
        salary_interval=sal_interval,
        posted_at=posted,
        tags=", ".join(str(x) for x in [cats.get("team"), cats.get("department"), cats.get("commitment")] if x),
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
        if not isinstance(data, list):
            res.errors.append(f"{token}: unexpected response shape")
            continue
        for job in data:
            try:
                parsed = _parse(job, company)
            except Exception as exc:
                res.errors.append(f"{token}: parse error {exc}")
                continue
            if parsed:
                res.jobs.append(parsed)
    return res
