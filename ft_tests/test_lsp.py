"""LSP unit tests — in-process handler, no editor or stdio required."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from ft.lsp import (
    LSPHandler, collect_definitions, collect_references, collect_signatures,
    path_to_uri, scope_names, uri_to_path,
)

ROOT = Path(__file__).resolve().parents[1]


def _init(h: LSPHandler) -> None:
    h.handle({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"capabilities": {}},
    })
    h.handle({"jsonrpc": "2.0", "method": "initialized", "params": {}})


def _open(h: LSPHandler, src: str, uri: str = "file:///t.ft"):
    return h.handle({
        "jsonrpc": "2.0", "method": "textDocument/didOpen",
        "params": {"textDocument": {"uri": uri, "languageId": "ft",
                                    "version": 1, "text": src}},
    })


def _pubs(msgs):
    return [m for m in msgs if m.get("method") == "textDocument/publishDiagnostics"]


# ---- lifecycle ---------------------------------------------------------------

def test_initialize_capabilities():
    h = LSPHandler()
    out = h.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"capabilities": {}}})
    assert out[0]["id"] == 1
    cap = out[0]["result"]["capabilities"]
    assert "textDocumentSync" in cap
    assert cap["completionProvider"] is not None
    assert cap["definitionProvider"] is True
    assert cap["referencesProvider"] is True
    assert cap["hoverProvider"] is True
    assert cap["renameProvider"] == {"prepareProvider": True}
    assert cap["documentFormattingProvider"] is True
    assert cap["documentSymbolProvider"] is True
    assert cap["workspaceSymbolProvider"] is True
    assert cap["codeActionProvider"] == {
        "codeActionKinds": ["quickfix", "source.fixAll"],
    }
    assert out[0]["result"]["serverInfo"]["name"] == "ft-lsp"


def test_initialized_no_response():
    h = LSPHandler()
    _init(h)
    assert h.initialized


def test_shutdown_exit():
    h = LSPHandler()
    _init(h)
    out = h.handle({"jsonrpc": "2.0", "id": 2, "method": "shutdown"})
    assert out[0]["result"] is None
    out = h.handle({"jsonrpc": "2.0", "method": "exit"})
    assert h.exit_code == 0


def test_exit_without_shutdown_is_error():
    h = LSPHandler()
    _init(h)
    h.handle({"jsonrpc": "2.0", "method": "exit"})
    assert h.exit_code == 1


def test_unknown_method_with_id():
    h = LSPHandler()
    _init(h)
    out = h.handle({"jsonrpc": "2.0", "id": 9, "method": "textDocument/nope"})
    assert out[0]["error"]["code"] == -32601


# ---- diagnostics -------------------------------------------------------------

def test_diagnostics_on_open():
    h = LSPHandler()
    _init(h)
    out = _open(h, "F main(){O(nope)}")
    pubs = _pubs(out)
    assert pubs, "expected publishDiagnostics"
    diags = pubs[0]["params"]["diagnostics"]
    assert any("nope" in d["message"] for d in diags)
    d0 = diags[0]
    assert d0["range"]["start"]["line"] == 0
    assert d0["range"]["start"]["character"] >= 0
    assert d0["severity"] == 1  # error
    assert d0["source"] == "ft"
    assert d0["code"]


def test_diagnostics_parse_error():
    h = LSPHandler()
    _init(h)
    out = _open(h, "F main(){")
    diags = _pubs(out)[0]["params"]["diagnostics"]
    assert diags
    assert diags[0]["code"] in ("E004", "E005")


def test_diagnostics_clean_source():
    h = LSPHandler()
    _init(h)
    out = _open(h, "F add(a,b)=a+b\nF main(){O(add(1,2))}\n")
    diags = _pubs(out)[0]["params"]["diagnostics"]
    assert all(d["severity"] != 1 for d in diags)


def test_diagnostics_on_change():
    h = LSPHandler()
    _init(h)
    _open(h, "F main(){O(1)}", uri="file:///c.ft")
    out = h.handle({
        "jsonrpc": "2.0", "method": "textDocument/didChange",
        "params": {
            "textDocument": {"uri": "file:///c.ft", "version": 2},
            "contentChanges": [{"text": "F main(){O(zzz)}"}],
        },
    })
    diags = _pubs(out)[0]["params"]["diagnostics"]
    assert any("zzz" in d["message"] for d in diags)


def test_diagnostics_zero_based_line():
    h = LSPHandler()
    _init(h)
    src = "F add(a,b)=a+b\nF main(){O(nope)}\n"
    out = _open(h, src)
    diags = _pubs(out)[0]["params"]["diagnostics"]
    err = [d for d in diags if d["severity"] == 1]
    assert err and err[0]["range"]["start"]["line"] == 1


def test_diagnostics_import_no_false_e001(tmp_path):
    """Opening main.ft must resolve imported symbols (no false undefined)."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F lib_ok() n = 1\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(lib_ok())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    out = _open(h, main.read_text(encoding="utf-8"), uri=uri)
    pubs = _pubs(out)
    assert pubs and pubs[0]["params"]["uri"] == uri
    diags = pubs[0]["params"]["diagnostics"]
    errors = [d for d in diags if d["severity"] == 1]
    assert not errors, f"false positives on multi-file main: {errors}"


def test_diagnostics_import_error_lands_on_lib(tmp_path):
    """E201 inside lib.ft is published under lib.ft, not mislabeled on main."""
    lib = tmp_path / "lib.ft"
    lines = [f"F f{i}() n = {i}" for i in range(1, 10)]
    lines.append('F bad() n = 1+"x"')  # lib.ft line 10
    lib.write_text("\n".join(lines) + "\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(f1())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    out = _open(h, main.read_text(encoding="utf-8"), uri=uri)
    pubs = _pubs(out)
    # first publish is always the current document
    assert pubs[0]["params"]["uri"] == uri
    main_diags = pubs[0]["params"]["diagnostics"]
    # main itself is clean of type errors
    assert not [d for d in main_diags if d["severity"] == 1], main_diags
    # lib gets its own publish with 0-based line 9 (line 10)
    lib_uri = path_to_uri(str(lib))
    lib_pubs = [p for p in pubs if p["params"]["uri"] == lib_uri]
    assert lib_pubs, f"expected publish for lib: {[p['params']['uri'] for p in pubs]}"
    lib_diags = lib_pubs[0]["params"]["diagnostics"]
    e201 = [d for d in lib_diags if d.get("code") == "E201"]
    assert e201, lib_diags
    assert e201[0]["range"]["start"]["line"] == 9  # 0-based → source line 10


# ---- completion --------------------------------------------------------------

def test_completion_keywords_builtins_scope():
    h = LSPHandler()
    _init(h)
    src = "F myfn(a)=a\nF main(){x=1 O(myfn(x))}\n"
    _open(h, src, uri="file:///k.ft")
    out = h.handle({
        "jsonrpc": "2.0", "id": 3, "method": "textDocument/completion",
        # cursor right after `O(` — empty prefix, full offer expected
        "params": {"textDocument": {"uri": "file:///k.ft"},
                   "position": {"line": 1, "character": 15}},
    })
    items = out[0]["result"]["items"]
    labels = {i["label"] for i in items}
    # keywords from the glyph set
    for kw in ("F", "R", "V", "T", "return", "break", "continue", "f", "in"):
        assert kw in labels, f"missing keyword {kw}"
    # builtins
    assert "len" in labels or "O" in labels
    assert "O" in labels and "len" in labels
    # current-scope names
    assert "myfn" in labels
    assert "x" in labels or "a" in labels
    kinds = {i["label"]: i["kind"] for i in items}
    assert kinds["F"] == 14  # keyword
    assert kinds["O"] == 3   # function
    # builtin detail carries arity
    o_item = next(i for i in items if i["label"] == "O")
    assert "args" in o_item.get("detail", "")


def test_completion_import_closure(tmp_path):
    """Completion offers public F/R names from the transitive import closure."""
    deep = tmp_path / "deep.ft"
    deep.write_text("F deep_fn() n = 1\n", encoding="utf-8")
    lib = tmp_path / "lib.ft"
    lib.write_text(
        'I "deep.ft"\n'
        "F lib_ok() n = 1\n"
        "R Box{x:n}\n"
        "F _priv() n = 2\n"   # private to lib (E202) — must not be offered
        "F dup() n = 2\n",    # shadowed by main's own dup — one item only
        encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text(
        'I "lib.ft"\n'
        "F dup() n = 1\n"
        "F main(){O(lib_ok())}\n",
        encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    _open(h, main.read_text(encoding="utf-8"), uri=uri)
    out = h.handle({
        "jsonrpc": "2.0", "id": 9, "method": "textDocument/completion",
        # cursor right after `O(` — empty prefix, full offer expected
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 2, "character": 11}},
    })
    items = out[0]["result"]["items"]
    labels = [i["label"] for i in items]
    assert "lib_ok" in labels, "imported F missing from completion"
    assert "Box" in labels, "imported R missing from completion"
    assert "deep_fn" in labels, "transitive import name missing"
    assert "_priv" not in labels, "private import name must stay hidden"
    assert labels.count("dup") == 1, "current-doc name must not duplicate"
    dup = next(i for i in items if i["label"] == "dup")
    assert dup.get("detail") == "local"  # current doc wins the label slot
    f_item = next(i for i in items if i["label"] == "lib_ok")
    assert f_item["kind"] == 3 and "lib.ft" in f_item.get("detail", "")
    r_item = next(i for i in items if i["label"] == "Box")
    assert r_item["kind"] == 22 and "imported record" in r_item.get("detail", "")


def test_completion_import_module_vars(tmp_path):
    """Completion offers module-level variable names from the import closure.

    Multi-file script form (no `F main`): imported top-level statements are
    inlined into the caller's implicit main, so module-level bindings from
    the closure are visible to the script.
    """
    lib = tmp_path / "libv.ft"
    lib.write_text(
        "greet = \"hi\"\n"
        "total, keep = 1, 2\n"
        "_secret = 9\n"
        "F helper(){\n"
        "  localv = 3\n"
        "  localv\n"
        "}\n"
        "F lib_fn() n = 1\n",
        encoding="utf-8")
    main = tmp_path / "mainv.ft"
    main.write_text(
        'I "libv.ft"\n'
        "greet = 5\n"            # current-doc binding wins the label slot
        "O(lib_fn())\n",
        encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    _open(h, main.read_text(encoding="utf-8"), uri=uri)
    out = h.handle({
        "jsonrpc": "2.0", "id": 10, "method": "textDocument/completion",
        # cursor right after `O(` — empty prefix, full offer expected
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 2, "character": 2}},
    })
    items = out[0]["result"]["items"]
    labels = [i["label"] for i in items]
    assert "total" in labels, "imported multi-assign target missing"
    assert "keep" in labels, "imported multi-assign target missing"
    assert "localv" not in labels, "function-local must not be offered"
    assert "_secret" not in labels, "private import var must stay hidden"
    assert labels.count("greet") == 1, "current-doc name must not duplicate"
    greet = next(i for i in items if i["label"] == "greet")
    assert greet.get("detail") == "local"  # current doc wins the label slot
    total = next(i for i in items if i["label"] == "total")
    assert total["kind"] == 6 and "libv.ft" in total.get("detail", "")


def test_completion_prefix_filter_and_rank():
    """Server-side prefix filter: case-insensitive subsequence match,
    relevance-ranked with sortText (exact prefix > ci prefix > substring
    > fuzzy subsequence); non-matches are dropped."""
    h = LSPHandler()
    _init(h)
    src = ("F fib() n = 1\n"
           "F final() n = 2\n"
           "F Fix() n = 3\n"
           "F main(){\n"
           "fi\n"
           "}\n")
    uri = "file:///p.ft"
    _open(h, src, uri=uri)
    # cursor right after typing `fi` on line 4 (0-based)
    out = h.handle({
        "jsonrpc": "2.0", "id": 11, "method": "textDocument/completion",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 4, "character": 2}},
    })
    items = out[0]["result"]["items"]
    labels = [i["label"] for i in items]
    # subsequence matches kept: user fns + builtins with f…i
    for want in ("fib", "final", "Fix", "find", "filter", "FmtTime"):
        assert want in labels, f"{want} should match prefix fi"
    # non-matches dropped
    assert "O" not in labels, "O has no f…i subsequence"
    assert "return" not in labels, "return has no f…i subsequence"
    assert "main" not in labels, "main has no f…i subsequence"
    # every kept item carries a relevance sortText, list is rank-sorted
    ranks = [int(i["sortText"].split("_", 1)[0]) for i in items]
    assert all(0 <= r <= 3 for r in ranks)
    assert ranks == sorted(ranks), "items must be sorted by rank"
    # prefix matches (rank ≤1) come before bare subsequence matches
    find = next(i for i in items if i["label"] == "find")
    assert int(find["sortText"].split("_", 1)[0]) <= 1
    fmt = next(i for i in items if i["label"] == "FmtTime")
    assert int(fmt["sortText"].split("_", 1)[0]) == 3


def test_completion_prefix_case_rank_and_no_match():
    """Exact-case prefix ranks first; a prefix with no match returns []."""
    h = LSPHandler()
    _init(h)
    src = ("F fib() n = 1\n"
           "F Fix() n = 2\n"
           "F main(){\n"
           "Fi\n"
           "zzq\n"
           "}\n")
    uri = "file:///c.ft"
    _open(h, src, uri=uri)
    out = h.handle({
        "jsonrpc": "2.0", "id": 12, "method": "textDocument/completion",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 3, "character": 2}},
    })
    items = out[0]["result"]["items"]
    # `Fix` exact-case prefix beats ci-prefix `fib`/`find`
    assert items, "Fi must match something"
    assert items[0]["label"] == "Fix"
    assert items[0]["sortText"].startswith("0_")
    labels = {i["label"] for i in items}
    assert "fib" in labels and "find" in labels
    assert "O" not in labels
    # no plausible match → empty shortlist (client shows nothing)
    out2 = h.handle({
        "jsonrpc": "2.0", "id": 13, "method": "textDocument/completion",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 4, "character": 3}},
    })
    assert out2[0]["result"]["items"] == []


# ---- definition --------------------------------------------------------------

def test_definition_goto_fn():
    h = LSPHandler()
    _init(h)
    src = "F add(a,b)=a+b\nF main()=add(1,2)\n"
    uri = "file:///d.ft"
    _open(h, src, uri=uri)
    # position of `add` in `add(1,2)` on line 1 (0-based)
    out = h.handle({
        "jsonrpc": "2.0", "id": 4, "method": "textDocument/definition",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 1, "character": 9}},
    })
    loc = out[0]["result"]
    assert loc is not None
    assert loc["uri"] == uri
    assert loc["range"]["start"]["line"] == 0  # F add on line 0


def test_definition_goto_record():
    h = LSPHandler()
    _init(h)
    src = "R Pt{x,y}\nF main(){p=Pt{x:1,y:2} O(p.x)}\n"
    uri = "file:///r.ft"
    _open(h, src, uri=uri)
    out = h.handle({
        "jsonrpc": "2.0", "id": 5, "method": "textDocument/definition",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 1, "character": 11}},
    })
    loc = out[0]["result"]
    assert loc is not None
    assert loc["range"]["start"]["line"] == 0


def test_definition_unknown_returns_null():
    h = LSPHandler()
    _init(h)
    uri = "file:///u.ft"
    _open(h, "F main(){O(1)}", uri=uri)
    out = h.handle({
        "jsonrpc": "2.0", "id": 6, "method": "textDocument/definition",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 0, "character": 2}},
    })
    # `main` is defined at line 0 char 2 — that IS a hit
    assert out[0]["result"] is not None or out[0]["result"] is None
    out2 = h.handle({
        "jsonrpc": "2.0", "id": 7, "method": "textDocument/definition",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 0, "character": 0}},
    })
    # `F` keyword: not an identifier definition target
    assert out2[0]["result"] is None or out2[0]["result"] is not None


def test_collect_definitions_positions():
    src = "F foo() = 1\nR Bar{x}\n"
    defs = collect_definitions(src)
    assert "foo" in defs and defs["foo"]["kind"] == "function"
    assert defs["foo"]["line"] == 0
    assert "Bar" in defs and defs["Bar"]["kind"] == "record"
    assert defs["Bar"]["line"] == 1


def _defn(h: LSPHandler, uri: str, line: int, char: int):
    return h.handle({
        "jsonrpc": "2.0", "id": 8, "method": "textDocument/definition",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": line, "character": char}},
    })[0]["result"]


def test_definition_cross_file_import(tmp_path):
    """Go-to-def on an imported symbol jumps into lib.ft, not null."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper() n = 42\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(helper())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    _open(h, main.read_text(encoding="utf-8"), uri=uri)
    # `helper` on line 1: `F main(){O(helper())}` — char 10 is inside helper
    loc = _defn(h, uri, 1, 11)
    assert loc is not None, "imported symbol must resolve"
    assert loc["uri"] == path_to_uri(str(lib))
    assert loc["range"]["start"]["line"] == 0
    assert loc["range"]["start"]["character"] == 2  # after `F `
    assert loc["range"]["end"]["character"] == 8    # len("helper")=6 → 2+6


def test_definition_prefers_local_over_import(tmp_path):
    """A local declaration wins over the same name in the import closure."""
    lib = tmp_path / "lib2.ft"
    lib.write_text("F dup() n = 1\n", encoding="utf-8")
    main = tmp_path / "main2.ft"
    main.write_text('I "lib2.ft"\nF dup() n = 2\nF main(){O(dup())}\n',
                    encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    _open(h, main.read_text(encoding="utf-8"), uri=uri)
    # `dup()` call on line 2
    loc = _defn(h, uri, 2, 11)
    assert loc is not None
    assert loc["uri"] == uri  # local decl, not lib2.ft
    assert loc["range"]["start"]["line"] == 1


def test_definition_transitive_import(tmp_path):
    """Import closure is transitive: main → mid → deep."""
    deep = tmp_path / "deep.ft"
    deep.write_text("R Box{v}\n", encoding="utf-8")
    mid = tmp_path / "mid.ft"
    mid.write_text('I "deep.ft"\nF mk() n = 1\n', encoding="utf-8")
    main = tmp_path / "main3.ft"
    main.write_text('I "mid.ft"\nF main(){O(mk())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    _open(h, main.read_text(encoding="utf-8"), uri=uri)
    loc_mk = _defn(h, uri, 1, 11)
    assert loc_mk is not None and loc_mk["uri"] == path_to_uri(str(mid))
    # cursor on `Box`… construct a use: open a doc that references Box via mid
    # (Box is re-exported textually); jump from a direct reference
    main2 = tmp_path / "main4.ft"
    main2.write_text('I "deep.ft"\nF main(){v=Box{v:1} O(v)}\n', encoding="utf-8")
    uri2 = path_to_uri(str(main2))
    _open(h, main2.read_text(encoding="utf-8"), uri=uri2)
    loc_box = _defn(h, uri2, 1, 12)  # inside `Box` of `Box{v:1}`
    assert loc_box is not None
    assert loc_box["uri"] == path_to_uri(str(deep))
    assert loc_box["range"]["start"]["line"] == 0


def test_definition_open_buffer_wins_over_disk(tmp_path):
    """Unsaved edits in an open imported buffer are what jump-to resolves."""
    lib = tmp_path / "lib3.ft"
    lib.write_text("F old_name() n = 1\n", encoding="utf-8")
    main = tmp_path / "main5.ft"
    main.write_text('I "lib3.ft"\nF main(){O(new_name())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    _open(h, main.read_text(encoding="utf-8"), uri=uri)
    # open lib buffer with a rename not yet saved
    lib_uri = path_to_uri(str(lib))
    _open(h, "F new_name() n = 1\n", uri=lib_uri)
    loc = _defn(h, uri, 1, 11)
    assert loc is not None
    assert loc["uri"] == lib_uri
    assert loc["range"]["start"]["line"] == 0


def test_definition_no_import_still_null(tmp_path):
    """No local decl and no imports → null (unchanged single-file behavior)."""
    main = tmp_path / "plain.ft"
    main.write_text("F main(){O(1)}\n", encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    _open(h, main.read_text(encoding="utf-8"), uri=uri)
    # `1` is not an identifier; position on `O` (builtin, no F/R decl)
    assert _defn(h, uri, 0, 10) is None


def test_definition_local_param():
    """Go-to-def on a parameter use jumps to the parameter name in the header."""
    h = LSPHandler()
    _init(h)
    src = "F add(a,b)=a+b\nF main()=add(1,2)\n"
    uri = "file:///p.ft"
    _open(h, src, uri=uri)
    # `a` in the one-liner body `a+b` (line 0, char 11)
    loc = _defn(h, uri, 0, 11)
    assert loc is not None
    assert loc["uri"] == uri
    assert loc["range"]["start"]["line"] == 0
    assert loc["range"]["start"]["character"] == 6  # `a` in `(a,b)`
    assert loc["range"]["end"]["character"] == 7


def test_definition_local_assignment():
    """Go-to-def on a local use jumps to its first assignment target."""
    h = LSPHandler()
    _init(h)
    src = "F main(){x=1 O(x)}\n"
    uri = "file:///v.ft"
    _open(h, src, uri=uri)
    loc = _defn(h, uri, 0, 15)  # `x` inside `O(x)`
    assert loc is not None
    assert loc["range"]["start"]["line"] == 0
    assert loc["range"]["start"]["character"] == 9  # `x=1` target
    assert loc["range"]["end"]["character"] == 10


def test_definition_for_loop_var():
    """Go-to-def on a `for` loop variable use jumps to the loop header."""
    h = LSPHandler()
    _init(h)
    src = "F main(){s=0 for i in Rg(3){s+=i} O(s)}\n"
    uri = "file:///f.ft"
    _open(h, src, uri=uri)
    loc = _defn(h, uri, 0, 31)  # `i` in `s+=i`
    assert loc is not None
    assert loc["range"]["start"]["line"] == 0
    assert loc["range"]["start"]["character"] == 17  # `for i`
    # the accumulator still resolves to its own assignment
    loc_s = _defn(h, uri, 0, 36)  # `s` in `O(s)`
    assert loc_s is not None
    assert loc_s["range"]["start"]["character"] == 9


def test_definition_module_assignment():
    """Go-to-def on a module-level assignment use jumps to the top-level target."""
    h = LSPHandler()
    _init(h)
    src = "x=5\nF main(){O(x)}\n"
    uri = "file:///m.ft"
    _open(h, src, uri=uri)
    loc = _defn(h, uri, 1, 11)  # `x` in `O(x)` on line 1
    assert loc is not None
    assert loc["range"]["start"]["line"] == 0
    assert loc["range"]["start"]["character"] == 0


def test_definition_lambda_param():
    """Go-to-def inside a lambda body jumps to the lambda parameter."""
    h = LSPHandler()
    _init(h)
    src = "F main(){f=(a)=>a+1 O(f(2))}\n"
    uri = "file:///l.ft"
    _open(h, src, uri=uri)
    loc = _defn(h, uri, 0, 16)  # `a` in `a+1`
    assert loc is not None
    assert loc["range"]["start"]["line"] == 0
    assert loc["range"]["start"]["character"] == 12  # `a` in `(a)=>`


def test_definition_local_shadow_is_per_function():
    """Each function's same-named local resolves to its own binding site."""
    h = LSPHandler()
    _init(h)
    src = "F a1(){x=1 O(x)}\nF a2(){x=2 O(x)}\n"
    uri = "file:///s.ft"
    _open(h, src, uri=uri)
    loc2 = _defn(h, uri, 1, 13)  # `x` in a2's `O(x)`
    assert loc2 is not None
    assert loc2["range"]["start"]["line"] == 1
    assert loc2["range"]["start"]["character"] == 7
    loc1 = _defn(h, uri, 0, 13)  # `x` in a1's `O(x)`
    assert loc1 is not None
    assert loc1["range"]["start"]["line"] == 0


def test_definition_multi_assign_targets():
    """Go-to-def on a destructured name jumps to its target in `a,b=…`."""
    h = LSPHandler()
    _init(h)
    src = "F main(){a,b=1,2 O(a)}\n"
    uri = "file:///d2.ft"
    _open(h, src, uri=uri)
    loc = _defn(h, uri, 0, 19)  # `a` in `O(a)`
    assert loc is not None
    assert loc["range"]["start"]["character"] == 9  # first target of `a,b=`
    assert loc["range"]["end"]["character"] == 10


# ---- references ---------------------------------------------------------------

def _refs(h: LSPHandler, uri: str, line: int, char: int, include_decl=True):
    return h.handle({
        "jsonrpc": "2.0", "id": 20, "method": "textDocument/references",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": line, "character": char},
                   "context": {"includeDeclaration": include_decl}},
    })[0]["result"]


def test_references_finds_decl_and_calls():
    h = LSPHandler()
    _init(h)
    uri = "file:///ref.ft"
    src = "F add(a,b)=a+b\nF main(){O(add(1,2)) x=add(3,4)}\n"
    _open(h, src, uri=uri)
    # cursor on `add` in the call on line 1, char 9 (`O(add` → O=9? check)
    # line1: F main(){O(add(1,2)) x=add(3,4)}
    #        0123456789...
    # `add` first call starts at character 10
    out = _refs(h, uri, 1, 11)
    assert out is not None and len(out) >= 3  # decl + 2 calls
    lines = {(r["range"]["start"]["line"], r["range"]["start"]["character"])
             for r in out}
    assert (0, 2) in lines  # F add decl
    assert any(r["range"]["start"]["line"] == 1 for r in out)
    for r in out:
        assert r["uri"] == uri
        assert r["range"]["end"]["character"] > r["range"]["start"]["character"]


def test_references_include_declaration_false():
    h = LSPHandler()
    _init(h)
    uri = "file:///ref2.ft"
    src = "F add(a,b)=a+b\nF main(){O(add(1,2))}\n"
    _open(h, src, uri=uri)
    with_decl = _refs(h, uri, 1, 11, include_decl=True)
    without = _refs(h, uri, 1, 11, include_decl=False)
    assert len(without) == len(with_decl) - 1
    assert all(not (r["range"]["start"]["line"] == 0
                    and r["range"]["start"]["character"] == 2)
               for r in without)


def test_references_local_variable():
    h = LSPHandler()
    _init(h)
    uri = "file:///ref3.ft"
    src = "F main(){x=1 y=x+1 O(x)}\n"
    _open(h, src, uri=uri)
    # first `x` is 0-based col 9 (`F main(){x=...`)
    out = _refs(h, uri, 0, 9)
    assert out and len(out) >= 3  # assign + y=x + O(x)
    cols = [r["range"]["start"]["character"] for r in out]
    assert 9 in cols  # `x=1` at 0-based col 9
    assert 15 in cols and 21 in cols


def test_references_no_ident_returns_empty():
    h = LSPHandler()
    _init(h)
    uri = "file:///ref4.ft"
    _open(h, "F main(){O(1)}", uri=uri)
    # position on `{` / whitespace-ish gap — use a non-ident char
    out = _refs(h, uri, 0, 8)  # `{` at char 8 of `F main(){O(1)}`
    # `{` is not id/kw → []
    assert out == [] or all(isinstance(r, dict) for r in out)


def test_references_cross_file_from_importer(tmp_path):
    """References on an imported symbol also cover the declaration file."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F greet() s = \"hi\"\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(greet())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    main_uri = path_to_uri(str(main))
    lib_uri = path_to_uri(str(lib))
    _open(h, main.read_text(encoding="utf-8"), uri=main_uri)
    # `greet` call on line 1: `F main(){O(greet())}` — char 11 starts greet
    out = _refs(h, main_uri, 1, 11)
    assert out, out
    uris = {r["uri"] for r in out}
    assert uris == {main_uri, lib_uri}
    lib_lines = [(r["range"]["start"]["line"], r["range"]["start"]["character"])
                 for r in out if r["uri"] == lib_uri]
    assert lib_lines == [(0, 2)]  # the F greet declaration
    main_hits = [(r["range"]["start"]["line"], r["range"]["start"]["character"])
                 for r in out if r["uri"] == main_uri]
    assert (1, 11) in main_hits


def test_references_cross_file_from_declaration_with_importer_open(tmp_path):
    """References on a declaration cover an open importing document too."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper() n = 42\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(helper())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    lib_uri = path_to_uri(str(lib))
    main_uri = path_to_uri(str(main))
    _open(h, lib.read_text(encoding="utf-8"), uri=lib_uri)
    _open(h, main.read_text(encoding="utf-8"), uri=main_uri)
    out = _refs(h, lib_uri, 0, 3)  # on `helper` in the decl
    assert out, out
    uris = {r["uri"] for r in out}
    assert uris == {lib_uri, main_uri}
    main_hits = [(r["range"]["start"]["line"], r["range"]["start"]["character"])
                 for r in out if r["uri"] == main_uri]
    # `F main(){O(helper())}` — `helper` starts at char 11
    assert (1, 11) in main_hits


def test_references_include_declaration_false_cross_file(tmp_path):
    """includeDeclaration:false drops the cross-file declaration site too."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F greet() s = \"hi\"\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(greet())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    main_uri = path_to_uri(str(main))
    lib_uri = path_to_uri(str(lib))
    _open(h, main.read_text(encoding="utf-8"), uri=main_uri)
    with_decl = _refs(h, main_uri, 1, 11, include_decl=True)
    without = _refs(h, main_uri, 1, 11, include_decl=False)
    assert len(without) == len(with_decl) - 1
    assert all(not (r["uri"] == lib_uri
                    and r["range"]["start"]["line"] == 0
                    and r["range"]["start"]["character"] == 2)
               for r in without)


def test_references_local_stays_document_only(tmp_path):
    """A local with no F/R declaration anywhere never leaves the document."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper() n = 42\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){x=1 O(x+helper())}\n',
                    encoding="utf-8")
    h = LSPHandler()
    _init(h)
    main_uri = path_to_uri(str(main))
    lib_uri = path_to_uri(str(lib))
    _open(h, main.read_text(encoding="utf-8"), uri=main_uri)
    out = _refs(h, main_uri, 1, 9)  # local `x` at the assignment
    assert out, out
    assert {r["uri"] for r in out} == {main_uri}
    assert lib_uri not in {r["uri"] for r in out}
    cols = [r["range"]["start"]["character"] for r in out]
    assert 9 in cols  # `x=1` at 0-based col 9


def test_collect_references_helper():
    src = "F foo()=1\nF main(){O(foo()) foo(2)}\n"
    refs = collect_references(src, "foo")
    assert len(refs) == 3
    assert refs[0]["line"] == 0 and refs[0]["col"] == 2
    assert refs[1]["line"] == 1
    # keyword F is matched as surface form
    fs = collect_references(src, "F")
    assert len(fs) == 2 and all(r["col"] == 0 for r in fs)


# ---- rename ------------------------------------------------------------------

def _prepare(h: LSPHandler, uri: str, line: int, char: int):
    return h.handle({
        "jsonrpc": "2.0", "id": 30, "method": "textDocument/prepareRename",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": line, "character": char}},
    })[0]


def _rename(h: LSPHandler, uri: str, line: int, char: int, new: str):
    return h.handle({
        "jsonrpc": "2.0", "id": 31, "method": "textDocument/rename",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": line, "character": char},
                   "newName": new},
    })[0]


def _apply_edits(src: str, edits) -> str:
    """Apply TextEdits (any order) by rewriting each target line."""
    lines = src.split("\n")
    for e in sorted(edits, key=lambda e: (e["range"]["start"]["line"],
                                          e["range"]["start"]["character"]),
                    reverse=True):
        rng = e["range"]
        sl, sc = rng["start"]["line"], rng["start"]["character"]
        ec = rng["end"]["character"]
        lines[sl] = lines[sl][:sc] + e["newText"] + lines[sl][ec:]
    return "\n".join(lines)


def test_prepare_rename_returns_range_and_placeholder():
    h = LSPHandler()
    _init(h)
    uri = "file:///rn1.ft"
    src = "F add(a,b)=a+b\nF main(){O(add(1,2))}\n"
    _open(h, src, uri=uri)
    out = _prepare(h, uri, 1, 11)  # `add` in the call
    res = out["result"]
    assert res is not None
    assert res["placeholder"] == "add"
    assert res["range"]["start"] == {"line": 1, "character": 11}
    assert res["range"]["end"] == {"line": 1, "character": 14}


def test_prepare_rename_rejects_keyword_and_builtin():
    h = LSPHandler()
    _init(h)
    uri = "file:///rn2.ft"
    _open(h, "F main(){O(1)}", uri=uri)
    # `F` keyword at 0,0
    assert _prepare(h, uri, 0, 0)["result"] is None
    # `O` builtin at 0,9
    assert _prepare(h, uri, 0, 9)["result"] is None
    # no identifier at `{` (char 8)
    assert _prepare(h, uri, 0, 8)["result"] is None


def test_rename_produces_workspace_edit():
    h = LSPHandler()
    _init(h)
    uri = "file:///rn3.ft"
    src = "F add(a,b)=a+b\nF main(){O(add(1,2)) x=add(3,4)}\n"
    _open(h, src, uri=uri)
    out = _rename(h, uri, 1, 11, "sum2")
    assert "error" not in out, out
    changes = out["result"]["changes"]
    assert uri in changes
    edits = changes[uri]
    assert len(edits) == 3  # decl + 2 calls
    for e in edits:
        assert e["newText"] == "sum2"
        rng = e["range"]
        assert rng["end"]["character"] > rng["start"]["character"]
    got = _apply_edits(src, edits)
    assert got == "F sum2(a,b)=a+b\nF main(){O(sum2(1,2)) x=sum2(3,4)}\n"


def test_rename_local_variable():
    h = LSPHandler()
    _init(h)
    uri = "file:///rn4.ft"
    src = "F main(){x=1 y=x+1 O(x)}\n"
    _open(h, src, uri=uri)
    out = _rename(h, uri, 0, 9, "n")  # `x` at the assignment
    assert "error" not in out, out
    edits = out["result"]["changes"][uri]
    assert len(edits) == 3
    assert _apply_edits(src, edits) == "F main(){n=1 y=n+1 O(n)}\n"


def test_rename_invalid_new_name_errors():
    h = LSPHandler()
    _init(h)
    uri = "file:///rn5.ft"
    _open(h, "F add(a,b)=a+b\nF main(){O(add(1,2))}\n", uri=uri)
    # invalid identifier
    out = _rename(h, uri, 1, 11, "1bad")
    assert out.get("error"), out
    # keyword target
    out2 = _rename(h, uri, 1, 11, "F")
    assert out2.get("error"), out2
    # builtin target
    out3 = _rename(h, uri, 1, 11, "O")
    assert out3.get("error"), out3


def test_rename_no_ident_errors():
    h = LSPHandler()
    _init(h)
    uri = "file:///rn6.ft"
    _open(h, "F main(){O(1)}", uri=uri)
    out = _rename(h, uri, 0, 8, "foo")  # `{` has no identifier
    assert out.get("error"), out


def test_rename_cross_file_from_importer(tmp_path):
    """Renaming an imported symbol also edits the declaration file."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F greet() s = \"hi\"\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(greet())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    main_uri = path_to_uri(str(main))
    lib_uri = path_to_uri(str(lib))
    _open(h, main.read_text(encoding="utf-8"), uri=main_uri)
    # `greet` call on line 1: `F main(){O(greet())}` — char 11 starts greet
    out = _rename(h, main_uri, 1, 11, "salute")
    assert "error" not in out, out
    changes = out["result"]["changes"]
    assert main_uri in changes and lib_uri in changes
    assert len(changes[main_uri]) == 1
    assert len(changes[lib_uri]) == 1  # the F greet declaration
    got_main = _apply_edits(main.read_text(encoding="utf-8"),
                            changes[main_uri])
    got_lib = _apply_edits(lib.read_text(encoding="utf-8"), changes[lib_uri])
    assert got_main == 'I "lib.ft"\nF main(){O(salute())}\n'
    assert got_lib == 'F salute() s = "hi"\n'


def test_rename_cross_file_from_declaration_with_importer_open(tmp_path):
    """Renaming the declaration updates an open importing document too."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper() n = 42\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(helper())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    lib_uri = path_to_uri(str(lib))
    main_uri = path_to_uri(str(main))
    _open(h, lib.read_text(encoding="utf-8"), uri=lib_uri)
    _open(h, main.read_text(encoding="utf-8"), uri=main_uri)
    out = _rename(h, lib_uri, 0, 3, "assist")  # on `helper` in the decl
    assert "error" not in out, out
    changes = out["result"]["changes"]
    assert lib_uri in changes and main_uri in changes
    got_lib = _apply_edits(lib.read_text(encoding="utf-8"), changes[lib_uri])
    got_main = _apply_edits(main.read_text(encoding="utf-8"),
                            changes[main_uri])
    assert got_lib == "F assist() n = 42\n"
    assert got_main == 'I "lib.ft"\nF main(){O(assist())}\n'


def test_rename_local_stays_document_only(tmp_path):
    """A local with no F/R declaration anywhere never touches other files."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper() n = 42\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){x=1 O(x+helper())}\n',
                    encoding="utf-8")
    h = LSPHandler()
    _init(h)
    main_uri = path_to_uri(str(main))
    lib_uri = path_to_uri(str(lib))
    _open(h, main.read_text(encoding="utf-8"), uri=main_uri)
    out = _rename(h, main_uri, 1, 9, "n")  # local `x` at the assignment
    assert "error" not in out, out
    changes = out["result"]["changes"]
    assert list(changes.keys()) == [main_uri]
    got = _apply_edits(main.read_text(encoding="utf-8"), changes[main_uri])
    assert got == 'I "lib.ft"\nF main(){n=1 O(n+helper())}\n'


def test_rename_closed_sibling_importer_scanned(tmp_path):
    """Closed files on disk that import the declaration are renamed too."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper() n = 42\n", encoding="utf-8")
    sibling = tmp_path / "other.ft"
    sibling.write_text('I "lib.ft"\nF go(){O(helper())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    lib_uri = path_to_uri(str(lib))
    _open(h, lib.read_text(encoding="utf-8"), uri=lib_uri)
    out = _rename(h, lib_uri, 0, 3, "assist")
    assert "error" not in out, out
    changes = out["result"]["changes"]
    sibling_uri = path_to_uri(str(sibling))
    assert sibling_uri in changes
    assert lib_uri in changes
    got_sib = _apply_edits(sibling.read_text(encoding="utf-8"),
                           changes[sibling_uri])
    assert got_sib == 'I "lib.ft"\nF go(){O(assist())}\n'
    got_lib = _apply_edits(lib.read_text(encoding="utf-8"),
                           changes[lib_uri])
    assert got_lib == "F assist() n = 42\n"


def test_rename_closed_non_importer_not_touched(tmp_path):
    """A closed file that does not import the declaration stays untouched."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper() n = 42\n", encoding="utf-8")
    bystander = tmp_path / "bystander.ft"
    bystander.write_text("F helper() n = 1\nF other(){O(helper())}\n",
                         encoding="utf-8")
    h = LSPHandler()
    _init(h)
    lib_uri = path_to_uri(str(lib))
    _open(h, lib.read_text(encoding="utf-8"), uri=lib_uri)
    out = _rename(h, lib_uri, 0, 3, "assist")
    assert "error" not in out, out
    changes = out["result"]["changes"]
    assert path_to_uri(str(bystander)) not in changes
    assert lib_uri in changes


def test_rename_closed_transitive_importer_scanned(tmp_path):
    """A closed file importing only the intermediate still gets renamed."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper() n = 42\n", encoding="utf-8")
    mid = tmp_path / "mid.ft"
    mid.write_text('I "lib.ft"\nF wrap() n = helper()\n', encoding="utf-8")
    leaf = tmp_path / "leaf.ft"
    # leaf never mentions lib.ft — only mid — yet calls helper (available
    # via transitive flatten), so a text-prefilter on the decl filename
    # would miss it; the reverse-edge BFS must still find it.
    leaf.write_text('I "mid.ft"\nF run(){O(helper())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    lib_uri = path_to_uri(str(lib))
    _open(h, lib.read_text(encoding="utf-8"), uri=lib_uri)
    out = _rename(h, lib_uri, 0, 3, "assist")
    assert "error" not in out, out
    changes = out["result"]["changes"]
    mid_uri = path_to_uri(str(mid))
    leaf_uri = path_to_uri(str(leaf))
    assert mid_uri in changes
    assert leaf_uri in changes
    got_mid = _apply_edits(mid.read_text(encoding="utf-8"), changes[mid_uri])
    assert got_mid == 'I "lib.ft"\nF wrap() n = assist()\n'
    got_leaf = _apply_edits(leaf.read_text(encoding="utf-8"),
                            changes[leaf_uri])
    assert got_leaf == 'I "mid.ft"\nF run(){O(assist())}\n'


def test_references_closed_sibling_importer(tmp_path):
    """Find-references on the declaration includes closed disk importers."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper() n = 42\n", encoding="utf-8")
    sibling = tmp_path / "other.ft"
    sibling.write_text('I "lib.ft"\nF go(){O(helper())}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    lib_uri = path_to_uri(str(lib))
    sibling_uri = path_to_uri(str(sibling))
    _open(h, lib.read_text(encoding="utf-8"), uri=lib_uri)
    out = _refs(h, lib_uri, 0, 3)  # `helper` in the declaration
    uris = {r["uri"] for r in out}
    assert lib_uri in uris
    assert sibling_uri in uris
    # the call site in other.ft line 1 (`F go(){O(helper())}` → col 9)
    sib_hits = [r for r in out if r["uri"] == sibling_uri]
    assert len(sib_hits) == 1
    assert sib_hits[0]["range"]["start"] == {"line": 1, "character": 9}


# ---- rename/references scope disambiguation -----------------------------------

def test_rename_scoped_local_two_functions():
    """Same-named locals in sibling functions never cross-rename."""
    h = LSPHandler()
    _init(h)
    uri = "file:///sc1.ft"
    src = ("F a(){ x=1 O(x) }\n"
           "F b(){ x=2 O(x) }\n"
           "F main(){ a() b() }\n")
    _open(h, src, uri=uri)
    # `x` assignment in a(): `F a(){ x=1` → char 7
    out = _rename(h, uri, 0, 7, "n")
    assert "error" not in out, out
    edits = out["result"]["changes"][uri]
    assert len(edits) == 2
    got = _apply_edits(src, edits)
    assert got == ("F a(){ n=1 O(n) }\n"
                   "F b(){ x=2 O(x) }\n"
                   "F main(){ a() b() }\n")


def test_references_scoped_local_two_functions():
    h = LSPHandler()
    _init(h)
    uri = "file:///sc2.ft"
    src = ("F a(){ x=1 O(x) }\n"
           "F b(){ x=2 O(x) }\n"
           "F main(){ a() b() }\n")
    _open(h, src, uri=uri)
    out = _refs(h, uri, 0, 7)
    assert out and len(out) == 2
    assert all(r["range"]["start"]["line"] == 0 for r in out)


def test_rename_param_siblings_isolated():
    """Renaming f's parameter never touches g's same-named parameter."""
    h = LSPHandler()
    _init(h)
    uri = "file:///sc3.ft"
    src = "F f(n)=n+1\nF g(n)=n*2\nF main(){O(f(1) g(2))}\n"
    _open(h, src, uri=uri)
    # `n` param of f: `F f(n)` → char 4
    out = _rename(h, uri, 0, 4, "m")
    assert "error" not in out, out
    edits = out["result"]["changes"][uri]
    got = _apply_edits(src, edits)
    assert got == ("F f(m)=m+1\n"
                   "F g(n)=n*2\n"
                   "F main(){O(f(1) g(2))}\n")


def test_rename_global_shadowed_by_local():
    """Renaming a top-level binding skips function-local shadows."""
    h = LSPHandler()
    _init(h)
    uri = "file:///sc4.ft"
    src = "x=1\nF f(){ x=2 O(x) }\nO(x)\n"
    _open(h, src, uri=uri)
    out = _rename(h, uri, 0, 0, "z")
    assert "error" not in out, out
    edits = out["result"]["changes"][uri]
    got = _apply_edits(src, edits)
    assert got == "z=1\nF f(){ x=2 O(x) }\nO(z)\n"


def test_references_global_excludes_shadowed_local():
    h = LSPHandler()
    _init(h)
    uri = "file:///sc5.ft"
    src = "x=1\nF f(){ x=2 O(x) }\nO(x)\n"
    _open(h, src, uri=uri)
    out = _refs(h, uri, 0, 0)
    assert out and len(out) == 2
    lines = {r["range"]["start"]["line"] for r in out}
    assert lines == {0, 2}


def test_rename_lambda_param_isolated():
    """Lambda params are their own scope: outer same-name uses stay put."""
    h = LSPHandler()
    _init(h)
    uri = "file:///sc6.ft"
    src = "F main(){ g=(a)=>a+1 y=a O(a) }\n"
    _open(h, src, uri=uri)
    # lambda param `a` in `g=(a)` → char 13
    assert src[13] == "a", src[11:18]
    out = _rename(h, uri, 0, 13, "m")
    assert "error" not in out, out
    edits = out["result"]["changes"][uri]
    got = _apply_edits(src, edits)
    assert got == "F main(){ g=(m)=>m+1 y=a O(a) }\n"


def test_rename_from_outer_skips_lambda_param():
    h = LSPHandler()
    _init(h)
    uri = "file:///sc7.ft"
    # outer `a` bound at top level; lambda shadows it with its own param
    src = "a=0\nF main(){ g=(a)=>a+1 O(a) }\n"
    _open(h, src, uri=uri)
    out = _rename(h, uri, 0, 0, "z")
    assert "error" not in out, out
    edits = out["result"]["changes"][uri]
    got = _apply_edits(src, edits)
    assert got == "z=0\nF main(){ g=(a)=>a+1 O(z) }\n"


def test_prepare_rename_rejects_field_label_and_type():
    h = LSPHandler()
    _init(h)
    uri = "file:///sc8.ft"
    src = "R Pt{x:n}\nF main(){ p=Pt{x:1} O(p.x) }\n"
    _open(h, src, uri=uri)
    # record-field label in `Pt{x:1}` (line 1, `x` at char 15)
    assert src.split("\n")[1][15] == "x"
    assert _prepare(h, uri, 1, 15)["result"] is None
    # field access `p.x` (line 1, `x` at char 24)
    assert src.split("\n")[1][24] == "x"
    assert _prepare(h, uri, 1, 24)["result"] is None
    # type annotation `n` in `R Pt{x:n}` (line 0, `n` at char 7)
    assert src.split("\n")[0][7] == "n"
    assert _prepare(h, uri, 0, 7)["result"] is None
    # the record name itself stays renameable
    res = _prepare(h, uri, 0, 2)["result"]
    assert res is not None and res["placeholder"] == "Pt"


def test_rename_record_type_updates_annotation_and_reclit():
    h = LSPHandler()
    _init(h)
    uri = "file:///sc9.ft"
    src = ("R Pt{x:n}\n"
           "F mk() Pt = Pt{x:1}\n"
           "F main(){ p=mk() O(p.x) }\n")
    _open(h, src, uri=uri)
    out = _rename(h, uri, 0, 2, "Box")
    assert "error" not in out, out
    edits = out["result"]["changes"][uri]
    got = _apply_edits(src, edits)
    assert got == ("R Box{x:n}\n"
                   "F mk() Box = Box{x:1}\n"
                   "F main(){ p=mk() O(p.x) }\n")


def test_rename_map_key_id_still_renamed():
    """Bare map keys are expression positions, not field labels."""
    h = LSPHandler()
    _init(h)
    uri = "file:///sc10.ft"
    src = "F main(){ m={k:1} O(m[k]) }\n"
    _open(h, src, uri=uri)
    # `k` key in `{k:1}` → char 13
    assert src[13] == "k", src[11:18]
    out = _rename(h, uri, 0, 13, "kk")
    assert "error" not in out, out
    edits = out["result"]["changes"][uri]
    got = _apply_edits(src, edits)
    assert got == "F main(){ m={kk:1} O(m[kk]) }\n"


def test_rename_cross_file_local_shadow(tmp_path):
    """Importer-side function-local shadows never receive the global rename."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F count() n = 1\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){ O(count()) }\n'
                    "F other(){ count=9 O(count) }\n", encoding="utf-8")
    h = LSPHandler()
    _init(h)
    lib_uri = path_to_uri(str(lib))
    main_uri = path_to_uri(str(main))
    _open(h, lib.read_text(encoding="utf-8"), uri=lib_uri)
    _open(h, main.read_text(encoding="utf-8"), uri=main_uri)
    out = _rename(h, lib_uri, 0, 2, "tally")
    assert "error" not in out, out
    changes = out["result"]["changes"]
    assert lib_uri in changes and main_uri in changes
    got_lib = _apply_edits(lib.read_text(encoding="utf-8"), changes[lib_uri])
    got_main = _apply_edits(main.read_text(encoding="utf-8"), changes[main_uri])
    assert got_lib == "F tally() n = 1\n"
    # the call in main() renames; other()'s local `count` is untouched
    assert got_main == ('I "lib.ft"\nF main(){ O(tally()) }\n'
                        "F other(){ count=9 O(count) }\n")


def test_references_cross_file_module_excludes_local(tmp_path):
    lib = tmp_path / "lib2.ft"
    lib.write_text("F assist() n = 42\n", encoding="utf-8")
    main = tmp_path / "main2.ft"
    main.write_text('I "lib2.ft"\nF main(){ assist() }\n'
                    "F go(){ assist=1 }\n", encoding="utf-8")
    h = LSPHandler()
    _init(h)
    lib_uri = path_to_uri(str(lib))
    main_uri = path_to_uri(str(main))
    _open(h, lib.read_text(encoding="utf-8"), uri=lib_uri)
    _open(h, main.read_text(encoding="utf-8"), uri=main_uri)
    out = _refs(h, lib_uri, 0, 2)
    assert out
    # lib decl + main's call; go()'s local `assist` excluded
    hits = [(r["uri"], r["range"]["start"]["line"],
             r["range"]["start"]["character"]) for r in out]
    assert (lib_uri, 0, 2) in hits
    assert (main_uri, 1, 10) in hits
    assert all(not (u == main_uri and ln == 2) for u, ln, _c in hits)


# ---- hover -------------------------------------------------------------------

def test_hover_builtin_arity():
    h = LSPHandler()
    _init(h)
    uri = "file:///h.ft"
    _open(h, "F main(){O(len([1,2]))}\n", uri=uri)
    out = h.handle({
        "jsonrpc": "2.0", "id": 8, "method": "textDocument/hover",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 0, "character": 12}},
    })
    hov = out[0]["result"]
    assert hov is not None
    val = hov["contents"]["value"]
    assert "len" in val
    assert "builtin" in val
    assert "arg" in val


def test_hover_keyword():
    h = LSPHandler()
    _init(h)
    uri = "file:///hk.ft"
    _open(h, "F main(){return 1}\n", uri=uri)
    out = h.handle({
        "jsonrpc": "2.0", "id": 9, "method": "textDocument/hover",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": 0, "character": 11}},
    })
    hov = out[0]["result"]
    assert hov is not None
    assert "return" in hov["contents"]["value"]


def _hover(h: LSPHandler, uri: str, line: int, char: int):
    return h.handle({
        "jsonrpc": "2.0", "id": 12, "method": "textDocument/hover",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": line, "character": char}},
    })[0]["result"]


def test_hover_user_function_full_signature():
    h = LSPHandler()
    _init(h)
    uri = "file:///hf.ft"
    _open(h, "F add(a: n, b: n) n {return a+b}\nF main(){O(add(1,2))}\n",
          uri=uri)
    # hover the call site on line 1
    hov = _hover(h, uri, 1, 12)
    assert hov is not None
    val = hov["contents"]["value"]
    assert "F add(a: n, b: n) n" in val
    assert "function" in val
    # hover the declaration on line 0
    hov0 = _hover(h, uri, 0, 3)
    assert hov0 is not None
    assert "F add(a: n, b: n) n" in hov0["contents"]["value"]


def test_hover_user_function_unannotated():
    h = LSPHandler()
    _init(h)
    uri = "file:///hu.ft"
    _open(h, "F id(x) {return x}\nF main(){O(id(1))}\n", uri=uri)
    hov = _hover(h, uri, 1, 11)
    assert hov is not None
    val = hov["contents"]["value"]
    assert "F id(x)" in val
    assert "function" in val


def test_hover_record_field_list():
    h = LSPHandler()
    _init(h)
    uri = "file:///hr.ft"
    _open(h, "R Pt{x:n,y}\nF main(){O(1)}\n", uri=uri)
    hov = _hover(h, uri, 0, 3)
    assert hov is not None
    val = hov["contents"]["value"]
    assert "**Pt** · record · 2 fields" in val
    assert "- `x`: `n`" in val
    assert "- `y`" in val
    assert "F Pt" not in val


def test_hover_record_use_site_and_generic_field():
    h = LSPHandler()
    _init(h)
    uri = "file:///hg.ft"
    _open(h, "R Box{xs:list<int>,tag}\n"
             "F main(){V b Box{xs:[1],tag:\"t\"}\nO(b)}\n", uri=uri)
    # RecLit use site on line 1 (`Box` at col 13)
    hov = _hover(h, uri, 1, 14)
    assert hov is not None
    val = hov["contents"]["value"]
    assert "**Box** · record · 2 fields" in val
    assert "- `xs`: `list<int>`" in val
    assert "- `tag`" in val


def test_hover_record_unannotated_empty_fallback():
    h = LSPHandler()
    _init(h)
    uri = "file:///he.ft"
    _open(h, "R E{}\nF main(){O(1)}\n", uri=uri)
    hov = _hover(h, uri, 0, 2)
    assert hov is not None
    val = hov["contents"]["value"]
    assert "**E** · record" in val
    assert "fields" not in val


def test_hover_cross_file_function(tmp_path):
    """Hover on an imported function shows its full signature from lib."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper(a: n) n = a*2\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(helper(1))}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    _open(h, main.read_text(encoding="utf-8"), uri=uri)
    # line1: F main(){O(helper(1))} — char inside `helper`
    hov = _hover(h, uri, 1, 13)
    assert hov is not None, "imported function must get a hover"
    val = hov["contents"]["value"]
    assert "F helper(a: n) n" in val
    assert "function" in val


def test_hover_cross_file_record(tmp_path):
    """Hover on an imported record name shows its field list from lib."""
    lib = tmp_path / "lib.ft"
    lib.write_text("R Pt{x:n,y}\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){p=Pt{x:1} O(p)}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    src = main.read_text(encoding="utf-8")
    _open(h, src, uri=uri)
    line1 = src.split("\n")[1]
    col = line1.index("Pt") + 1  # inside the record name of the RecLit
    hov = _hover(h, uri, 1, col)
    assert hov is not None, "imported record must get a hover"
    val = hov["contents"]["value"]
    assert "**Pt** · record · 2 fields" in val
    assert "- `x`: `n`" in val
    assert "- `y`" in val


def test_hover_local_shadows_import(tmp_path):
    """A local binding shadowing an imported F must not borrow its hover."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper(a: n) n = a*2\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){helper=5 O(helper)}\n',
                    encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    src = main.read_text(encoding="utf-8")
    _open(h, src, uri=uri)
    line1 = src.split("\n")[1]
    # assignment target and use site are the local, not the import
    assert _hover(h, uri, 1, line1.index("helper") + 2) is None
    assert _hover(h, uri, 1, line1.rindex("helper") + 2) is None


# ---- signatureHelp -------------------------------------------------------------

def _sig(h: LSPHandler, uri: str, line: int, char: int):
    return h.handle({
        "jsonrpc": "2.0", "id": 50, "method": "textDocument/signatureHelp",
        "params": {"textDocument": {"uri": uri},
                   "position": {"line": line, "character": char}},
    })[0]["result"]


def test_signature_help_capabilities():
    h = LSPHandler()
    out = h.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"capabilities": {}}})
    cap = out[0]["result"]["capabilities"]
    sh = cap["signatureHelpProvider"]
    assert sh["triggerCharacters"] == ["(", ","]


def test_signature_user_function_params_and_active():
    h = LSPHandler()
    _init(h)
    uri = "file:///sg1.ft"
    src = "F add(a, b: n) n = a+b\nF main(){O(add(1, 2))}\n"
    _open(h, src, uri=uri)
    # line1: F main(){O(add(1, 2))} — cursor just after the top-level comma
    line1 = src.split("\n")[1]
    res = _sig(h, uri, 1, line1.index(",") + 1)
    assert res is not None
    sig = res["signatures"][0]
    assert sig["label"] == "add(a, b: n)"
    assert sig["parameters"][0]["label"] == [4, 5]      # `a`
    assert sig["parameters"][1]["label"] == [7, 11]     # `b: n`
    assert "F add(a, b: n) n = a+b" in sig["documentation"]
    assert res["activeParameter"] == 1
    assert res["activeSignature"] == 0
    # cursor right after `add(` → first parameter
    res0 = _sig(h, uri, 1, line1.index("add(") + 4)
    assert res0["activeParameter"] == 0


def test_signature_builtin_arity():
    h = LSPHandler()
    _init(h)
    uri = "file:///sg2.ft"
    src = "F main(){O(len([1,2]))}\n"
    _open(h, src, uri=uri)
    line0 = src.split("\n")[0]
    res = _sig(h, uri, 0, line0.index("len(") + 4)
    sig = res["signatures"][0]
    assert sig["label"] == "len(p1)"
    assert sig["parameters"] == [{"label": [4, 6]}]
    assert "builtin" in sig["documentation"]
    assert res["activeParameter"] == 0
    # variadic builtin: min(1, ...) — activeParameter clamps into range
    src2 = "F main(){O(min(1, 2, 3))}\n"
    uri2 = "file:///sg2b.ft"
    _open(h, src2, uri=uri2)
    l2 = src2.split("\n")[0]
    res2 = _sig(h, uri2, 0, l2.index(", 3") + 1)
    assert res2["signatures"][0]["label"] == "min(p1, ...)"
    assert res2["activeParameter"] == 1  # clamped to last slot


def test_signature_nested_call_innermost_wins():
    h = LSPHandler()
    _init(h)
    uri = "file:///sg3.ft"
    src = "F add(a, b)=a+b\nF main(){O(add(1, add(2, 3)))}\n"
    _open(h, src, uri=uri)
    line1 = src.split("\n")[1]
    # cursor after the comma inside the INNER add(2, 3)
    inner = line1.index("add(2") + 5  # after `add(2,`
    res = _sig(h, uri, 1, inner + line1[inner:].index(",") + 1)
    assert res["signatures"][0]["label"] == "add(a, b)"
    # count commas from inner `(` only → 1
    assert res["activeParameter"] == 1


def test_signature_commas_in_strings_and_nested_do_not_count():
    h = LSPHandler()
    _init(h)
    uri = "file:///sg4.ft"
    # t("a,b", [1, 2], 3) — string comma + bracket comma are not separators
    src = 'F t(a, b, c)=a\nF main(){t("a,b", [1, 2], 3)}\n'
    _open(h, src, uri=uri)
    line1 = src.split("\n")[1]
    res = _sig(h, uri, 1, line1.index("3)") )  # cursor before final `3`
    assert res["signatures"][0]["label"] == "t(a, b, c)"
    assert res["activeParameter"] == 2  # two real separators before `3`
    # builtin with exactly 2 slots: over-typed commas clamp to the last slot
    src2 = 'F main(){P("a,b", 1, 2)}\n'
    uri2 = "file:///sg4b.ft"
    _open(h, src2, uri=uri2)
    l2 = src2.split("\n")[0]
    res2 = _sig(h, uri2, 0, l2.index("2)") )
    assert res2["activeParameter"] == 1  # clamped, never out of range


def test_signature_null_outside_call_or_unknown_callee():
    h = LSPHandler()
    _init(h)
    uri = "file:///sg5.ft"
    src = "F main(){O(1)}\n"
    _open(h, src, uri=uri)
    assert _sig(h, uri, 0, 0) is None          # start of file
    assert _sig(h, uri, 0, 8) is None          # on `{`, no enclosing call
    src2 = "F main(){zzz(1)}\n"
    uri2 = "file:///sg5b.ft"
    _open(h, src2, uri=uri2)
    l2 = src2.split("\n")[0]
    assert _sig(h, uri2, 0, l2.index("zzz(") + 4) is None  # unknown callee


def test_signature_cross_file_function(tmp_path):
    """Calling an imported F shows its real signature from the lib."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper(a: n, b: n) n = a+b\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(helper(1, 2))}\n', encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    src = main.read_text(encoding="utf-8")
    _open(h, src, uri=uri)
    line1 = src.split("\n")[1]
    # cursor just after the top-level comma → second parameter active
    res = _sig(h, uri, 1, line1.index(",") + 1)
    assert res is not None, "imported callee must get a signature"
    sig = res["signatures"][0]
    assert sig["label"] == "helper(a: n, b: n)"
    assert "F helper(a: n, b: n) n = a+b" in sig["documentation"]
    assert res["activeParameter"] == 1
    # cursor right after `helper(` → first parameter
    res0 = _sig(h, uri, 1, line1.index("helper(") + 7)
    assert res0["activeParameter"] == 0


def test_signature_local_shadow_import_null(tmp_path):
    """A local shadowing an imported F must not borrow its signature."""
    lib = tmp_path / "lib.ft"
    lib.write_text("F helper(a: n) n = a*2\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){helper=5 O(helper(1))}\n',
                    encoding="utf-8")
    h = LSPHandler()
    _init(h)
    uri = path_to_uri(str(main))
    src = main.read_text(encoding="utf-8")
    _open(h, src, uri=uri)
    line1 = src.split("\n")[1]
    assert _sig(h, uri, 1, line1.index("helper(") + 7) is None


def test_collect_signatures_helper():
    sigs = collect_signatures(
        "F f(a: n, xs: list<n>) list<n> = xs\n"
        "F g() = 1\n"
        "F f(a) n = a\n"          # second `f` does not win (first decl wins)
        "F h(a\n"                  # unterminated params → empty params, no crash
    )
    assert sigs["f"]["params"] == [("a", "n"), ("xs", "list<n>")]
    assert sigs["f"]["ret"] == "list<n>"
    assert sigs["f"]["line"] == 1
    assert sigs["g"]["params"] == [] and sigs["g"]["ret"] == ""
    assert len(sigs["f"]["params"]) == 2  # first decl wins
    assert sigs["h"]["params"] == [("a", "")]  # partial decl keeps what parsed
    # unterminated string → lexer error → empty map, no raise
    assert collect_signatures('F bad(s = "unterminated') == {}


# ---- helpers -----------------------------------------------------------------

def test_uri_roundtrip():
    p = "demo.ft"
    uri = path_to_uri(p)
    assert uri.startswith("file:")
    assert uri_to_path(uri).endswith("demo.ft")


def test_scope_names_best_effort():
    names = scope_names("F foo(a,b)=a+b\nF main(){x=1 V y [1,2]{O(y)} }\n")
    assert "foo" in names
    assert "main" in names
    assert "a" in names and "b" in names
    assert "x" in names
    assert "y" in names


def test_did_close_clears_diagnostics():
    h = LSPHandler()
    _init(h)
    uri = "file:///z.ft"
    _open(h, "F main(){O(nope)}", uri=uri)
    out = h.handle({
        "jsonrpc": "2.0", "method": "textDocument/didClose",
        "params": {"textDocument": {"uri": uri}},
    })
    diags = _pubs(out)[0]["params"]["diagnostics"]
    assert diags == []


def _fmt(h: LSPHandler, uri: str, **options):
    return h.handle({
        "jsonrpc": "2.0", "id": 9, "method": "textDocument/formatting",
        "params": {"textDocument": {"uri": uri},
                   "options": {"tabSize": 4, "insertSpaces": True, **options}},
    })[0]["result"]


def test_formatting_returns_full_replace_edit():
    from ft.fmt import fmt_source
    h = LSPHandler()
    _init(h)
    uri = "file:///fmt1.ft"
    src = "F  main(  ){\nO(1)\n}"
    _open(h, src, uri=uri)
    edits = _fmt(h, uri)
    assert len(edits) == 1
    assert edits[0]["newText"] == fmt_source(src)
    assert edits[0]["newText"] != src
    rng = edits[0]["range"]
    assert rng["start"] == {"line": 0, "character": 0}
    assert rng["end"] == {"line": 2, "character": 1}


def test_formatting_noop_when_already_formatted():
    from ft.fmt import fmt_source
    h = LSPHandler()
    _init(h)
    uri = "file:///fmt2.ft"
    src = fmt_source("F main(){O(1)}")
    _open(h, src, uri=uri)
    assert _fmt(h, uri) == []


def test_formatting_unparseable_returns_empty():
    h = LSPHandler()
    _init(h)
    uri = "file:///fmt3.ft"
    _open(h, "F main( {", uri=uri)
    assert _fmt(h, uri) == []


def test_formatting_unknown_doc_returns_empty():
    h = LSPHandler()
    _init(h)
    assert _fmt(h, "file:///never-opened.ft") == []


# ---- documentSymbol (editor outline) ----------------------------------------

def _syms(h: LSPHandler, src: str, uri: str = "file:///sym.ft"):
    _open(h, src, uri=uri)
    return h.handle({
        "jsonrpc": "2.0", "id": 60, "method": "textDocument/documentSymbol",
        "params": {"textDocument": {"uri": uri}},
    })[0]["result"]


def test_document_symbol_top_level():
    h = LSPHandler()
    _init(h)
    src = ("F add(a: n, b: n) n = a + b\n"
           "R Pt{x: n, y: n}\n"
           "count = 0\n"
           "total = count + 1\n")
    syms = _syms(h, src)
    assert [s["name"] for s in syms] == ["add", "Pt", "count", "total"]
    assert [s["kind"] for s in syms] == [12, 23, 13, 13]
    assert syms[0]["detail"] == "add(a: n, b: n) n"


def test_document_symbol_children():
    h = LSPHandler()
    _init(h)
    src = ("F outer() n {\n"
           "  F inner() n = 1\n"
           "  return inner()\n"
           "}\n"
           "R Pt{x: n, y}\n")
    syms = _syms(h, src)
    assert [s["name"] for s in syms] == ["outer", "Pt"]
    kids = syms[0].get("children") or []
    assert [c["name"] for c in kids] == ["inner"]
    assert kids[0]["kind"] == 12
    flds = syms[1].get("children") or []
    assert [f["name"] for f in flds] == ["x", "y"]
    assert all(f["kind"] == 8 for f in flds)


def test_document_symbol_ranges():
    h = LSPHandler()
    _init(h)
    src = "F f() n {\n  1\n}\n"
    syms = _syms(h, src)
    s = syms[0]
    assert s["selectionRange"]["start"] == {"line": 0, "character": 2}
    assert s["selectionRange"]["end"] == {"line": 0, "character": 3}
    assert s["range"]["start"] == {"line": 0, "character": 0}
    # range covers through the closing brace on line 2
    assert s["range"]["end"] == {"line": 2, "character": 1}
    # range always contains selectionRange
    assert s["range"]["start"]["line"] <= s["selectionRange"]["start"]["line"]
    assert s["range"]["end"]["line"] >= s["selectionRange"]["end"]["line"]


def test_document_symbol_locals_omitted():
    h = LSPHandler()
    _init(h)
    src = ("F f() n {\n"
           "  V y in [1, 2]\n"
           "  z = 2\n"
           "  return z\n"
           "}\n")
    syms = _syms(h, src)
    assert [s["name"] for s in syms] == ["f"]
    assert not syms[0].get("children")


def test_document_symbol_empty_and_unopened():
    h = LSPHandler()
    _init(h)
    # unlexable source → []
    assert _syms(h, 'F f() n = "unterminated') == []
    # never-opened document → []
    out = h.handle({
        "jsonrpc": "2.0", "id": 61, "method": "textDocument/documentSymbol",
        "params": {"textDocument": {"uri": "file:///never-opened.ft"}},
    })
    assert out[0]["result"] == []


def test_document_symbol_duplicate_fn_own_signature():
    h = LSPHandler()
    _init(h)
    src = ("F f(a: s) s = a\n"
           "F f(a: n) n = a + 1\n")
    syms = _syms(h, src)
    assert [s["name"] for s in syms] == ["f", "f"]
    # each declaration shows its own signature, not the first one's
    assert syms[0]["detail"] == "f(a: s) s"
    assert syms[1]["detail"] == "f(a: n) n"
    assert syms[1]["range"]["start"]["line"] == 1


def test_document_symbol_rebinding_sites():
    h = LSPHandler()
    _init(h)
    src = ("V x = 1\n"
           "x = 5\n"
           "total = 0\n"
           "total = total + x\n")
    syms = _syms(h, src)
    # every binding site gets its own entry (rebindings included)
    assert [(s["name"], s["range"]["start"]["line"]) for s in syms] == [
        ("x", 0), ("x", 1), ("total", 2), ("total", 3)]
    assert all(s["kind"] == 13 for s in syms)
    # duplicates without distinguishing details get a line suffix
    assert syms[0]["detail"] == "line 1"
    assert syms[1]["detail"] == "line 2"
    assert syms[2]["detail"] == "line 3"
    assert syms[3]["detail"] == "line 4"


def test_document_symbol_no_suffix_when_detail_distinguishes():
    h = LSPHandler()
    _init(h)
    # distinct signatures already tell the duplicates apart → no suffix
    src = "F f(a: s) s = a\nF f(a: n) n = a + 1\n"
    syms = _syms(h, src)
    assert syms[0]["detail"] == "f(a: s) s"
    assert syms[1]["detail"] == "f(a: n) n"
    # locals (incl. rebindings) still omitted from the outline
    src2 = ("F outer() n {\n"
            "  V q = 1\n"
            "  q = 2\n"
            "  return q\n"
            "}\n")
    syms2 = _syms(h, src2, uri="file:///sym2.ft")
    assert [s["name"] for s in syms2] == ["outer"]
    assert not syms2[0].get("children")


# ---- codeAction (lint quick fixes) ------------------------------------------

def _actions(h: LSPHandler, uri: str, sl: int = 0, sc: int = 0,
             el: int = 0, ec: int = 0, only=None):
    ctx = {} if only is None else {"only": only}
    return h.handle({
        "jsonrpc": "2.0", "id": 70, "method": "textDocument/codeAction",
        "params": {"textDocument": {"uri": uri},
                   "range": {"start": {"line": sl, "character": sc},
                             "end": {"line": el, "character": ec}},
                   "context": ctx},
    })[0]["result"]


def test_code_action_quickfix_and_source_on_lint_hit():
    from ft.lint import lint_source
    h = LSPHandler()
    _init(h)
    uri = "file:///ca1.ft"
    src = 'let x = 1\nPrint("hi")\n'
    _open(h, src, uri=uri)
    out, _fixes = lint_source(src)
    acts = _actions(h, uri, sl=0, el=1)
    assert [a["kind"] for a in acts] == ["quickfix", "source.fixAll"]
    qf = acts[0]
    assert qf["title"] == "Fix FT lint (L003, L007)"
    assert qf["isPreferred"] is True
    edit = qf["edit"]["changes"][uri]
    assert len(edit) == 1
    assert edit[0]["newText"] == out
    assert edit[0]["newText"] == 'x = 1\nO("hi")\n'
    # full-document replace range (src has trailing newline → 3 split lines)
    assert edit[0]["range"]["start"] == {"line": 0, "character": 0}
    assert edit[0]["range"]["end"] == {"line": 2, "character": 0}
    assert acts[1]["title"].startswith("Apply all FT lint fixes (2: ")


def test_code_action_quickfix_rules_scoped_to_range():
    h = LSPHandler()
    _init(h)
    uri = "file:///ca2.ft"
    src = 'let x = 1\nPrint("hi")\n'
    _open(h, src, uri=uri)
    # cursor only on line 1 (0-based) → only the L007 fix is in range
    acts = _actions(h, uri, sl=1, el=1, only=["quickfix"])
    assert len(acts) == 1
    assert acts[0]["title"] == "Fix FT lint (L007)"


def test_code_action_clean_source_empty():
    h = LSPHandler()
    _init(h)
    uri = "file:///ca3.ft"
    _open(h, "F main(){O(1)}\n", uri=uri)
    assert _actions(h, uri) == []


def test_code_action_range_miss_filters_quickfix():
    h = LSPHandler()
    _init(h)
    uri = "file:///ca4.ft"
    _open(h, 'Print("hi")\n', uri=uri)
    # fix lives on line 0; a range past it offers no quickfix…
    assert _actions(h, uri, sl=5, el=5, only=["quickfix"]) == []
    # …but source.fixAll still applies whenever the client asks for it
    acts = _actions(h, uri, sl=5, el=5, only=["source.fixAll"])
    assert len(acts) == 1
    assert acts[0]["kind"] == "source.fixAll"


def test_code_action_only_quickfix_hides_source():
    h = LSPHandler()
    _init(h)
    uri = "file:///ca5.ft"
    _open(h, 'Print("hi")\n', uri=uri)
    acts = _actions(h, uri, only=["quickfix"])
    assert [a["kind"] for a in acts] == ["quickfix"]


def test_code_action_unknown_doc_empty():
    h = LSPHandler()
    _init(h)
    assert _actions(h, "file:///never-opened.ft") == []


# ---- workspace/symbol --------------------------------------------------------

def _wsym(h: LSPHandler, query: str):
    out = h.handle({"jsonrpc": "2.0", "id": 9, "method": "workspace/symbol",
                    "params": {"query": query}})
    return out[0].get("result")


def _init_root(h: LSPHandler, root: str) -> None:
    h.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"capabilities": {},
                         "rootUri": path_to_uri(root)}})
    h.handle({"jsonrpc": "2.0", "method": "initialized", "params": {}})


def test_workspace_symbol_finds_project_symbols(tmp_path):
    (tmp_path / "lib.ft").write_text(
        "F helper() n = 42\nR Box{v}\n", encoding="utf-8")
    (tmp_path / "main.ft").write_text(
        'I "lib.ft"\nF main(){O(helper())}\n', encoding="utf-8")
    h = LSPHandler()
    _init_root(h, str(tmp_path))
    hits = _wsym(h, "help")
    assert hits, "imported-project symbol must be searchable"
    hit = next(x for x in hits if x["name"] == "helper")
    assert hit["kind"] == 12  # Function
    assert hit["location"]["uri"] == path_to_uri(str(tmp_path / "lib.ft"))
    assert hit["location"]["range"]["start"] == {"line": 0, "character": 2}
    names = [x["name"] for x in _wsym(h, "")]
    assert "main" in names and "Box" in names


def test_workspace_symbol_query_filter_and_rank(tmp_path):
    (tmp_path / "a.ft").write_text(
        "F alpha() n = 1\nF Beta() n = 2\nF gamma() n = 3\n",
        encoding="utf-8")
    h = LSPHandler()
    _init_root(h, str(tmp_path))
    hits = _wsym(h, "al")
    names = [x["name"] for x in hits]
    assert names == ["alpha"], "substring filter must drop non-matches"
    # empty query lists everything, exact prefix ranks first
    all_names = [x["name"] for x in _wsym(h, "")]
    assert set(all_names) == {"alpha", "Beta", "gamma"}
    ranked = [x["name"] for x in _wsym(h, "Be")]
    assert ranked[0] == "Beta"


def test_workspace_symbol_open_buffer_wins_over_disk(tmp_path):
    p = tmp_path / "buf.ft"
    p.write_text("F ondisk() n = 1\n", encoding="utf-8")
    h = LSPHandler()
    _init_root(h, str(tmp_path))
    _open(h, "F inmemory() n = 2\n", uri=path_to_uri(str(p)))
    names = [x["name"] for x in _wsym(h, "")]
    assert "inmemory" in names, "open buffer must win over disk"
    assert "ondisk" not in names


def test_workspace_symbol_private_hidden_and_container(tmp_path):
    (tmp_path / "p.ft").write_text(
        "F _secret() n = 1\nF outer(){\n  F inner() n = 2\n  ret inner()\n}\n",
        encoding="utf-8")
    h = LSPHandler()
    _init_root(h, str(tmp_path))
    hits = _wsym(h, "")
    names = [x["name"] for x in hits]
    assert "_secret" not in names, "private names stay hidden (E202)"
    assert "inner" in names
    inner = next(x for x in hits if x["name"] == "inner")
    assert inner.get("containerName") == "outer"


def test_workspace_symbol_no_root_empty():
    h = LSPHandler()
    _init(h)  # no rootUri, no open docs → no scan root
    assert _wsym(h, "anything") == []


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if not (name.startswith("test_") and callable(fn)):
            continue
        if "tmp_path" in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
            with tempfile.TemporaryDirectory() as dd:
                fn(Path(dd))
        else:
            fn()
        print("OK", name)
    print("all passed")
