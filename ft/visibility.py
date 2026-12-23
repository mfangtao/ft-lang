"""E202 module visibility: `F _name` / `R _Name` are private to their file.

`I "other.ft"` textually flattens modules (see api._expand_text), so private
decls leak into the merged namespace at compile time. This pass re-reads the
raw modules, records each file's private decl names, and flags uses of another
file's privates with E202 (see ft_docs/DIAG_CODES.md). Same-file use of a
private is fine; public names (no leading `_`) stay importable.

Positions in the returned Diags are raw-source coordinates of the file where
the use occurs; `Diag.file` carries that path. Uses inside non-entry modules
are also prefixed with that file's basename in the message so older CLI
output without a file field stays unambiguous.
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Set, Tuple

from . import ast as A
from .checker import Diag
from .errors import FTError
from .parser import parse

_IMPORT_RE = re.compile(r'^\s*I\s+"([^"]+)"\s*$', re.M)
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def collect_modules(src: str, base_dir: str = ".",
                    root: Optional[str] = None) -> Dict[str, str]:
    """Map normpath -> raw source for the entry file and its transitive imports.

    The entry is the first key. Import resolution mirrors api._expand_text;
    missing files and import cycles are skipped here (the flatten step already
    reports them).
    """
    modules: Dict[str, str] = {}
    entry = os.path.normpath(os.path.abspath(root)) if root else "<entry>"
    modules[entry] = src

    def walk(text: str, bdir: str, stack: List[str]) -> None:
        for m in _IMPORT_RE.finditer(text):
            raw = m.group(1)
            path = raw if os.path.isabs(raw) else os.path.join(bdir, raw)
            path = os.path.normpath(path)
            if path in stack or path in modules:
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    sub = f.read()
            except OSError:
                continue
            modules[path] = sub
            walk(sub, os.path.dirname(path), stack + [path])

    walk(src, base_dir, [entry])
    return modules


def _is_private(name: str) -> bool:
    return name.startswith("_")


def _decl_names(prog: A.Program) -> Tuple[Set[str], Set[str]]:
    """(private, all) top-level F/R names of one module."""
    private: Set[str] = set()
    all_names: Set[str] = set()
    for d in prog.decls:
        if isinstance(d, (A.FnDef, A.RecDef)):
            all_names.add(d.name)
            if _is_private(d.name):
                private.add(d.name)
    return private, all_names


def _bound_names(prog: A.Program) -> Set[str]:
    """Every name this module binds anywhere: decls, params, locals, loop vars."""
    out: Set[str] = set()

    def bind(name: str) -> None:
        if name:
            out.add(name)

    def walk(n) -> None:
        if n is None:
            return
        if isinstance(n, A.FnDef):
            bind(n.name)
            for p in n.params:
                bind(p[0])
            for s in n.body:
                walk(s)
        elif isinstance(n, A.RecDef):
            bind(n.name)
        elif isinstance(n, A.Assign):
            bind(n.name)
            walk(n.value)
            for ix in n.indices:
                walk(ix)
        elif isinstance(n, A.MultiAssign):
            for name in n.names:
                bind(name)
            walk(n.value)
        elif isinstance(n, A.ForEach):
            bind(n.var)
            walk(n.iterable)
            for s in n.body:
                walk(s)
        elif isinstance(n, A.While):
            walk(n.cond)
            for s in n.body:
                walk(s)
        elif isinstance(n, A.IfStmt):
            walk(n.cond)
            for s in n.then:
                walk(s)
            for s in n.other or []:
                walk(s)
        elif isinstance(n, A.Lambda):
            for p in n.params:
                bind(p[0])
            walk(n.body)
        elif isinstance(n, A.Return):
            walk(n.value)
        elif isinstance(n, A.Block):
            for s in n.stmts:
                walk(s)

    for d in prog.decls:
        walk(d)
    return out


def _used_names(prog: A.Program) -> List[Tuple[str, int, int]]:
    """(name, line, col) for every name *reference*: Name nodes, record
    literals (`_Pt{x:1}`) and type annotations (`a:_Pt`)."""
    out: List[Tuple[str, int, int]] = []

    def use(name: str, n) -> None:
        if name:
            out.append((name, getattr(n, "line", 0), getattr(n, "col", 0)))

    def ann(typ: str, n) -> None:
        for name in _IDENT_RE.findall(typ or ""):
            use(name, n)

    def walk(n) -> None:
        if n is None:
            return
        if isinstance(n, A.Name):
            use(n.id, n)
        elif isinstance(n, A.BinOp):
            walk(n.left)
            walk(n.right)
        elif isinstance(n, A.UnOp):
            walk(n.expr)
        elif isinstance(n, A.Call):
            walk(n.fn)
            for a in n.args:
                walk(a)
        elif isinstance(n, A.Index):
            walk(n.obj)
            walk(n.index)
        elif isinstance(n, A.Field):
            walk(n.obj)  # field names are not module names
        elif isinstance(n, A.ListLit):
            for it in n.items:
                walk(it)
        elif isinstance(n, A.MapLit):
            for k, v in n.pairs:
                walk(k)
                walk(v)
        elif isinstance(n, A.RecLit):
            use(n.name, n)
            for _, v in n.pairs:
                walk(v)
        elif isinstance(n, A.Lambda):
            walk(n.body)
        elif isinstance(n, A.IfExpr):
            walk(n.cond)
            walk(n.then)
            walk(n.other)
        elif isinstance(n, A.Block):
            for s in n.stmts:
                walk(s)
        elif isinstance(n, A.Assign):
            walk(n.value)
            for ix in n.indices:
                walk(ix)
        elif isinstance(n, A.MultiAssign):
            walk(n.value)
        elif isinstance(n, A.While):
            walk(n.cond)
            for s in n.body:
                walk(s)
        elif isinstance(n, A.ForEach):
            walk(n.iterable)
            for s in n.body:
                walk(s)
        elif isinstance(n, A.IfStmt):
            walk(n.cond)
            for s in n.then:
                walk(s)
            for s in n.other or []:
                walk(s)
        elif isinstance(n, A.Return):
            walk(n.value)
        elif isinstance(n, A.FnDef):
            for _, t in n.params:
                ann(t, n)
            ann(n.ret, n)
            for s in n.body:
                walk(s)
        elif isinstance(n, A.RecDef):
            for _, t in n.fields:
                ann(t, n)

    for d in prog.decls:
        walk(d)
    return out


def check_visibility(modules: Dict[str, str], entry: Optional[str] = None,
                     include_imported: bool = True) -> List[Diag]:
    """E202 for uses of private names declared in a *different* module.

    `modules` maps file path -> raw source (see collect_modules); `entry`
    defaults to the first key. Set `include_imported=False` to only report
    uses inside the entry module (e.g. for LSP, whose diags are per-document).
    """
    if not modules:
        return []
    keys = list(modules)
    entry = entry if entry in modules else keys[0]

    parsed: Dict[str, A.Program] = {}
    for path, src in modules.items():
        try:
            parsed[path] = parse(src)
        except FTError:
            continue  # syntax errors surface from the regular check

    private_of: Dict[str, Set[str]] = {}
    bound_of: Dict[str, Set[str]] = {}
    for path, prog in parsed.items():
        private_of[path], _ = _decl_names(prog)
        bound_of[path] = _bound_names(prog)

    diags: List[Diag] = []
    for path in keys:
        if not include_imported and path != entry:
            continue
        prog = parsed.get(path)
        if prog is None:
            continue
        owner: Dict[str, str] = {}
        for other in keys:
            if other == path:
                continue
            for name in private_of.get(other, ()):
                owner.setdefault(name, other)
        if not owner:
            continue
        bound = bound_of[path]
        for name, line, col in _used_names(prog):
            if name not in owner or name in bound:
                continue
            who = os.path.basename(owner[name])
            msg = f"private name {name!r} of {who} is not visible here"
            if path != entry:
                msg = f"{os.path.basename(path)}: {msg}"
            diags.append(Diag("error", line, col, "E202", msg, file=path))
    diags.sort(key=lambda d: (d.line, d.col, d.message))
    deduped: List[Diag] = []
    for d in diags:
        if not deduped or (deduped[-1].line, deduped[-1].col, deduped[-1].message) != (d.line, d.col, d.message):
            deduped.append(d)
    return deduped
