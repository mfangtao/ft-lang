"""`ft watch` — rerun a .ft program when its sources change.

Polls mtime/size of the entry file and its transitive `I "..."` imports
(stdlib-only polling — no filesystem-event dependency, identical on
Windows/macOS/Linux). Runs the program once at start, then re-runs on
each detected change. A failing run prints `ft error: ...` to stderr but
does not stop the loop — fix the source and save again. Ctrl+C exits 0.

Exit codes: 0 = stopped normally (Ctrl-C); 1 = entry missing / not a
file / bad interval.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from .errors import FTError

# path -> (mtime_ns, size) or None when missing
Snap = Dict[str, Optional[Tuple[int, int]]]


def watch_files(entry: str | Path) -> List[str]:
    """Entry plus transitive imports that exist on disk (deduped, stable order)."""
    from .deps import collect_imports
    entry = Path(entry)
    out: List[str] = []
    seen: set = set()

    def add(p) -> None:
        key = str(p)
        if key not in seen:
            seen.add(key)
            out.append(key)

    add(str(entry.resolve()) if entry.is_file() else str(entry))
    try:
        for imp in collect_imports(entry):
            p = imp.get("path")
            if p and not imp.get("missing") and Path(p).is_file():
                add(str(p))
    except FTError:
        pass  # entry vanished mid-watch; keep polling the entry path
    return out


def snapshot(paths: Iterable[str]) -> Snap:
    """Current (mtime_ns, size) per path; None for missing/unreadable files."""
    out: Snap = {}
    for p in paths:
        try:
            st = os.stat(p)
            out[p] = (st.st_mtime_ns, st.st_size)
        except OSError:
            out[p] = None
    return out


def run_program(entry: str, argv: Optional[List] = None) -> int:
    """Run the program once like `ft run`; never raises on program errors."""
    from . import builtins as B
    from .api import run_file
    B.ARGS = list(argv or [])
    try:
        run_file(entry)
        return 0
    except (FTError, OSError, UnicodeDecodeError) as e:
        print(f"ft error: {e}", file=sys.stderr)
        return 1


def watch_loop(entry: str, argv: Optional[List] = None, *,
               interval: float = 0.3,
               sleep: Optional[Callable[[float], None]] = None,
               max_ticks: Optional[int] = None,
               run: Optional[Callable[[], int]] = None) -> int:
    """Run once, then poll every `interval` seconds; rerun on source change.

    `sleep`/`run` are injectable for tests; `max_ticks` bounds the loop
    (None = until Ctrl+C). The watch set is re-resolved after each
    detected change so newly added imports join the poll. Returns 0.
    """
    if sleep is None:
        sleep = time.sleep
    if run is None:
        run = lambda: run_program(entry, argv)
    paths = watch_files(entry)
    prev = snapshot(paths)
    run()
    ticks = 0
    while max_ticks is None or ticks < max_ticks:
        sleep(interval)
        ticks += 1
        cur = snapshot(paths)
        if cur != prev:
            # re-resolve: the edit may have added/removed imports
            paths = watch_files(entry)
            prev = snapshot(paths)
            run()
    return 0
