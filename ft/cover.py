"""`ft cover` — line coverage for a .ft program (stack VM).

Runs the program once under unfused, all-sync debug bundles (ft/vm.py
`_COV`) and records every source line the VM touched. Coverable lines are
the lines the compiler emitted bytecode for; with `I` imports the program
is expanded first and `api.LineMap` translates expanded coordinates back
to each source file, so reported line numbers match the files on disk.

Exit codes: 0 = ran (and met `--min` if given); 1 = file/compile/run error
or coverage below `--min`. Program stdout is discarded so the report stays
clean.
"""
from __future__ import annotations

import contextlib
import io
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set

from .errors import FTError

_UNCOVERED_CAP = 20  # max uncovered line numbers listed per file


class _Collector:
    """Receives VM line-change events through the `vm._dbg.on_line` hook."""

    def __init__(self) -> None:
        self.lines: Set[int] = set()

    def on_line(self, vm, frame, line: int, proto) -> None:
        if line > 0:
            self.lines.add(line)


def cover_file(path: str, out=None, min_pct: Optional[float] = None) -> int:
    """Run `path` once and write a coverage report to `out` (default stdout)."""
    if out is None:
        out = sys.stdout
    from . import builtins as B
    from .api import LineMap, compile_source
    from .vm import VM
    import ft.vm as vm_mod

    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        out.write(f"error: {e}\n")
        return 1

    lmap = LineMap()
    prev_cov = vm_mod._COV
    # set before compile: the compiler skips constant folding under _COV so
    # coverable lines match the source as written (dead literal branches
    # stay measurable)
    vm_mod._COV = True
    try:
        mod = compile_source(text,
                             base_dir=os.path.dirname(os.path.abspath(path)) or ".",
                             root=path, line_map=lmap, src_path=path)
    except FTError as e:
        vm_mod._COV = prev_cov
        out.write(f"error: {e.format(path)}\n")
        return 1

    B.ARGS = []
    col = _Collector()
    vm = VM(mod)
    vm._dbg = col
    status = 0
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            try:
                vm.run_main()
            except FTError as e:
                out.write(f"error: {e.format(path)}\n")
                status = 1
    finally:
        vm._dbg = None
        vm_mod._COV = prev_cov

    # Coverable = every line the compiler emitted bytecode for (expanded
    # coordinates); executed ⊆ coverable by construction.
    coverable: Set[int] = set()
    for p in mod.protos:
        coverable.update(ln for ln in p.lines if ln > 0)

    files: Dict[str, Dict[str, Set[int]]] = {}
    for ln in coverable:
        org = lmap.origin(ln)
        if org is None:
            continue
        files.setdefault(org[0], {"cov": set(), "exe": set()})["cov"].add(org[1])
    for ln in col.lines:
        org = lmap.origin(ln)
        if org is None:
            continue
        files.setdefault(org[0], {"cov": set(), "exe": set()})["exe"].add(org[1])

    if not files:
        out.write(f"{path}: 100.0% (0/0 lines)\n")
        return status

    def _disp(pth: str) -> str:
        """Entry keeps the caller's spelling; imports show entry-dir relative."""
        if pth == path:
            return pth
        try:
            base = os.path.dirname(os.path.abspath(path)) or "."
            return os.path.relpath(pth, base)
        except ValueError:
            return os.path.basename(pth)

    # Entry file first, then alphabetical.
    order = sorted(files, key=lambda p: (p != path, p))
    total_cov = total_exe = 0
    uncovered_all: List[str] = []
    for pth in order:
        cov = files[pth]["cov"]
        exe = files[pth]["exe"] & cov
        total_cov += len(cov)
        total_exe += len(exe)
        pct = (100.0 * len(exe) / len(cov)) if cov else 100.0
        out.write(f"{_disp(pth)}: {pct:.1f}% ({len(exe)}/{len(cov)} lines)\n")
        miss = sorted(cov - exe)
        if miss:
            shown = ", ".join(str(n) for n in miss[:_UNCOVERED_CAP])
            if len(miss) > _UNCOVERED_CAP:
                shown += f", +{len(miss) - _UNCOVERED_CAP} more"
            label = _disp(pth)
            prefix = f"uncovered {label}: " if len(files) > 1 else "uncovered: "
            uncovered_all.append(f"{prefix}{shown}")
    if len(files) > 1:
        tpct = (100.0 * total_exe / total_cov) if total_cov else 100.0
        out.write(f"total: {tpct:.1f}% ({total_exe}/{total_cov} lines)\n")
    for line in uncovered_all:
        out.write(line + "\n")

    if min_pct is not None:
        tpct = (100.0 * total_exe / total_cov) if total_cov else 100.0
        if tpct < min_pct:
            out.write(f"below --min {min_pct:g}% ({tpct:.1f}%)\n")
            return 1
    return status
