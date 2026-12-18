"""Terminal prompt helpers: questionary when available + TTY, numbered fallback otherwise."""
from __future__ import annotations

import sys
from typing import Any

try:
    import questionary
    from questionary import Choice
except Exception:  # pragma: no cover - optional dependency
    questionary = None
    Choice = None  # type: ignore[assignment]


def is_tty() -> bool:
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except Exception:
        return False


def choose(message: str, options: list[tuple[str, Any]], use_search: bool = True) -> Any | None:
    """options: list of (label, value). Returns the chosen value, or None on cancel/back."""
    if questionary is not None and is_tty():
        kwargs: dict[str, Any] = {}
        if use_search:
            kwargs["use_search_filter"] = True
            kwargs["use_jk_keys"] = False
        try:
            picked = questionary.select(message, choices=[label for label, _ in options], **kwargs).ask()
            if picked is None:
                return None
            label2val = dict(options)
            if picked in label2val:
                return label2val[picked]
            for label, value in options:
                if str(label).startswith(str(picked)):
                    return value
            return None
        except Exception:
            pass
    return numbered(message, options)


def numbered(message: str, options: list[tuple[str, Any]]) -> Any | None:
    labels = [label for label, _ in options]
    print(message)
    for i, label in enumerate(labels, 1):
        print(f"  {i:>2}. {label}")
    raw = input(f"choose [1-{len(options)}] (blank = back): ").strip()
    if raw in ("", "q", "b", "back"):
        return None
    try:
        idx = int(raw)
    except ValueError:
        return None
    if 1 <= idx <= len(options):
        return options[idx - 1][1]
    return None


def text(message: str, default: str = "") -> str | None:
    if questionary is not None and is_tty():
        try:
            return questionary.text(message, default=default).ask()
        except Exception:
            pass
    raw = input(f"{message}" + (f" [{default}]" if default else "") + ": ").strip()
    return raw or default or None


def checkbox(
    message: str,
    items: list[tuple[str, Any, bool]],
    disabled: list[tuple[str, str]] | None = None,
) -> list[Any]:
    """Multi-select. items: (label, value, checked). Returns list of selected values."""
    if questionary is not None and is_tty() and Choice is not None:
        choices: list[Any] = [Choice(label, value=value, checked=checked) for label, value, checked in items]
        for label, why in disabled or []:
            choices.append(Choice(f"{label}  (locked: {why})", disabled=True))
        try:
            return questionary.checkbox(message, choices=choices).ask() or []
        except Exception:
            pass
    values = [v for _, v, _c in items]
    checked = [c for _, _, c in items]
    labels = [l for l, _, _ in items]
    while True:
        print(message)
        for i, (label, checked_now) in enumerate(zip(labels, checked), 1):
            mark = "x" if checked_now else " "
            print(f"  {i:>2}. [{mark}] {label}")
        raw = input("toggle number(s) e.g. '1 3', or Enter to confirm: ").strip()
        if not raw:
            return [v for v, c in zip(values, checked) if c]
        for part in raw.replace(",", " ").split():
            try:
                i = int(part) - 1
                if 0 <= i < len(checked):
                    checked[i] = not checked[i]
            except ValueError:
                pass


def pause() -> None:
    try:
        input("\nPress Enter to continue...")
    except (KeyboardInterrupt, EOFError):
        pass
