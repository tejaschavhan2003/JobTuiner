"""jt - JobTuiner command line interface."""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import config as cfgmod
from .db import (
    APPLICATION_STATUSES,
    CLOSED_STATUSES,
    compute_job_hash,
    connect,
    get_application,
    get_job,
    get_score,
    init_db,
    job_to_dict,
    log_run,
    update_job_filter,
    upsert_application,
    upsert_job,
)
from .filters import FAMILY_LABELS, FilterRules, evaluate_job
from .models import FetchResult, RawJob
from .net import FetchError, Http
from .render import build_render_yaml, render_pdf
from .scoring import Embedder, Matcher, refresh_job_salary, score_job
from .sources import SOURCE_NAMES, enabled_sources, fetch_source
from .tailor import (
    _clean_candidate,
    build_gap_report,
    build_manual_prompt,
    default_limits,
    tailor_resume,
    trim_tailored,
    validate_rewrite,
    validate_summary,
)
from .textutil import format_lpa, now_iso, today_iso, truncate, days_since
from .llm import make_llm, parse_json_object
from .loading import spinner

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _load(cfg_path: str | None):
    cfg = cfgmod.load_config(cfg_path)
    return cfg


def _open_db(cfg):
    conn = connect(cfgmod.db_path(cfg))
    init_db(conn)
    return conn


def _fail(msg: str, code: int = 1):
    print(f"ERROR: {msg}")
    raise SystemExit(code)


def _print_fetch_result_line(name: str, fetched: int, new: int, updated: int, dup: int, rej: int, errors: list[str]):
    line = (
        f"  {name:10s} fetched={fetched:4d}  new={new:4d}  updated={updated:4d}  "
        f"duplicates={dup:3d}  rejected={rej:4d}"
    )
    if errors:
        line += f"  errors={len(errors)} (first: {truncate(errors[0], 90)})"
    print(line)


def _ingest_job(conn: sqlite3.Connection, job: RawJob, rules: FilterRules, fx: dict[str, float], cfg: dict) -> tuple[str, bool]:
    """Returns (status, eligible)."""
    salary_annual = refresh_job_salary(job.__dict__, cfg)
    eligible, reason, family = evaluate_job(
        title=job.title,
        location=job.location,
        remote=job.remote,
        posted_at=job.posted_at,
        salary_annual_inr=salary_annual,
        rules=rules,
    )
    h = compute_job_hash(job.company, job.title, job.location, job.remote)
    job_id, status = upsert_job(
        conn,
        source=job.source,
        source_job_id=job.source_job_id,
        company=job.company,
        title=job.title,
        location=job.location,
        remote=job.remote,
        url=job.url,
        apply_url=job.apply_url,
        description=job.description,
        salary_text=job.salary_text,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        salary_interval=job.salary_interval,
        salary_annual_inr=salary_annual,
        posted_at=job.posted_at,
        fetched_at=now_iso(),
        hash_value=h,
        eligible=eligible,
        reject_reason=reason or None,
        role_family=family,
    )
    return status, eligible


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------


def cmd_fetch(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    rules = FilterRules.from_config(cfg)
    fx = cfgmod.fx_rates(cfg)
    http = Http(
        cfg.get("general", {}).get("user_agent", "JobTuiner/0.2"),
        min_interval=1.05,
        timeout=60.0,
    )
    wanted = args.source or enabled_sources(cfg)
    unknown = [n for n in wanted if n not in SOURCE_NAMES]
    if unknown:
        _fail(f"unknown source(s): {', '.join(unknown)}. Known: {', '.join(SOURCE_NAMES)}")
    wanted = [n for n in wanted if n in enabled_sources(cfg)] or wanted

    results: dict[str, FetchResult] = {}
    with spinner(f"fetching {len(wanted)} sources (rate-limited, ~1 req/s)...") as set_status:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = {pool.submit(fetch_source, name, cfg, http): name for name in wanted}
            total = len(futures)
            done = 0
            for fut in as_completed(futures):
                name = futures[fut]
                try:
                    results[name] = fut.result()
                except Exception as exc:
                    results[name] = FetchResult(errors=[f"source failed: {exc}"])
                done += 1
                set_status(f"fetching sources... {done}/{total} done")

    total_new = 0
    for name in wanted:
        res = results.get(name, FetchResult(errors=["skipped"]))
        counts = {"new": 0, "updated": 0, "duplicate": 0, "rejected": 0}
        for job in res.jobs:
            try:
                status, eligible = _ingest_job(conn, job, rules, fx, cfg)
                counts[status] = counts.get(status, 0) + 1
                if not eligible:
                    counts["rejected"] += 1
            except sqlite3.Error as exc:
                res.errors.append(f"{name} row {job.source_job_id}: {exc}")
        conn.commit()
        log_run(
            conn,
            started_at=now_iso(),
            finished_at=now_iso(),
            source=name,
            fetched=len(res.jobs),
            new=counts["new"],
            updated=counts["updated"],
            duplicates=counts["duplicate"],
            rejected=counts["rejected"],
            errors=res.errors,
        )
        conn.commit()
        _print_fetch_result_line(
            name, len(res.jobs), counts["new"], counts["updated"], counts["duplicate"], counts["rejected"], res.errors
        )
        total_new += counts["new"]

    print(f"ingest done: {total_new} new jobs stored")
    if args.no_score:
        return 0
    n = _score_missing(conn, cfg, quiet=False)
    if n == 0:
        print("scoring: nothing new to score")
    return 0


def _score_missing(conn, cfg, quiet: bool = True, limit: int | None = None) -> int:
    rows = conn.execute(
        """
        SELECT j.id FROM jobs j
        LEFT JOIN scores s ON s.job_id = j.id
        WHERE s.job_id IS NULL AND j.eligible = 1
        ORDER BY j.posted_at DESC
        """
    ).fetchall()
    ids = [r["id"] for r in rows]
    if limit:
        ids = ids[:limit]
    if not ids:
        return 0
    with spinner("loading embedding model (first run may download ~30 MB)..."):
        matcher = Matcher(cfg)
    if quiet:
        for jid in ids:
            job = get_job(conn, jid)
            if job:
                score_job(conn, job, matcher, cfg)
        conn.commit()
        return len(ids)
    print(f"scoring {len(ids)} jobs with {matcher.embedder.label} ...")
    done = 0
    for jid in ids:
        job = get_job(conn, jid)
        if job:
            score_job(conn, job, matcher, cfg)
            done += 1
            if done % 25 == 0:
                print(f"  scored {done}/{len(ids)}")
    conn.commit()
    print(f"scoring done: {done} jobs")
    return done


def cmd_score(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    if args.job_id:
        job = get_job(conn, args.job_id)
        if not job:
            _fail(f"no job with id {args.job_id}")
        with spinner("loading embedding model..."):
            matcher = Matcher(cfg)
        result = score_job(conn, job, matcher, cfg)
        conn.commit()
        print(f"scored job {args.job_id}: {result['score']}/100 ({matcher.embedder.label})")
        return 0
    if args.all:
        rows = conn.execute("SELECT id FROM jobs WHERE eligible = 1 ORDER BY posted_at DESC").fetchall()
        ids = [r["id"] for r in rows]
    else:
        return _score_missing(conn, cfg, quiet=False) or 0
    if not ids:
        print("nothing to score")
        return 0
    with spinner("loading embedding model (first run may download ~30 MB)..."):
        matcher = Matcher(cfg)
    print(f"scoring {len(ids)} eligible jobs with {matcher.embedder.label} ...")
    for i, jid in enumerate(ids, 1):
        job = get_job(conn, jid)
        if job:
            score_job(conn, job, matcher, cfg)
        if i % 25 == 0:
            print(f"  scored {i}/{len(ids)}")
    conn.commit()
    print("scoring done")
    return 0


def cmd_refilter(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    rules = FilterRules.from_config(cfg)
    rows = conn.execute("SELECT * FROM jobs").fetchall()
    changed = 0
    for row in rows:
        job = job_to_dict(row)
        eligible, reason, family = evaluate_job(
            title=job["title"],
            location=job.get("location"),
            remote=job.get("remote", False),
            posted_at=job.get("posted_at"),
            salary_annual_inr=job.get("salary_annual_inr"),
            rules=rules,
        )
        if bool(job.get("eligible")) != eligible or (job.get("reject_reason") or "") != (reason or "") or (
            job.get("role_family") or ""
        ) != (family or ""):
            update_job_filter(conn, job["id"], eligible, reason or None, family)
            changed += 1
    conn.commit()
    print(f"refilter done: {changed} of {len(rows)} jobs changed eligibility")
    return 0


def cmd_sources(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    enabled = set(enabled_sources(cfg))
    print(f"{'source':12s} {'state':8s} {'boards':7s} {'jobs':7s} {'eligible':9s} last run")
    for name in SOURCE_NAMES:
        src_cfg = cfg.get("sources", {}).get(name, {})
        boards = src_cfg.get("boards", {})
        n_boards = len(boards) if isinstance(boards, dict) else 0
        cnt = conn.execute("SELECT COUNT(*) c FROM jobs WHERE source = ?", (name,)).fetchone()["c"]
        ok = conn.execute("SELECT COUNT(*) c FROM jobs WHERE source = ? AND eligible = 1", (name,)).fetchone()["c"]
        last = conn.execute(
            "SELECT started_at, errors FROM runs WHERE source = ? ORDER BY id DESC LIMIT 1", (name,)
        ).fetchone()
        state = "enabled" if name in enabled else "disabled"
        last_txt = "-"
        if last:
            last_txt = str(last["started_at"])[:19]
            try:
                import json as _json

                errs = _json.loads(last["errors"] or "[]")
                if errs:
                    last_txt += f" ({len(errs)} errors)"
            except Exception:
                pass
        print(f"{name:12s} {state:8s} {n_boards:<7d} {cnt:<7d} {ok:<9d} {last_txt}")
    return 0


def _list_query(conn, args_like) -> list[sqlite3.Row]:
    where = ["j.eligible = 1"]
    params: list = []
    if not getattr(args_like, "all", False):
        where.append("(a.status IS NULL OR a.status = 'prepared')")
    if getattr(args_like, "source", None):
        where.append("j.source = ?")
        params.append(args_like.source)
    if getattr(args_like, "family", None):
        where.append("COALESCE(s.role_family, j.role_family) = ?")
        params.append(args_like.family)
    if getattr(args_like, "remote", False):
        where.append("j.remote = 1")
    if getattr(args_like, "min_score", None) is not None:
        where.append("COALESCE(s.score, -1) >= ?")
        params.append(args_like.min_score)
    sql = f"""
        SELECT j.*, s.score AS score_val, COALESCE(s.role_family, j.role_family) AS fam, a.status AS app_status
        FROM jobs j
        LEFT JOIN scores s ON s.job_id = j.id
        LEFT JOIN applications a ON a.job_id = j.id
        WHERE {' AND '.join(where)}
        ORDER BY COALESCE(s.score, -1) DESC, j.posted_at DESC
        LIMIT ?
    """
    params.append(args_like.limit)
    return conn.execute(sql, params).fetchall()


def cmd_list(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    rows = _list_query(conn, args)
    total = conn.execute("SELECT COUNT(*) c FROM jobs WHERE eligible = 1").fetchone()["c"]
    target = cfg.get("general", {}).get("daily_application_target", 3)
    print(
        f"{'ID':>6} {'SCORE':>6}  {'TITLE':40}  {'COMPANY':22}  {'LOCATION':28}  {'SALARY':>9}  {'POSTED':10} {'SOURCE':9} {'APP':9}"
    )
    for r in rows:
        job = job_to_dict(r)
        loc = job.get("location") or ""
        loc = ("R " + loc) if job.get("remote") else ("O " + loc)
        sal = format_lpa(job.get("salary_annual_inr"))
        score = "-" if r["score_val"] is None else f"{r['score_val']:.0f}"
        posted = (job.get("posted_at") or "-")[:10]
        app = r["app_status"] or ""
        print(
            f"{job['id']:>6} {score:>6}  {truncate(job['title'], 40):40}  {truncate(job['company'], 22):22}  "
            f"{truncate(loc, 28):28}  {sal:>9}  {posted:10} {job['source']:9} {app:9}"
        )
    print(f"-- {len(rows)} shown of {total} eligible jobs (target: {target} applications/day)")
    return 0


def cmd_show(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    job = get_job(conn, args.job_id)
    if not job:
        _fail(f"no job with id {args.job_id}")
    score = get_score(conn, args.job_id)
    app = get_application(conn, args.job_id)
    print(f"JOB {job['id']}  [{job['source']}]")
    print(f"  title:    {job['title']}")
    print(f"  company:  {job['company']}")
    print(f"  location: {job.get('location') or '-'}  remote={job.get('remote')}")
    print(f"  posted:   {job.get('posted_at') or '-'}   fetched: {str(job.get('fetched_at'))[:19]}")
    print(f"  url:      {job.get('url') or '-'}")
    print(f"  apply:    {job.get('apply_url') or '-'}")
    print(
        f"  salary:   {job.get('salary_text') or '-'}  "
        f"(annual est: {format_lpa(job.get('salary_annual_inr'))})"
    )
    print(f"  eligible: {job.get('eligible')}" + (f"  reason: {job.get('reject_reason')}" if job.get("reject_reason") else ""))
    if score:
        print(
            f"  score:    {score.get('score')}/100 "
            f"(embed {score.get('score_embed')}, keyword {score.get('score_keyword')}, title {score.get('score_title')}) "
            f"family={score.get('role_family')}"
        )
        mk = ", ".join(score.get("matched_keywords", []))
        ms = ", ".join(score.get("missing_keywords", []))
        print(f"  matched:  {truncate(mk, 500) or '-'}")
        print(f"  missing:  {truncate(ms, 500) or '-'}")
    else:
        print("  score:    not scored yet (run: jt score --new)")
    if app:
        print(f"  status:   {app['status']}  applied_at={app.get('applied_at') or '-'}")
        if app.get("notes"):
            print(f"  notes:    {app['notes']}")
    print()
    print("---- description (first 7000 chars) ----")
    desc = job.get("description") or "(no description stored)"
    print(desc[:7000])
    if len(desc) > 7000:
        print(f"... ({len(desc) - 7000} more chars in DB)")
    return 0


TRIM_STEPS: list[dict] = [
    {"current_org_bullets": 3},
    {"project_bullets": 1},
    {"max_skills_groups": 6},
    {"max_projects": 2},
    {"max_skills_groups": 5},
    {"older_org_bullets": 1},
    {"max_skills_groups": 4},
    {"include_certifications": False},
    {"include_projects": False},
]


def cmd_prompt(args) -> int:
    """Manual AI mode: write a ready-to-paste prompt for one job."""
    cfg = _load(args.config)
    conn = _open_db(cfg)
    job = get_job(conn, args.job_id)
    if not job:
        _fail(f"no job with id {args.job_id}")
    if not job.get("eligible"):
        _fail(f"job {args.job_id} is not eligible ({job.get('reject_reason')}); use a job from 'jt list'")
    outdir = cfgmod.out_dir(cfg) / str(args.job_id)
    outdir.mkdir(parents=True, exist_ok=True)
    with spinner("loading embedding model..."):
        matcher = Matcher(cfg)
    score = get_score(conn, args.job_id)
    with spinner("selecting the best bullets..."):
        tailored = tailor_resume(job, score, cfg, matcher, llm=None, use_llm=False)
    prompt = build_manual_prompt(job, tailored, cfg)
    path = outdir / "llm_prompt.txt"
    path.write_text(prompt, encoding="utf-8")
    print(f"prompt written: {path}")
    print("next steps:")
    print("  1. open the file, copy everything, paste it into any AI chat (ChatGPT / Claude / ...)")
    print(f"  2. save the AI's JSON reply to: {outdir / 'llm_reply.txt'}")
    print(f"  3. run: jt import {args.job_id}")
    return 0


def cmd_import(args) -> int:
    """Manual AI mode: apply a pasted LLM reply (JSON) and re-render the PDF."""
    cfg = _load(args.config)
    conn = _open_db(cfg)
    job = get_job(conn, args.job_id)
    if not job:
        _fail(f"no job with id {args.job_id}")
    if not job.get("eligible"):
        _fail(f"job {args.job_id} is not eligible ({job.get('reject_reason')}); use a job from 'jt list'")
    outdir = cfgmod.out_dir(cfg) / str(args.job_id)
    outdir.mkdir(parents=True, exist_ok=True)
    reply_path = Path(args.replies) if args.replies else outdir / "llm_reply.txt"
    if not reply_path.exists():
        _fail(f"reply file not found: {reply_path}\npaste the AI's answer there first (run: jt prompt {args.job_id})")
    content = reply_path.read_text(encoding="utf-8", errors="replace")
    parsed = parse_json_object(content)
    rewrites_raw = parsed.get("rewrites") or []
    rewrites = {
        str(i.get("id")): str(i.get("text", "")).strip()
        for i in rewrites_raw
        if isinstance(i, dict) and i.get("id") and isinstance(i.get("text"), str)
    }
    cand_summary = parsed.get("summary") if isinstance(parsed.get("summary"), str) else None
    if not rewrites and not cand_summary:
        _fail(
            "no usable JSON found in the reply - it must contain "
            '{"rewrites": [{"id": ..., "text": ...}], "summary": "..."}'
        )
    with spinner("loading embedding model..."):
        matcher = Matcher(cfg)
    score = get_score(conn, args.job_id)
    with spinner("building tailored resume..."):
        tailored = tailor_resume(job, score, cfg, matcher, llm=None, use_llm=False)
    applied = 0
    rejected = 0
    for section in ("experience", "projects"):
        for entry in tailored.get(section, []):
            for rec in entry.get("bullets", []):
                cand = rewrites.get(str(rec["id"]))
                if not cand:
                    continue
                good, why = validate_rewrite(rec["original_text"], cand)
                if good:
                    rec["text"] = _clean_candidate(cand)
                    rec["rewritten"] = True
                    applied += 1
                else:
                    rejected += 1
                    tailored["llm"].setdefault("rewrites_rejected", []).append(
                        {"id": rec["id"], "reason": why}
                    )
    llm_info = tailored["llm"]
    llm_info["used"] = bool(applied or cand_summary)
    llm_info["model"] = "manual paste"
    llm_info["rewrites_applied"] = applied
    if cand_summary:
        good, why = validate_summary(matcher.profile_text, matcher.resume_keywords, cand_summary)
        if good:
            tailored["summary"]["text"] = _clean_candidate(cand_summary)
            tailored["summary"]["source"] = "llm"
            llm_info["summary_source"] = "llm"
        else:
            llm_info["summary_rejected_reason"] = why
            print(f"  summary rejected by validator ({why}) - keeping master summary")
    print(f"applied {applied} rewrite(s); rejected {rejected}")
    master = matcher.master
    max_pages = int(cfg.get("resume", {}).get("max_pages", 1))
    tailored, pdf, pages = _render_with_limits(tailored, master, cfg, outdir, max_pages)
    with open(outdir / "tailored.json", "w", encoding="utf-8") as f:
        json.dump(tailored, f, ensure_ascii=False, indent=2)
    with open(outdir / "gap_report.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(build_gap_report(job, score, tailored))
    print(f"resume:    {pdf} ({pages} page(s))")
    print(f"provenance: {outdir / 'gap_report.md'}")
    return 0


def _render_with_limits(tailored, master, cfg, outdir: Path, max_pages: int):
    """Render; if pages exceed the limit, deterministically trim and retry.

    Trim steps are cumulative: each one removes a little more content.
    """
    current = tailored
    params: dict = {}
    step_no = 0
    with spinner("rendering PDF (fit to 1 page)...") as set_status:
        pdf, pages = render_pdf(build_render_yaml(current, master, cfg), outdir)
        for step in TRIM_STEPS:
            if pages <= max_pages:
                break
            step_no += 1
            set_status(f"rendering PDF... {pages} pages, trimming (step {step_no})...")
            params.update(step)
            current = trim_tailored(current, **params)
            pdf, pages = render_pdf(build_render_yaml(current, master, cfg), outdir)
    return current, pdf, pages


def _tailor_job(conn, cfg, job_id: int, use_llm: bool, outdir: Path) -> tuple[dict, Path, int]:
    job = get_job(conn, job_id)
    if not job:
        _fail(f"no job with id {job_id}")
    if not job.get("eligible"):
        _fail(f"job {job_id} is not eligible ({job.get('reject_reason')}); use a job from 'jt list'")
    matcher: Matcher
    with spinner("loading embedding model..."):
        matcher = Matcher(cfg)
    llm = make_llm(cfg, enabled=use_llm)
    score = get_score(conn, job_id)
    with spinner(f"tailoring ({matcher.embedder.label}, LLM {'on' if llm else 'off'})..."):
        tailored = tailor_resume(job, score, cfg, matcher, llm=llm, use_llm=llm is not None)
    master = matcher.master
    max_pages = int(cfg.get("resume", {}).get("max_pages", 1))
    tailored, pdf, pages = _render_with_limits(tailored, master, cfg, outdir, max_pages)

    with open(outdir / "tailored.json", "w", encoding="utf-8") as f:
        json.dump(tailored, f, ensure_ascii=False, indent=2)
    with open(outdir / "gap_report.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(build_gap_report(job, score, tailored))
    return tailored, pdf, pages


def cmd_tailor(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    outdir = cfgmod.out_dir(cfg) / str(args.job_id)
    outdir.mkdir(parents=True, exist_ok=True)
    tailored, pdf, pages = _tailor_job(conn, cfg, args.job_id, use_llm=not args.no_llm, outdir=outdir)
    llm = tailored.get("llm", {})
    print(f"tailored job {args.job_id}: {tailored['headline']}")
    print(f"  resume:   {pdf}")
    print(f"  pages:    {pages}")
    print(f"  gap:      {len(tailored.get('missing_keywords', []))} missing / {len(tailored.get('matched_keywords', []))} matched keywords")
    print(f"  LLM:      {'yes (' + str(llm.get('model')) + '), rewrites applied ' + str(llm.get('rewrites_applied', 0)) + ', rejected ' + str(len(llm.get('rewrites_rejected', []))) if llm.get('used') else 'no'}")
    print(f"  provenance: {outdir / 'gap_report.md'}")
    return 0


def cmd_packet(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    job = get_job(conn, args.job_id)
    if not job:
        _fail(f"no job with id {args.job_id}")
    outdir = cfgmod.out_dir(cfg) / str(args.job_id)
    outdir.mkdir(parents=True, exist_ok=True)
    tailored_path = outdir / "tailored.json"
    pdf_path = outdir / "resume.pdf"
    if not tailored_path.exists() or not pdf_path.exists():
        print(f"packet: tailoring job {args.job_id} first ...")
        _tailor_job(conn, cfg, args.job_id, use_llm=not args.no_llm, outdir=outdir)
    with open(tailored_path, "r", encoding="utf-8") as f:
        tailored = json.load(f)
    score = get_score(conn, args.job_id)
    notes = f"""# Application notes - {job['title']} @ {job['company']}

- Job ID: {job['id']} (source: {job['source']})
- Location: {job.get('location') or '-'} (remote={bool(job.get('remote'))})
- URL: {job.get('url') or '-'}
- Apply here: {job.get('apply_url') or job.get('url') or '-'}
- Salary: {job.get('salary_text') or '-'} (est. annual {format_lpa(job.get('salary_annual_inr'))})
- Score: {score.get('score') if score else '-'} / 100
- Target role family: {tailored.get('family', '-')}
- Tailored headline: {tailored.get('headline', '-')}

## Keywords matched / missing
- matched: {', '.join(tailored.get('matched_keywords', [])) or '-'}
- missing (NOT added to resume): {', '.join(tailored.get('missing_keywords', [])) or '-'}

## Checklist
- [ ] Read `resume.pdf` and confirm every line is true
- [ ] Read `gap_report.md` (provenance of every bullet)
- [ ] Open the apply URL and submit manually (never auto-submit)
- [ ] Run: jt apply {job['id']} --status applied
- [ ] (optional) add a note below

## Notes
(nothing yet)
"""
    (outdir / "notes.md").write_text(notes, encoding="utf-8")
    app = get_application(conn, args.job_id)
    upsert_application(
        conn,
        args.job_id,
        status=(app or {}).get("status") or "prepared",
        now=now_iso(),
        prepared_at=now_iso(),
        resume_path=str(pdf_path),
    )
    conn.commit()
    print(f"packet ready: {outdir}")
    print(f"  resume.pdf, tailored.json, gap_report.md, notes.md")
    print(f"  next: open {job.get('apply_url') or job.get('url')} and submit, then: jt apply {args.job_id} --status applied")
    return 0


def cmd_apply(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    job = get_job(conn, args.job_id)
    if not job:
        _fail(f"no job with id {args.job_id}")
    if args.status not in APPLICATION_STATUSES:
        _fail(f"invalid status '{args.status}'. valid: {', '.join(APPLICATION_STATUSES)}")
    app = get_application(conn, args.job_id)
    now = now_iso()
    applied_at = app.get("applied_at") if app else None
    if args.status == "applied" and not applied_at:
        applied_at = now
    follow_up = None
    if args.follow_up is not None:
        from datetime import date, timedelta

        follow_up = (date.today() + timedelta(days=args.follow_up)).isoformat()
    upsert_application(
        conn,
        args.job_id,
        status=args.status,
        now=now,
        applied_at=applied_at,
        notes=args.note,
        follow_up_at=follow_up,
    )
    conn.commit()
    print(f"job {args.job_id} ({job['title']} @ {job['company']}): status -> {args.status}")
    if args.status == "applied":
        target = int(cfg.get("general", {}).get("daily_application_target", 3))
        today = today_iso()
        cnt = conn.execute(
            "SELECT COUNT(*) c FROM applications WHERE status = 'applied' AND substr(applied_at, 1, 10) = ?",
            (today,),
        ).fetchone()["c"]
        print(f"applications today: {cnt} / target {target}")
    return 0


def cmd_today(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    target = int(cfg.get("general", {}).get("daily_application_target", 3))
    today = today_iso()
    cnt = conn.execute(
        "SELECT COUNT(*) c FROM applications WHERE status = 'applied' AND substr(applied_at, 1, 10) = ?",
        (today,),
    ).fetchone()["c"]
    prepared = conn.execute(
        "SELECT COUNT(*) c FROM applications WHERE status = 'prepared'"
    ).fetchone()["c"]
    followups = conn.execute(
        """
        SELECT j.id, j.title, j.company, a.follow_up_at FROM applications a
        JOIN jobs j ON j.id = a.job_id
        WHERE a.follow_up_at IS NOT NULL AND a.follow_up_at <= ? AND a.status IN ('applied','interview','ghosted')
        ORDER BY a.follow_up_at ASC LIMIT 10
        """,
        (today,),
    ).fetchall()
    print(f"today: {cnt} applied / target {target}   prepared-not-yet-applied: {prepared}")
    if cnt >= target:
        print("target reached for today - nice.")
    else:
        print(f"remaining today: {target - cnt}")
    if followups:
        print("follow-ups due:")
        for r in followups:
            print(f"  {r['id']:>6}  {r['follow_up_at']}  {truncate(r['title'], 40):40}  {truncate(r['company'], 22)}")
    print()
    print("top unapplied eligible jobs:")
    args.limit = 10
    args.all = False
    rows = _list_query(conn, args)
    for r in rows:
        job = job_to_dict(r)
        sal = format_lpa(job.get("salary_annual_inr"))
        score = "-" if r["score_val"] is None else f"{r['score_val']:.0f}"
        loc = ("R " if job.get("remote") else "O ") + (job.get("location") or "")
        print(
            f"  {job['id']:>6} {score:>5}  {truncate(job['title'], 38):38}  {truncate(job['company'], 20):20}  "
            f"{truncate(loc, 26):26}  {sal:>9}  {job['source']:9}"
        )
    return 0


def cmd_export(args) -> int:
    cfg = _load(args.config)
    conn = _open_db(cfg)
    outdir = cfgmod.out_dir(cfg)
    outdir.mkdir(parents=True, exist_ok=True)
    path = Path(args.csv) if args.csv else outdir / "applications.csv"
    rows = conn.execute(
        """
        SELECT a.job_id, a.status, a.applied_at, a.follow_up_at, a.resume_path, a.notes,
               j.company, j.title, j.location, j.remote, j.url, j.source,
               s.score, j.salary_annual_inr
        FROM applications a
        JOIN jobs j ON j.id = a.job_id
        LEFT JOIN scores s ON s.job_id = a.job_id
        ORDER BY a.job_id
        """
    ).fetchall()
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "job_id", "status", "applied_at", "follow_up_at", "resume_path", "notes",
                "company", "title", "location", "remote", "url", "source", "score", "salary_annual_inr",
            ]
        )
        for r in rows:
            d = dict(r)
            d["remote"] = bool(d["remote"])
            w.writerow([d[c] if d[c] is not None else "" for c in d.keys()])
    print(f"exported {len(rows)} rows -> {path}")
    return 0


def cmd_config(args) -> int:
    cfg = _load(args.config)
    print(f"config file: {cfg['_path']}")
    print(f"root:        {cfg['_root']}")
    print(f"db:          {cfgmod.db_path(cfg)}")
    print(f"resume dir:  {cfgmod.resume_dir(cfg)}")
    print(f"out dir:     {cfgmod.out_dir(cfg)}")
    rules = FilterRules.from_config(cfg)
    print(f"families:    {', '.join(rules.families)}")
    print(f"onsite cities: {', '.join(rules.onsite_cities)}")
    print(f"salary floor: {rules.salary_floor_inr / 100000:.0f} LPA (annual INR)")
    print(f"max age:     {rules.max_age_days} days")
    print(f"sources:     {', '.join(enabled_sources(cfg))}")
    sc = cfg.get("scoring", {})
    print(f"scoring:     weights e/k/t = {sc.get('embedding_weight')}/{sc.get('keyword_weight')}/{sc.get('title_weight')}, cos floor/ceil = {sc.get('cos_floor')}/{sc.get('cos_ceil')}")
    llm = cfg.get("llm", {})
    print(f"llm:         {llm.get('provider')} {llm.get('host')} model={llm.get('model')} enabled={llm.get('enabled')}")
    return 0


def cmd_doctor(args) -> int:
    cfg = _load(args.config)
    ok = True

    def check(name: str, good: bool, detail: str = ""):
        nonlocal ok
        print(f"  [{'OK' if good else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))
        if not good:
            ok = False

    print("JobTuiner doctor")
    try:
        conn = _open_db(cfg)
        check("config + database", True, str(cfgmod.db_path(cfg)))
    except Exception as exc:
        check("config + database", False, str(exc))
        return 1
    try:
        master = __import__("json").load(open(cfgmod.resume_dir(cfg) / "master.json", encoding="utf-8"))
        check("master.json", bool(master.get("basics", {}).get("name")), master.get("basics", {}).get("name", ""))
    except Exception as exc:
        check("master.json", False, str(exc))
    try:
        bullets = __import__("jobtuiner.scoring", fromlist=["load_bullets"]).load_bullets(cfg)
        ids = [b.get("id") for b in bullets]
        check("bullets.yaml", len(bullets) > 0 and len(ids) == len(set(ids)), f"{len(bullets)} bullets, unique ids={len(set(ids))}")
    except Exception as exc:
        check("bullets.yaml", False, str(exc))
    with spinner("loading embedding model (first run may download ~30 MB)..."):
        emb = Embedder(cfg.get("scoring", {}).get("embedding_model"))
    check("embedding model", emb.model is not None, emb.label if emb.model is not None else emb.load_error)
    try:
        import rendercv  # noqa: F401

        check("rendercv import", True)
    except Exception as exc:
        check("rendercv import", False, str(exc))
    llm = make_llm(cfg)
    if llm is None:
        check("llm provider", True, "manual mode (use: jt prompt <id> / jt import <id>)")
    else:
        good, detail = llm.available()
        check(f"llm ({llm.provider})", good, detail)
    try:
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            mini = {
                "cv": {
                    "name": "Test User",
                    "location": "Test City",
                    "email": "t@example.com",
                    "sections": {"summary": ["Render check."]},
                },
                "design": {"theme": "engineeringresumes"},
            }
            from .render import render_pdf

            with spinner("test-rendering a PDF..."):
                _, pages = render_pdf(mini, Path(td))
            check("rendercv render test", pages >= 1, f"{pages} page(s)")
    except Exception as exc:
        check("rendercv render test", False, str(exc)[:300])
    print("all good" if ok else "some checks failed")
    return 0 if ok else 1


def cmd_resume(args) -> int:
    cfg = _load(args.config)
    import json

    master = json.load(open(cfgmod.resume_dir(cfg) / "master.json", encoding="utf-8"))
    bullets = __import__("jobtuiner.scoring", fromlist=["load_bullets"]).load_bullets(cfg)
    print(f"master: {master['basics']['name']} - {master['basics'].get('label', '')}")
    print(f"  work: {len(master.get('work', []))} entries, projects: {len(master.get('projects', []))}, skills: {len(master.get('skills', []))} groups")
    ids = [b.get("id") for b in bullets]
    dupes = {i for i in ids if ids.count(i) > 1}
    print(f"  bullet bank: {len(bullets)} bullets, duplicate ids: {len(dupes) or 'none'}")
    for org in master.get("work", []):
        print(f"    {org.get('name')}: {org.get('position')} ({org.get('startDate')} - {org.get('endDate') or 'present'})")
    rdir = cfgmod.resume_dir(cfg)
    if (rdir / "master.draft.json").is_file():
        print("  NOTE: import drafts found - review them, then run: jt resume apply-draft")
    return 0


def cmd_resume_edit(args) -> int:
    from .resume_editor import edit_resume

    cfg = _load(args.config)
    edit_resume(cfg)
    return 0


def cmd_resume_import(args) -> int:
    from . import resume_import
    from .llm import LLMError, parse_json_object

    cfg = _load(args.config)
    try:
        text = resume_import.extract_text(args.file)
    except Exception as exc:
        _fail(str(exc))
    if len(text) < 200:
        _fail("extracted text is too short - is this actually a resume?")
    if args.from_reply:
        reply_path = Path(args.from_reply)
        if not reply_path.is_file():
            _fail(f"reply file not found: {reply_path}")
        parsed = parse_json_object(reply_path.read_text(encoding="utf-8", errors="replace"))
        if not isinstance(parsed, dict) or not isinstance(parsed.get("work"), list):
            _fail("reply JSON missing 'work'/'basics' - check the reply file")
        master_raw = parsed
    else:
        llm = make_llm(cfg)
        if llm is None:
            rdir = cfgmod.resume_dir(cfg)
            prompt_path = rdir / "import_prompt.txt"
            prompt_path.write_text(resume_import.build_prompt(text), encoding="utf-8")
            print(f"manual AI mode - prompt written: {prompt_path}")
            print("  1. copy the file's contents into any AI web chat (ChatGPT / Claude / ...)")
            print("  2. save the AI's JSON reply to a file, then run:")
            print(f'     jt resume import "{args.file}" --from-reply "<reply file>"')
            return 0
        with spinner(f"structuring resume with {llm.provider} ({llm.model})..."):
            try:
                master_raw = resume_import.structure_with_llm(cfg, text)
            except (LLMError, RuntimeError, ValueError) as exc:
                _fail(f"resume import failed: {exc}")
    master = resume_import.normalize_master(master_raw, args.name)
    bullets = resume_import.bullets_from_master(master, text)
    flagged = [b for b in bullets if b.get("_flag")]
    paths = resume_import.write_drafts(cfg, master, bullets, flagged)
    print(f"master draft:   {paths['master_draft']}")
    print(f"bullets draft:  {paths['bullets_draft']}  ({len(bullets)} bullets, {len(flagged)} flagged for review)")
    print(f"report:         {paths['report']}")
    print(f"candidate: {master['basics'].get('name', '?')} - {len(master.get('work', []))} work entries, {len(master.get('skills', []))} skill groups")
    print("REVIEW the drafts (they become your resume!), then run: jt resume apply-draft")
    return 0


def cmd_resume_apply(args) -> int:
    from . import resume_import

    cfg = _load(args.config)
    with spinner("applying resume draft..."):
        try:
            report = resume_import.apply_drafts(cfg)
        except (FileNotFoundError, ValueError) as exc:
            _fail(str(exc))
    print(f"master resume replaced: {report['name']}")
    print(f"  work entries: {report['work']}, bullets in bank: {report['bullets']}")
    if report["backups"]:
        print(f"  backups: {', '.join(report['backups'])}")
    print("next: jt resume (inspect) and jt doctor (verify everything loads)")
    return 0


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jt", description="JobTuiner - local job application pipeline (CLI)")
    p.add_argument("--config", help="path to config.toml", default=None)
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("fetch", help="fetch jobs from all enabled sources, filter, store, score")
    sp.add_argument("--source", action="append", help="restrict to one source (repeatable)")
    sp.add_argument("--no-score", action="store_true", help="skip scoring after fetch")
    sp.set_defaults(func=cmd_fetch)

    sp = sub.add_parser("list", help="list eligible jobs ranked by score")
    sp.add_argument("--min-score", type=float, default=None)
    sp.add_argument("--limit", type=int, default=20)
    sp.add_argument("--family", choices=["swe", "devops", "linux"], default=None)
    sp.add_argument("--source", default=None)
    sp.add_argument("--remote", action="store_true")
    sp.add_argument("--all", action="store_true", help="include applied/closed jobs")
    sp.set_defaults(func=cmd_list)

    sp = sub.add_parser("show", help="show one job in detail")
    sp.add_argument("job_id", type=int)
    sp.set_defaults(func=cmd_show)

    sp = sub.add_parser("score", help="(re)score jobs")
    sp.add_argument("job_id", type=int, nargs="?")
    sp.add_argument("--all", action="store_true", help="rescore every eligible job")
    sp.add_argument("--new", action="store_true", help="score jobs without a score yet")
    sp.set_defaults(func=cmd_score)

    sp = sub.add_parser("refilter", help="re-apply hard filters to all stored jobs")
    sp.set_defaults(func=cmd_refilter)

    sp = sub.add_parser("tailor", help="tailor a resume for one job and render the PDF")
    sp.add_argument("job_id", type=int)
    sp.add_argument("--no-llm", action="store_true", help="skip local LLM rewording/summary")
    sp.set_defaults(func=cmd_tailor)

    sp = sub.add_parser("packet", help="prepare the application folder (resume + notes)")
    sp.add_argument("job_id", type=int)
    sp.add_argument("--no-llm", action="store_true")
    sp.set_defaults(func=cmd_packet)

    sp = sub.add_parser("prompt", help="manual AI mode: write a ready-to-paste prompt for one job")
    sp.add_argument("job_id", type=int)
    sp.set_defaults(func=cmd_prompt)

    sp = sub.add_parser("import", help="manual AI mode: apply a pasted AI reply (JSON) and re-render")
    sp.add_argument("job_id", type=int)
    sp.add_argument("--replies", default=None, help="path to the pasted reply (default out/<id>/llm_reply.txt)")
    sp.set_defaults(func=cmd_import)

    sp = sub.add_parser("apply", help="record application status for a job")
    sp.add_argument("job_id", type=int)
    sp.add_argument("--status", required=True, choices=APPLICATION_STATUSES)
    sp.add_argument("--note", default=None)
    sp.add_argument("--follow-up", type=int, default=None, metavar="DAYS")
    sp.set_defaults(func=cmd_apply)

    sp = sub.add_parser("today", help="daily application progress + follow-ups + top jobs")
    sp.set_defaults(func=cmd_today)

    sp = sub.add_parser("export", help="export applications to CSV")
    sp.add_argument("--csv", default=None)
    sp.set_defaults(func=cmd_export)

    sp = sub.add_parser("sources", help="show configured sources and their DB stats")
    sp.set_defaults(func=cmd_sources)

    sp = sub.add_parser("refilterx", help=argparse.SUPPRESS)
    sp.set_defaults(func=cmd_refilter)

    sp = sub.add_parser("config", help="show effective configuration")
    sp.set_defaults(func=cmd_config)

    sp = sub.add_parser("doctor", help="check environment: db, resume data, embedding model, rendercv, ollama")
    sp.set_defaults(func=cmd_doctor)

    sp = sub.add_parser("menu", help="interactive terminal menu (default when run with no arguments)")
    sp.set_defaults(func=lambda args: __import__("jobtuiner.menu", fromlist=["run_menu"]).run_menu() or 0)

    sp = sub.add_parser("resume", help="inspect master resume + bullet bank; 'resume import' loads a new CV")
    rsub = sp.add_subparsers(dest="resume_cmd")
    sp.set_defaults(func=cmd_resume)

    rsp = rsub.add_parser("import", help="import a resume file (PDF/DOCX/TXT/MD) into review drafts")
    rsp.add_argument("file", help="path to the resume file")
    rsp.add_argument("--from-reply", default=None, dest="from_reply", help="JSON reply from a web chat (manual AI mode)")
    rsp.add_argument("--name", default=None, help="override the candidate name")
    rsp.set_defaults(func=cmd_resume_import)

    rsp = rsub.add_parser("edit", help="interactive editor: contact info + bullet bank")
    rsp.set_defaults(func=cmd_resume_edit)

    rsp = rsub.add_parser("apply-draft", help="replace master.json/bullets.yaml with the reviewed drafts (backs up old)")
    rsp.set_defaults(func=cmd_resume_apply)
    return p


def main(argv: list[str] | None = None) -> int:
    argv_list = list(sys.argv[1:]) if argv is None else list(argv)
    if not argv_list or argv_list[0] == "menu":
        try:
            from .menu import run_menu

            return run_menu() or 0
        except Exception as exc:
            print(f"interactive menu unavailable ({exc}); falling back to command help\n")
            build_parser().print_help()
            return 2
    parser = build_parser()
    args = parser.parse_args(argv_list)
    try:
        return args.func(args)
    except FetchError as exc:
        print(f"ERROR: {exc}")
        return 2
    except KeyboardInterrupt:
        print("interrupted")
        return 130
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
