"""Ashby public Job Posting API (no auth documented)."""
from __future__ import annotations

from ..filters import is_remote_location
from ..models import FetchResult, RawJob
from ..net import FetchError, Http
from ..textutil import clean_html, parse_date_loose, parse_salary_text

API = "https://api.ashbyhq.com/posting-api/job-board/{token}?includeCompensation=true"


def _extract_compensation(comp) -> tuple[str, float | None, float | None, str | None, str | None]:
    if not isinstance(comp, dict):
        return "", None, None, None, None
    text = str(comp.get("compensationTierSummary") or "")
    mn = mx = None
    cur = None
    interval = None

    def walk(obj):
        nonlocal mn, mx, cur, interval
        if isinstance(obj, dict):
            if obj.get("minValue") is not None or obj.get("maxValue") is not None:
                try:
                    a = float(obj["minValue"]) if obj.get("minValue") is not None else None
                    b = float(obj["maxValue"]) if obj.get("maxValue") is not None else None
                    if mn is None and a is not None:
                        mn = a
                    if mx is None and b is not None:
                        mx = b
                    if cur is None:
                        cur = obj.get("currencyCode") or obj.get("currency")
                    iv = str(obj.get("interval") or "").lower()
                    if interval is None and iv:
                        if iv in ("year", "month", "hour", "day"):
                            interval = iv
                        elif "year" in iv or "annual" in iv:
                            interval = "year"
                        elif "month" in iv:
                            interval = "month"
                        elif "hour" in iv:
                            interval = "hour"
                except (TypeError, ValueError):
                    pass
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(comp)
    if mn is None and mx is None and text:
        a, b, c, i = parse_salary_text(text)
        mn, mx, cur, interval = a, b, cur or c, interval or i
    return text, mn, mx, cur, interval


def _parse(job: dict, company: str) -> RawJob | None:
    jid = job.get("id") or job.get("jobId") or job.get("jobUrl")
    title = job.get("title") or ""
    if not jid or not title:
        return None
    loc = str(job.get("location") or "").strip()
    parts: list[str] = []
    if loc:
        parts.append(loc)
    for sec in job.get("secondaryLocations") or []:
        if isinstance(sec, dict):
            s = str(sec.get("location") or "")
            country = ""
            addr = sec.get("address") or {}
            if isinstance(addr, dict):
                country = str((addr.get("postalAddress") or {}).get("addressCountry") or "")
            if s:
                parts.append(f"{s} ({country})" if country else s)
        elif isinstance(sec, str) and sec:
            parts.append(sec)
    location = "; ".join([p for p in parts if p])
    workplace = str(job.get("workplaceType") or "")
    workplace_remote = workplace.lower() == "remote"
    remote = workplace_remote or is_remote_location(location)
    # Ashby sets isRemote=True even for Hybrid city roles (e.g. OpenAI "Seattle"); only
    # trust it when the location itself is empty or already reads as remote.
    if job.get("isRemote") and (workplace_remote or not location or is_remote_location(location)):
        remote = True
    desc = job.get("descriptionPlain") or clean_html(job.get("descriptionHtml") or "")
    sal_text, sal_min, sal_max, sal_cur, sal_int = _extract_compensation(job.get("compensation"))
    if not sal_text and (sal_min is not None or sal_max is not None):
        sal_text = f"{sal_cur or ''} {sal_min or ''} - {sal_max or ''} / {sal_int or 'year'}".strip()
    posted = parse_date_loose(job.get("publishedAt") or job.get("updatedAt"))
    job_url = job.get("jobUrl") or ""
    apply_url = job.get("applyUrl") or job_url
    tags = ", ".join(str(x) for x in [job.get("department"), job.get("team"), job.get("employmentType")] if x)
    return RawJob(
        source="ashby",
        source_job_id=str(jid),
        company=company,
        title=title.strip(),
        location=location,
        remote=remote,
        url=job_url,
        apply_url=apply_url,
        description=(desc or "")[:30000],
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
        jobs = data.get("jobs", []) if isinstance(data, dict) else []
        for job in jobs:
            try:
                parsed = _parse(job, company)
            except Exception as exc:
                res.errors.append(f"{token}: parse error {exc}")
                continue
            if parsed:
                res.jobs.append(parsed)
    return res
