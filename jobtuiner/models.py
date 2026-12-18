"""Shared data models."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RawJob:
    source: str
    source_job_id: str
    company: str
    title: str
    location: str = ""
    remote: bool = False
    url: str = ""
    apply_url: str = ""
    description: str = ""
    salary_text: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_interval: str | None = None  # year | month | hour | day | None
    posted_at: str | None = None  # YYYY-MM-DD
    tags: str = ""


@dataclass
class FetchResult:
    jobs: list[RawJob] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
