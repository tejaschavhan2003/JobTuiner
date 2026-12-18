"""Himalayas public remote jobs API."""
from __future__ import annotations

from ..models import FetchResult, RawJob
from ..net import FetchError, Http
from ..textutil import clean_html, parse_date_loose


def _num(v) -> float | None:
    if v in (None, ""):
        return None
    try:
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def _period(raw) -> str | None:
    s = str(raw or "").lower()
    if "year" in s or "annual" in s:
        return "year"
    if "month" in s:
        return "month"
    if "hour" in s:
        return "hour"
    if "day" in s:
        return "day"
    return None


def fetch(cfg_src: dict, http: Http) -> FetchResult:
    res = FetchResult()
    base_url = cfg_src.get("url") or "https://himalayas.app/jobs/api?limit=100"
    pages = int(cfg_src.get("pages", 5))
    for page in range(max(1, pages)):
        url = base_url
        if page > 0:
            sep = "&" if "?" in base_url else "?"
            url = f"{base_url}{sep}offset={page * 20}"
        try:
            data = http.get_json(url)
        except FetchError as exc:
            res.errors.append(str(exc))
            return res
        jobs = data.get("jobs", []) if isinstance(data, dict) else []
        if not jobs:
            break
        for j in jobs:
            try:
                title = j.get("title") or ""
                company = j.get("companyName") or ""
                if not title or not company:
                    continue
                guid = j.get("guid") or j.get("applicationLink") or f"{company}:{title}"
                locs = j.get("locationRestrictions")
                if isinstance(locs, list) and locs:
                    location = "; ".join(str(x) for x in locs)
                elif isinstance(locs, str) and locs:
                    location = locs
                else:
                    location = "Worldwide"
                mins = _num(j.get("minSalary"))
                maxs = _num(j.get("maxSalary"))
                cur = j.get("currency") or None
                period = _period(j.get("salaryPeriod")) or ("year" if (mins or maxs) else None)
                sal_text = ""
                if mins or maxs:
                    sal_text = f"{cur or ''} {mins or ''} - {maxs or ''} / {period or ''}".strip()
                apply_url = str(j.get("applicationLink") or "")
                cats = list(j.get("categories") or []) + list(j.get("parentCategories") or [])
                res.jobs.append(
                    RawJob(
                        source="himalayas",
                        source_job_id=str(guid),
                        company=str(company).strip(),
                        title=str(title).strip(),
                        location=location,
                        remote=True,
                        url=apply_url or str(guid),
                        apply_url=apply_url,
                        description=clean_html(j.get("description") or j.get("excerpt") or ""),
                        salary_text=sal_text,
                        salary_min=mins,
                        salary_max=maxs,
                        salary_currency=cur,
                        salary_interval=period,
                        posted_at=parse_date_loose(j.get("pubDate")),
                        tags=", ".join(str(c) for c in cats if c),
                    )
                )
            except Exception as exc:
                res.errors.append(f"himalayas row: {exc}")
    return res
