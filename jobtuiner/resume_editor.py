"""Interactive master-resume editor: contact info + bullet bank (`jt resume edit`).

Every save is backed up first; edits only affect future tailored resumes.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from .config import load_config, resume_dir
from .filters import derive_family_from_text
from .lexicon import extract_keywords
from .prompts import checkbox, choose, text
from .render import github_user, linkedin_user
from .resume_import import master_markdown, _slug, _topic_for

FAMILY_LABELS = {"swe": "SWE / full-stack", "devops": "DevOps / SRE / cloud", "linux": "Linux / systems admin"}


# ---------------------------------------------------------------------------
# pure helpers (unit-testable)
# ---------------------------------------------------------------------------


def sync_profiles(basics: dict, website_url: str | None, linkedin_url: str | None) -> None:
    """Keep basics.profiles consistent with the website / LinkedIn fields."""
    profiles = [p for p in (basics.get("profiles") or []) if str(p.get("network", "")).lower() not in ("github", "linkedin")]
    if website_url:
        gh = github_user(website_url)
        if gh:
            profiles.append({"network": "GitHub", "username": gh, "url": website_url})
    if linkedin_url:
        li = linkedin_user(linkedin_url)
        if li:
            profiles.append({"network": "LinkedIn", "username": li, "url": linkedin_url})
    basics["profiles"] = profiles


def next_bullet_id(bullets: list[dict], org: str) -> str:
    base = _slug(org)
    used = {str(b.get("id", "")) for b in bullets}
    n = 1
    while f"{base}-{n}" in used:
        n += 1
    return f"{base}-{n}"


# ---------------------------------------------------------------------------
# interactive editor
# ---------------------------------------------------------------------------


def _backup(path: Path, tag: str) -> Path | None:
    if not path.exists():
        return None
    dst = path.with_name(f"{path.name}.backup-edit-{tag}")
    if not dst.exists():
        import shutil

        shutil.copy2(path, dst)
    return dst


def _save_master(rdir: Path, master: dict, tag: str) -> None:
    _backup(rdir / "master.json", tag)
    (rdir / "master.json").write_text(json.dumps(master, ensure_ascii=False, indent=2), encoding="utf-8")
    (rdir / "master.md").write_text(master_markdown(master), encoding="utf-8")


def _save_bullets(rdir: Path, bullets: list[dict], tag: str) -> None:
    _backup(rdir / "bullets.yaml", tag)
    (rdir / "bullets.yaml").write_text(
        "# Bullet bank - closed world of facts for resume tailoring.\n"
        + yaml.safe_dump({"version": 1, "bullets": bullets}, allow_unicode=True, sort_keys=False, width=100),
        encoding="utf-8",
    )


def edit_resume(cfg: dict, config_path: str | None = None) -> None:
    cfg = load_config(config_path) if config_path else cfg
    rdir = resume_dir(cfg)
    tag = datetime.now().strftime("%Y%m%d-%H%M%S")
    master_path = rdir / "master.json"
    bullets_path = rdir / "bullets.yaml"
    master = json.loads(master_path.read_text(encoding="utf-8"))
    bullets = list((yaml.safe_load(bullets_path.read_text(encoding="utf-8")) or {}).get("bullets", []))
    saved = False

    while True:
        choice = choose(
            "Resume editor (changes save immediately, backups are kept)",
            [
                ("Edit contact info (name, headline, email, phone, location, links, summary)", "basics"),
                ("Edit / delete a bullet", "edit_bullet"),
                ("Add a new bullet", "add_bullet"),
                ("Show current contact block", "show"),
                ("Back", None),
            ],
            use_search=False,
        )
        if choice is None:
            break
        if choice == "basics":
            if _edit_basics(master):
                _save_master(rdir, master, tag)
                saved = True
                print("contact info saved (master.json + master.md)")
                print("note: new packets will use it - re-run 'jt packet <id>' for existing jobs")
        elif choice == "show":
            _show_contact(master)
        elif choice == "edit_bullet":
            if _edit_bullets(bullets):
                _save_bullets(rdir, bullets, tag)
                saved = True
                print("bullet bank saved")
        elif choice == "add_bullet":
            if _add_bullet(bullets):
                _save_bullets(rdir, bullets, tag)
                saved = True
                print("bullet bank saved")

    if saved:
        print("reminder: run 'jt doctor' any time to verify the resume data still loads.")


def _show_contact(master: dict) -> None:
    b = master.get("basics", {})
    print(f"  name:     {b.get('name', '')}")
    print(f"  headline: {b.get('label', '')}")
    print(f"  email:    {b.get('email', '')}")
    print(f"  phone:    {b.get('phone', '')}")
    loc = b.get("location") or {}
    print(f"  city:     {loc.get('city', '')}  country: {loc.get('countryCode', '')}")
    print(f"  website:  {b.get('url', '') or '-'}")
    for p in b.get("profiles", []) or []:
        print(f"  {p.get('network')}: {p.get('url') or p.get('username')}")


def _ask(label: str, current: str, allow_clear: bool = False) -> str | None:
    hint = " (blank = keep" + (", '-' = clear" if allow_clear else "") + ")"
    raw = text(f"{label}{hint}", default=str(current or ""))
    if raw is None:
        return current or ""
    if allow_clear and raw.strip() == "-":
        return ""
    return raw.strip()


def _edit_basics(master: dict) -> bool:
    b = master.setdefault("basics", {})
    loc = b.setdefault("location", {})
    print("Press Enter to keep the current value; type '-' to clear (where allowed).")
    name = _ask("Name", b.get("name", ""))
    label = _ask("Headline", b.get("label", ""))
    email = _ask("Email", b.get("email", ""))
    phone = _ask("Phone", b.get("phone", ""))
    city = _ask("City", loc.get("city", ""))
    country = _ask("Country code (IN, US, ...)", loc.get("countryCode", ""), allow_clear=True)
    url = _ask("Website / GitHub URL", b.get("url", ""), allow_clear=True)
    linkedin = _ask("LinkedIn URL (blank = none)", _linkedin_current(b), allow_clear=True)
    summary = _ask("Summary (single line)", b.get("summary", ""), allow_clear=True)

    b["name"], b["label"], b["email"], b["phone"] = name, label, email, phone
    b["url"] = url
    loc["city"], loc["countryCode"] = city, country.upper()
    b["summary"] = summary
    sync_profiles(b, url or None, linkedin or None)
    return True


def _linkedin_current(basics: dict) -> str:
    for p in basics.get("profiles") or []:
        if str(p.get("network", "")).lower() == "linkedin":
            return str(p.get("url") or "")
    url = str(basics.get("url") or "")
    m = re.search(r"linkedin\.com/in/\S+", url, re.IGNORECASE)
    return m.group(0) if m else ""


def _pick_bullet(bullets: list[dict]) -> dict | None:
    options = [
        (f"[{b.get('section', ''):10}] {b.get('org', '')[:18]:18} {str(b.get('text', ''))[:60]}", i)
        for i, b in enumerate(bullets)
    ]
    return _index(bullets, options)


def _index(bullets: list[dict], options: list[tuple[str, int]]) -> dict | None:
    from .prompts import choose as _choose

    picked = _choose(f"{len(bullets)} bullets", options, use_search=True)
    if picked is None:
        return None
    return bullets[picked]


def _edit_bullets(bullets: list[dict]) -> bool:
    while True:
        b = _pick_bullet(bullets)
        if b is None:
            return False
        action = choose(
            f"Bullet {b.get('id')}",
            [
                ("Edit text", "edit"),
                ("Delete (with confirmation)", "delete"),
                ("Back", None),
            ],
            use_search=False,
        )
        if action == "edit":
            new = text("Bullet text", str(b.get("text", "")))
            if new and new.strip() and new.strip() != b.get("text"):
                b["text"] = new.strip()
                b["tags"] = sorted(extract_keywords(b["text"]))[:12]
                b["topic"] = _topic_for(extract_keywords(b["text"]))
                return True
        elif action == "delete":
            sure = choose("Really delete this bullet?", [("Yes, delete", "yes"), ("No", "no")], use_search=False)
            if sure == "yes":
                bullets.remove(b)
                return True
        elif action is None:
            return False


def _add_bullet(bullets: list[dict]) -> bool:
    orgs = sorted({str(b.get("org", "")) for b in bullets if b.get("org")})
    options = [(o, o) for o in orgs] + [("+ a new organisation / project", "__new__")]
    org = choose("Which organisation / project does this belong to?", options, use_search=False)
    if org is None:
        return False
    if org == "__new__":
        org = text("Organisation / project name", "")
        if not org:
            return False
    section = choose("Section", [("Experience", "experience"), ("Project", "project")], use_search=False)
    if section is None:
        return False
    fams = checkbox("Role families this bullet fits", [(v, k, False) for k, v in FAMILY_LABELS.items()])
    body = text("Bullet text (one achievement, with the real numbers)", "")
    if not body or not body.strip():
        return False
    kws = extract_keywords(body)
    if not fams:
        fams = [derive_family_from_text(body, fallback="swe")]
    bullets.append(
        {
            "id": next_bullet_id(bullets, org),
            "section": section,
            "org": org,
            "topic": _topic_for(kws),
            "families": fams,
            "tags": sorted(kws)[:12],
            "text": body.strip(),
        }
    )
    return True
