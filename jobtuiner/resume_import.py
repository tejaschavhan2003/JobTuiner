"""Import a resume file (PDF / DOCX / TXT / MD) into master.json + bullets.yaml drafts.

Flow: extract text -> structure it with the configured AI (or a manual web-chat prompt)
-> post-process deterministically into a master draft + a traced bullet bank draft ->
human reviews -> `jt resume apply-draft` swaps them in (with backups).

Fabrication guard: every bullet must come from the uploaded CV text; bullets whose words
are mostly absent from the source text are flagged for review in the import report.
"""
from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from .filters import FilterRules, classify_title, derive_family_from_text
from .lexicon import extract_keywords
from .llm import parse_json_object

SCHEMA_EXAMPLE = """{
 "basics": {"name": "...", "email": "...", "phone": "...", "location": {"city": "..."}, "summary": "...", "url": "https://github.com/..."},
 "skills": [{"name": "CI/CD", "keywords": ["Jenkins", "Git"]}],
 "work": [{"name": "Company", "position": "Software Engineer", "location": "City", "startDate": "2026-04", "endDate": "present", "highlights": ["achievement bullet..."]}],
 "projects": [{"name": "...", "description": "...", "highlights": ["..."]}],
 "education": [{"institution": "...", "area": "...", "studyType": "B.E.", "startDate": "2020", "endDate": "2024", "score": "7.77"}],
 "certificates": [{"name": "...", "issuer": "...", "date": "2025"}]
}"""

TOPIC_KEYWORDS: dict[str, set[str]] = {
    "cicd": {"jenkins", "ci/cd", "github actions", "gitlab ci", "circleci", "argocd", "azure devops", "deployment"},
    "pacs": {"dicom", "pacs", "orthanc", "ohif"},
    "backup": {"backup", "disaster recovery", "point-in-time recovery"},
    "security": {"security", "audit", "firewall", "rbac", "authentication", "licensing", "rsa"},
    "database": {"postgresql", "mysql", "mongodb", "redis", "sqlite", "prisma", "database", "migration"},
    "infra": {"linux", "nginx", "docker", "docker swarm", "kubernetes", "wireguard", "networking", "aws", "cloud", "vps", "vpn", "systemd", "monitoring", "observability"},
}


# ---------------------------------------------------------------------------
# text extraction
# ---------------------------------------------------------------------------


def extract_text(path: str | Path) -> str:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"file not found: {p}")
    suf = p.suffix.lower()
    if suf == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(p))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    elif suf == ".docx":
        from docx import Document

        doc = Document(str(p))
        text = "\n".join(par.text for par in doc.paragraphs)
    elif suf in (".txt", ".md"):
        text = p.read_text(encoding="utf-8", errors="replace")
    else:
        raise ValueError(f"unsupported file type '{suf}' - use .pdf / .docx / .txt / .md")
    return text.strip()


# ---------------------------------------------------------------------------
# AI structuring
# ---------------------------------------------------------------------------


def build_prompt(resume_text: str) -> str:
    return (
        "You convert resume text into a strict JSON structure. Rules:\n"
        "1. Preserve every fact EXACTLY - do not invent employers, dates, numbers, technologies or claims.\n"
        "2. Dates: YYYY-MM when the month is known, otherwise YYYY. Use 'present' for the current role.\n"
        "3. 'highlights' are the candidate's achievement bullets, cleaned up only for formatting.\n"
        "4. If a section is absent in the text, use an empty list. Only use the keys shown below.\n"
        "Return ONLY the JSON object, no explanations, no markdown fences.\n\n"
        f"SCHEMA:\n{SCHEMA_EXAMPLE}\n\n"
        f"RESUME TEXT:\n\"\"\"\n{resume_text[:15000]}\n\"\"\""
    )


def structure_with_llm(cfg: dict, text: str) -> dict:
    from .llm import make_llm

    llm = make_llm(cfg)
    if llm is None:
        raise RuntimeError("LLM provider is 'manual' - generate the prompt and use --from-reply")
    ok, detail = llm.available()
    if not ok:
        raise RuntimeError(f"LLM unavailable: {detail}")
    system = "You convert resumes into strict JSON. Preserve facts exactly. Return JSON only."
    content = llm._chat(system, build_prompt(text), json_mode=True)  # noqa: SLF001 - same package
    parsed = parse_json_object(content)
    if not isinstance(parsed, dict) or not isinstance(parsed.get("work"), list) or not parsed.get("basics"):
        raise ValueError("the AI reply did not match the schema (need 'basics' and 'work'); try again or use manual mode")
    return parsed


# ---------------------------------------------------------------------------
# deterministic post-processing
# ---------------------------------------------------------------------------


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-") or "x"


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#./]+", (s or "").lower()))


def _unsourced(text: str, resume_words: set[str]) -> bool:
    """True when a bullet's words are mostly absent from the source CV (likely invented)."""
    w = _words(text)
    if not w:
        return False
    return len(w - resume_words) / len(w) > 0.35


def _topic_for(kws: set[str]) -> str:
    for topic, terms in TOPIC_KEYWORDS.items():
        if kws & terms:
            return topic
    return "swe-app"


def normalize_master(raw: dict, name: str | None = None) -> dict:
    """Coerce the AI's JSON into a complete master.json structure."""
    basics = dict(raw.get("basics") or {})
    work = [dict(w) for w in (raw.get("work") or []) if isinstance(w, dict)]
    projects = [dict(p) for p in (raw.get("projects") or []) if isinstance(p, dict)]
    skills = []
    for s in raw.get("skills") or []:
        if isinstance(s, dict) and s.get("name"):
            skills.append(
                {
                    "name": str(s["name"]),
                    "keywords": [str(k) for k in (s.get("keywords") or []) if k],
                }
            )
    education = [dict(e) for e in (raw.get("education") or []) if isinstance(e, dict)]
    certificates = [dict(c) for c in (raw.get("certificates") or []) if isinstance(c, dict)]

    if name:
        basics["name"] = name
    if not basics.get("summary"):
        first = work[0] if work else {}
        basics["summary"] = (
            f"{first.get('position') or 'Engineer'}"
            + (f" at {first.get('name')}" if first.get("name") else "")
            + "."
        )
    loc = basics.get("location")
    if not isinstance(loc, dict):
        basics["location"] = {"city": str(loc or "")}
    for w in work:
        w["name"] = str(w.get("name", ""))
        w["position"] = str(w.get("position", ""))
        w["location"] = str(w.get("location", ""))
        w["startDate"] = str(w.get("startDate", "") or "")
        w["endDate"] = str(w.get("endDate", "") or "present") or "present"
        w["highlights"] = [str(h).strip() for h in (w.get("highlights") or []) if str(h).strip()]
    for p in projects:
        p["name"] = str(p.get("name", ""))
        p["description"] = str(p.get("description", ""))
        p["highlights"] = [str(h).strip() for h in (p.get("highlights") or []) if str(h).strip()]
    for e in education:
        e["institution"] = str(e.get("institution", ""))
        e["area"] = str(e.get("area", ""))
        e["studyType"] = str(e.get("studyType", ""))
    return {
        "basics": basics,
        "work": work,
        "projects": projects,
        "education": education,
        "certificates": certificates,
        "skills": skills,
        "meta": {"source": "resume import", "imported": datetime.now().isoformat(timespec="seconds")},
    }


def bullets_from_master(master: dict, resume_text: str) -> list[dict[str, Any]]:
    """Build the bullet bank from the master draft; every bullet traces to the CV text."""
    rules = FilterRules.from_config({})
    resume_words = _words(resume_text)
    bullets: list[dict[str, Any]] = []
    counters: dict[str, int] = {}

    def add(org: str, section: str, default_family: str | None, text: str) -> None:
        text = text.strip()
        if not text:
            return
        counters[org] = counters.get(org, 0) + 1
        kws = extract_keywords(text)
        fam = default_family or derive_family_from_text(text, fallback="swe")
        bullets.append(
            {
                "id": f"{_slug(org)}-{counters[org]}",
                "section": section,
                "org": org,
                "topic": _topic_for(kws),
                "families": [fam],
                "tags": sorted(kws)[:12],
                "text": text,
                "_flag": _unsourced(text, resume_words),
            }
        )

    for w in master.get("work", []) or []:
        org = str(w.get("name", "")) or "Unknown"
        fam, _reason = classify_title(str(w.get("position", "")), rules)
        for h in w.get("highlights") or []:
            add(org, "experience", fam, str(h))
    for p in master.get("projects", []) or []:
        org = str(p.get("name", "")) or "Unknown"
        for h in p.get("highlights") or []:
            add(org, "project", None, str(h))
    return bullets


# ---------------------------------------------------------------------------
# validation / drafts / apply
# ---------------------------------------------------------------------------


def validate_master(master: dict) -> list[str]:
    errors: list[str] = []
    basics = master.get("basics") or {}
    if not str(basics.get("name", "")).strip():
        errors.append("basics.name is empty")
    if not (master.get("work") or []):
        errors.append("no work entries")
    for i, w in enumerate(master.get("work") or []):
        if not str(w.get("name", "")).strip() or not str(w.get("position", "")).strip():
            errors.append(f"work[{i}] missing name or position")
    return errors


def validate_bullets(bullets: list[dict]) -> list[str]:
    errors: list[str] = []
    if len(bullets) < 3:
        errors.append(f"only {len(bullets)} bullets (need at least 3)")
    ids = [str(b.get("id", "")) for b in bullets]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        errors.append(f"duplicate bullet ids: {', '.join(sorted(dupes))}")
    for b in bullets:
        if not str(b.get("text", "")).strip():
            errors.append(f"bullet {b.get('id')} has empty text")
        if not b.get("org") or b.get("section") not in ("experience", "project"):
            errors.append(f"bullet {b.get('id')} missing org/section")
    return errors


def master_markdown(master: dict) -> str:
    basics = master.get("basics", {})
    lines = [
        f"# {basics.get('name', '')}",
        "",
        f"**{basics.get('label', '')}**" if basics.get("label") else "",
        "",
        " · ".join(x for x in [str(basics.get("phone", "")), str(basics.get("email", "")),
                               ((basics.get("location") or {}).get("city", ""))] if x),
        "",
        basics.get("summary", ""),
        "",
        "## Technical Skills",
        "",
    ]
    for s in master.get("skills", []) or []:
        lines.append(f"- **{s.get('name')}** - {', '.join(s.get('keywords', []))}")
    lines += ["", "## Experience", ""]
    for w in master.get("work", []) or []:
        end = w.get("endDate") or "present"
        lines.append(f"### {w.get('position')} - {w.get('name')}")
        lines.append(f"*{w.get('startDate', '')} - {end}*" + (f" - {w.get('location')}" if w.get("location") else ""))
        lines.append("")
        for h in w.get("highlights", []):
            lines.append(f"- {h}")
        lines.append("")
    if master.get("projects"):
        lines += ["## Projects", ""]
        for p in master.get("projects", []):
            lines.append(f"- **{p.get('name')}** - {p.get('description', '')}")
            for h in p.get("highlights", []):
                lines.append(f"  - {h}")
        lines.append("")
    if master.get("education"):
        lines += ["## Education", ""]
        for e in master.get("education", []):
            lines.append(f"- **{e.get('studyType', '')} {e.get('area', '')}** - {e.get('institution', '')}"
                         + (f" - {e.get('score')}" if e.get("score") else "")
                         + f" ({e.get('startDate', '')} - {e.get('endDate', '')})")
        lines.append("")
    return "\n".join(x for x in lines)


def write_drafts(
    cfg: dict, master: dict, bullets: list[dict], flagged: list[dict]
) -> dict[str, Path]:
    rdir = Path(cfgmod_resume_dir(cfg))
    dm = rdir / "master.draft.json"
    db = rdir / "bullets.draft.yaml"
    report = rdir / "import_report.txt"
    dm.write_text(json.dumps(master, ensure_ascii=False, indent=2), encoding="utf-8")
    db.write_text(
        yaml.safe_dump({"version": 1, "bullets": bullets}, allow_unicode=True, sort_keys=False, width=100),
        encoding="utf-8",
    )
    lines = [
        "RESUME IMPORT REPORT",
        "====================",
        f"name: {master.get('basics', {}).get('name', '')}",
        f"work entries: {len(master.get('work', []))}",
        f"projects: {len(master.get('projects', []))}",
        f"skill groups: {len(master.get('skills', []))}",
        f"bullets: {len(bullets)}",
        f"FLAGGED as possibly-unsourced (review these!): {len(flagged)}",
        "",
    ]
    if flagged:
        lines.append("Flagged bullets (words mostly absent from the source CV):")
        for b in flagged:
            lines.append(f"  - [{b['id']}] {b['text'][:140]}")
        lines.append("")
    lines += [
        "CHECKLIST before applying:",
        "1. Open master.draft.json - check name, contact info, dates, every bullet is true.",
        "2. Open bullets.draft.yaml - same check; delete anything you do not want used.",
        "3. Run: jt resume apply-draft",
    ]
    report.write_text("\n".join(lines), encoding="utf-8")
    return {"master_draft": dm, "bullets_draft": db, "report": report}


def cfgmod_resume_dir(cfg: dict) -> Path:
    from .config import resume_dir

    return resume_dir(cfg)


def apply_drafts(cfg: dict) -> dict[str, Any]:
    rdir = cfgmod_resume_dir(cfg)
    dm = rdir / "master.draft.json"
    db = rdir / "bullets.draft.yaml"
    if not dm.is_file() or not db.is_file():
        raise FileNotFoundError("no drafts found - run 'jt resume import <file>' first")
    master = json.loads(dm.read_text(encoding="utf-8"))
    bullets = list((yaml.safe_load(db.read_text(encoding="utf-8")) or {}).get("bullets", []))
    errors = validate_master(master) + validate_bullets(bullets)
    if errors:
        raise ValueError("draft failed validation: " + "; ".join(errors))
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    backups: list[str] = []
    for src, suffix in ((rdir / "master.json", f"master.json.backup-{ts}"), (rdir / "bullets.yaml", f"bullets.yaml.backup-{ts}")):
        if src.exists():
            shutil.copy2(src, rdir / suffix)
            backups.append(suffix)
    for b in bullets:
        b.pop("_flag", None)
    (rdir / "master.json").write_text(json.dumps(master, ensure_ascii=False, indent=2), encoding="utf-8")
    (rdir / "bullets.yaml").write_text(
        "# Bullet bank - closed world of facts for resume tailoring (generated by jt resume import).\n"
        + yaml.safe_dump({"version": 1, "bullets": bullets}, allow_unicode=True, sort_keys=False, width=100),
        encoding="utf-8",
    )
    (rdir / "master.md").write_text(master_markdown(master), encoding="utf-8")
    dm.unlink()
    db.unlink()
    return {
        "name": master.get("basics", {}).get("name", ""),
        "work": len(master.get("work", [])),
        "bullets": len(bullets),
        "backups": backups,
    }
