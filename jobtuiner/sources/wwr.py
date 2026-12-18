"""We Work Remotely RSS feed."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from ..models import FetchResult, RawJob
from ..net import FetchError, Http
from ..textutil import clean_html, parse_date_loose


def _split_title(raw: str) -> tuple[str, str]:
    raw = raw.strip()
    for sep in (": ", ":", " - "):
        if sep in raw:
            company, title = raw.split(sep, 1)
            company, title = company.strip(), title.strip()
            if company and title and len(company) <= 60:
                return company, title
    return "Unknown", raw


def fetch(cfg_src: dict, http: Http) -> FetchResult:
    res = FetchResult()
    url = cfg_src.get("url") or "https://weworkremotely.com/categories/remote-programming-jobs.rss"
    try:
        text = http.get_text(url)
    except FetchError as exc:
        res.errors.append(str(exc))
        return res
    try:
        root = ET.fromstring(text.encode("utf-8"))
    except ET.ParseError as exc:
        res.errors.append(f"wwr: invalid RSS ({exc})")
        return res
    for item in root.iter("item"):
        try:
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or item.findtext("guid") or "").strip()
            if not raw_title or not link:
                continue
            company, title = _split_title(raw_title)
            region = (item.findtext("region") or "").strip() or "Remote"
            guid = (item.findtext("guid") or link).strip()
            tags = [x for x in [(item.findtext("category") or "").strip(), (item.findtext("type") or "").strip()] if x]
            res.jobs.append(
                RawJob(
                    source="wwr",
                    source_job_id=guid,
                    company=company,
                    title=title,
                    location=region,
                    remote=True,
                    url=link,
                    apply_url=link,
                    description=clean_html(item.findtext("description") or ""),
                    posted_at=parse_date_loose(item.findtext("pubDate")),
                    tags=", ".join(tags),
                )
            )
        except Exception as exc:
            res.errors.append(f"wwr item: {exc}")
    return res
