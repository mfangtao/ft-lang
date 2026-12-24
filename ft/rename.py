"""`ft rename`: scope-aware rename with stable-anchor lookup (ROADMAP30 #25).

Two entry points:
  - ``find_by_anchor(docs, anchor)`` — locate ``name#anchor`` across files
    (the anchor is the stable ID the lexer ignores; the name is what renames).
  - ``rename_symbol(docs, name, new)`` — scope-aware rename reusing the LSP
    binding model: module-level F/R/vars rename across all given files
    (shadowed locals, field accesses, record labels and type annotations are
    never touched); a purely local name renames only when it binds in
    exactly one function scope across the file set. Definition anchors
    (``F add#a1``) sit after the name token, so edits preserve them.

All edits are computed from lexer token spans, so only the identifier
characters are replaced — ``#anchor`` text, strings, comments and field
positions stay byte-identical.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple

from .builtins import BUILTINS
from .errors import FTError
from .lexer import lex
from .lsp import (
    KEYWORDS,
    _NEW_IDENT_RE,
    _occ_flags,
    _record_names,
    _resolve,
    _scope_model,
    _surface_form,
    collect_definitions,
    collect_module_vars,
)

__all__ = [
    "RenameError", "find_by_anchor", "rename_symbol", "expand_paths",
    "read_ft", "write_ft",
]

_SKIP_DIRS = ("node_modules", "__pycache__", ".venv")
_ANCHOR_AFTER_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*#([A-Za-z0-9_]+)")


class RenameError(Exception):
    """User-facing rename failure (bad name, missing anchor, ambiguity)."""


def read_ft(path: str) -> str:
    """Read a source file without newline translation (CRLF-safe)."""
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write_ft(path: str, text: str) -> None:
    """Write back without newline translation (preserves CRLF bytes)."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def expand_paths(paths: List[str]) -> List[str]:
    """Files → themselves; directories → .ft files (hidden/junk dirs skipped).

    Raises RenameError for a path that is neither a .ft file nor a directory.
    """
    out: List[str] = []
    seen = set()
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            if p.suffix != ".ft":
                raise RenameError(f"not a .ft file: {raw}")
            key = str(p)
            if key not in seen:
                seen.add(key)
                out.append(key)
        elif p.is_dir():
            for f in sorted(p.rglob("*.ft")):
                rel = f.relative_to(p)
                if any(part.startswith(".") or part in _SKIP_DIRS
                       for part in rel.parts):
                    continue
                key = str(f)
                if key not in seen:
                    seen.add(key)
                    out.append(key)
        else:
            raise RenameError(f"no such file or directory: {raw}")
    return out


def find_by_anchor(docs: Dict[str, str], anchor: str) -> Tuple[str, str]:
    """Locate ``name#anchor`` → (path, name). First hit wins on a unique name.

    Scans lexer ``id`` tokens only (anchors inside strings/comments are not
    tokens, so they never match). Raises RenameError when nothing matches or
    the same anchor is attached to two different names.
    """
    if not anchor or not re.match(r"^[A-Za-z0-9_]+$", anchor):
        raise RenameError(f"invalid anchor {anchor!r}")
    hits: List[Tuple[str, str]] = []
    for path, text in docs.items():
        try:
            toks = lex(text)
        except FTError:
            continue
        lines = text.split("\n")
        for t in toks:
            if t.kind != "id" or not t.val:
                continue
            li = t.line - 1
            if li >= len(lines):
                continue
            m = _ANCHOR_AFTER_NAME.match(lines[li][t.col - 1:])
            if m and m.group(1) == anchor:
                name = m.group(0).split("#", 1)[0]
                hits.append((path, name))
    if not hits:
        raise RenameError(f"anchor #{anchor} not found")
    names = {n for _p, n in hits}
    if len(names) > 1:
        raise RenameError(
            f"anchor #{anchor} is ambiguous: {', '.join(sorted(names))}")
    return hits[0]


def _refs_with_scope(model, name: str, records: set
                     ) -> List[Tuple[int, Dict[str, int]]]:
    """All non-excluded occurrences of name as (scope_id, ref) pairs."""
    toks = model["toks"]
    flags = _occ_flags(model, records)
    scopes = model["scopes"]
    out: List[Tuple[int, Dict[str, int]]] = []
    for i, t in enumerate(toks):
        if t.kind not in ("id", "kw") or not t.val:
            continue
        if _surface_form(model["src"], t) != name or flags[i]:
            continue
        s = _resolve(scopes, i, name)
        sl, sc = t.line - 1, t.col - 1
        out.append((s, {"line": sl, "col": sc, "end": sc + len(name)}))
    return out


def _apply_edits(text: str, refs: List[Dict[str, int]], new: str) -> str:
    """Splice refs (0-based line/col, end exclusive) right-to-left.

    Splits on "\\n" only — matches the lexer's line counter, keeps any
    "\\r" (CRLF) as part of the line content.
    """
    lines = text.split("\n")
    for r in sorted(refs, key=lambda r: (-r["line"], -r["col"])):
        li, col, end = r["line"], r["col"], r["end"]
        if not 0 <= li < len(lines):
            continue
        lines[li] = lines[li][:col] + new + lines[li][end:]
    return "\n".join(lines)


def rename_symbol(docs: Dict[str, str], name: str, new: str
                  ) -> Dict[str, str]:
    """Scope-aware rename over {path: text} → {path: new_text} (changed only).

    Raises RenameError for invalid/keyword/builtin names, unknown old names
    and ambiguous local bindings (local name bound in >1 scope — use the LSP
    rename with a cursor position instead).
    """
    if not name:
        raise RenameError("missing name to rename")
    if name in KEYWORDS or name in BUILTINS:
        raise RenameError(f"cannot rename keyword/builtin {name!r}")
    if not _NEW_IDENT_RE.match(new or ""):
        raise RenameError(f"invalid new name {new!r}")
    if new in KEYWORDS or new in BUILTINS:
        raise RenameError(f"new name {new!r} is a keyword or builtin")
    if new == name:
        raise RenameError(f"new name equals old name {name!r}")

    records: set = set()
    for text in docs.values():
        records |= _record_names(text)

    models: Dict[str, object] = {}
    refs_by_doc: Dict[str, List[Tuple[int, Dict[str, int]]]] = {}
    for path, text in docs.items():
        model = _scope_model(text)
        if model is None:
            continue
        models[path] = model
        refs_by_doc[path] = _refs_with_scope(model, name, records)

    total = sum(len(v) for v in refs_by_doc.values())
    if total == 0:
        raise RenameError(f"no occurrences of {name!r}")

    module_level = any(
        name in collect_definitions(text) or name in collect_module_vars(text)
        for text in docs.values())

    changed: Dict[str, str] = {}
    if module_level:
        for path, pairs in refs_by_doc.items():
            refs = [r for s, r in pairs if s == 0]
            if refs:
                changed[path] = _apply_edits(docs[path], refs, new)
        if not changed:
            raise RenameError(f"no occurrences of {name!r}")
        return changed

    # Local binding: rename only when it binds in exactly one (file, scope).
    groups: Dict[Tuple[str, int], List[Dict[str, int]]] = {}
    module_refs: Dict[str, List[Dict[str, int]]] = {}
    for path, pairs in refs_by_doc.items():
        for s, r in pairs:
            if s == 0:
                module_refs.setdefault(path, []).append(r)
            else:
                groups.setdefault((path, s), []).append(r)
    if len(groups) > 1:
        where = ", ".join(sorted(f"{p}:scope{s}" for p, s in groups))
        raise RenameError(
            f"{name!r} binds in {len(groups)} local scopes ({where}); "
            "rename from one position via the LSP rename instead")
    if groups:
        (path, _s), refs = next(iter(groups.items()))
        return {path: _apply_edits(docs[path], refs, new)}
    # Undefined/free name used at module level only — rename those uses.
    for path, refs in module_refs.items():
        if refs:
            changed[path] = _apply_edits(docs[path], refs, new)
    if not changed:
        raise RenameError(f"no occurrences of {name!r}")
    return changed
