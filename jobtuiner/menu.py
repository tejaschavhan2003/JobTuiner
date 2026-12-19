"""Interactive terminal menu for JobTuiner (questionary when available, numbered fallback otherwise)."""
from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path
from typing import Any

from .cli import (
    APPLICATION_STATUSES,
    _list_query,
    cmd_apply,
    cmd_config,
    cmd_doctor,
    cmd_export,
    cmd_fetch,
    cmd_import,
    cmd_list,
    cmd_packet,
    cmd_prompt,
    cmd_refilter,
    cmd_resume_edit,
    cmd_score,
    cmd_show,
    cmd_sources,
    cmd_tailor,
    cmd_today,
)
from .config import db_path, load_config
from .db import connect, get_job
from .prompts import choose as _choose, checkbox as _checkbox, pause as _pause, text as _text
from .settings_ui import run_settings

SOURCE_CHOICES = ["greenhouse", "lever", "ashby", "remotive", "remoteok", "arbeitnow", "himalayas", "wwr"]


def _ns(**kw) -> argparse.Namespace:
    kw.setdefault("config", None)
    return argparse.Namespace(**kw)


# ---------------------------------------------------------------------------
# screens
# ---------------------------------------------------------------------------


def run_menu() -> int:
    print("JobTuiner - local job application pipeline")
    while True:
        try:
            choice = _choose(
                "Main menu",
                [
                    ("Fetch jobs (all enabled sources)", "fetch"),
                    ("Browse jobs", "browse"),
                    ("Today - target, follow-ups, top suggestions", "today"),
                    ("Applications & tracker", "apps"),
                    ("Settings", "settings"),
                    ("Import a new resume (PDF/DOCX)", "import_resume"),
                    ("Edit my resume (contact info / bullets)", "edit_resume"),
                    ("Sources status", "sources"),
                    ("Health check (doctor)", "doctor"),
                    ("Show effective config", "config"),
                    ("Quit", "quit"),
                ],
            )
        except (KeyboardInterrupt, EOFError):
            print()
            return 0
        if choice in (None, "quit"):
            return 0
        try:
            if choice == "fetch":
                cmd_fetch(_ns(source=None, no_score=False))
                _pause()
            elif choice == "browse":
                browse_menu()
            elif choice == "today":
                cmd_today(_ns())
                job_id = _pick_from_top(limit=10)
                if job_id:
                    job_menu(job_id)
            elif choice == "apps":
                applications_menu()
            elif choice == "settings":
                if run_settings():
                    if _choose(
                        "Settings saved. Re-apply filters now?",
                        [("Yes - refilter + rescore", "yes"), ("No, later", "no")],
                    ) == "yes":
                        cmd_refilter(_ns())
                        cmd_score(_ns(job_id=None, all=True, new=False))
            elif choice == "import_resume":
                path = _text("Path to the resume file (.pdf / .docx / .txt / .md)", "")
                if path:
                    cmd_resume_import(_ns(file=path.strip('"'), from_reply=None, name=None))
                    if _choose(
                        "Apply the draft now? (reviewing first is safer)",
                        [("Review later (recommended)", "no"), ("Apply now", "yes")],
                    ) == "yes":
                        cmd_resume_apply(_ns())
                _pause()
            elif choice == "edit_resume":
                cmd_resume_edit(_ns())
                _pause()
            elif choice == "sources":
                cmd_sources(_ns())
                _pause()
            elif choice == "doctor":
                cmd_doctor(_ns())
                _pause()
            elif choice == "config":
                cmd_config(_ns())
                _pause()
        except KeyboardInterrupt:
            print("\n(cancelled)")


def browse_menu() -> None:
    while True:
        mode = _choose(
            "Browse jobs",
            [
                ("Top eligible jobs (all)", "top"),
                ("Remote only", "remote"),
                ("Onsite in allowed cities only", "onsite"),
                ("By role family", "family"),
                ("By source", "source"),
                ("Minimum score", "minscore"),
                ("Back", None),
            ],
        )
        if mode is None:
            return
        args = _ns(min_score=None, limit=30, family=None, source=None, remote=False, all=False)
        if mode == "remote":
            args.remote = True
        elif mode == "onsite":
            args.remote = False
            args.onsite = True
        elif mode == "family":
            fam = _choose("Role family", [("swe", "swe"), ("devops", "devops"), ("linux", "linux")])
            if not fam:
                continue
            args.family = fam
        elif mode == "source":
            src = _choose("Source", [(s, s) for s in SOURCE_CHOICES])
            if not src:
                continue
            args.source = src
        elif mode == "minscore":
            raw = _text("Minimum score (0-100)", "70")
            try:
                args.min_score = float(raw)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                continue
        job_id = _pick_from_rows(args)
        if job_id:
            job_menu(job_id)


def _pick_from_rows(args: argparse.Namespace) -> int | None:
    cfg = load_config(args.config)
    conn = connect(db_path(cfg))
    onsite = getattr(args, "onsite", False)
    if onsite:
        # quick variant: reuse list query but filter non-remote in SQL-free way
        rows = [r for r in _list_query(conn, args) if not r["remote"]]
    else:
        rows = _list_query(conn, args)
    if not rows:
        print("no jobs matched (run 'jt fetch' first)")
        return None
    options: list[tuple[str, int]] = []
    for r in rows:
        job = dict(r)
        score = "-" if job.get("score_val") is None else f"{job['score_val']:.0f}"
        loc = ("R " if job.get("remote") else "O ") + (job.get("location") or "-")
        label = (
            f"{score:>3}  {job['title'][:44]:44}  {job['company'][:20]:20}  {loc[:26]:26}"
            f"  [{job['source']}]"
        )
        options.append((label, int(job["id"])))
    print(f"{len(options)} eligible jobs (best first)")
    return _choose("Pick a job", options, use_search=True)


def _pick_from_top(limit: int = 10) -> int | None:
    args = _ns(min_score=None, limit=limit, family=None, source=None, remote=False, all=False)
    return _pick_from_rows(args)


def job_menu(job_id: int) -> None:
    while True:
        cfg = load_config(None)
        conn = connect(db_path(cfg))
        job = get_job(conn, job_id)
        if not job:
            print(f"job {job_id} not found")
            return
        head = f"{job['title'][:44]} @ {job['company'][:20]}"
        choice = _choose(
            f"Job {job_id}: {head}",
            [
                ("Show full details", "show"),
                ("Tailor resume + render PDF", "tailor"),
                ("Build application packet", "packet"),
                ("Manual AI: write prompt (any web chat)", "prompt"),
                ("Manual AI: import pasted reply", "import"),
                ("Open job URL in browser", "url"),
                ("Open apply URL in browser", "apply_url"),
                ("Mark status (prepared/applied/...)", "status"),
                ("Back", None),
            ],
        )
        if choice is None:
            return
        try:
            if choice == "show":
                cmd_show(_ns(job_id=job_id))
                _pause()
            elif choice == "tailor":
                use_llm = _choose("Use local LLM rewording?", [("Yes (slower)", "yes"), ("No", "no")])
                cmd_tailor(_ns(job_id=job_id, no_llm=(use_llm != "yes")))
                _pause()
            elif choice == "packet":
                cmd_packet(_ns(job_id=job_id, no_llm=False))
                _pause()
            elif choice == "prompt":
                cmd_prompt(_ns(job_id=job_id))
                _pause()
            elif choice == "import":
                path = _text("Reply file path (blank = out/<id>/llm_reply.txt)", "") or None
                cmd_import(_ns(job_id=job_id, replies=path))
                _pause()
            elif choice == "url":
                if job.get("url"):
                    webbrowser.open(job["url"])
            elif choice == "apply_url":
                if job.get("apply_url") or job.get("url"):
                    webbrowser.open(job.get("apply_url") or job["url"])
            elif choice == "status":
                st = _choose("New status", [(s, s) for s in APPLICATION_STATUSES])
                if st:
                    note = _text("Note (optional)", "") or None
                    cmd_apply(_ns(job_id=job_id, status=st, note=note, follow_up=None))
                    _pause()
        except KeyboardInterrupt:
            print("\n(cancelled)")


def applications_menu() -> None:
    cfg = load_config(None)
    conn = connect(db_path(cfg))
    rows = conn.execute(
        """
        SELECT a.job_id, a.status, a.applied_at, a.follow_up_at, j.title, j.company
        FROM applications a JOIN jobs j ON j.id = a.job_id
        ORDER BY a.updated_at DESC LIMIT 40
        """
    ).fetchall()
    options: list[tuple[str, Any]] = []
    for r in rows:
        label = f"[{r['status']:9}] {r['title'][:40]:40} @ {r['company'][:18]:18} applied={str(r['applied_at'] or '-')[:10]}"
        options.append((label, int(r["job_id"])))
    options.append(("Export all applications to CSV", "export"))
    options.append(("Today screen (target, follow-ups)", "today"))
    choice = _choose("Applications (newest first)", options, use_search=True)
    if choice is None:
        return
    if choice == "export":
        path = _text("CSV path", "out/applications.csv")
        cmd_export(_ns(csv=path))
        _pause()
    elif choice == "today":
        cmd_today(_ns())
        _pause()
    else:
        st = _choose("New status", [(s, s) for s in APPLICATION_STATUSES])
        if st:
            note = _text("Note (optional)", "") or None
            cmd_apply(_ns(job_id=choice, status=st, note=note, follow_up=None))
            _pause()
