"""FT public API."""
from __future__ import annotations

import os
from typing import Any, List, Optional, Tuple

from .compiler import compile_program, Module
from .parser import parse
from .vm import VM


class LineMap:
    """Expanded-program line → (source path, original line) attribution.

    `I "..."` imports are inlined textually, so parser/VM line numbers live
    in the *expanded* coordinate space. `ft cover` feeds every expansion
    segment through `feed` so each expanded line can be mapped back to the
    file and line it came from.
    """
    __slots__ = ("origins", "_open")

    def __init__(self) -> None:
        self.origins: List[Tuple[str, int]] = []
        self._open = False  # last expanded line has no trailing newline yet

    def feed(self, text: str, path: str, start_ln: int) -> None:
        """Attribute `text` (a whole expansion segment) starting at `start_ln`.

        `start_ln` is the source line of the text's first character. A
        segment may continue a line left open by a previous segment (an
        import whose file lacks a trailing newline) — that line's origin is
        already recorded and is skipped up to the first newline.
        """
        if not text:
            return
        pos = 0
        if self._open:
            j = text.find("\n")
            if j < 0:
                return  # still the same open line
            pos = j + 1
            if pos >= len(text):
                self._open = False
                return
        first = start_ln + text.count("\n", 0, pos)
        seg = text[pos:]
        n = seg.count("\n") + (0 if seg.endswith("\n") else 1)
        for k in range(n):
            self.origins.append((path, first + k))
        self._open = not seg.endswith("\n")

    def origin(self, exp_line: int) -> Optional[Tuple[str, int]]:
        if 1 <= exp_line <= len(self.origins):
            return self.origins[exp_line - 1]
        return None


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
                 root: Optional[str] = None, line_map: Optional[LineMap] = None,
                 src_path: str = "<entry>") -> str:
    import re
    from .errors import FTParseError
    pat = re.compile(r'^\s*I\s+"([^"]+)"\s*$', re.M)
    if stack is None:
        stack = []
        if root:
            stack.append(os.path.normpath(os.path.abspath(root)))

    # Same semantics as pat.sub(repl, src), but attribution-friendly: each
    # segment is appended (and, when line_map is given, fed with its source
    # origin) so expanded line numbers can be mapped back to source files.
    parts: List[str] = []
    pos = 0          # offset of the next unconsumed char in src
    seg_ln = 1       # source line number of the line holding offset pos
    for m in pat.finditer(src):
        pre = src[pos:m.start()]
        if line_map is not None:
            line_map.feed(pre, src_path, seg_ln)
        parts.append(pre)
        seg_ln += pre.count("\n")   # now the I-line's number
        raw = m.group(1)
        path = raw if os.path.isabs(raw) else os.path.join(base_dir, raw)
        path = os.path.normpath(path)
        if path in stack:
            names = [os.path.basename(x) for x in stack[stack.index(path):]]
            names.append(os.path.basename(path))
            line = src.count("\n", 0, m.start()) + 1
            raise FTParseError("import cycle: " + " -> ".join(names), line=line)
        if path in seen:
            # duplicate import expands to nothing
            pos = m.end()
            continue
        seen.add(path)
        try:
            with open(path, encoding="utf-8") as f:
                sub = f.read()
        except OSError as e:
            raise FTParseError(f"cannot import {raw!r}: {e}",
                               line=src.count("\n", 0, m.start()) + 1) from None
        parts.append(_expand_text(sub, os.path.dirname(path), seen,
                                  stack + [path], line_map=line_map,
                                  src_path=path))
        pos = m.end()
        # offset pos sits on the I-line (before its newline): seg_ln stays
    tail = src[pos:]
    if line_map is not None:
        line_map.feed(tail, src_path, seg_ln)
    parts.append(tail)
    return "".join(parts)


def compile_source(src: str, base_dir: str = ".", root: Optional[str] = None,
                   line_map: Optional[LineMap] = None,
                   src_path: str = "<entry>") -> Module:
    return compile_program(parse(_expand_text(src, base_dir, set(), root=root,
                                              line_map=line_map,
                                              src_path=src_path)))


def run(src: str, base_dir: str = ".", root: Optional[str] = None) -> Any:
    mod = compile_source(src, base_dir, root=root)
    return VM(mod).run_main()


def run_file(path: str) -> Any:
    """Run a .ft file, using the `.ftc` bytecode cache when enabled.

    The key covers the *expanded* source (imports inlined) plus the FT
    version and compiler-pipeline bytes, so any change recompiles; cache
    failures fall back to a normal compile. `run()` stays uncached so
    in-process benchmarks (perf_gate) keep measuring compile+run.
    """
    with open(path, encoding="utf-8") as f:
        src = f.read()
    base_dir = os.path.dirname(os.path.abspath(path)) or "."
    from . import cache
    if not cache.enabled():
        cache.note("off")
        return run(src, base_dir=base_dir, root=path)
    expanded = _expand_text(src, base_dir, set(), root=path)
    key = cache.key_for(expanded)
    mod = cache.load(key)
    if mod is not None:
        cache.note("hit")
        return VM(mod).run_main()
    cache.note("miss")
    mod = compile_program(parse(expanded))
    cache.save(key, mod)
    return VM(mod).run_main()


def disasm(mod: Module) -> str:
    lines = []
    for i, p in enumerate(mod.protos):
        lines.append(f"proto[{i}] {p.name} params={p.params}")
        lines.append(f"  consts={p.consts!r}")
        lines.append(f"  names={p.names!r}")
        for pc, (o, a) in enumerate(p.code):
            lines.append(f"  {pc:4} {o} {a!r}")
    return "\n".join(lines)
