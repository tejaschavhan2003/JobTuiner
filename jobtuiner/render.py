"""Render the tailored resume to PDF via RenderCV (Typst engine)."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml
from pypdf import PdfReader

LOCATION_TEXT = "Navi Mumbai, India"


def build_render_yaml(tailored: dict[str, Any], master: dict[str, Any], cfg: dict, include_school: bool = False) -> dict:
    basics = master.get("basics", {})
    github = "tejaschavhan2003"
    website = basics.get("url") or f"https://github.com/{github}"
    sections: dict[str, Any] = {
        "summary": [tailored["summary"]["text"]],
        "skills": [{"label": s["label"], "details": s["details"]} for s in tailored.get("skills", [])],
        "experience": [],
        "projects": [],
        "education": [],
        "certifications": tailored.get("certifications", []),
    }
    for exp in tailored.get("experience", []):
        entry: dict[str, Any] = {
            "company": exp["company"],
            "position": exp.get("position", ""),
            "location": exp.get("location", ""),
            "start_date": exp.get("start_date", ""),
            "highlights": [b["text"] for b in exp.get("bullets", [])],
        }
        if exp.get("end_date"):
            entry["end_date"] = exp["end_date"]
        sections["experience"].append(entry)
    for proj in tailored.get("projects", []):
        entry = {
            "name": proj["name"],
            "highlights": [b["text"] for b in proj.get("bullets", [])],
        }
        if proj.get("description"):
            entry["summary"] = proj["description"]
        sections["projects"].append(entry)
    for e in tailored.get("education", []):
        entry = {
            "institution": e.get("institution", ""),
            "area": e.get("area", ""),
            "degree": e.get("degree", ""),
            "start_date": e.get("start_date", ""),
            "highlights": e.get("highlights", []),
        }
        if e.get("end_date"):
            entry["end_date"] = e.get("end_date")
        # Higher-secondary school is master data; the rendered CV keeps only degrees unless asked.
        if (e.get("degree") or "").upper().startswith("HSC") and not include_school:
            continue
        sections["education"].append(entry)

    # drop sections that ended up empty so RenderCV does not print orphan headings
    sections = {k: v for k, v in sections.items() if v}
    return {
        "cv": {
            "name": basics.get("name", ""),
            "headline": tailored.get("headline", ""),
            "location": LOCATION_TEXT,
            "email": basics.get("email", ""),
            "phone": basics.get("phone", ""),
            "website": website,
            "social_networks": [{"network": "GitHub", "username": github}],
            "sections": sections,
        },
        "design": {"theme": str(cfg.get("resume", {}).get("theme", "engineeringresumes"))},
    }


def _count_pages(pdf_path: Path) -> int:
    try:
        return len(PdfReader(str(pdf_path)).pages)
    except Exception:
        return 1


def render_pdf(yaml_dict: dict, workdir: Path, timeout: float = 240.0) -> tuple[Path, int]:
    """Write resume.yaml, render it with RenderCV, return (pdf_path, pages)."""
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    yaml_path = workdir / "resume.yaml"
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(yaml_dict, f, allow_unicode=True, sort_keys=False, width=100)

    build_dir = workdir / "rendercv_build"
    if build_dir.exists():
        shutil.rmtree(build_dir, ignore_errors=True)
    build_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "rendercv",
        "render",
        str(yaml_path),
        "-o",
        str(build_dir),
        "-nomd",
        "-nohtml",
        "-nopng",
        "-q",
    ]
    proc = subprocess.run(cmd, cwd=str(workdir), capture_output=True, text=True, timeout=timeout)
    pdfs = list(build_dir.rglob("*.pdf"))
    if not pdfs:
        tail = (proc.stdout or "") + (proc.stderr or "")
        raise RuntimeError(f"RenderCV produced no PDF. Output tail: {tail[-1500:]}")
    pdf_path = workdir / "resume.pdf"
    shutil.copyfile(pdfs[0], pdf_path)
    shutil.rmtree(build_dir, ignore_errors=True)
    pages = _count_pages(pdf_path)
    return pdf_path, pages
