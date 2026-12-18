"""Interactive settings editor: edits config.toml from the terminal and saves with tomli-w."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import tomli_w

from .config import load_config
from .prompts import choose, checkbox, text, numbered as _numbered

try:
    import questionary
except Exception:  # pragma: no cover
    questionary = None

THEMES = [
    "engineeringresumes", "classic", "sb2nov", "moderncv", "harvard", "ink", "opal", "ember",
]
SOURCE_LABELS = {
    "greenhouse": "Greenhouse (ATS)",
    "lever": "Lever (ATS)",
    "ashby": "Ashby (ATS)",
    "remotive": "Remotive (remote feed)",
    "remoteok": "RemoteOK (remote feed)",
    "arbeitnow": "Arbeitnow (EU feed)",
    "himalayas": "Himalayas (remote feed)",
    "wwr": "We Work Remotely (RSS)",
}
FAMILY_LABELS = {"swe": "SWE / full-stack", "devops": "DevOps / SRE / cloud", "linux": "Linux / systems admin"}


def run_settings(config_path: str | None = None) -> bool:
    """Edit config in memory; returns True if saved."""
    cfg = load_config(config_path)
    path = Path(cfg["_path"])
    dirty = False

    while True:
        states = _source_states(cfg)
        fams = ", ".join(cfg.get("filters", {}).get("role_families", []))
        llm_on = cfg.get("llm", {}).get("enabled", True)
        menu = [
            (f"Job sources           ({states})", "sources"),
            (f"Role families         ({fams})", "families"),
            (f"Onsite cities         ({', '.join(cfg.get('filters', {}).get('onsite_cities', []))})", "cities"),
            (f"Salary floor          ({cfg.get('filters', {}).get('salary_floor_inr', 0) / 100000:g} LPA)", "salary"),
            (f"Max job age           ({cfg.get('general', {}).get('max_age_days', 45)} days)", "age"),
            (f"Daily target          ({cfg.get('general', {}).get('daily_application_target', 3)} applications/day)", "target"),
            (f"Local LLM             ({'on - ' + str(cfg.get('llm', {}).get('model')) if llm_on else 'off'})", "llm"),
            (f"Resume theme          ({cfg.get('resume', {}).get('theme')})", "theme"),
            ("Open config.toml in editor (advanced)", "editor"),
            ("Save & exit", "save"),
            ("Discard changes & exit", "discard"),
        ]
        choice = choose("Settings", menu, use_search=False)
        if choice is None or choice == "discard":
            if dirty and choice == "discard" and not _confirm("Discard unsaved changes?"):
                continue
            return False
        if choice == "save":
            if _save(cfg, path):
                return True
            continue

        dirty = True
        if choice == "sources":
            _edit_sources(cfg)
        elif choice == "families":
            _edit_families(cfg)
        elif choice == "cities":
            _edit_cities(cfg)
        elif choice == "salary":
            _edit_salary(cfg)
        elif choice == "age":
            _edit_int(cfg, "general", "max_age_days", "Max job age in days", cfg.get("general", {}).get("max_age_days", 45))
        elif choice == "target":
            _edit_int(cfg, "general", "daily_application_target", "Applications per day", cfg.get("general", {}).get("daily_application_target", 3))
        elif choice == "llm":
            _edit_llm(cfg)
        elif choice == "theme":
            _edit_theme(cfg)
        elif choice == "editor":
            subprocess.run(["notepad.exe", str(path)])


def _source_states(cfg: dict) -> str:
    src = cfg.get("sources", {})
    enabled = [name for name in SOURCE_LABELS if src.get(name, {}).get("enabled", False)]
    return f"{len(enabled)}/{len(SOURCE_LABELS)} on"


def _edit_sources(cfg: dict) -> None:
    src = cfg.setdefault("sources", {})
    items = []
    for name, label in SOURCE_LABELS.items():
        boards = src.get(name, {}).get("boards", {})
        extra = f" - {len(boards)} boards" if isinstance(boards, dict) and boards else ""
        items.append((label + extra, name, bool(src.get(name, {}).get("enabled", False))))
    selected = checkbox(
        "Which job sources are enabled? (arrow keys / space to toggle)",
        items,
        disabled=[("linkedin", "never scraped - safety policy, not a setting")],
    )
    for name in SOURCE_LABELS:
        entry = src.setdefault(name, {})
        entry["enabled"] = name in selected


def _edit_families(cfg: dict) -> None:
    f = cfg.setdefault("filters", {})
    current = f.get("role_families", [])
    items = [
        (label, name, name in current)
        for name, label in FAMILY_LABELS.items()
    ]
    selected = checkbox("Which role families to keep?", items)
    if selected:
        f["role_families"] = [s for s in ["swe", "devops", "linux"] if s in selected]


def _edit_cities(cfg: dict) -> None:
    f = cfg.setdefault("filters", {})
    current = ", ".join(f.get("onsite_cities", []))
    raw = text("Onsite/hybrid cities, comma separated (everything else must be remote)", current)
    if raw is None:
        return
    cities = [c.strip().lower() for c in raw.replace(";", ",").split(",") if c.strip()]
    if cities:
        f["onsite_cities"] = cities


def _edit_salary(cfg: dict) -> None:
    f = cfg.setdefault("filters", {})
    cur_lpa = float(f.get("salary_floor_inr", 0)) / 100000
    raw = text("Salary floor in LPA (annual INR; jobs without salary info are kept)", f"{cur_lpa:g}")
    if raw is None:
        return
    try:
        lpa = float(raw)
    except ValueError:
        return
    f["salary_floor_inr"] = int(round(lpa * 100000))


def _edit_int(cfg: dict, section: str, key: str, message: str, default: int) -> None:
    raw = text(message, str(default))
    if raw is None:
        return
    try:
        cfg.setdefault(section, {})[key] = int(float(raw))
    except ValueError:
        pass


def _edit_llm(cfg: dict) -> None:
    llm = cfg.setdefault("llm", {})
    on = choose(
        "Use the local LLM for bullet rewording and summaries?",
        [("Yes", "yes"), ("No (faster, template wording)", "no")],
        use_search=False,
    )
    if on is not None:
        llm["enabled"] = on == "yes"
    if not llm.get("enabled", True):
        return
    models = _ollama_models(str(llm.get("host", "http://localhost:11434")))
    if models:
        cur = str(llm.get("model", ""))
        options = [(m + (" (current)" if m == cur else ""), m) for m in models]
        pick = choose("Ollama model", options, use_search=True)
        if pick:
            llm["model"] = pick
    else:
        raw = text("Ollama model name", str(llm.get("model", "qwen2.5vl:7b")))
        if raw:
            llm["model"] = raw


def _ollama_models(host: str) -> list[str]:
    try:
        import requests

        r = requests.get(host.rstrip("/") + "/api/tags", timeout=4)
        r.raise_for_status()
        return [str(m.get("name", "")) for m in r.json().get("models", []) if m.get("name")]
    except Exception:
        return []


def _edit_theme(cfg: dict) -> None:
    r = cfg.setdefault("resume", {})
    cur = str(r.get("theme", "engineeringresumes"))
    pick = choose("PDF theme", [(t + (" (current)" if t == cur else ""), t) for t in THEMES], use_search=False)
    if pick:
        r["theme"] = pick


def _confirm(message: str) -> bool:
    return choose(message, [("Yes", True), ("No", False)], use_search=False) is True


def _save(cfg: dict, path: Path) -> bool:
    data: dict[str, Any] = {k: v for k, v in cfg.items() if not str(k).startswith("_")}
    try:
        if path.exists():
            shutil.copyfile(path, path.with_name(path.name + ".backup"))
        with open(path, "wb") as f:
            tomli_w.dump(data, f)
    except Exception as exc:
        print(f"ERROR saving config: {exc}")
        return False
    print(f"saved -> {path} (backup: {path.name}.backup)")
    print("note: comments in the original file are not preserved by the editor")
    return True
