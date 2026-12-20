"""H1 semantic-close tests (items 181–182; 183–186 pending).

Covers:
  181. statement-level leading `(` must not glue to the previous call
       (pitfall #14). Adjacent `)(` still chains.
  181b. bare list-literal statements: whitespace before `[` breaks index glue
       (`xs=[1,2,3]` + `[4,5,6]` is two statements). Tight `x[i]` still indexes.
  182. empty list/dict truthiness: JS FT_truthy matches VM truthy()
       (empty collections falsy) at if/while/!/&&/||/?:/Bv/Flt.

Parity: VM always, JS when node exists. (C backend out of scope here.)
"""
from __future__ import annotations

import contextlib
import io
import subprocess
import tempfile
from pathlib import Path

from ft.api import run

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def _run_js(src: str):
    from ft.codegen_js import emit_js
    js = emit_js(src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _parity(src: str, expect: str):
    out = run_capture(src)
    assert expect in out, ("vm", src, out)
    js_out = _run_js(src)
    assert expect in js_out, ("js", src, js_out)


# ===========================================================================
# 181. leading-paren statement glue (pitfall #14)
# ===========================================================================

def test_181_pitfall14_paren_statement():
    # `n=Od(c)` then `(n>3)?1:2` must be two statements, not `Od(c)(n>3)?1:2`
    _parity('F main(){c="A"\nn=Od(c)\n(n>3)?1:2\nO("ok")}', "ok")


def test_181_paren_stmt_can_still_call():
    # statement starting with `(` is its own statement; inside it `)(` chains
    _parity("F main(){x=1\n(O)(9)}", "9")


def test_181_adjacent_call_chain():
    # `)(` with no gap still chains: f(x)(y)
    _parity("F f(x)=(y)=>x+y\nF main(){O(f(1)(2))}", "3")


def test_181_iife_lambda_chain():
    # `((x)=>x)(3)` — adjacent `)(` chains even at statement start
    _parity("F main(){r=((x)=>x)(3) O(r)}", "3")
    _parity("F main(){O(((x)=>x)(3))}", "3")


def test_181_newline_breaks_chain():
    # call on one line, `(`-led statement on the next must not glue
    _parity("F g(y)=y+1\nF main(){r=g(2)\n(r>2)?1:2\nO(r)}", "3")


# ===========================================================================
# 181b. bare list-literal statement (whitespace before `[` breaks index glue)
# ===========================================================================

def test_181b_list_lit_statement_after_assign():
    # `xs=[1,2,3]` + next-line `[4,5,6]` is two statements, not `xs=[1,2,3][4`
    _parity("F main(){xs=[1,2,3]\n[4,5,6]\nO(xs) O(\"done\")}", "[1,2,3]\ndone")


def test_181b_list_lit_statement_same_line():
    _parity("F main(){x=1 [2,3] O(x)}", "1")


def test_181b_tight_index_still_works():
    _parity("F main(){xs=[1,2,3] O(xs[0]) y=xs[1] O(y)}", "1\n2")


def test_181b_spaced_index_is_juxtaposition():
    # whitespace before `[` starts a new statement (list literal), like `(` (Item 181)
    _parity("F main(){xs=[1,2,3] y=xs [0] O(y)}", "[1,2,3]")


# ===========================================================================
# 182. empty-collection truthiness (JS ≡ VM; VM truthy = bool(v))
# ===========================================================================

def test_181_and_182_empty_list_if():
    # [] falsy, non-empty list truthy
    _parity("F main(){l=[] T l{O(\"T\")}:{O(\"F\")} T [0]{O(\"T\")}:{O(\"F\")}}",
            "F\nT")


def test_182_empty_map_if():
    _parity("F main(){m={} T m{O(\"T\")}:{O(\"F\")} n={\"a\":1} T n{O(\"T\")}:{O(\"F\")}}",
            "F\nT")


def test_182_empty_list_not_and_or():
    _parity('F main(){O(![]) O(!{}) O(!0) O(![1])}', "true\ntrue\ntrue\nfalse")
    # || / && short-circuit on truthy() but return the operand VALUE (VM semantics)
    _parity('F main(){O([]||"t") O([0]||"t") O([]&&"t") O([0]&&1)}',
            "t\n[0]\n[]\n1")


def test_182_empty_list_ternary():
    _parity('F main(){O([]?1:2) O([0]?1:2) O({}?"y":"n")}', "2\n1\nn")


def test_182_bv_matches_truthy():
    _parity('F main(){O(Bv([])) O(Bv([0])) O(Bv({})) O(Bv(0)) O(Bv(""))}',
            "false\ntrue\nfalse\nfalse\nfalse")


def test_182_flt_uses_truthy():
    _parity('F main(){O(Flt([[],[1],{},0,2],(x)=>x))}', "[[1],2]")


def test_182_while_empty_falsy():
    _parity("F main(){n=0 ~[]{n=n+1} c=[1] ~c{n=n+1 c=[]} O(n)}", "1")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
