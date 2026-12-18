"""Simple loading indicator: animated spinner (rich) in real terminals, plain line otherwise."""
from __future__ import annotations

import sys
from contextlib import contextmanager
from typing import Callable, Iterator


def stdout_is_tty() -> bool:
    try:
        return sys.stdout.isatty()
    except Exception:
        return False


@contextmanager
def spinner(message: str) -> Iterator[Callable[[str], None]]:
    """Animated status line when rich + a real terminal; a plain printed line otherwise.

    The context yields an `update(text)` callable to change the message while running:

        with spinner("fetching sources...") as set_text:
            for ...:
                set_text("fetching sources... 3/8 done")
    """
    if stdout_is_tty():
        try:
            from rich.console import Console

            console = Console()
            with console.status(message) as status:
                yield status.update
            return
        except Exception:
            pass
    try:
        print(message, end="", flush=True)
        yield lambda text: print(f" -> {text}", end="", flush=True)
    finally:
        print("", flush=True)
