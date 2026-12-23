"""FT Language Server: minimal LSP over stdio JSON-RPC.

Supports initialize/initialized/shutdown/exit, diagnostics on open/change,
completion (keywords + builtins + best-effort scope names), definition
(F/R decls), references, rename (prepare + document-wide workspace edit),
hover (builtin arity), and formatting (`fmt_source`).

In-process use: construct `LSPHandler` and call `handle(msg)` — no editor
or stdio required (see ft_tests/test_lsp.py).
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, TextIO, Tuple
from urllib.parse import unquote, urlparse

from . import ast as A
from .builtins import BUILTINS, BUILTIN_ARITY
from .checker import Diag, check_source
from .errors import FTError
from .lexer import Tok, lex
from .parser import parse

__all__ = [
    "LSPHandler", "serve_stdio", "path_to_uri", "uri_to_path",
    "collect_definitions", "collect_references", "scope_names",
    "renameable_at",
]

# CompletionItemKind
_KIND_KEYWORD = 14
_KIND_FUNCTION = 3
_KIND_VARIABLE = 6
_KIND_FIELD = 5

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


class LSPHandler:
    """In-process LSP message handler. `handle(msg)` returns messages to send."""

    def __init__(self) -> None:
        self.docs: Dict[str, str] = {}
        self.initialized = False
        self.shutdown = False
        self.exit_code: Optional[int] = None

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
            if method == "textDocument/formatting":
                return [self._response(msg_id, self._on_formatting(params))]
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
                "documentFormattingProvider": True,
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
        # unused args kept for API stability / future prefix filtering
        _ = (line, character)
        return {"isIncomplete": False, "items": items}

    def _on_definition(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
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
        defs = collect_definitions(src)
        if name not in defs:
            return None
        d = defs[name]
        return {
            "uri": uri,
            "range": _range(d["line"], d["col"],
                            d["line"], d["col"] + len(name)),
        }

    def _on_references(self, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """textDocument/references → Location[] of every occurrence of the
        identifier under the cursor (current document).

        `context.includeDeclaration` (default true) drops the F/R declaration
        site when false. Returns [] when the position has no identifier.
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
        defs = collect_definitions(src)
        decl = defs.get(name)
        out: List[Dict[str, Any]] = []
        for r in collect_references(src, name):
            if (not include_decl and decl is not None
                    and r["line"] == decl["line"] and r["col"] == decl["col"]):
                continue
            out.append({
                "uri": uri,
                "range": _range(r["line"], r["col"], r["line"], r["end"]),
            })
        return out

    def _on_prepare_rename(self, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """textDocument/prepareRename → {range, placeholder} of the renameable
        identifier under the cursor, or null (no ident / keyword / builtin)."""
        td = params.get("textDocument") or {}
        uri = td.get("uri", "")
        src = self.docs.get(uri, "")
        pos = params.get("position") or {}
        hit = renameable_at(src, int(pos.get("line", 0)),
                            int(pos.get("character", 0)))
        if not hit:
            return None
        name, sc, ec = hit
        line = int(pos.get("line", 0))
        return {"range": _range(line, sc, line, ec), "placeholder": name}

    def _on_rename(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """textDocument/rename → WorkspaceEdit {changes: {uri: TextEdit[]}}.

        Document-wide lexical rename (same scan as references): every
        occurrence of the renameable identifier under the cursor is replaced.
        Rejects invalid new names, keywords, and builtins with a JSON-RPC
        error so the editor surfaces the refusal.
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
        edits = [{
            "range": _range(r["line"], r["col"], r["line"], r["end"]),
            "newText": new,
        } for r in collect_references(src, name)]
        return {"changes": {uri: edits}}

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
        if name in defs:
            kind = defs[name]["kind"]
            return {
                "contents": {"kind": "markdown", "value": f"**{name}** · {kind}"},
                "range": _range(line, sc, line, ec),
            }
        return None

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
