"""SQLite storage: jobs, scores, applications, runs."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_job_id TEXT NOT NULL,
    company TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT,
    remote INTEGER NOT NULL DEFAULT 0,
    url TEXT,
    apply_url TEXT,
    description TEXT,
    salary_text TEXT,
    salary_min REAL,
    salary_max REAL,
    salary_currency TEXT,
    salary_interval TEXT,
    salary_annual_inr REAL,
    posted_at TEXT,
    fetched_at TEXT NOT NULL,
    hash TEXT NOT NULL UNIQUE,
    eligible INTEGER NOT NULL DEFAULT 1,
    reject_reason TEXT,
    role_family TEXT,
    UNIQUE(source, source_job_id)
);
CREATE INDEX IF NOT EXISTS idx_jobs_eligible ON jobs(eligible);
CREATE INDEX IF NOT EXISTS idx_jobs_posted ON jobs(posted_at);

CREATE TABLE IF NOT EXISTS scores (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
    score REAL NOT NULL,
    score_embed REAL,
    score_keyword REAL,
    score_title REAL,
    role_family TEXT,
    matched_keywords TEXT,
    missing_keywords TEXT,
    model TEXT,
    scored_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS applications (
    job_id INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    prepared_at TEXT,
    applied_at TEXT,
    resume_path TEXT,
    notes TEXT,
    follow_up_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT,
    finished_at TEXT,
    source TEXT,
    fetched INTEGER,
    new INTEGER,
    updated INTEGER,
    duplicates INTEGER,
    rejected INTEGER,
    errors TEXT
);
"""

APPLICATION_STATUSES = (
    "prepared",
    "applied",
    "interview",
    "offer",
    "rejected",
    "ghosted",
    "withdrawn",
    "skipped",
)
# Statuses that mean "the user has dealt with this job; hide it from the default list".
CLOSED_STATUSES = ("applied", "interview", "offer", "rejected", "ghosted", "withdrawn", "skipped")


def connect(path: str | Path) -> sqlite3.Connection:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def compute_job_hash(company: str, title: str, location: str | None, remote: bool) -> str:
    import re

    def nk(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

    loc = "remote" if remote else nk(location or "")
    # strip generic remote words so "Remote" and "Remote - India" dedupe within a company/title
    raw = f"{nk(company)}|{nk(title)}|{loc}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def upsert_job(
    conn: sqlite3.Connection,
    *,
    source: str,
    source_job_id: str,
    company: str,
    title: str,
    location: str | None,
    remote: bool,
    url: str | None,
    apply_url: str | None,
    description: str | None,
    salary_text: str | None,
    salary_min: float | None,
    salary_max: float | None,
    salary_currency: str | None,
    salary_interval: str | None,
    salary_annual_inr: float | None,
    posted_at: str | None,
    fetched_at: str,
    hash_value: str,
    eligible: bool,
    reject_reason: str | None,
    role_family: str | None,
) -> tuple[int, str]:
    """Insert or update a job. Returns (job_id, status) where status is new|updated|duplicate."""
    row = conn.execute(
        "SELECT id FROM jobs WHERE source = ? AND source_job_id = ?",
        (source, str(source_job_id)),
    ).fetchone()
    if row:
        job_id = row["id"]
        # keep a unique hash: if another row owns this hash, keep our existing hash
        other = conn.execute("SELECT id FROM jobs WHERE hash = ? AND id != ?", (hash_value, job_id)).fetchone()
        new_hash = row_hash = conn.execute("SELECT hash FROM jobs WHERE id = ?", (job_id,)).fetchone()["hash"]
        if not other:
            new_hash = hash_value
        conn.execute(
            """
            UPDATE jobs SET
                company = ?, title = ?, location = ?, remote = ?, url = ?, apply_url = ?,
                description = ?, salary_text = ?, salary_min = ?, salary_max = ?,
                salary_currency = ?, salary_interval = ?, salary_annual_inr = ?,
                posted_at = COALESCE(?, posted_at), fetched_at = ?, hash = ?,
                eligible = ?, reject_reason = ?, role_family = ?
            WHERE id = ?
            """,
            (
                company, title, location, int(remote), url, apply_url,
                description, salary_text, salary_min, salary_max,
                salary_currency, salary_interval, salary_annual_inr,
                posted_at, fetched_at, new_hash,
                int(eligible), reject_reason, role_family, job_id,
            ),
        )
        return job_id, "updated"

    dup = conn.execute("SELECT id FROM jobs WHERE hash = ?", (hash_value,)).fetchone()
    if dup:
        return dup["id"], "duplicate"

    cur = conn.execute(
        """
        INSERT INTO jobs (
            source, source_job_id, company, title, location, remote, url, apply_url,
            description, salary_text, salary_min, salary_max, salary_currency,
            salary_interval, salary_annual_inr, posted_at, fetched_at, hash,
            eligible, reject_reason, role_family
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            source, str(source_job_id), company, title, location, int(remote), url, apply_url,
            description, salary_text, salary_min, salary_max, salary_currency,
            salary_interval, salary_annual_inr, posted_at, fetched_at, hash_value,
            int(eligible), reject_reason, role_family,
        ),
    )
    return int(cur.lastrowid), "new"


def update_job_filter(conn: sqlite3.Connection, job_id: int, eligible: bool, reason: str | None, family: str | None) -> None:
    conn.execute(
        "UPDATE jobs SET eligible = ?, reject_reason = ?, role_family = ? WHERE id = ?",
        (int(eligible), reason, family, job_id),
    )


def upsert_score(conn: sqlite3.Connection, job_id: int, **kw) -> None:
    conn.execute(
        """
        INSERT INTO scores (job_id, score, score_embed, score_keyword, score_title, role_family,
                            matched_keywords, missing_keywords, model, scored_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(job_id) DO UPDATE SET
            score = excluded.score,
            score_embed = excluded.score_embed,
            score_keyword = excluded.score_keyword,
            score_title = excluded.score_title,
            role_family = excluded.role_family,
            matched_keywords = excluded.matched_keywords,
            missing_keywords = excluded.missing_keywords,
            model = excluded.model,
            scored_at = excluded.scored_at
        """,
        (
            job_id,
            kw["score"],
            kw.get("score_embed"),
            kw.get("score_keyword"),
            kw.get("score_title"),
            kw.get("role_family"),
            json.dumps(sorted(kw.get("matched_keywords", []))),
            json.dumps(sorted(kw.get("missing_keywords", []))),
            kw.get("model"),
            kw["scored_at"],
        ),
    )


def score_row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    for key in ("matched_keywords", "missing_keywords"):
        try:
            d[key] = json.loads(d.get(key) or "[]")
        except (TypeError, ValueError):
            d[key] = []
    return d


def get_score(conn: sqlite3.Connection, job_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM scores WHERE job_id = ?", (job_id,)).fetchone()
    return score_row_to_dict(row)


def get_application(conn: sqlite3.Connection, job_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM applications WHERE job_id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


def upsert_application(
    conn: sqlite3.Connection,
    job_id: int,
    *,
    status: str,
    now: str,
    prepared_at: str | None = None,
    applied_at: str | None = None,
    resume_path: str | None = None,
    notes: str | None = None,
    follow_up_at: str | None = None,
) -> None:
    existing = get_application(conn, job_id)
    if existing:
        conn.execute(
            """
            UPDATE applications SET
                status = ?,
                prepared_at = COALESCE(?, prepared_at),
                applied_at = COALESCE(?, applied_at),
                resume_path = COALESCE(?, resume_path),
                notes = COALESCE(?, notes),
                follow_up_at = COALESCE(?, follow_up_at),
                updated_at = ?
            WHERE job_id = ?
            """,
            (status, prepared_at, applied_at, resume_path, notes, follow_up_at, now, job_id),
        )
    else:
        conn.execute(
            """
            INSERT INTO applications (job_id, status, prepared_at, applied_at, resume_path, notes, follow_up_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (job_id, status, prepared_at, applied_at, resume_path, notes, follow_up_at, now),
        )


def log_run(conn: sqlite3.Connection, **kw) -> None:
    conn.execute(
        """
        INSERT INTO runs (started_at, finished_at, source, fetched, new, updated, duplicates, rejected, errors)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            kw.get("started_at"),
            kw.get("finished_at"),
            kw.get("source"),
            kw.get("fetched", 0),
            kw.get("new", 0),
            kw.get("updated", 0),
            kw.get("duplicates", 0),
            kw.get("rejected", 0),
            json.dumps(kw.get("errors", [])),
        ),
    )


def job_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    d = dict(row)
    d["remote"] = bool(d.get("remote"))
    d["eligible"] = bool(d.get("eligible"))
    return d


def get_job(conn: sqlite3.Connection, job_id: int) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return job_to_dict(row)


def jobs_by_ids(conn: sqlite3.Connection, ids: Iterable[int]) -> list[dict[str, Any]]:
    ids = list(ids)
    if not ids: return []
    q = ",".join("?" for _ in ids)
    rows = conn.execute(f"SELECT * FROM jobs WHERE id IN ({q})", ids).fetchall()
    return [job_to_dict(r) for r in rows]  # type: ignore[misc]
