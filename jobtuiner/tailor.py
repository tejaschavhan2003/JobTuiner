"""Resume tailoring: deterministic bullet-bank selection + optional validated LLM rewording."""
from __future__ import annotations

import copy
import re
from typing import Any

from .filters import FAMILY_LABELS
from .lexicon import extract_keywords
from .llm import LLMClient, LLMError, resume_numbers
from .loading import spinner
from .scoring import Matcher
from .textutil import now_iso

_PLACEHOLDER_RE = re.compile(r"\[[A-Za-z0-9]{1,4}\]|\bTODO\b|\bTBD\b|\.\.\.|…")


def default_limits(cfg: dict) -> dict[str, int]:
    r = cfg.get("resume", {})
    return {
        "current_org_bullets": int(r.get("max_experience_bullets", 4)),
        "older_org_bullets": 2,
        "max_projects": int(r.get("max_projects", 3)),
        "project_bullets": int(r.get("max_project_bullets", 2)),
        "min_projects": 1,
    }


def _clean_candidate(text: str) -> str:
    c = (text or "").strip().strip('"').strip("'").strip()
    c = re.sub(r"^[-*\u2022]\s*", "", c)
    c = re.sub(r"\s+", " ", c)
    return c.strip()


def _kw_freq_rank(jd_text: str, kws: list[str]) -> list[str]:
    """Order keywords by how often they appear in the JD (descending)."""
    t = (jd_text or "").lower()

    def cnt(k: str) -> int:
        term = "golang" if k.lower() == "go" else k.lower()
        return t.count(term)

    return sorted(kws, key=lambda k: (-cnt(k), k))


def validate_rewrite(original: str, candidate: str) -> tuple[bool, str]:
    """Accept an LLM rewrite only if it adds no numbers and no new tech keywords."""
    c = _clean_candidate(candidate)
    if not c:
        return False, "empty"
    if _PLACEHOLDER_RE.search(c):
        return False, "placeholder"
    if len(c) < 0.45 * len(original):
        return False, "too_short"
    if len(c) > 1.35 * len(original) + 40:
        return False, "too_long"
    if not resume_numbers(c) <= resume_numbers(original):
        return False, "new_number"
    new_kw = extract_keywords(c) - extract_keywords(original)
    if new_kw:
        return False, "new_keyword:" + ",".join(sorted(new_kw))
    return True, ""


def validate_summary(profile_text: str, resume_kw: set[str], candidate: str) -> tuple[bool, str]:
    c = _clean_candidate(candidate)
    if not c:
        return False, "empty"
    if _PLACEHOLDER_RE.search(c):
        return False, "placeholder"
    words = c.split()
    if len(words) < 8 or len(words) > 70:
        return False, "bad_length"
    if not resume_numbers(c) <= resume_numbers(profile_text):
        return False, "new_number"
    new_kw = extract_keywords(c) - resume_kw
    if new_kw:
        return False, "new_keyword:" + ",".join(sorted(new_kw))
    return True, ""


def score_bullets(
    jd_text: str, jd_kw: set[str], family: str, bullets: list[dict], matcher: Matcher
) -> list[dict[str, Any]]:
    texts = [str(b.get("text", "")) for b in bullets]
    cos_list = matcher.embedder.cosine_texts(jd_text, texts)
    out: list[dict[str, Any]] = []
    for b, cos in zip(bullets, cos_list):
        emb01 = matcher.calibrate(cos) if matcher.embedder.model is not None else max(0.0, min(1.0, cos))
        bkw = extract_keywords(str(b.get("text", "")))
        overlap = len(bkw & jd_kw)
        kw_b = 0.6 * (overlap / max(1, len(bkw))) + 0.4 * min(1.0, overlap / 3.0)
        fam_bonus = 0.15 if family in (b.get("families") or []) else 0.0
        base = 0.55 * emb01 + 0.30 * kw_b + fam_bonus
        out.append({"bullet": b, "base": base, "cos": cos, "overlap": overlap})
    return out


def _select_experience(
    scored: list[dict[str, Any]], org_order: list[str], counts: dict[str, int]
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for org in org_order:
        cands = [s for s in scored if s["bullet"].get("org") == org and s["bullet"].get("section") == "experience"]
        n = counts.get(org, 0)
        if not cands or n <= 0:
            continue
        ordered = sorted(cands, key=lambda s: -s["base"])
        picked: list[dict[str, Any]] = []
        seen_topics: set[str] = set()
        for s in ordered:
            if len(picked) >= n:
                break
            topic = str(s["bullet"].get("topic", ""))
            if topic not in seen_topics:
                picked.append(s)
                seen_topics.add(topic)
        for s in ordered:
            if len(picked) >= n:
                break
            if all(s is not p for p in picked):
                picked.append(s)
        picked.sort(key=lambda s: -s["base"])
        selected.extend(picked)
    return selected


def _select_projects(
    scored: list[dict[str, Any]], exclude_orgs: set[str], max_projects: int, per_project: int
) -> list[tuple[str, list[dict[str, Any]]]]:
    by_org: dict[str, list[dict[str, Any]]] = {}
    for s in scored:
        b = s["bullet"]
        org = b.get("org")
        if not org or org in exclude_orgs or b.get("section") != "project":
            continue
        by_org.setdefault(org, []).append(s)
    groups = sorted(by_org.items(), key=lambda kv: -max(s["base"] for s in kv[1]))
    chosen: list[tuple[str, list[dict[str, Any]]]] = []
    for org, items in groups[:max_projects]:
        take = sorted(items, key=lambda s: -s["base"])[: max(1, per_project)]
        take.sort(key=lambda s: -s["base"])
        chosen.append((org, take))
    return chosen


def _bullet_rec(entry: dict[str, Any]) -> dict[str, Any]:
    text = str(entry["bullet"].get("text", "")).strip()
    return {
        "id": entry["bullet"].get("id"),
        "text": text,
        "original_text": text,
        "rewritten": False,
        "source": "bullet_bank",
        "score": round(float(entry.get("base", 0.0)), 4),
    }


def tailor_resume(
    job: dict[str, Any],
    score: dict[str, Any] | None,
    cfg: dict,
    matcher: Matcher,
    llm: LLMClient | None = None,
    use_llm: bool = True,
    limits: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Build a tailored resume object where every bullet traces back to a bank id."""
    master = matcher.master
    bullets = matcher.bullets
    lim = default_limits(cfg)
    if limits:
        lim.update(limits)

    score = score or {}
    title = job.get("title") or ""
    desc = job.get("description") or ""
    jd_text = f"{title}\n{desc}"
    jd_kw = extract_keywords(jd_text)
    resume_kw = matcher.resume_keywords
    matched = sorted(jd_kw & resume_kw)
    missing = sorted(jd_kw - resume_kw)

    family = score.get("role_family") or job.get("role_family") or "swe"
    headline = FAMILY_LABELS.get(family, "Software Engineer")

    scored = score_bullets(jd_text, jd_kw, family, bullets, matcher)
    work = master.get("work", []) or []
    org_order = [str(w.get("name", "")) for w in work if w.get("name")]
    counts = {}
    for idx, org in enumerate(org_order):
        counts[org] = lim["current_org_bullets"] if idx == 0 else lim["older_org_bullets"]
    exp_selected = _select_experience(scored, org_order, counts)
    # a project whose topic is already covered by a selected experience bullet would duplicate
    covered = set(org_order)
    for s in exp_selected:
        text_l = str(s["bullet"].get("text", "")).lower()
        for b in bullets:
            org = str(b.get("org", ""))
            if b.get("section") == "project" and org and org.lower() in text_l:
                covered.add(org)
    proj_selected = _select_projects(scored, covered, lim["max_projects"], lim["project_bullets"])

    # ---- build experience / project structures with provenance ----
    experience: list[dict[str, Any]] = []
    exp_records: list[dict[str, Any]] = []
    for w in work:
        org = str(w.get("name", ""))
        recs = [_bullet_rec(s) for s in exp_selected if s["bullet"].get("org") == org]
        if not recs:
            continue
        rec = {
            "company": org,
            "position": w.get("position", ""),
            "location": w.get("location", ""),
            "start_date": w.get("startDate", ""),
            "end_date": w.get("endDate", "present"),
            "bullets": recs,
        }
        experience.append(rec)
        exp_records.extend(recs)

    projects: list[dict[str, Any]] = []
    proj_meta = {str(p.get("name", "")): p for p in master.get("projects", []) or []}
    for org, items in proj_selected:
        recs = [_bullet_rec(s) for s in items]
        projects.append(
            {
                "name": org,
                "description": str((proj_meta.get(org) or {}).get("description", "")),
                "bullets": recs,
            }
        )

    # ---- LLM rewording (validated; any failure falls back to original text) ----
    llm_info: dict[str, Any] = {
        "used": False,
        "model": None,
        "rewrites_applied": 0,
        "rewrites_rejected": [],
        "summary_source": "master",
    }
    master_summary = str((master.get("basics") or {}).get("summary", "")).strip()

    if use_llm and llm is not None and cfg.get("llm", {}).get("enabled", True):
        ok, detail = llm.available()
        if ok:
            llm_info["used"] = True
            llm_info["model"] = detail
            llm_cfg = cfg.get("llm", {})
            max_rewrites = int(llm_cfg.get("max_rewrites", 4))
            batch_recs = exp_records[:max_rewrites]
            rewrites: dict[str, str] = {}
            if batch_recs and max_rewrites > 0:
                try:
                    with spinner(f"local LLM ({llm.model}): rewording {len(batch_recs)} bullets..."):
                        rewrites = llm.rewrite_bullets(
                            title,
                            _kw_freq_rank(jd_text, matched) or sorted(jd_kw)[:15],
                            [{"id": r["id"], "text": r["original_text"]} for r in batch_recs],
                        )
                except LLMError as exc:
                    llm_info["error"] = str(exc)

            targets = list(exp_records)
            if llm_cfg.get("rewrite_projects", False):
                for p in projects:
                    targets.extend(p["bullets"])
            for rec in targets:
                cand = rewrites.get(str(rec["id"]))
                if not cand:
                    continue
                good, why = validate_rewrite(rec["original_text"], cand)
                if good:
                    rec["text"] = _clean_candidate(cand)
                    rec["rewritten"] = True
                    llm_info["rewrites_applied"] += 1
                else:
                    llm_info["rewrites_rejected"].append({"id": rec["id"], "reason": why})

            with spinner(f"local LLM ({llm.model}): drafting summary..."):
                cand_summary = llm.write_summary(
                    master_summary,
                    headline,
                    _kw_freq_rank(jd_text, matched) or sorted(jd_kw)[:15],
                    [r["text"] for r in exp_records[:6]],
                )
            if cand_summary:
                good, why = validate_summary(matcher.profile_text, resume_kw, cand_summary)
                if good:
                    summary_text = _clean_candidate(cand_summary)
                    llm_info["summary_source"] = "llm"
                else:
                    summary_text = master_summary
                    llm_info["summary_rejected_reason"] = why
            else:
                summary_text = master_summary
        else:
            llm_info["error"] = detail
            summary_text = master_summary
    else:
        summary_text = master_summary

    if not summary_text:
        kws = _kw_freq_rank(jd_text, matched)[:6] if matched else sorted(resume_kw)[:6]
        summary_text = f"{headline} with hands-on experience across {', '.join(kws)}."
        llm_info["summary_source"] = "template"

    # ---- skills: reorder groups by JD relevance ----
    skills: list[dict[str, Any]] = []
    for idx, s in enumerate(master.get("skills", []) or []):
        kw_list = [str(k) for k in (s.get("keywords") or [])]
        sk = extract_keywords(str(s.get("name", "")) + " " + " ".join(kw_list))
        overlap = len(sk & jd_kw)
        skills.append(
            {"label": str(s.get("name", "")), "details": ", ".join(kw_list), "_score": overlap, "_idx": idx}
        )
    skills.sort(key=lambda x: (-x["_score"], x["_idx"]))
    for s in skills:
        s.pop("_score", None)
        s.pop("_idx", None)

    # ---- education & certifications ----
    education: list[dict[str, Any]] = []
    for e in master.get("education", []) or []:
        item = {
            "institution": e.get("institution", ""),
            "area": e.get("area", ""),
            "degree": e.get("studyType") or e.get("degree") or "",
            "start_date": e.get("startDate", ""),
            "end_date": e.get("endDate", ""),
            "highlights": [],
        }
        if e.get("score"):
            item["highlights"].append(f"CGPA: {e['score']}" if e.get("studyType") == "B.E." else str(e["score"]))
        education.append(item)
    certifications: list[str] = []
    for c in master.get("certificates", []) or []:
        parts = [str(c.get("name", ""))]
        if c.get("issuer"):
            parts.append(str(c["issuer"]))
        if c.get("date"):
            parts.append(f"({c['date']})")
        certifications.append(" - ".join(parts[:2]) + (f" {parts[2]}" if len(parts) > 2 else ""))

    return {
        "job_id": job.get("id"),
        "job_title": title,
        "company": job.get("company", ""),
        "family": family,
        "headline": headline,
        "generated_at": now_iso(),
        "llm": llm_info,
        "summary": {"text": summary_text, "original": master_summary, "source": llm_info["summary_source"]},
        "skills": skills,
        "experience": experience,
        "projects": projects,
        "education": education,
        "certifications": certifications,
        "matched_keywords": matched,
        "missing_keywords": missing,
        "limits_used": dict(lim),
    }


def trim_tailored(
    tailored: dict[str, Any],
    *,
    current_org_bullets: int | None = None,
    older_org_bullets: int | None = None,
    max_projects: int | None = None,
    project_bullets: int | None = None,
    max_skills_groups: int | None = None,
    include_certifications: bool = True,
    include_projects: bool = True,
) -> dict[str, Any]:
    """Deterministically shrink a tailored resume to fit page limits.

    Keeps the highest-scoring bullets; provenance (bullet ids) is preserved.
    """
    t = copy.deepcopy(tailored)
    experience = t.get("experience", [])
    if current_org_bullets is not None and experience:
        keep_top_n_bullets(experience[0], int(current_org_bullets))
    if older_org_bullets is not None:
        for exp in experience[1:]:
            keep_top_n_bullets(exp, int(older_org_bullets))
    # drop experience entries that ended up with no bullets
    t["experience"] = [e for e in experience if e.get("bullets")]

    projects = t.get("projects", [])
    if max_projects is not None:
        projects = projects[: int(max_projects)]
    if project_bullets is not None:
        for p in projects:
            keep_top_n_bullets(p, int(project_bullets))
    t["projects"] = [p for p in projects if p.get("bullets")]
    if not include_projects:
        t["projects"] = []

    skills = t.get("skills", [])
    if max_skills_groups is not None and len(skills) > int(max_skills_groups):
        n = int(max_skills_groups)
        kept = skills[:n]
        labels = {s.get("label", "") for s in kept}
        # always keep the Languages group if it exists
        for s in skills[n:]:
            if s.get("label", "") == "Languages" and "Languages" not in labels:
                kept[-1] = s
                labels.add("Languages")
                break
        t["skills"] = kept

    if not include_certifications:
        t["certifications"] = []
    return t


def keep_top_n_bullets(entry: dict[str, Any], n: int) -> None:
    bullets = entry.get("bullets") or []
    if n <= 0:
        entry["bullets"] = []
        return
    bullets = sorted(bullets, key=lambda b: -float(b.get("score", 0.0)))[:n]
    entry["bullets"] = bullets


def build_manual_prompt(job: dict[str, Any], tailored: dict[str, Any], cfg: dict) -> str:
    """A ready-to-paste prompt for manual mode: paste into any AI chat, get JSON back.

    The reply is validated by the same rules as the automated LLM path (no new
    numbers/skills; invalid lines fall back to the original bullet).
    """
    import json as _json

    jd_text = f"{job.get('title', '')}\n{job.get('description') or ''}"
    matched = _kw_freq_rank(jd_text, tailored.get("matched_keywords", []))
    max_rewrites = int(cfg.get("llm", {}).get("max_rewrites", 4))
    bullets = [
        {"id": b["id"], "text": b["original_text"]}
        for exp in tailored.get("experience", [])
        for b in exp.get("bullets", [])
    ][:max_rewrites]
    lines = [
        "You are a resume editor. You may ONLY reword the bullets given below. Rules:",
        "1. Never add a technology, tool, metric, number, employer, responsibility or claim that is not in the original bullet.",
        "2. Keep every number exactly the same.",
        "3. Max ~32 words per bullet, ATS-friendly, strong action verb first.",
        "4. Use a keyword from KEYWORDS only if the original bullet already demonstrates it.",
        "5. 'summary': 2 sentences, max 45 words, only facts/skills/numbers that appear in the CURRENT SUMMARY or BULLETS.",
        "",
        f"JOB: {job.get('title', '')} @ {job.get('company', '')}",
        f"TARGET ROLE: {tailored.get('headline', '')}",
        "",
        "KEYWORDS (from the job description):",
        ", ".join(matched[:30]) or "(none)",
        "",
        "CURRENT SUMMARY:",
        tailored.get("summary", {}).get("original", "") or "(none)",
        "",
        "BULLETS (rewrite each one; keep the ids exactly):",
        _json.dumps(bullets, ensure_ascii=True, indent=1),
        "",
        "OUTPUT - reply with ONLY this JSON object, no explanations, no markdown fences:",
        '{"rewrites": [{"id": "<bullet id>", "text": "<reworded bullet>"}], "summary": "<2 sentence summary>"}',
        "",
        "Reminder: ids must match exactly, and every text must obey rules 1-4.",
    ]
    return "\n".join(lines)


def build_gap_report(job: dict[str, Any], score: dict[str, Any] | None, tailored: dict[str, Any]) -> str:
    score = score or {}
    matched = tailored.get("matched_keywords", [])
    missing = tailored.get("missing_keywords", [])
    llm = tailored.get("llm", {})
    lines: list[str] = []
    lines.append(f"# Gap report - {job.get('title', '')} @ {job.get('company', '')}")
    lines.append("")
    lines.append(f"- Job ID: {job.get('id')}")
    lines.append(f"- Source: {job.get('source', '')}")
    lines.append(f"- Location: {job.get('location', '')} (remote={bool(job.get('remote'))})")
    if job.get("url"):
        lines.append(f"- URL: {job.get('url')}")
    if score:
        lines.append(
            f"- Score: {score.get('score', '-')} / 100 "
            f"(embed {score.get('score_embed', '-')}, keywords {score.get('score_keyword', '-')}, title {score.get('score_title', '-')})"
        )
    lines.append(f"- Target family: {tailored.get('family', '')}")
    lines.append(
        f"- Local LLM: {'used (' + str(llm.get('model')) + ')' if llm.get('used') else 'not used'}; "
        f"rewrites applied: {llm.get('rewrites_applied', 0)}, rejected: {len(llm.get('rewrites_rejected', []))}"
    )
    lines.append("")
    lines.append("## Keywords from the job description that ARE in your resume")
    lines.append("")
    lines.append(", ".join(matched) if matched else "(none detected)")
    lines.append("")
    lines.append("## Keywords from the job description that are NOT in your resume (gaps)")
    lines.append("")
    lines.append(", ".join(missing) if missing else "(none detected)")
    lines.append("")
    lines.append("These gaps are reported only. They were NOT added to the resume. If you truly have one of")
    lines.append("these skills, add a bullet for it to `resume/bullets.yaml` so future tailoring can use it.")
    lines.append("")
    if llm.get("rewrites_rejected"):
        lines.append("## LLM rewrites rejected by the validator")
        lines.append("")
        for rej in llm["rewrites_rejected"]:
            lines.append(f"- `{rej.get('id')}`: {rej.get('reason')}")
        lines.append("")
    lines.append("## Provenance (every line on the resume traces to a bullet bank id)")
    lines.append("")
    for exp in tailored.get("experience", []):
        for b in exp.get("bullets", []):
            tag = "reworded" if b.get("rewritten") else "verbatim"
            lines.append(f"- `{b.get('id')}` ({exp.get('company')}, {tag}): {b.get('text')}")
    for proj in tailored.get("projects", []):
        for b in proj.get("bullets", []):
            tag = "reworded" if b.get("rewritten") else "verbatim"
            lines.append(f"- `{b.get('id')}` ({proj.get('name')}, {tag}): {b.get('text')}")
    lines.append("")
    return "\n".join(lines)
