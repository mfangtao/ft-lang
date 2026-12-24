"""`ft debug` — interactive line debugger for the stack VM.

Runs a program with unfused debug bundles (see ft/vm.py `_DBG`) and stops
on line changes: at entry, at `--break` lines, and under step/next. The
stop loop is line-granular — a stop fires when the executed line changes,
so a whole statement (including calls it makes) is one step.

Commands at the `(ft-debug)` prompt:
    c / continue   run to next breakpoint (or end)
    n / next       step over: next line at current-or-outer depth
    s / step       step into: next line at any depth
    bt             backtrace (innermost first)
    p <name>       print a name from the current frame (chain + builtins)
    l              list source around the current line
    b <line> / d <line>   add / delete a breakpoint
    q / quit       abort the run (exit 130)
    h / help       this text
    <empty>        repeat the previous command (default: n)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Set

from .errors import FTError


class DebugQuit(Exception):
    """Raised inside a stop to abort the debugged run (user `q` / EOF)."""


class Debugger:
    def __init__(self, path: str, src_lines: List[str], breaks: Set[int],
                 input_fn: Callable[[str], str], out) -> None:
        self.path = path
        self.src = src_lines
        self.breaks: Set[int] = set(breaks)
        self._input = input_fn
        self._out = out
        self.mode = "into"          # into | over | run
        self.until_depth = 0
        self.last = "n"
        self.line = 0
        self.frame = None
        self.proto = None
        self.vm = None

    # ---- VM hook (ft/vm.py exec_proto line-change branch) -----------------
    def on_line(self, vm, frame, line: int, proto) -> None:
        if line <= 0:
            return  # no source line (e.g. closing-brace RETURN) — not stoppable
        if self.mode == "run":
            if line not in self.breaks:
                return
        elif self.mode == "over":
            if vm._depth_tls.d > self.until_depth and line not in self.breaks:
                return
        # mode "into": always stop on the next line change
        self.stop(vm, frame, line, proto)

    # ---- stop loop --------------------------------------------------------
    def stop(self, vm, frame, line: int, proto) -> None:
        self.vm = vm
        self.frame = frame
        self.proto = proto
        self.line = line
        self._out.write(f"-- {self.path}:{line}  {line} | "
                        f"{self.src[line - 1] if 0 < line <= len(self.src) else ''}\n")
        while True:
            self._out.write("(ft-debug) ")
            self._out.flush()
            try:
                raw = self._input("")
            except (EOFError, KeyboardInterrupt):
                raise DebugQuit from None
            cmd = (raw or "").strip()
            if not cmd:
                cmd = self.last
            else:
                self.last = cmd
            head, _, rest = cmd.partition(" ")
            head = head.lower()
            rest = rest.strip()
            if head in ("c", "continue"):
                self.mode = "run"
                return
            if head in ("n", "next"):
                self.mode = "over"
                self.until_depth = vm._depth_tls.d
                return
            if head in ("s", "step"):
                self.mode = "into"
                return
            if head in ("q", "quit"):
                raise DebugQuit
            if head in ("h", "help", "?"):
                self._out.write(_HELP)
            elif head == "bt":
                self._bt()
            elif head == "p":
                self._print_name(rest)
            elif head == "l":
                self._list_src()
            elif head == "b":
                self._set_break(rest, add=True)
            elif head == "d":
                self._set_break(rest, add=False)
            else:
                self._out.write(f"unknown command {head!r} (h for help)\n")

    # ---- command helpers --------------------------------------------------
    def _bt(self) -> None:
        """Backtrace by walking Python frames: every exec_proto activation on
        the stack exposes its `proto` and frozen `cur_line` locals, so outer
        frames show their call-site line with zero VM bookkeeping."""
        import sys
        f = sys._getframe()
        rows = []
        while f is not None:
            if f.f_code.co_name == "exec_proto":
                loc = f.f_locals
                pr = loc.get("proto")
                rows.append((getattr(pr, "name", "?") or "?",
                             loc.get("cur_line") or 0))
            f = f.f_back
        if not rows:
            self._out.write("(no FT frames)\n")
            return
        for i, (name, ln) in enumerate(rows):
            if i == 0:
                self._out.write(f"-> {name} at {self.path}:{ln}  "
                                f"{self.src[ln - 1] if 0 < ln <= len(self.src) else ''}\n")
            else:
                self._out.write(f"   {name} at line {ln}  "
                                f"{self.src[ln - 1] if 0 < ln <= len(self.src) else ''}\n")

    def _print_name(self, name: str) -> None:
        if not name:
            self._out.write("usage: p <name>\n")
            return
        try:
            v = self.frame.get(name)
        except FTError as e:
            self._out.write(f"error: {e}\n")
        else:
            self._out.write(f"{name} = {v!r}\n")

    def _list_src(self) -> None:
        lo = max(1, self.line - 5)
        hi = min(len(self.src), self.line + 5)
        for i in range(lo, hi + 1):
            mark = "*" if i == self.line else " "
            self._out.write(f"{mark}{i:4} | {self.src[i - 1]}\n")

    def _set_break(self, rest: str, add: bool) -> None:
        try:
            n = int(rest)
        except ValueError:
            self._out.write(f"usage: {'b' if add else 'd'} <line>\n")
            return
        if add:
            self.breaks.add(n)
            self._out.write(f"breakpoint at line {n}\n")
        elif n in self.breaks:
            self.breaks.discard(n)
            self._out.write(f"deleted breakpoint at line {n}\n")
        else:
            self._out.write(f"no breakpoint at line {n}\n")


_HELP = (
    "commands: c continue | n next (over) | s step (into) | bt backtrace\n"
    "          p <name> print | l list source | b <line> / d <line> break\n"
    "          q quit | h help | empty repeats the previous command\n"
)


def debug_run(path: str, breaks: Optional[Iterable[int]] = None,
              argv: Optional[List[str]] = None,
              input_fn: Optional[Callable[[str], str]] = None,
              out=None) -> int:
    """Run `path` under the debugger. Returns 0 (finished), 130 (quit), 1 (error)."""
    from . import builtins as B
    from .api import compile_source
    from .vm import VM
    import ft.vm as vm_mod

    if out is None:
        out = sys.stdout
    if input_fn is None:
        input_fn = input
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        out.write(f"error: {e}\n")
        return 1
    prev_dbg = vm_mod._DBG
    # set before compile: the compiler skips constant folding under _DBG so
    # the debugger steps the program as written (every source line exists)
    vm_mod._DBG = True
    try:
        mod = compile_source(text,
                             base_dir=os.path.dirname(os.path.abspath(path)) or ".",
                             root=path)
    except FTError as e:
        vm_mod._DBG = prev_dbg
        out.write(f"error: {e}\n")
        return 1
    B.ARGS = list(argv or [])
    dbg = Debugger(path, text.splitlines(), set(breaks or ()), input_fn, out)
    vm = VM(mod)
    vm._dbg = dbg
    try:
        vm.run_main()
        return 0
    except DebugQuit:
        out.write("quit\n")
        return 130
    except FTError as e:
        out.write(f"error: {e}\n")
        return 1
    finally:
        vm._dbg = None
        vm_mod._DBG = prev_dbg
