"""FT public API."""
from __future__ import annotations

import os
from typing import Any, Optional

from .compiler import compile_program, Module
from .parser import parse
from .vm import VM


def _expand_imports(src: str, base_dir: str = ".") -> str:
    """Inline `I "path.ft"` imports (one level of file path, no cycles)."""
    from . import ast as A
    out_lines = []
    seen = set()
    prog = parse(src)
    for d in prog.decls:
        if isinstance(d, A.Import):
            path = d.path
            if not os.path.isabs(path):
                path = os.path.join(base_dir, path)
            path = os.path.normpath(path)
            if path in seen:
                continue
            seen.add(path)
            with open(path, encoding="utf-8") as f:
                sub = f.read()
            out_lines.append(_expand_imports(sub, os.path.dirname(path)))
        else:
            # re-emit by source slice is hard; re-parse path: simply keep original text
            # We re-generate a minimal form via reconstructing is lossy — instead
            # expand by concatenating file texts for imports and keep main source.
            pass
    # Simpler robust approach: textual expand of I "..." lines via AST positions
    return _expand_text(src, base_dir, set())


def _expand_text(src: str, base_dir: str, seen: set, stack: Optional[list] = None,
                 root: Optional[str] = None) -> str:
    import re
    from .errors import FTParseError
    pat = re.compile(r'^\s*I\s+"([^"]+)"\s*$', re.M)
    if stack is None:
        stack = []
        if root:
            stack.append(os.path.normpath(os.path.abspath(root)))

    def repl(m):
        raw = m.group(1)
        path = raw if os.path.isabs(raw) else os.path.join(base_dir, raw)
        path = os.path.normpath(path)
        if path in stack:
            names = [os.path.basename(x) for x in stack[stack.index(path):]]
            names.append(os.path.basename(path))
            line = src.count("\n", 0, m.start()) + 1
            raise FTParseError("import cycle: " + " -> ".join(names), line=line)
        if path in seen:
            return ""
        seen.add(path)
        try:
            with open(path, encoding="utf-8") as f:
                sub = f.read()
        except OSError as e:
            raise FTParseError(f"cannot import {raw!r}: {e}", line=src.count("\n", 0, m.start()) + 1) from None
        return _expand_text(sub, os.path.dirname(path), seen, stack + [path])

    return pat.sub(repl, src)


def compile_source(src: str, base_dir: str = ".", root: Optional[str] = None) -> Module:
    return compile_program(parse(_expand_text(src, base_dir, set(), root=root)))


def run(src: str, base_dir: str = ".", root: Optional[str] = None) -> Any:
    mod = compile_source(src, base_dir, root=root)
    return VM(mod).run_main()


def run_file(path: str) -> Any:
    with open(path, encoding="utf-8") as f:
        src = f.read()
    return run(src, base_dir=os.path.dirname(os.path.abspath(path)) or ".",
               root=path)


def disasm(mod: Module) -> str:
    lines = []
    for i, p in enumerate(mod.protos):
        lines.append(f"proto[{i}] {p.name} params={p.params}")
        lines.append(f"  consts={p.consts!r}")
        lines.append(f"  names={p.names!r}")
        for pc, (o, a) in enumerate(p.code):
            lines.append(f"  {pc:4} {o} {a!r}")
    return "\n".join(lines)
