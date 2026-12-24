"""FT Language Server: minimal LSP over stdio JSON-RPC.

Supports initialize/initialized/shutdown/exit, diagnostics on open/change,
completion (keywords + builtins + best-effort scope names), definition
(locals/params/module assignments in-document, then `F`/`R` decls via the
`I "..."` import closure), references, rename (prepare + document-wide
workspace edit), hover (builtin arity), signatureHelp (innermost call at
the cursor), formatting (`fmt_source`), and documentSymbol (hierarchical
outline for the editor).

In-process use: construct `LSPHandler` and call `handle(msg)` — no editor
or stdio required (see ft_tests/test_lsp.py).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, TextIO, Tuple
from urllib.parse import unquote, urlparse

from . import ast as A
from .builtins import BUILTINS, BUILTIN_ARITY
from .checker import Diag, check_source
from .errors import FTError
from .lexer import Tok, lex
from .parser import parse

__all__ = [
    "LSPHandler", "serve_stdio", "path_to_uri", "uri_to_path",
    "collect_definitions", "collect_references", "collect_signatures",
    "collect_record_fields", "collect_document_symbols",
    "collect_module_vars",
    "scope_names", "renameable_at", "local_definition",
]

# CompletionItemKind
_KIND_KEYWORD = 14
_KIND_FUNCTION = 3
_KIND_VARIABLE = 6
_KIND_FIELD = 5
_KIND_STRUCT = 22

# DiagnosticSeverity
_SEV_ERROR = 1
_SEV_WARN = 2
_SEV_INFO = 3

# Keywords offered in completion (core glyph set + common word forms).
KEYWORDS: Tuple[str, ...] = (
    "F", "R", "V", "T", "return", "break", "continue", "f", "in",
    "I", "true", "false", "null", "for",
)


def path_to_uri(path: str) -> str:
    return Path(path).resolve().as_uri()


def uri_to_path(uri: str) -> str:
    if not uri.startswith("file:"):
        return uri
    parsed = urlparse(uri)
    path = unquote(parsed.path)
    # Windows file:///F:/... → F:/...
    if re.match(r"^/[A-Za-z]:", path):
        path = path[1:]
    return path


def _pos(line: int, col: int) -> Dict[str, int]:
    return {"line": line, "character": col}


def _range(sl: int, sc: int, el: int, ec: int) -> Dict[str, Any]:
    return {"start": _pos(sl, sc), "end": _pos(el, ec)}


def _diag_severity(sev: str) -> int:
    return _SEV_ERROR if sev == "error" else _SEV_WARN if sev == "warn" else _SEV_INFO


def _surface_form(src: str, t: Tok) -> str:
    """Recover the source spelling of a token (keyword tokens store canonical vals)."""
    lines = src.splitlines()
    if 1 <= t.line <= len(lines):
        line = lines[t.line - 1]
        start = t.col - 1
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", line[start:])
        if m:
            return m.group(0)
    return t.val


def _ident_at(src: str, line: int, character: int) -> Optional[Tuple[str, int, int]]:
    """Return (name, start_col, end_col) for the identifier at 0-based position."""
    try:
        toks = lex(src)
    except FTError:
        return None
    for t in toks:
        if t.kind not in ("id", "kw") or not t.val:
            continue
        name = _surface_form(src, t)
        sl, sc = t.line - 1, t.col - 1
        end = sc + len(name)
        if sl == line and sc <= character < end:
            return name, sc, end
    return None


_NEW_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Disk-sibling importer scan (rename/references of module-level F/R):
# best-effort walk of the project root for closed files that transitively
# import the declaration file. Caps keep the walk bounded on huge trees.
_DISK_SCAN_MAX_FILES = 5000
_DISK_SCAN_MAX_BYTES = 1_000_000
_DISK_SKIP_DIRS = ("node_modules", "__pycache__", ".venv")


def renameable_at(src: str, line: int, character: int
                  ) -> Optional[Tuple[str, int, int]]:
    """(name, start_col, end_col) when the token under the cursor can be
    renamed; None for no identifier, keywords, and builtins."""
    hit = _ident_at(src, line, character)
    if not hit:
        return None
    name, sc, ec = hit
    if name in KEYWORDS or name in BUILTINS:
        return None
    return hit


def collect_definitions(src: str) -> Dict[str, Dict[str, Any]]:
    """Map F/R declaration names → {line, col, kind} using token positions.

    Best-effort: first declaration of a name wins (matches VM last-binding
    only loosely; good enough for go-to-definition).
    """
    defs: Dict[str, Dict[str, Any]] = {}
    try:
        toks = lex(src)
    except FTError:
        return defs
    i = 0
    while i < len(toks) - 1:
        t = toks[i]
        if t.kind == "kw" and t.val in ("F", "R") and toks[i + 1].kind == "id":
            name = toks[i + 1].val
            if name not in defs:
                nt = toks[i + 1]
                defs[name] = {
                    "line": nt.line - 1,
                    "col": nt.col - 1,
                    "kind": "function" if t.val == "F" else "record",
                }
        i += 1
    return defs


def collect_references(src: str, name: str) -> List[Dict[str, Any]]:
    """All identifier/keyword-token occurrences of `name` (0-based positions).

    Best-effort whole-document scan via the lexer (no scope analysis): good
    enough for find-references / rename scaffolding on a single file.
    """
    try:
        toks = lex(src)
    except FTError:
        return []
    refs: List[Dict[str, Any]] = []
    for t in toks:
        if t.kind not in ("id", "kw") or not t.val:
            continue
        surface = _surface_form(src, t)
        if surface != name:
            continue
        sl, sc = t.line - 1, t.col - 1
        refs.append({"line": sl, "col": sc, "end": sc + len(name)})
    return refs


# ---- scope model: rename / references binding disambiguation -----------------
#
# Lexical scope tree over tokens: module (top level) + one scope per `F`
# declaration (brace or one-liner body) + one per `(params)=>expr` lambda.
# Blocks (`T`/`V`/`~` braces) are NOT scopes — they run in the enclosing
# frame. Binding resolution mirrors the VM: walk from the innermost
# containing scope outward; a name assigned/param'd anywhere in a function
# is that function's local (static approximation of the slot fall-through).

_ASSIGN_OPS = frozenset({"=", "+=", "-=", "*=", "/="})
_BIN_OPS = frozenset({
    "+", "-", "*", "/", "%", "==", "!=", "<=", ">=", "<", ">", "&&", "||",
    "?", ":", "..",
})


def _match_close(toks: List[Tok], i: int) -> int:
    """Index of the `)`/`]`/`}` matching the opener at i, or -1."""
    depth = 0
    j = i
    n = len(toks)
    while j < n:
        t = toks[j]
        if t.kind == "op":
            if t.val in ("(", "[", "{"):
                depth += 1
            elif t.val in (")", "]", "}"):
                depth -= 1
                if depth == 0:
                    return j
        j += 1
    return -1


def _expr_end(toks: List[Tok], s: int) -> int:
    """Exclusive end of the expression starting at token index s (best-effort).

    Stops before a top-level statement boundary: closers/commas at depth 0,
    statement keywords, or any non-continuation token once the expression is
    complete. Used for braceless one-liner `F` bodies and `=>` lambda bodies.
    """
    i = s
    n = len(toks)
    depth = 0
    need = True  # an operand is expected (start / after a binary operator)
    while i < n:
        t = toks[i]
        if t.kind == "eof":
            return i
        v = t.val if t.kind == "op" else None
        if v in (")", "]", "}"):
            if depth == 0:
                return i
            depth -= 1
            need = False
            i += 1
            continue
        if v in ("(", "[", "{"):
            if need or not t.ws:
                depth += 1
                i += 1
                continue
            return i
        if depth > 0:
            i += 1
            continue
        if need:
            if t.kind in ("id", "num", "str") or t.kind == "kw":
                need = False
                i += 1
                continue
            if v in ("-", "!", "+", "~"):
                i += 1
                continue
            return i
        if v in _BIN_OPS:
            need = True
            i += 1
            continue
        return i
    return i


def _collect_params(toks: List[Tok], lp: int, rp: int) -> Dict[str, int]:
    """Param name → token index between `(` at lp and `)` at rp.

    Type annotations (`n`, `list<int>`) are skipped: only the name position
    of each comma-separated parameter counts. First occurrence of a name wins.
    """
    out: Dict[str, int] = {}
    i = lp + 1
    expect = True
    gen = 0
    while i < rp:
        t = toks[i]
        if t.kind == "op":
            if t.val == "<":
                gen += 1
            elif t.val == ">":
                gen = max(0, gen - 1)
            elif t.val == ":":
                expect = False
            elif t.val == "," and gen == 0:
                expect = True
        elif t.kind == "id" and expect and gen == 0:
            out.setdefault(t.val, i)
            expect = False
        i += 1
    return out


def _build_scopes(toks: List[Tok]) -> Tuple[List[Dict[str, Any]], List[Tuple[int, int, str]]]:
    """Scope tree + type regions over tokens.

    Scopes: index 0 is the module; each `F` decl and each `(..)=>` lambda
    adds one. Type regions are token spans where ids are type names:
    `(params)` and `R .. {fields}` use mode "ann" (only after `:`/`<`),
    return-type spans use mode "any".
    """
    n = len(toks)
    metas: List[Dict[str, Any]] = []
    regions: List[Tuple[int, int, str]] = []
    i = 0
    while i < n:
        t = toks[i]
        if (t.kind == "kw" and t.val == "F" and i + 2 < n
                and toks[i + 1].kind == "id" and toks[i + 2].val == "("):
            lp = i + 2
            rp = _match_close(toks, lp)
            if rp < 0:
                i += 1
                continue
            pmap = _collect_params(toks, lp, rp)
            names, idxs = set(pmap), set(pmap.values())
            regions.append((lp + 1, rp, "ann"))
            k = rp + 1
            ret_s = k
            if k < n and toks[k].kind == "id":
                k += 1
                if k < n and toks[k].val == "<":
                    depth = 0
                    while k < n:
                        if toks[k].kind == "op" and toks[k].val == "<":
                            depth += 1
                        elif toks[k].kind == "op" and toks[k].val == ">":
                            depth -= 1
                            if depth <= 0:
                                k += 1
                                break
                        k += 1
            ret_e = k
            if ret_e > ret_s:
                regions.append((ret_s, ret_e, "any"))
            if k < n and toks[k].val in ("=", "->"):
                body_s = k + 1
                body_e = _expr_end(toks, body_s)
                metas.append({"s": i, "body_s": body_s, "body_e": max(body_e, body_s),
                              "params": names, "param_toks": idxs, "pmap": pmap,
                              "lambda": False})
            elif k < n and toks[k].val == "{":
                close = _match_close(toks, k)
                body_e = close + 1 if close >= 0 else n
                metas.append({"s": i, "body_s": k, "body_e": body_e,
                              "params": names, "param_toks": idxs, "pmap": pmap,
                              "lambda": False})
        elif t.kind == "op" and t.val == "(":
            rp = _match_close(toks, i)
            if rp >= 0 and rp + 1 < n and toks[rp + 1].kind == "op" \
                    and toks[rp + 1].val == "=>":
                pmap = _collect_params(toks, i, rp)
                names, idxs = set(pmap), set(pmap.values())
                regions.append((i + 1, rp, "ann"))
                body_s = rp + 2
                body_e = _expr_end(toks, body_s)
                metas.append({"s": i, "body_s": body_s, "body_e": max(body_e, body_s),
                              "params": names, "param_toks": idxs, "pmap": pmap,
                              "lambda": True})
        elif (t.kind == "kw" and t.val == "R" and i + 2 < n
                and toks[i + 1].kind == "id" and toks[i + 2].val == "{"):
            close = _match_close(toks, i + 2)
            if close >= 0:
                regions.append((i, close + 1, "ann"))
        i += 1

    scopes: List[Dict[str, Any]] = [{
        "s": 0, "e": n, "body_s": 0, "body_e": n, "params": set(),
        "param_toks": set(), "locals": set(), "bind": {}, "parent": None,
        "kind": "module",
    }]
    metas.sort(key=lambda m: m["s"])
    stack = [0]
    for m in metas:
        while len(stack) > 1 and scopes[stack[-1]]["e"] <= m["s"]:
            stack.pop()
        sc = {
            "s": m["s"], "e": m["body_e"], "body_s": m["body_s"],
            "body_e": m["body_e"], "params": m["params"],
            "param_toks": m["param_toks"], "locals": set(m["params"]),
            "bind": dict(m["pmap"]),
            "parent": stack[-1],
            "kind": "lambda" if m["lambda"] else "fn",
        }
        scopes.append(sc)
        stack.append(len(scopes) - 1)

    start_map = {m["s"]: m for m in metas if not m["lambda"]}
    for sc in scopes:
        if sc["kind"] == "lambda":
            continue  # params only — lambda bodies are expressions
        _scan_bindings(toks, sc["body_s"], sc["body_e"], sc["locals"],
                       start_map, sc["bind"])
    return scopes, regions


def _scan_bindings(toks: List[Tok], s: int, e: int, out: set,
                   start_map: Dict[int, Dict[str, Any]],
                   bind: Optional[Dict[str, int]] = None,
                   sites: Optional[List[Tuple[str, int]]] = None) -> None:
    """Collect names bound in [s, e): params come from the caller; here
    nested `F` names, `V`/`for` loop vars, `R` names and assignment targets.
    Nested function bodies are jumped over (they own their own bindings).
    When `bind` is given, also record the first binding-site token index
    per name (go-to-definition on locals). When `sites` is given, record
    every binding occurrence (name, token idx) in document order — the
    outline needs rebindings too, go-to-definition must not jump past
    the first site."""
    i = s
    n = len(toks)

    def note(name: str, idx: int) -> None:
        if bind is not None:
            bind.setdefault(name, idx)
        if sites is not None:
            sites.append((name, idx))

    while i < e and i < n:
        t = toks[i]
        if t.kind == "kw" and t.val == "F" and i in start_map:
            m = start_map[i]
            if i + 1 < n and toks[i + 1].kind == "id":
                out.add(toks[i + 1].val)
                note(toks[i + 1].val, i + 1)
            i = max(m["body_e"], i + 1)
            continue
        if t.kind == "kw" and t.val in ("V", "R") and i + 1 < n \
                and toks[i + 1].kind == "id":
            out.add(toks[i + 1].val)
            note(toks[i + 1].val, i + 1)
            i += 1
            continue
        if (t.kind == "id" and t.val == "for" and i + 2 < n
                and toks[i + 1].kind == "id" and toks[i + 2].kind == "id"
                and toks[i + 2].val == "in"):
            out.add(toks[i + 1].val)
            note(toks[i + 1].val, i + 1)
            i += 1
            continue
        if t.kind == "id":
            nxt = toks[i + 1] if i + 1 < n else None
            if nxt is not None and nxt.kind == "op":
                if nxt.val in _ASSIGN_OPS:
                    out.add(t.val)
                    note(t.val, i)
                    i += 1
                    continue
                if nxt.val == ",":
                    names = [t.val]
                    name_idxs = [i]
                    k = i + 1
                    while (k < n and toks[k].kind == "op" and toks[k].val == ","
                           and k + 1 < n and toks[k + 1].kind == "id"):
                        names.append(toks[k + 1].val)
                        name_idxs.append(k + 1)
                        k += 2
                    if k < n and toks[k].kind == "op" and toks[k].val in _ASSIGN_OPS:
                        out.update(names)
                        for nm, nidx in zip(names, name_idxs):
                            note(nm, nidx)
                    i += 1
                    continue
        i += 1


def _scope_model(src: str) -> Optional[Dict[str, Any]]:
    """Lex + scope tree for src, or None when the source does not lex."""
    try:
        toks = lex(src)
        scopes, regions = _build_scopes(toks)
    except Exception:
        return None
    return {"src": src, "toks": toks, "scopes": scopes, "regions": regions}


def _record_names(src: str) -> set:
    return {n for n, d in collect_definitions(src).items()
            if d.get("kind") == "record"}


def _occ_flags(model: Dict[str, Any], records: set) -> List[bool]:
    """Per-token occurrence exclusion: field access (`p.x`), record-field
    labels (`Pt{x:1}` / `R Pt{x:n}`), and type-annotation positions whose
    name is not a declared record type (`x:n`, `() list<int>`)."""
    toks = model["toks"]
    n = len(toks)
    flags = [False] * n
    for s, e, mode in model["regions"]:
        if mode == "any":
            for i in range(max(0, s), min(e, n)):
                t = toks[i]
                if t.kind == "id" and t.val not in records:
                    flags[i] = True
            continue
        # "ann": after `:` / inside `<..>` until the next top-level `,`
        gen = 0
        in_type = False
        for i in range(max(0, s), min(e, n)):
            t = toks[i]
            if t.kind == "op":
                if t.val == "<":
                    gen += 1
                    in_type = True
                elif t.val == ">":
                    gen = max(0, gen - 1)
                elif t.val == ":" and gen == 0:
                    in_type = True
                elif t.val == "," and gen == 0:
                    in_type = False
            elif t.kind == "id" and in_type and t.val not in records:
                flags[i] = True
    for i in range(1, n):
        if toks[i].kind in ("id", "kw") and toks[i - 1].kind == "op" \
                and toks[i - 1].val == ".":
            flags[i] = True
    # record-field labels: id at pair-key position inside a `Name{..}` group
    stack: List[Tuple[bool, int]] = []  # (is_rec, content_depth)
    depth = 0
    for i, t in enumerate(toks):
        if t.kind == "op":
            if t.val in ("(", "[", "{"):
                depth += 1
                if t.val == "{":
                    stack.append((i > 0 and toks[i - 1].kind == "id", depth))
            elif t.val in (")", "]", "}"):
                if t.val == "}" and stack:
                    stack.pop()
                depth = max(0, depth - 1)
        elif t.kind == "id" and stack and stack[-1][0] \
                and depth == stack[-1][1]:
            prev = toks[i - 1] if i > 0 else None
            nxt = toks[i + 1] if i + 1 < n else None
            if (prev is not None and prev.kind == "op"
                    and prev.val in ("{", ",")
                    and nxt is not None and nxt.kind == "op"
                    and nxt.val == ":"):
                flags[i] = True
    return flags


def _resolve(scopes: List[Dict[str, Any]], idx: int, name: str) -> int:
    """Scope id the identifier at token idx binds to (0 = module)."""
    best = 0
    for si in range(1, len(scopes)):
        sc = scopes[si]
        if sc["s"] <= idx < sc["e"] and (best == 0 or sc["s"] > scopes[best]["s"]):
            best = si
    cur = best
    if (cur != 0 and idx < scopes[cur]["body_s"]
            and idx not in scopes[cur]["param_toks"]):
        # F/lambda header outside param names (the `F` name itself, return
        # types): the declaration binds in the parent scope.
        p = scopes[cur]["parent"]
        cur = p if p is not None else 0
    while cur != 0:
        if name in scopes[cur]["locals"]:
            return cur
        p = scopes[cur]["parent"]
        cur = p if p is not None else 0
    return 0


def _token_idx(model: Dict[str, Any], line: int, sc: int, name: str
               ) -> Optional[int]:
    for i, t in enumerate(model["toks"]):
        if t.kind in ("id", "kw") and t.line - 1 == line and t.col - 1 == sc \
                and _surface_form(model["src"], t) == name:
            return i
    return None


def binding_at(src: str, line: int, character: int,
               record_names: Optional[set] = None) -> Optional[Dict[str, Any]]:
    """Binding of the identifier at 0-based (line, character).

    Returns {"name", "kind", "scope"} with kind:
      - "module":   top-level / imported-symbol binding (rename may span files)
      - "local":    bound inside one function/lambda (rename stays in-doc)
      - "excluded": field access, record-field label, type annotation, or a
                    keyword — not a variable binding; rename must refuse and
                    references fall back to the lexical scan.
    None when the position has no identifier.
    """
    hit = _ident_at(src, line, character)
    if not hit:
        return None
    name, sc, _ec = hit
    model = _scope_model(src)
    if model is None:
        return {"name": name, "kind": "module", "scope": 0}
    records = set(record_names) if record_names is not None else _record_names(src)
    idx = _token_idx(model, line, sc, name)
    if idx is None:
        return {"name": name, "kind": "module", "scope": 0}
    if model["toks"][idx].kind == "kw":
        return {"name": name, "kind": "excluded", "scope": -1}
    if _occ_flags(model, records)[idx]:
        return {"name": name, "kind": "excluded", "scope": -1}
    scope = _resolve(model["scopes"], idx, name)
    return {"name": name,
            "kind": "module" if scope == 0 else "local", "scope": scope}


def local_definition(src: str, line: int, character: int,
                     record_names: Optional[set] = None
                     ) -> Optional[Dict[str, Any]]:
    """Binding site of a local/param/module-assignment identifier.

    Returns {"line", "col", "len"} (0-based) of the first binding-site
    token — parameter name, `V`/`for` loop variable, assignment target or
    module-level assignment. None when the position has no identifier, is
    excluded (keyword / field access / record label / type annotation),
    the name is an `F`/`R` declaration (handled by `collect_definitions`),
    or the scope model cannot resolve a bind site.
    """
    hit = _ident_at(src, line, character)
    if not hit:
        return None
    name, sc, _ec = hit
    model = _scope_model(src)
    if model is None:
        return None
    records = set(record_names) if record_names is not None else _record_names(src)
    idx = _token_idx(model, line, sc, name)
    if idx is None:
        return None
    if model["toks"][idx].kind == "kw":
        return None
    if _occ_flags(model, records)[idx]:
        return None
    scope = _resolve(model["scopes"], idx, name)
    scopes = model["scopes"]
    if scope == 0:
        if name in collect_definitions(src):
            return None  # F/R declarations keep the existing path
        bind = scopes[0].get("bind") or {}
    else:
        bind = scopes[scope].get("bind") or {}
    bi = bind.get(name)
    if bi is None:
        return None
    t = model["toks"][bi]
    return {"line": t.line - 1, "col": t.col - 1, "len": len(name)}


def _refs_filtered(model: Dict[str, Any], name: str, records: set,
                   keep_scope) -> List[Dict[str, Any]]:
    toks = model["toks"]
    flags = _occ_flags(model, records)
    scopes = model["scopes"]
    out: List[Dict[str, Any]] = []
    for i, t in enumerate(toks):
        if t.kind not in ("id", "kw") or not t.val:
            continue
        if _surface_form(model["src"], t) != name or flags[i]:
            continue
        if not keep_scope(_resolve(scopes, i, name)):
            continue
        sl, sc = t.line - 1, t.col - 1
        out.append({"line": sl, "col": sc, "end": sc + len(name)})
    return out


def scoped_references(src: str, name: str, line: int, character: int,
                      record_names: Optional[set] = None
                      ) -> Optional[List[Dict[str, Any]]]:
    """Occurrences of `name` resolving to the same binding as the position.

    Falls back to the lexical scan when the identifier at the position is
    not a variable binding (keyword / field access / record label / type
    annotation) or scope analysis fails. None when there is no identifier.
    """
    hit = _ident_at(src, line, character)
    if not hit:
        return None
    b = binding_at(src, line, character, record_names)
    model = _scope_model(src)
    if b is None or model is None or b["kind"] == "excluded":
        return collect_references(src, name)
    records = set(record_names) if record_names is not None else _record_names(src)
    if b["kind"] == "local":
        want = b["scope"]
        keep = lambda s, _w=want: s == _w  # noqa: E731
    else:
        keep = lambda s: s == 0  # noqa: E731
    return _refs_filtered(model, name, records, keep)


def _sig_label(name: str, parts: List[str]) -> Tuple[str, List[List[int]]]:
    """Signature label `name(p1, p2)` + per-parameter [start, end] offsets."""
    label = name + "("
    ranges: List[List[int]] = []
    for i, p in enumerate(parts):
        if i:
            label += ", "
        st = len(label)
        label += p
        ranges.append([st, len(label)])
    label += ")"
    return label, ranges


def _read_type(toks: List[Tok], j: int) -> Tuple[str, int]:
    """Read a type (`id` or `id<...>`) at token index j → (text, next_index)."""
    if j >= len(toks) or toks[j].kind != "id":
        return "", j
    out = toks[j].val
    j += 1
    if j < len(toks) and toks[j].kind == "op" and toks[j].val == "<":
        depth = 0
        while j < len(toks):
            t = toks[j]
            out += t.val
            if t.kind == "op" and t.val == "<":
                depth += 1
            elif t.kind == "op" and t.val == ">":
                depth -= 1
            j += 1
            if depth == 0:
                break
    return out, j


def collect_record_fields(src: str) -> Dict[str, List[Tuple[str, str]]]:
    """Map R declaration name → [(field, type)...] (type "" if unannotated).

    Lexer-based (same tolerance as `collect_signatures`: only an
    unterminated string aborts). First declaration of a name wins —
    mirrors `collect_definitions`.
    """
    try:
        toks = lex(src)
    except FTError:
        return {}
    out: Dict[str, List[Tuple[str, str]]] = {}
    i = 0
    while i < len(toks) - 1:
        t = toks[i]
        if not (t.kind == "kw" and t.val == "R" and toks[i + 1].kind == "id"):
            i += 1
            continue
        name = toks[i + 1].val
        j = i + 2
        fields: List[Tuple[str, str]] = []
        if j < len(toks) and toks[j].kind == "op" and toks[j].val == "{":
            j += 1
            while (j < len(toks) and toks[j].kind != "eof"
                   and not (toks[j].kind == "op" and toks[j].val == "}")):
                if toks[j].kind != "id":
                    j += 1
                    continue
                fname = toks[j].val
                j += 1
                ftype = ""
                if (j < len(toks) and toks[j].kind == "op"
                        and toks[j].val == ":"):
                    j += 1
                    ftype, j = _read_type(toks, j)
                fields.append((fname, ftype))
                if (j < len(toks) and toks[j].kind == "op"
                        and toks[j].val == ","):
                    j += 1
        if name not in out:
            out[name] = fields
        i = max(j, i + 2)
    return out


def _fn_sig_at(toks: List[Tok], i: int
               ) -> Optional[Tuple[str, List[Tuple[str, str]], str, int]]:
    """Parse the `F` declaration starting at toks[i].

    Returns (name, params, ret, next_i) or None when toks[i] is not a
    declaration header. Return type is the bare type between `)` and
    `=`/`{`/`->`, exactly what `parse_fn` accepts.
    """
    n = len(toks)
    if (i + 1 >= n or toks[i].kind != "kw" or toks[i].val != "F"
            or toks[i + 1].kind != "id"):
        return None
    name = toks[i + 1].val
    j = i + 2
    params: List[Tuple[str, str]] = []
    ret = ""
    if j < n and toks[j].kind == "op" and toks[j].val == "(":
        j += 1
        while j < n and not (toks[j].kind == "op" and toks[j].val == ")"):
            if toks[j].kind != "id":
                j += 1
                continue
            pname = toks[j].val
            j += 1
            ptype = ""
            if j < n and toks[j].kind == "op" and toks[j].val == ":":
                j += 1
                ptype, j = _read_type(toks, j)
            params.append((pname, ptype))
            if j < n and toks[j].kind == "op" and toks[j].val == ",":
                j += 1
        if j < n:  # at ')'
            j += 1
            ret, j = _read_type(toks, j)
    return name, params, ret, max(j, i + 2)


def collect_signatures(src: str) -> Dict[str, Dict[str, Any]]:
    """Map F declaration names → {params: [(name, type)...], ret: str}.

    Lexer-based (works on partially-typed documents; only an unterminated
    string aborts). First declaration of a name wins — mirrors
    `collect_definitions`.
    """
    try:
        toks = lex(src)
    except FTError:
        return {}
    sigs: Dict[str, Dict[str, Any]] = {}
    i = 0
    while i < len(toks) - 1:
        parsed = _fn_sig_at(toks, i)
        if parsed is None:
            i += 1
            continue
        name, params, ret, j = parsed
        if name not in sigs:
            sigs[name] = {"params": params, "ret": ret, "line": toks[i].line}
        i = max(j, i + 2)
    return sigs


# SymbolKind (LSP)
_SYM_FIELD = 8
_SYM_FUNCTION = 12
_SYM_VARIABLE = 13
_SYM_STRUCT = 23


def _line_offsets(src: str) -> List[int]:
    """Byte offset of the start of each 1-based line (index 0 → line 1)."""
    offs = [0]
    for i, ch in enumerate(src):
        if ch == "\n":
            offs.append(i + 1)
    return offs


def _tok_end_pos(src: str, offs: List[int], toks: List[Tok],
                 i: int) -> Dict[str, int]:
    """0-based end position just past token i (source-accurate for str/id)."""
    t = toks[i]
    off = offs[t.line - 1] + t.col - 1
    n = len(src)
    if t.kind == "str":
        j = off + 1  # past the opening quote
        while j < n:
            if src[j] == "\\" and j + 1 < n:
                j += 2
                continue
            if src[j] == '"':
                j += 1
                break
            j += 1
        end = min(j, n)
    elif t.kind == "id":
        j = off
        while j < n and (src[j].isalnum() or src[j] == "_"):
            j += 1
        # stable anchor `name#a1` is consumed by the lexer but not in val
        if (j < n and src[j] == "#" and j + 1 < n
                and (src[j + 1].isalnum() or src[j + 1] == "_")):
            j += 1
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
        end = j
    elif t.kind == "eof":
        end = off
    else:
        end = min(off + len(t.val), n)
    lo, hi = 0, len(offs) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if offs[mid] <= end:
            lo = mid
        else:
            hi = mid - 1
    return {"line": lo, "character": end - offs[lo]}


def collect_module_vars(src: str) -> List[str]:
    """Module-scope variable binding names in document order (deduped).

    Assignments, `V`/`for` loop vars and multi-assign targets that live at
    module scope — nested `F` bodies are skipped (they own their locals),
    and `F`/`R` declaration names are excluded (they belong to
    `collect_definitions`). Best-effort; unlexable source yields [].
    """
    try:
        toks = lex(src)
        scopes, _ = _build_scopes(toks)
    except Exception:
        return []
    n = len(toks)
    fn_idx = [k for k, sc in enumerate(scopes) if sc["kind"] == "fn"]
    start_map = {scopes[k]["s"]: scopes[k] for k in fn_idx}
    sites: List[Tuple[str, int]] = []
    _scan_bindings(toks, 0, n, set(), start_map, None, sites)
    out: List[str] = []
    seen: set = set()
    for name, bi in sites:
        if bi < 0 or bi >= n or name in seen:
            continue
        if bi > 0:  # bi==0: no preceding token (eof is not a kw)
            prev = toks[bi - 1]
            if prev.kind == "kw" and prev.val in ("F", "R"):
                continue
        seen.add(name)
        out.append(name)
    return out


def collect_document_symbols(src: str) -> List[Dict[str, Any]]:
    """Hierarchical `DocumentSymbol[]` for the editor outline (best-effort).

    Top level: module-scope `F`/`R` declarations and module-level variable
    bindings in document order — every binding site, so rebindings (`x = 5`
    after `V x = 1`) each get their own entry. Nested `F` become children
    of the enclosing function; record fields become children of the record.
    Function locals and lambda parameters are omitted (outline noise).
    Duplicate names at the same level get a `line N` detail suffix so the
    outline can tell them apart. Unlexable source yields `[]`.
    """
    try:
        toks = lex(src)
        scopes, _ = _build_scopes(toks)
    except Exception:
        return []
    offs = _line_offsets(src)
    n = len(toks)
    fn_idx = [k for k, sc in enumerate(scopes) if sc["kind"] == "fn"]
    fn_scope_at = {scopes[k]["s"]: k for k in fn_idx}

    def start_pos(i: int) -> Dict[str, int]:
        t = toks[i]
        return {"line": t.line - 1, "character": t.col - 1}

    def span(i: int) -> Dict[str, Any]:
        return {"start": start_pos(i), "end": _tok_end_pos(src, offs, toks, i)}

    def owner(tok_i: int) -> int:
        """Innermost fn scope strictly containing tok_i; 0 = module."""
        best, best_s = 0, -1
        for k in fn_idx:
            sc = scopes[k]
            if sc["s"] < tok_i < sc["body_e"] and sc["s"] > best_s:
                best, best_s = k, sc["s"]
        return best

    buckets: Dict[int, List[Tuple[int, Dict[str, Any]]]] = {
        k: [] for k in range(len(scopes))}

    # F declarations — extents from the scope tree, signature parsed from
    # this declaration's own header (duplicate names must not inherit the
    # first declaration's signature).
    for k in fn_idx:
        sc = scopes[k]
        s = sc["s"]
        if s + 1 >= n or toks[s + 1].kind != "id":
            continue
        name = toks[s + 1].val
        end_i = max(min(sc["body_e"] - 1, n - 1), s + 1)
        sym: Dict[str, Any] = {
            "name": name,
            "kind": _SYM_FUNCTION,
            "range": {"start": start_pos(s),
                      "end": _tok_end_pos(src, offs, toks, end_i)},
            "selectionRange": span(s + 1),
        }
        parsed = _fn_sig_at(toks, s)
        if parsed:
            _, params, ret, _ = parsed
            parts = [p + (": " + t if t else "") for p, t in params]
            label = name + "(" + ", ".join(parts) + ")"
            if ret:
                label += " " + ret
            sym["detail"] = label
        buckets[owner(s)].append((s, sym))

    # R declarations (+ field children).
    i = 0
    while i < n - 2:
        t = toks[i]
        if (t.kind == "kw" and t.val == "R" and toks[i + 1].kind == "id"
                and toks[i + 2].kind == "op" and toks[i + 2].val == "{"):
            close = _match_close(toks, i + 2)
            if close < 0:
                i += 1
                continue
            children: List[Dict[str, Any]] = []
            j = i + 3
            expect_field = True
            while j < close:
                tj = toks[j]
                if tj.kind == "id" and expect_field:
                    children.append({
                        "name": tj.val, "kind": _SYM_FIELD,
                        "range": span(j), "selectionRange": span(j),
                    })
                    expect_field = False
                elif tj.kind == "op" and tj.val == ",":
                    expect_field = True
                j += 1
            sym = {
                "name": toks[i + 1].val,
                "kind": _SYM_STRUCT,
                "range": {"start": start_pos(i),
                          "end": _tok_end_pos(src, offs, toks, close)},
                "selectionRange": span(i + 1),
            }
            if children:
                sym["children"] = children
            buckets[owner(i)].append((i, sym))
            i = max(close, i + 3)
            continue
        i += 1

    # Module-level variable bindings — every binding site (rebindings
    # included); re-scan with `sites` because go-to-definition's `bind`
    # map is first-wins by design. F/R declaration names are skipped
    # (already listed as their own symbols).
    start_map = {scopes[k]["s"]: scopes[k] for k in fn_idx}
    sites: List[Tuple[str, int]] = []
    _scan_bindings(toks, 0, n, set(), start_map, None, sites)
    seen_idx: set = set()
    for name, bi in sites:
        if bi in seen_idx or bi < 0 or bi >= n:
            continue
        seen_idx.add(bi)
        if bi > 0:  # bi==0: leading binding has no preceding kw token
            prev = toks[bi - 1]
            if prev.kind == "kw" and prev.val in ("F", "R"):
                continue
        sym = {"name": name, "kind": _SYM_VARIABLE,
               "range": span(bi), "selectionRange": span(bi)}
        buckets[0].append((bi, sym))

    def assemble(k: int) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for tok_i, sym in sorted(buckets[k], key=lambda p: p[0]):
            m = fn_scope_at.get(tok_i) if sym["kind"] == _SYM_FUNCTION else None
            if m is not None:
                kids = assemble(m)
                if kids:
                    sym["children"] = kids
            out.append(sym)
        # Duplicate names at one level: when their details do not already
        # tell them apart, suffix `line N` so the outline can.
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for sym in out:
            groups.setdefault(sym["name"], []).append(sym)
        for members in groups.values():
            if len(members) < 2:
                continue
            details = [m.get("detail") for m in members]
            if len(set(details)) == len(details) and all(details):
                continue
            for m in members:
                line = m["selectionRange"]["start"]["line"] + 1
                suffix = "line %d" % line
                m["detail"] = (m["detail"] + " · " + suffix
                               if m.get("detail") else suffix)
        return out

    return assemble(0)


def _flatten_symbols(syms: List[Dict[str, Any]],
                     container: str = ""
                     ) -> List[Tuple[str, int, Dict[str, Any], str]]:
    """Flatten hierarchical DocumentSymbol[] → (name, kind, selectionRange,
    containerName) tuples; children carry the parent name as container."""
    out: List[Tuple[str, int, Dict[str, Any], str]] = []
    for s in syms:
        out.append((s.get("name", ""), int(s.get("kind", 0)),
                    s.get("selectionRange") or s.get("range", {}),
                    container))
        out.extend(_flatten_symbols(s.get("children") or [],
                                    s.get("name", "")))
    return out


def _code_chars(src: str, start: int, end: int):
    """Yield (offset, char) for code positions in [start, end).

    Skips string literals (with escapes) and `//`/`#` comments; a `#`
    glued to an identifier (`name#a1` anchor) stays code, matching the
    lexer's anchor rule.
    """
    i = start
    n = len(src)
    in_str = False
    while i < end:
        c = src[i]
        if in_str:
            if c == "\\" and i + 1 < n:
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            i += 1
            continue
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < end and src[i] != "\n":
                i += 1
            continue
        if c == "#":
            prev = src[i - 1] if i > 0 else ""
            nxt = src[i + 1] if i + 1 < n else ""
            if (prev.isalnum() or prev == "_") and nxt.isalnum():
                i += 1  # anchor char inside ident
                continue
            while i < end and src[i] != "\n":
                i += 1
            continue
        yield i, c
        i += 1


def _ident_before(src: str, p: int) -> str:
    """Identifier glued immediately before offset p (call callee), or "".

    Accepts the stable-anchor form `name#a1` (stripped to `name`, matching
    the lexer's token value). Requires no whitespace before `(` — FT's
    call-glue rule (`parse_postfix` breaks on ws before `(`).
    """
    j = p - 1
    if j < 0 or not (src[j].isalnum() or src[j] == "_"):
        return ""
    while j >= 0 and (src[j].isalnum() or src[j] == "_"):
        j -= 1
    if j >= 0 and src[j] == "#":  # name#a1 anchor
        k = j - 1
        if k >= 0 and (src[k].isalnum() or src[k] == "_"):
            j = k
            while j >= 0 and (src[j].isalnum() or src[j] == "_"):
                j -= 1
    name = src[j + 1:p]
    if not name or not (name[0].isalpha() or name[0] == "_"):
        return ""
    return name.split("#", 1)[0]


def _count_args(src: str, p: int, end: int) -> int:
    """Top-level commas between `(` at p and offset end (strings/comments
    skipped; commas nested in ()/[]/{} do not count)."""
    depth = 0
    commas = 0
    for _i, c in _code_chars(src, p + 1, end):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            if depth > 0:
                depth -= 1
        elif c == "," and depth == 0:
            commas += 1
    return commas


def _call_context(src: str, line: int, character: int
                  ) -> Optional[Tuple[str, int, int, int]]:
    """(callee, active_param, callee_line, callee_char) for the innermost
    call enclosing the cursor.

    Walks the unclosed-`(` stack innermost-first so nested calls win;
    returns None when the cursor is not inside any glued call.
    `callee_line`/`callee_char` point at the callee's last character so
    callers can run scope checks at the callee, not at the cursor.
    """
    lines = src.split("\n")
    if line >= len(lines) or line < 0:
        return None
    character = max(character, 0)
    offset = (sum(len(x) + 1 for x in lines[:line])
              + min(character, len(lines[line])))
    stack: List[int] = []
    for i, c in _code_chars(src, 0, offset):
        if c == "(":
            stack.append(i)
        elif c == ")":
            if stack:
                stack.pop()
    for p in reversed(stack):
        callee = _ident_before(src, p)
        if callee:
            j = p - 1  # last char of the callee (identifiers are single-line)
            ln = src.count("\n", 0, j)
            ls = src.rfind("\n", 0, j)
            col = j - (ls + 1) if ls >= 0 else j
            return callee, _count_args(src, p, offset), ln, col
    return None


def scope_names(src: str) -> List[str]:
    """Best-effort names bound in the document: decls, params, assigns, loop vars."""
    names: set = set()
    try:
        prog = parse(src)
    except FTError:
        return sorted(names)

    def walk(n: Any) -> None:
        if n is None:
            return
        if isinstance(n, A.FnDef):
            names.add(n.name)
            for p in n.params:
                names.add(p[0] if isinstance(p, tuple) else p)
            for s in n.body:
                walk(s)
        elif isinstance(n, A.RecDef):
            names.add(n.name)
            for f in n.fields:
                names.add(f[0] if isinstance(f, tuple) else f)
        elif isinstance(n, A.Assign):
            names.add(n.name)
            walk(n.value)
            for ix in getattr(n, "indices", []) or []:
                walk(ix)
        elif isinstance(n, A.MultiAssign):
            names.update(n.names)
            walk(n.value)
        elif isinstance(n, A.ForEach):
            names.add(n.var)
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
            for s in (n.other or []):
                walk(s)
        elif isinstance(n, A.Lambda):
            for p in n.params:
                names.add(p[0] if isinstance(p, tuple) else p)
            walk(n.body)
        elif isinstance(n, A.Block):
            for s in n.stmts:
                walk(s)
        elif isinstance(n, A.Call):
            walk(n.fn)
            for a in n.args:
                walk(a)
        elif isinstance(n, A.BinOp):
            walk(n.left)
            walk(n.right)
        elif isinstance(n, A.UnOp):
            walk(n.expr)
        elif isinstance(n, A.Index):
            walk(n.obj)
            walk(n.index)
        elif isinstance(n, A.Field):
            walk(n.obj)
        elif isinstance(n, A.ListLit):
            for it in n.items:
                walk(it)
        elif isinstance(n, A.MapLit):
            for k, v in n.pairs:
                walk(k)
                walk(v)
        elif isinstance(n, A.RecLit):
            for _, v in n.pairs:
                walk(v)
        elif isinstance(n, A.Return):
            walk(n.value)
        elif isinstance(n, A.IfExpr):
            walk(n.cond)
            walk(n.then)
            walk(n.other)

    for d in prog.decls:
        walk(d)
    return sorted(names)


def _to_lsp_diagnostic(d: Diag, src: str) -> Dict[str, Any]:
    """Map checker Diag (1-based) to an LSP Diagnostic (0-based)."""
    line = max(d.line - 1, 0) if d.line else 0
    col = max(d.col - 1, 0) if d.col else 0
    # grow end over the identifier at the start position when possible
    end_col = col + 1
    if 0 <= line < len(src.splitlines()):
        lines = src.splitlines()
        text = lines[line] if line < len(lines) else ""
        m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", text[col:])
        if m:
            end_col = col + len(m.group(0))
        elif col < len(text):
            end_col = col + 1
        else:
            end_col = max(col + 1, 1)
    return {
        "range": _range(line, col, line, end_col),
        "severity": _diag_severity(d.severity),
        "code": d.code,
        "source": "ft",
        "message": d.message,
    }


def _completion_prefix(src: str, line: int, character: int) -> str:
    """Trailing identifier run before the cursor (best-effort, ASCII+`_`).

    Positions outside the document yield ``""`` (no filtering). A cursor
    inside a string literal still walks the literal's characters — the
    client's own word pattern is the final arbiter there.
    """
    lines = src.splitlines()
    if line < 0 or line >= len(lines):
        return ""
    text = lines[line][:max(0, character)]
    i = len(text)
    while i > 0 and (text[i - 1].isalnum() or text[i - 1] == "_"):
        i -= 1
    return text[i:]


def _match_rank(label: str, prefix: str) -> int:
    """Relevance rank of ``label`` for ``prefix``; -1 = no match.

    0 exact-case prefix · 1 case-insensitive prefix · 2 substring ·
    3 case-insensitive subsequence (fuzzy, mirrors client scorers).
    """
    if label.startswith(prefix):
        return 0
    ll, lp = label.lower(), prefix.lower()
    if ll.startswith(lp):
        return 1
    if lp in ll:
        return 2
    it = iter(ll)
    if all(ch in it for ch in lp):
        return 3
    return -1


class LSPHandler:
    """In-process LSP message handler. `handle(msg)` returns messages to send."""

    def __init__(self) -> None:
        self.docs: Dict[str, str] = {}
        self.initialized = False
        self.shutdown = False
        self.exit_code: Optional[int] = None
        self.ws_root: Optional[str] = None  # workspace/symbol scan root

    # ---- protocol ----
    def handle(self, msg: Dict[str, Any]) -> List[Dict[str, Any]]:
        method = msg.get("method", "")
        msg_id = msg.get("id")
        params = msg.get("params") or {}
        try:
            if method == "initialize":
                return [self._response(msg_id, self._on_initialize(params))]
            if method == "initialized":
                self.initialized = True
                return []
            if method == "shutdown":
                self.shutdown = True
                return [self._response(msg_id, None)]
            if method == "exit":
                self.exit_code = 0 if self.shutdown else 1
                return []
            if method == "textDocument/didOpen":
                return self._on_did_open(params)
            if method == "textDocument/didChange":
                return self._on_did_change(params)
            if method == "textDocument/didClose":
                return self._on_did_close(params)
            if method == "textDocument/didSave":
                return self._on_did_save(params)
            if method == "textDocument/completion":
                return [self._response(msg_id, self._on_completion(params))]
            if method == "textDocument/definition":
                return [self._response(msg_id, self._on_definition(params))]
            if method == "textDocument/references":
                return [self._response(msg_id, self._on_references(params))]
            if method == "textDocument/prepareRename":
                return [self._response(msg_id, self._on_prepare_rename(params))]
            if method == "textDocument/rename":
                return [self._response(msg_id, self._on_rename(params))]
            if method == "textDocument/hover":
                return [self._response(msg_id, self._on_hover(params))]
            if method == "textDocument/signatureHelp":
                return [self._response(msg_id, self._on_signature_help(params))]
            if method == "textDocument/formatting":
                return [self._response(msg_id, self._on_formatting(params))]
            if method == "textDocument/documentSymbol":
                return [self._response(msg_id, self._on_document_symbol(params))]
            if method == "textDocument/codeAction":
                return [self._response(msg_id, self._on_code_action(params))]
            if method == "workspace/symbol":
                return [self._response(msg_id, self._on_workspace_symbol(params))]
            if msg_id is not None:
                return [self._error(msg_id, -32601, f"method not found: {method}")]
            return []
        except Exception as e:  # keep the server alive
            if msg_id is not None:
                return [self._error(msg_id, -32603, str(e))]
            return []

    @staticmethod
    def _response(msg_id: Any, result: Any) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    @staticmethod
    def _error(msg_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": code, "message": message}}

    @staticmethod
    def _notify(method: str, params: Any) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "method": method, "params": params}

    # ---- lifecycle ----
    def _on_initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        from .version import __version__
        # Workspace root for workspace/symbol: rootUri > rootPath >
        # first workspaceFolder; later didOpen fallback happens on demand.
        if not self.ws_root:
            root = params.get("rootUri") or ""
            if root.startswith("file:"):
                self.ws_root = uri_to_path(root)
            elif params.get("rootPath"):
                self.ws_root = str(params["rootPath"])
            else:
                folders = params.get("workspaceFolders") or []
                fu = folders[0].get("uri", "") if folders else ""
                if fu.startswith("file:"):
                    self.ws_root = uri_to_path(fu)
        return {
            "capabilities": {
                "textDocumentSync": 1,  # Full
                "completionProvider": {
                    "triggerCharacters": [],
                    "resolveProvider": False,
                },
                "definitionProvider": True,
                "referencesProvider": True,
                "renameProvider": {"prepareProvider": True},
                "hoverProvider": True,
                "signatureHelpProvider": {"triggerCharacters": ["(", ","]},
                "documentFormattingProvider": True,
                "documentSymbolProvider": True,
                "workspaceSymbolProvider": True,
                "codeActionProvider": {
                    "codeActionKinds": ["quickfix", "source.fixAll"],
                },
            },
            "serverInfo": {"name": "ft-lsp", "version": __version__},
        }

    # ---- text sync ----
    def _on_did_open(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        self.docs[uri] = td.get("text", "")
        return self._publish(uri)

    def _on_did_change(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        changes = params.get("contentChanges") or []
        if changes:
            # full sync: last change carries the whole text
            self.docs[uri] = changes[-1].get("text", "")
        return self._publish(uri)

    def _on_did_close(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        self.docs.pop(uri, None)
        return [self._notify("textDocument/publishDiagnostics",
                             {"uri": uri, "diagnostics": []})]

    def _on_did_save(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        if uri in self.docs:
            return self._publish(uri)
        return []

    def _publish(self, uri: str) -> List[Dict[str, Any]]:
        """Publish diagnostics for `uri` and, when imports are involved, for
        imported files that have diagnostics (multi-file attribution).

        Single-file documents keep one publishDiagnostics message exactly as
        before. Multi-file entries expand `I "..."` via LineMap so imported
        symbols resolve (no false E001) and each diag lands on its own file.
        """
        src = self.docs.get(uri, "")
        path = uri_to_path(uri) if uri.startswith("file:") else uri
        base = os.path.dirname(os.path.abspath(path)) if path else "."
        entry = os.path.abspath(path) if path else None

        by_file: Dict[str, List[Tuple[Diag, str]]] = {}
        try:
            from .api import _expand_text, LineMap
            lmap = LineMap()
            expanded = _expand_text(src, base, set(), root=entry,
                                    line_map=lmap, src_path=entry or uri)
            diags = check_source(expanded)
            for d in diags:
                if d.line:
                    origin = lmap.origin(d.line)
                    if origin:
                        d.file, d.line = origin[0], origin[1]
                if d.file is None:
                    d.file = entry or uri
            # E202 across the import closure (per-file raw sources)
            from .visibility import check_visibility, collect_modules
            if entry:
                modules = collect_modules(src, base, root=entry)
                diags += check_visibility(modules)
                src_of = {entry: src}
                for p, text in modules.items():
                    src_of.setdefault(p, text)
            else:
                src_of = {uri: src}
            for d in diags:
                f = os.path.normpath(d.file or entry or uri)
                text = src_of.get(f)
                if text is None:
                    # open buffer wins for the current document
                    buf = self.docs.get(path_to_uri(f) if os.path.isabs(f) else uri)
                    if buf is not None and (
                            not entry or os.path.normpath(f) == entry):
                        text = buf
                    elif os.path.isfile(f):
                        try:
                            text = Path(f).read_text(encoding="utf-8")
                        except OSError:
                            text = ""
                    else:
                        text = src
                by_file.setdefault(f, []).append((d, text))
        except Exception as e:
            by_file = {(entry or uri): [(Diag("error", 1, 1, "E004",
                                              f"internal: {e}", file=entry),
                                         src)]}

        msgs: List[Dict[str, Any]] = []
        # Always publish for the current document first (clears stale diags).
        cur_key = os.path.normpath(entry) if entry else uri
        cur_items = [_to_lsp_diagnostic(d, text)
                     for d, text in by_file.get(cur_key, [])]
        msgs.append(self._notify("textDocument/publishDiagnostics",
                                 {"uri": uri, "diagnostics": cur_items}))
        # Other files in the import closure that have diagnostics.
        for f, pairs in by_file.items():
            if f == cur_key:
                continue
            items = [_to_lsp_diagnostic(d, text) for d, text in pairs]
            other_uri = path_to_uri(f) if os.path.isabs(f) else f
            msgs.append(self._notify("textDocument/publishDiagnostics",
                                     {"uri": other_uri, "diagnostics": items}))
        return msgs

    # ---- language features ----
    def _on_completion(self, params: Dict[str, Any]) -> Dict[str, Any]:
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri, "")
        pos = params.get("position") or {}
        line = int(pos.get("line", 0))
        character = int(pos.get("character", 0))

        items: List[Dict[str, Any]] = []
        seen: set = set()

        def add(label: str, kind: int, detail: str = "",
                doc: str = "") -> None:
            if label in seen:
                return
            seen.add(label)
            item: Dict[str, Any] = {"label": label, "kind": kind}
            if detail:
                item["detail"] = detail
            if doc:
                item["documentation"] = doc
            items.append(item)

        for kw in KEYWORDS:
            add(kw, _KIND_KEYWORD, "keyword")
        for name in sorted(BUILTINS):
            arity = BUILTIN_ARITY.get(name)
            detail = "builtin"
            if arity is not None:
                lo, hi = arity
                if hi is None:
                    detail = f"builtin · {lo}+ args"
                elif lo == hi:
                    detail = f"builtin · {lo} arg" + ("" if lo == 1 else "s")
                else:
                    detail = f"builtin · {lo}–{hi} args"
            add(name, _KIND_FUNCTION, detail)
        for name in scope_names(src):
            add(name, _KIND_VARIABLE, "local")
        # import-closure public F/R names + module-level variables
        # (multi-file completion; open buffers win over disk; private `_`
        # names stay hidden per E202)
        for p, (_ou, text) in self._import_texts(uri, src).items():
            fname = os.path.basename(p)
            for name, d in collect_definitions(text).items():
                if name.startswith("_"):
                    continue
                if d.get("kind") == "record":
                    add(name, _KIND_STRUCT, f"imported record · {fname}")
                else:
                    add(name, _KIND_FUNCTION, f"imported · {fname}")
            for name in collect_module_vars(text):
                if name.startswith("_"):
                    continue
                add(name, _KIND_VARIABLE, f"imported variable · {fname}")
        # Server-side prefix filter + relevance ranking: clients without
        # their own scorer get a shortlist, VS Code keeps its fuzzy pass
        # on top (subsequence filter is a superset of its word match).
        prefix = _completion_prefix(src, line, character)
        if prefix:
            ranked: List[Tuple[int, str, Dict[str, Any]]] = []
            for it in items:
                r = _match_rank(it["label"], prefix)
                if r < 0:
                    continue
                it["sortText"] = f"{r}_{it['label'].lower()}"
                ranked.append((r, it["label"].lower(), it))
            ranked.sort(key=lambda t: (t[0], t[1]))
            items = [it for _r, _k, it in ranked]
        return {"isIncomplete": False, "items": items}

    def _on_definition(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """textDocument/definition → Location of the binding under the cursor.

        Locals first (parameter / `V`/`for` variable / assignment target /
        module-level assignment → same document, first binding site). Then
        `F`/`R` declarations: current document first; when the name is not
        declared locally, walk the `I "..."` import closure (same resolution
        as diagnostics) and return the first imported module that declares
        it. Open buffers win over disk for imported files (unsaved edits
        stay jumpable).
        """
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri, "")
        pos = params.get("position") or {}
        line = int(pos.get("line", 0))
        character = int(pos.get("character", 0))
        hit = _ident_at(src, line, character)
        if not hit:
            return None
        name, sc, ec = hit
        site = local_definition(src, line, character)
        if site is not None:
            return {
                "uri": uri,
                "range": _range(site["line"], site["col"],
                                site["line"], site["col"] + site["len"]),
            }
        defs = collect_definitions(src)
        if name in defs:
            d = defs[name]
            return {
                "uri": uri,
                "range": _range(d["line"], d["col"],
                                d["line"], d["col"] + len(name)),
            }
        return self._definition_in_imports(uri, src, name)

    def _import_texts(self, uri: str, src: str
                      ) -> Dict[str, Tuple[str, str]]:
        """Import closure of `uri` (excluding itself):
        normpath → (out_uri, text). Open buffers win over disk."""
        if not uri.startswith("file:"):
            return {}
        path = uri_to_path(uri)
        if not path:
            return {}
        try:
            from .visibility import collect_modules
            entry = os.path.abspath(path)
            modules = collect_modules(src, os.path.dirname(entry), root=entry)
        except Exception:
            return {}
        open_bufs: Dict[str, Tuple[str, str]] = {}
        for u, t in self.docs.items():
            if u.startswith("file:"):
                p = os.path.normpath(uri_to_path(u))
                open_bufs.setdefault(p, (u, t))
        cur = os.path.normpath(entry)
        out: Dict[str, Tuple[str, str]] = {}
        for f, text in modules.items():
            nf = os.path.normpath(f)
            if nf == cur:
                continue  # current document already searched
            out_uri = path_to_uri(nf)
            buf = open_bufs.get(nf)
            if buf is not None:
                out_uri, text = buf  # unsaved buffer wins over disk
            out[nf] = (out_uri, text)
        return out

    def _decl_in_imports(self, uri: str, src: str, name: str
                         ) -> Optional[Tuple[str, str, Dict[str, Any]]]:
        """First F/R declaration of `name` in the import closure of `uri`.

        Returns (out_uri, text, decl) — open buffers win over disk — or
        None when the name is not declared anywhere in the closure.
        """
        for _p, (out_uri, text) in self._import_texts(uri, src).items():
            d = collect_definitions(text).get(name)
            if d:
                return out_uri, text, d
        return None

    def _definition_in_imports(self, uri: str, src: str,
                               name: str) -> Optional[Dict[str, Any]]:
        """Locate `name`'s F/R declaration in the import closure of `uri`."""
        hit = self._decl_in_imports(uri, src, name)
        if hit is None:
            return None
        out_uri, _text, d = hit
        return {
            "uri": out_uri,
            "range": _range(d["line"], d["col"],
                            d["line"], d["col"] + len(name)),
        }

    @staticmethod
    def _workspace_root(start: str) -> str:
        """Nearest ancestor of `start` holding a project marker (ft.json
        or .git); `start` itself when no marker exists up to the fs root."""
        start = os.path.abspath(start)
        d = start
        while True:
            if (os.path.isfile(os.path.join(d, "ft.json"))
                    or os.path.isdir(os.path.join(d, ".git"))):
                return d
            parent = os.path.dirname(d)
            if parent == d:
                return start
            d = parent

    def _disk_importers(self, decl_path: str, start_dir: str,
                        skip: Set[str]) -> Dict[str, Tuple[str, str]]:
        """Closed on-disk `.ft` files whose import closure contains
        `decl_path`, excluding paths in `skip` (open buffers win over disk
        and the caller already added them).

        Reverse-BFS over direct `I "..."` edges so transitive importers
        (`other.ft` → `mid.ft` → decl) are found; open buffers supply the
        edges of open files so unsaved imports stay consistent. Best-effort:
        only files under the project root of `start_dir`, capped at
        `_DISK_SCAN_MAX_FILES` / `_DISK_SCAN_MAX_BYTES`.
        """
        from .visibility import _IMPORT_RE
        if not start_dir or not os.path.isdir(start_dir):
            return {}
        root = self._workspace_root(start_dir)
        if not os.path.isdir(root):
            return {}
        open_bufs: Dict[str, str] = {}
        for u, t in self.docs.items():
            if u.startswith("file:"):
                p = uri_to_path(u)
                if p:
                    open_bufs[os.path.normpath(p)] = t
        edges: Dict[str, List[str]] = {}
        texts: Dict[str, str] = {}
        n = 0
        stopped = False
        for dirpath, dirnames, filenames in os.walk(root):
            if stopped:
                break
            dirnames[:] = [d for d in dirnames
                           if not d.startswith(".")
                           and d not in _DISK_SKIP_DIRS]
            for fn in filenames:
                if not fn.endswith(".ft"):
                    continue
                n += 1
                if n > _DISK_SCAN_MAX_FILES:
                    stopped = True
                    break
                p = os.path.normpath(os.path.join(dirpath, fn))
                text = open_bufs.get(p)
                if text is None:
                    try:
                        if os.path.getsize(p) > _DISK_SCAN_MAX_BYTES:
                            continue
                        with open(p, encoding="utf-8",
                                  errors="replace") as f:
                            text = f.read()
                    except OSError:
                        continue
                texts[p] = text
                bdir = os.path.dirname(p)
                edges[p] = [
                    os.path.normpath(
                        raw if os.path.isabs(raw)
                        else os.path.join(bdir, raw))
                    for raw in _IMPORT_RE.findall(text)
                ]
        # Reverse edges: destination → importers, then BFS from decl.
        rev: Dict[str, List[str]] = {}
        for sp, dests in edges.items():
            for d in dests:
                rev.setdefault(d, []).append(sp)
        seen: Set[str] = {decl_path}
        stack = [decl_path]
        out: Dict[str, Tuple[str, str]] = {}
        while stack:
            node = stack.pop()
            for imp in rev.get(node, ()):
                if imp in seen:
                    continue
                seen.add(imp)
                stack.append(imp)
                if imp in skip or imp not in texts:
                    continue  # open/covered elsewhere; still traversed above
                out[imp] = (path_to_uri(imp), texts[imp])
        return out

    def _global_docs(self, uri: str, src: str, name: str
                     ) -> Optional[Dict[str, Tuple[str, str]]]:
        """Document set for a global F/R symbol: {normpath: (out_uri, text)}
        including the current document — current doc ∪ import closure ∪ open
        documents that import the declaration file ∪ closed on-disk files
        under the project root whose import closure reaches the declaration
        file (buffers win over disk).

        None when the identifier is purely local (no F/R declaration in the
        current doc or its closure) or the uri is not a file.
        """
        if not uri.startswith("file:"):
            return None
        cur = os.path.normpath(uri_to_path(uri))
        decl_path: Optional[str] = cur if name in collect_definitions(src) else None
        closure = self._import_texts(uri, src)
        if decl_path is None:
            for p, (_ou, text) in closure.items():
                if name in collect_definitions(text):
                    decl_path = p
                    break
        if decl_path is None:
            return None
        docs: Dict[str, Tuple[str, str]] = {cur: (uri, src)}
        for p, (ou, text) in closure.items():
            docs[p] = (ou, text)
        open_paths: Set[str] = set()
        for ou2, text2 in list(self.docs.items()):
            if ou2 == uri or not ou2.startswith("file:"):
                continue
            p2 = os.path.normpath(uri_to_path(ou2))
            open_paths.add(p2)
            if p2 == cur or p2 in closure:
                continue  # already covered above
            try:
                from .visibility import collect_modules
                entry2 = os.path.abspath(p2)
                mods = collect_modules(text2, os.path.dirname(entry2),
                                       root=entry2)
            except Exception:
                continue
            if decl_path not in {os.path.normpath(f) for f in mods}:
                continue  # does not import the declaration file
            docs[p2] = (ou2, text2)
        # Closed sibling importers on disk (skip = everything already in
        # docs ∪ open buffers, so buffer text always wins over disk).
        cur_abs = os.path.abspath(cur)
        if os.path.isfile(cur_abs):
            skip = set(docs.keys()) | open_paths
            docs.update(self._disk_importers(
                decl_path, os.path.dirname(cur_abs), skip))
        return docs

    def _on_references(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """textDocument/references → Location[] of every occurrence that
        resolves to the same binding as the identifier under the cursor.

        Scope-aware: same-named locals in other functions, shadowing
        bindings, field accesses, record-field labels and type annotations
        are not mixed in (non-binding cursors fall back to the lexical
        scan). Global module bindings scan the same document set as rename:
        current doc ∪ import closure ∪ open importers of the declaration
        file ∪ closed on-disk importers under the project root. Local
        identifiers stay current-document only.
        `context.includeDeclaration` (default true) drops the F/R
        declaration site when false. Returns [] when the position has no
        identifier.
        """
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri, "")
        pos = params.get("position") or {}
        line = int(pos.get("line", 0))
        character = int(pos.get("character", 0))
        hit = _ident_at(src, line, character)
        if not hit:
            return []
        name, _sc, _ec = hit
        ctx = params.get("context") or {}
        include_decl = bool(ctx.get("includeDeclaration", True))
        gdocs = self._global_docs(uri, src, name)
        records: set = set()
        if gdocs:
            for _p, (_ou, text) in gdocs.items():
                records |= _record_names(text)
        else:
            records = _record_names(src)
        b = binding_at(src, line, character, records)
        if b is None:
            return []
        if b["kind"] == "local":
            docs: Dict[str, Tuple[str, str]] = {uri: (uri, src)}
        else:
            docs = gdocs or {uri: (uri, src)}
        want_local = b["kind"] == "local"
        want_scope = b["scope"]

        def _refs_for(text: str) -> List[Dict[str, Any]]:
            if b["kind"] == "excluded":
                return collect_references(text, name)
            model = _scope_model(text)
            if model is None:
                return collect_references(text, name)
            if want_local:
                keep = lambda s, _w=want_scope: s == _w  # noqa: E731
            else:
                keep = lambda s: s == 0  # noqa: E731
            return _refs_filtered(model, name, records, keep)

        out: List[Dict[str, Any]] = []
        for _p, (out_uri, text) in docs.items():
            decl = collect_definitions(text).get(name)
            for r in _refs_for(text):
                if (not include_decl and decl is not None
                        and r["line"] == decl["line"]
                        and r["col"] == decl["col"]):
                    continue
                out.append({
                    "uri": out_uri,
                    "range": _range(r["line"], r["col"], r["line"], r["end"]),
                })
        return out

    def _on_prepare_rename(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """textDocument/prepareRename → {range, placeholder} of the renameable
        identifier under the cursor, or null (no ident / keyword / builtin /
        field access / record label / type annotation)."""
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri, "")
        pos = params.get("position") or {}
        line = int(pos.get("line", 0))
        character = int(pos.get("character", 0))
        hit = renameable_at(src, line, character)
        if not hit:
            return None
        name, sc, ec = hit
        gdocs = self._global_docs(uri, src, name)
        records: set = set()
        if gdocs:
            for _p, (_ou, text) in gdocs.items():
                records |= _record_names(text)
        else:
            records = _record_names(src)
        b = binding_at(src, line, character, records)
        if b is None or b["kind"] == "excluded":
            return None
        return {"range": _range(line, sc, line, ec), "placeholder": name}

    def _on_rename(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """textDocument/rename → WorkspaceEdit {changes: {uri: TextEdit[]}}.

        Scope-aware rename: every edit resolves to the same binding as the
        cursor — same-named locals in other functions, shadowing bindings,
        field accesses, record-field labels and type annotations are never
        touched. Module-level bindings (F/R declared in the current document
        or its import closure) expand across the closure plus any other open
        document that imports the declaration file (buffers win over disk)
        plus closed on-disk importers under the project root; local
        bindings stay document-wide only. Rejects invalid new names,
        keywords, builtins and non-binding positions with a JSON-RPC error
        so the editor surfaces the refusal.
        """
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri, "")
        pos = params.get("position") or {}
        line = int(pos.get("line", 0))
        character = int(pos.get("character", 0))
        hit = renameable_at(src, line, character)
        if not hit:
            raise ValueError("rename: no renameable identifier at position")
        name, _sc, _ec = hit
        new = params.get("newName") or ""
        if not _NEW_IDENT_RE.match(new):
            raise ValueError(f"rename: invalid new name {new!r}")
        if new in KEYWORDS or new in BUILTINS:
            raise ValueError(f"rename: new name {new!r} is a keyword or builtin")
        gdocs = self._global_docs(uri, src, name)
        records: set = set()
        if gdocs:
            for _p, (_ou, text) in gdocs.items():
                records |= _record_names(text)
        else:
            records = _record_names(src)
        b = binding_at(src, line, character, records)
        if b is None or b["kind"] == "excluded":
            raise ValueError("rename: no renameable identifier at position")
        if b["kind"] == "local":
            docs: Dict[str, Tuple[str, str]] = {uri: (uri, src)}
        else:
            docs = gdocs or {uri: (uri, src)}
        want_local = b["kind"] == "local"
        want_scope = b["scope"]

        def _edits(text: str) -> List[Dict[str, Any]]:
            model = _scope_model(text)
            if model is None:
                refs = collect_references(text, name)
            elif want_local:
                refs = _refs_filtered(
                    model, name, records,
                    lambda s, _w=want_scope: s == _w)
            else:
                refs = _refs_filtered(model, name, records, lambda s: s == 0)
            return [{
                "range": _range(r["line"], r["col"], r["line"], r["end"]),
                "newText": new,
            } for r in refs]

        changes: Dict[str, List[Dict[str, Any]]] = {uri: _edits(src)}
        for _p, (ou, text) in docs.items():
            if ou == uri:
                continue  # current document already edited above
            edits = _edits(text)
            if edits:
                changes[ou] = edits
        return {"changes": changes}

    def _on_hover(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri, "")
        pos = params.get("position") or {}
        line = int(pos.get("line", 0))
        character = int(pos.get("character", 0))
        hit = _ident_at(src, line, character)
        if not hit:
            return None
        name, sc, ec = hit
        if name in BUILTIN_ARITY:
            lo, hi = BUILTIN_ARITY[name]
            if hi is None:
                arity = f"{lo}+ args"
            elif lo == hi:
                arity = f"{lo} arg" + ("" if lo == 1 else "s")
            else:
                arity = f"{lo}–{hi} args"
            value = f"**{name}** · builtin · {arity}"
            return {
                "contents": {"kind": "markdown", "value": value},
                "range": _range(line, sc, line, ec),
            }
        if name in KEYWORDS:
            return {
                "contents": {"kind": "markdown", "value": f"**{name}** · keyword"},
                "range": _range(line, sc, line, ec),
            }
        defs = collect_definitions(src)
        decl_src = src
        if name in defs:
            d = defs[name]
        else:
            # Imported F/R — but only when the cursor identifier is not a
            # local binding here (a local shadow must not borrow the
            # import's hover).
            if local_definition(src, line, character) is not None:
                return None
            hit = self._decl_in_imports(uri, src, name)
            if hit is None:
                return None
            decl_src, d = hit[1], hit[2]
        kind = d["kind"]
        value = f"**{name}** · {kind}"
        if kind == "function":
            s = collect_signatures(decl_src).get(name)
            if s is not None:
                parts = [f"{n}: {t}" if t else n for n, t in s["params"]]
                decl = f"F {name}({', '.join(parts)})"
                if s["ret"]:
                    decl += f" {s['ret']}"
                value = f"```ft\n{decl}\n```\n· function"
        elif kind == "record":
            fields = collect_record_fields(decl_src).get(name)
            if fields:
                fl = "\n".join(
                    f"- `{fn}`" + (f": `{ft}`" if ft else "")
                    for fn, ft in fields)
                value = (f"**{name}** · record · "
                         f"{len(fields)} field"
                         + ("s" if len(fields) != 1 else "")
                         + f"\n{fl}")
        return {
            "contents": {"kind": "markdown", "value": value},
            "range": _range(line, sc, line, ec),
        }

    def _on_signature_help(self, params: Dict[str, Any]
                           ) -> Optional[Dict[str, Any]]:
        """textDocument/signatureHelp → SignatureHelp for the call at cursor.

        Best-effort: user `F` declarations from the current document
        (`collect_signatures`), otherwise builtins from `BUILTIN_ARITY`
        (generic `p1..pn` / `...` / `pN?` slots), otherwise an `F`
        declared in the `I "..."` import closure (open buffers win over
        disk; a local binding shadowing the name suppresses the import).
        `activeParameter` counts top-level commas inside the innermost
        glued call — commas in strings, comments, and nested ()/[]/{}
        do not count. No enclosing call or unknown callee → null.
        """
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri, "")
        pos = params.get("position") or {}
        line = int(pos.get("line", 0))
        character = int(pos.get("character", 0))
        ctx = _call_context(src, line, character)
        if ctx is None:
            return None
        callee, active, cal, cac = ctx

        parts: List[str] = []
        doc: Optional[str] = None
        sigs = collect_signatures(src)
        if callee in sigs:
            s = sigs[callee]
            parts = [f"{n}: {t}" if t else n for n, t in s["params"]]
            lines = src.split("\n")
            if 1 <= s["line"] <= len(lines):
                doc = lines[s["line"] - 1].strip()
        elif callee in BUILTIN_ARITY:
            lo, hi = BUILTIN_ARITY[callee]
            parts = [f"p{i}" for i in range(1, lo + 1)]
            if hi is None:
                parts.append("...")
            elif hi > lo:
                parts += [f"p{i}?" for i in range(lo + 1, hi + 1)]
            if hi is None:
                arity = f"{lo}+ args"
            elif lo == hi:
                arity = f"{lo} arg" + ("" if lo == 1 else "s")
            else:
                arity = f"{lo}–{hi} args"
            doc = f"builtin · {arity}"
        else:
            # Imported F — but only when the callee is not a local binding
            # in this document (a local shadow must not borrow the
            # import's signature).
            if local_definition(src, cal, cac) is not None:
                return None
            hit = self._decl_in_imports(uri, src, callee)
            if hit is None or hit[2]["kind"] != "function":
                return None
            text = hit[1]
            s = collect_signatures(text).get(callee)
            if s is None:
                return None
            parts = [f"{n}: {t}" if t else n for n, t in s["params"]]
            lines = text.split("\n")
            if 1 <= s["line"] <= len(lines):
                doc = lines[s["line"] - 1].strip()

        label, ranges = _sig_label(callee, parts)
        if ranges:
            active = min(active, len(ranges) - 1)
        else:
            active = 0
        sig: Dict[str, Any] = {
            "label": label,
            "parameters": [{"label": r} for r in ranges],
        }
        if doc:
            sig["documentation"] = doc
        return {"signatures": [sig], "activeSignature": 0,
                "activeParameter": active}

    def _on_formatting(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """textDocument/formatting → full-document replace via `fmt_source`.

        The formatter owns FT style; client options (tabSize/insertSpaces)
        are ignored. Unknown or unparseable documents yield no edits so
        format-on-save never errors the client.
        """
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri)
        if src is None:
            return []
        try:
            from .fmt import fmt_source
            out = fmt_source(src)
        except Exception:
            return []
        if out == src:
            return []
        lines = src.split("\n")
        return [{
            "range": _range(0, 0, len(lines) - 1, len(lines[-1])),
            "newText": out,
        }]

    def _on_code_action(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """textDocument/codeAction → lint quick fixes + source fix-all.

        Lint rules compose into one whole-file rewrite (`lint_source`
        fixpoint), so each action applies the full safe-fix set; titles
        list the rule codes rather than pretending single-fix isolation.
        The quickfix is offered when any fix's line falls inside the
        requested range; `source.fixAll` whenever fixes exist (both
        filtered by `context.only` when the client sends one).
        """
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri)
        if src is None:
            return []
        ctx = params.get("context") or {}
        only = ctx.get("only")
        rng = params.get("range") or {}
        start_line = int((rng.get("start") or {}).get("line", 0))
        end_line = int((rng.get("end") or {}).get("line", start_line))
        try:
            from .lint import lint_source
            out, fixes = lint_source(src)
        except Exception:
            return []
        if not fixes or out == src:
            return []
        # LintFix lines are 1-based; the LSP range is 0-based.
        hit = [f for f in fixes if start_line + 1 <= f.line <= end_line + 1]
        lines = src.split("\n")
        full = _range(0, 0, len(lines) - 1, len(lines[-1]))
        edit: Dict[str, Any] = {
            "changes": {uri: [{"range": full, "newText": out}]},
        }
        want_qf = only is None or any(k == "quickfix" for k in only)
        want_src = only is None or any(
            k == "source" or k.startswith("source.") for k in only
        )
        actions: List[Dict[str, Any]] = []
        if hit and want_qf:
            rules = sorted({f.rule for f in hit})
            actions.append({
                "title": f"Fix FT lint ({', '.join(rules)})",
                "kind": "quickfix",
                "edit": edit,
                "isPreferred": True,
            })
        if want_src:
            all_rules = sorted({f.rule for f in fixes})
            actions.append({
                "title": (
                    f"Apply all FT lint fixes ({len(fixes)}: "
                    f"{', '.join(all_rules)})"
                ),
                "kind": "source.fixAll",
                "edit": edit,
            })
        return actions

    def _on_document_symbol(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """textDocument/documentSymbol → hierarchical outline of the document.

        Best-effort lexical symbols via `collect_document_symbols`; unknown
        (never-opened) documents yield `[]`.
        """
        td = params.get("textDocument") or {}
        src = self.docs.get(td.get("uri", ""))
        if src is None:
            return []
        return collect_document_symbols(src)

    # ---- workspace symbol search (Ctrl+T / workspace/symbol) ----
    _WS_SYMBOL_MAX = 200

    def _on_workspace_symbol(self, params: Dict[str, Any]
                             ) -> List[Dict[str, Any]]:
        """workspace/symbol → flat SymbolInformation[] across the project.

        Scans every `.ft` under the workspace root (initialize rootUri /
        rootPath / workspaceFolders, else the project root of the first
        open file document; no root → `[]`). Open buffers win over disk.
        Hierarchy from `collect_document_symbols` is flattened with
        `containerName` (parent function / record); query filters via
        `_match_rank` (empty query lists all), results ranked then
        name-sorted, capped at `_WS_SYMBOL_MAX`. Private `_` names are
        hidden (same E202 rule as completion).
        """
        query = str(params.get("query", "") or "")
        root = self.ws_root
        if not root:
            for u in self.docs:
                if u.startswith("file:"):
                    p = uri_to_path(u)
                    if p:
                        root = self._workspace_root(os.path.dirname(p))
                        break
        if not root or not os.path.isdir(root):
            return []
        open_bufs: Dict[str, str] = {}
        for u, t in self.docs.items():
            if u.startswith("file:"):
                p = uri_to_path(u)
                if p:
                    open_bufs[os.path.normpath(p)] = t
        found: List[Tuple[int, str, str, Dict[str, Any]]] = []
        n = 0
        stopped = False
        for dirpath, dirnames, filenames in os.walk(root):
            if stopped:
                break
            dirnames[:] = [d for d in dirnames
                           if not d.startswith(".")
                           and d not in _DISK_SKIP_DIRS]
            for fn in filenames:
                if not fn.endswith(".ft"):
                    continue
                n += 1
                if n > _DISK_SCAN_MAX_FILES:
                    stopped = True
                    break
                p = os.path.normpath(os.path.join(dirpath, fn))
                text = open_bufs.get(p)
                if text is None:
                    try:
                        if os.path.getsize(p) > _DISK_SCAN_MAX_BYTES:
                            continue
                        with open(p, encoding="utf-8",
                                  errors="replace") as f:
                            text = f.read()
                    except OSError:
                        continue
                uri = path_to_uri(p)
                for name, kind, sel, container in _flatten_symbols(
                        collect_document_symbols(text)):
                    if name.startswith("_"):
                        continue  # E202: private names not workspace-visible
                    rank = _match_rank(name, query) if query else 0
                    if rank < 0:
                        continue
                    entry: Dict[str, Any] = {
                        "name": name,
                        "kind": kind,
                        "location": {"uri": uri, "range": sel},
                    }
                    if container:
                        entry["containerName"] = container
                    found.append((rank, name, uri, entry))
        found.sort(key=lambda x: (x[0], x[1], x[2]))
        return [e for _, _, _, e in found[:self._WS_SYMBOL_MAX]]


# ---- stdio transport ----
def _read_message(stream: TextIO) -> Optional[Dict[str, Any]]:
    """Read one Content-Length framed JSON-RPC message."""
    content_length = None
    while True:
        line = stream.readline()
        if not line:
            return None
        line = line.strip()
        if not line:
            break  # end of headers
        if ":" in line:
            key, _, val = line.partition(":")
            if key.strip().lower() == "content-length":
                try:
                    content_length = int(val.strip())
                except ValueError:
                    return None
    if content_length is None:
        return None
    body = stream.read(content_length)
    if not body or len(body) < content_length:
        return None
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


def _write_message(stream: TextIO, msg: Dict[str, Any]) -> None:
    body = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    header = f"Content-Length: {len(body)}\r\n\r\n"
    # binary-safe write on text streams: re-decode
    stream.write(header)
    stream.write(body.decode("utf-8"))
    stream.flush()


def serve_stdio(stdin: Optional[TextIO] = None,
                stdout: Optional[TextIO] = None) -> int:
    """Run the language server on stdio until `exit`. Returns process exit code."""
    handler = LSPHandler()
    # Prefer binary-safe wrappers: LSP framing is Content-Length over bytes.
    if stdin is None or stdout is None:
        # re-open stdio in binary and wrap as text for readline/read
        import io
        raw_in = stdin or io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8",
                                           newline="")
        raw_out = stdout or io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                             newline="")
    else:
        raw_in, raw_out = stdin, stdout

    while True:
        msg = _read_message(raw_in)
        if msg is None:
            break
        for out in handler.handle(msg):
            _write_message(raw_out, out)
        if handler.exit_code is not None:
            return handler.exit_code
    return handler.exit_code if handler.exit_code is not None else 0
