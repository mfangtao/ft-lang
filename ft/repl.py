"""FT interactive REPL: persistent session over the stack VM.

Each input line is parsed; F/R/I declarations accumulate in the session
and statements run against a persistent global frame (variables and
mutations survive). Commands: `:quit` `:load` `:help`.
"""
from __future__ import annotations

import contextlib
import io
import sys
from typing import Any, List, Optional, TextIO, Tuple

from . import ast as A
from .compiler import compile_program
from .errors import FTError
from .parser import parse
from .vm import Frame, Function, VM, reset_name_cache

__all__ = ["ReplSession", "run_repl", "eval_line"]

PROMPT = "ft> "
HELP = """\
FT REPL commands:
  :help, :h          show this help
  :quit, :q, :exit   leave the REPL
  :load <file>       evaluate a .ft file in the current session
  :clear             drop session variables and definitions

Type FT statements or expressions. Function/record definitions (`F`/`R`)
persist; assignments persist across lines.
"""


class ReplSession:
    """Persistent evaluation context (globals + accumulated decls)."""

    def __init__(self) -> None:
        self.defs: List[A.Node] = []  # FnDef / RecDef / Import AST nodes
        self.globals = Frame()
        self.counter = 0
        self._seen: List[Any] = []  # every proto compiled this session

    def eval(self, line: str) -> Tuple[Optional[Any], Optional[str], bool]:
        """Evaluate one input line.

        Returns (value, error_message, is_command). `value` is the result
        of the last expression/statement (None when not meaningful).
        A non-None error_message means the input failed; the session is
        unchanged for failed statements.
        """
        stripped = line.strip()
        if not stripped:
            return None, None, False
        if stripped.startswith(":"):
            return self._command(stripped)
        try:
            prog = parse(line)
        except FTError as e:
            return None, f"{e.format()}", False

        run_body: List[A.Node] = []
        for d in prog.decls:
            if isinstance(d, A.Import):
                self.defs.append(d)
            elif isinstance(d, A.RecDef):
                self.defs.append(d)
            elif isinstance(d, A.FnDef):
                if getattr(d, "script", False):
                    run_body.extend(d.body)
                else:
                    self.defs.append(d)
            else:
                run_body.append(d)

        if not run_body and not any(
                isinstance(d, A.Import) for d in prog.decls):
            # pure F/R definition: nothing to execute
            if not any(isinstance(d, (A.FnDef, A.RecDef)) for d in prog.decls):
                return None, None, False

        # imports: expand into defs via a one-shot compile of just those
        imports = [d for d in self.defs if isinstance(d, A.Import)]
        if imports and run_body is not None:
            try:
                self._absorb_imports(imports)
            except FTError as e:
                return None, e.format(), False

        if not run_body:
            return None, None, False
        return self._run_stmts(run_body)

    # ---- internals ----
    def _absorb_imports(self, imports: List[A.Import]) -> None:
        """Parse imported files and append their decls (once)."""
        import os
        seen_paths = set()
        for imp in list(imports):
            path = imp.path
            if not os.path.isabs(path):
                path = os.path.normpath(path)
            if path in seen_paths:
                continue
            seen_paths.add(path)
            try:
                with open(path, encoding="utf-8") as f:
                    src = f.read()
            except OSError as e:
                raise FTError(f"cannot import {imp.path!r}: {e}") from None
            sub = parse(src)
            for d in sub.decls:
                if isinstance(d, A.Import):
                    self.defs.append(d)
                    self._absorb_imports([d])
                elif isinstance(d, (A.FnDef, A.RecDef)) and not getattr(d, "script", False):
                    self.defs.append(d)
                elif isinstance(d, A.FnDef) and getattr(d, "script", False):
                    # top-level script in an imported file runs at import time
                    self._run_stmts(d.body)
        # drop consumed Import nodes so we don't re-import forever
        self.defs = [d for d in self.defs
                     if not (isinstance(d, A.Import) and d.path in seen_paths)]

    def _run_stmts(self, stmts: List[A.Node]) -> Tuple[Optional[Any], Optional[str], bool]:
        # Definitions may have been re-bound since the last run (or since a
        # carried lambda pinned them); drop all name-cache pins first.
        for p in self._seen:
            reset_name_cache(p)
        self.counter += 1
        entry = A.FnDef(name=f"<repl{self.counter}>", params=[],
                        body=stmts, script=True)
        prog = A.Program(decls=list(self.defs) + [entry])
        try:
            mod = compile_program(prog)
        except (FTError, RuntimeError) as e:
            return None, str(e), False
        self._seen.extend(mod.protos)
        # Share the session globals frame with the VM: named F/R defs are
        # re-bound into it each line, and closures built by earlier lines
        # resolve names through it — so redefinitions are seen everywhere.
        # Snapshot the dict so a failed line leaves the session unchanged.
        saved = dict(self.globals.locals)
        vm = VM(mod, self.globals)
        idx = max(i for i, p in enumerate(mod.protos) if p.name == entry.name)
        try:
            result = vm.exec_proto(mod.protos[idx], vm.globals)
        except SystemExit:
            self.globals.locals.clear()
            self.globals.locals.update(saved)
            raise
        except FTError as e:
            self.globals.locals.clear()
            self.globals.locals.update(saved)
            return None, e.format(), False
        return result, None, False

    def _command(self, line: str) -> Tuple[Optional[Any], Optional[str], bool]:
        parts = line.split(None, 1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if cmd in (":quit", ":q", ":exit"):
            return None, None, True  # caller treats as quit; see sentinel
        if cmd in (":help", ":h", ":?"):
            return HELP, None, False
        if cmd == ":clear":
            for p in self._seen:
                reset_name_cache(p)
            self._seen.clear()
            self.defs.clear()
            self.globals = Frame()
            return "session cleared", None, False
        if cmd == ":load":
            if not arg:
                return None, ":load requires a file path", False
            return self._load_file(arg)
        return None, f"unknown command {cmd!r} (try :help)", False

    def _load_file(self, path: str) -> Tuple[Optional[Any], Optional[str], bool]:
        try:
            with open(path, encoding="utf-8") as f:
                src = f.read()
        except OSError as e:
            return None, f"cannot read {path!r}: {e}", False
        try:
            prog = parse(src)
        except FTError as e:
            return None, e.format(), False
        body: List[A.Node] = []
        for d in prog.decls:
            if isinstance(d, (A.FnDef, A.RecDef, A.Import)) and not getattr(d, "script", False):
                self.defs.append(d)
            elif isinstance(d, A.FnDef) and getattr(d, "script", False):
                body.extend(d.body)
            else:
                body.append(d)
        # resolve imports pulled in by the file
        imports = [d for d in self.defs if isinstance(d, A.Import)]
        if imports:
            try:
                self._absorb_imports(imports)
            except FTError as e:
                return None, e.format(), False
        if not body:
            return f"loaded {path}", None, False
        val, err, _ = self._run_stmts(body)
        if err:
            return None, err, False
        return val if val is not None else f"loaded {path}", None, False


# ---- formatting ----
def _fmt_value(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (int, float, str)):
        return str(v)
    try:
        from .vm import VM
        return VM.to_str(v)
    except Exception:
        return repr(v)


def eval_line(session: ReplSession, line: str,
              out: Optional[TextIO] = None) -> Tuple[Optional[Any], Optional[str]]:
    """Evaluate `line` on `session`, writing O() output to `out`."""
    out = out or sys.stdout
    with contextlib.redirect_stdout(out):
        value, err, is_cmd = session.eval(line)
    # `:quit` is signalled by is_cmd + no error + the literal command
    stripped = line.strip().lower()
    if stripped.startswith(":") and stripped.split(None, 1)[0] in (
            ":quit", ":q", ":exit"):
        return None, "__quit__"
    return value, err


def run_repl(stdin: Optional[TextIO] = None,
             stdout: Optional[TextIO] = None) -> int:
    """Interactive loop. Returns 0 on clean exit."""
    session = ReplSession()
    raw_in = stdin if stdin is not None else sys.stdin
    raw_out = stdout if stdout is not None else sys.stdout

    def w(s: str) -> None:
        raw_out.write(s)
        raw_out.flush()

    w("FT " + "REPL — :help for commands, :quit to exit\n")
    while True:
        w(PROMPT)
        line = raw_in.readline()
        if not line:
            w("\n")
            break
        line = line.rstrip("\r\n")
        stripped = line.strip()
        if stripped.startswith(":"):
            cmd = stripped.split(None, 1)[0].lower()
            if cmd in (":quit", ":q", ":exit"):
                break
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                value, err, _ = session.eval(line)
            out_txt = buf.getvalue()
            if out_txt:
                w(out_txt)
            if err:
                w(err + "\n")
            elif value is not None:
                text = _fmt_value(value)
                if text:
                    w(text + "\n")
            continue
        if not stripped:
            continue
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                value, err, _ = session.eval(line)
            except SystemExit as e:
                w(buf.getvalue())
                return int(e.code or 0) if isinstance(e.code, int) else 0
        out_txt = buf.getvalue()
        if out_txt:
            w(out_txt)
        if err:
            w(err + "\n")
        elif value is not None:
            text = _fmt_value(value)
            if text:
                w(text + "\n")
    return 0
