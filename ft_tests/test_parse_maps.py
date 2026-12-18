"""L8 parser tests: map literal `{"k":v}` in an expression immediately
followed by a `{` block.

Fix rule (ft/parser.py `parse_primary`):
  - `{` in expression-start position is ALWAYS a map literal (a block can
    never begin an expression; map braces are self-delimiting, so a map
    never swallows the following `{ body }`).
  - The `no_record` gate applies ONLY to `Name{...}` record literals:
    in T / V / ~ / F headers `Name{` stays "name + block", while bare
    `{k:v}` stays a map. Blocks are parsed after the header expression
    completes.

Regression anchors: T/V/~ headers, F bodies, record-literal gating.
"""
from __future__ import annotations

import contextlib
import io
from pathlib import Path

try:
    import pytest
except ImportError:
    class _Raises:
        def __init__(self, exc):
            self.exc = exc
            self.value = None
        def __enter__(self):
            return self
        def __exit__(self, et, ev, tb):
            if et is None:
                raise AssertionError(f"expected {self.exc}")
            if not issubclass(et, self.exc):
                return False
            self.value = ev
            return True

    class _PytestStub:
        @staticmethod
        def raises(exc):
            return _Raises(exc)

        class mark:
            @staticmethod
            def parametrize(*a, **k):
                def deco(f):
                    return f
                return deco

    pytest = _PytestStub()

from ft import ast as A
from ft.api import run
from ft.errors import FTParseError
from ft.parser import parse

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def first_stmt(src: str) -> A.Node:
    prog = parse(src)
    main = prog.decls[-1]
    assert isinstance(main, A.FnDef)
    return main.body[0]


# ===========================================================================
# the three examples from LIMITS L8 (must work)
# ===========================================================================

def test_l8_t_call_map_then_block_else():
    assert run_capture('T G({"a":1},"a",0)>0{O("y")}:{O("n")}') == "y\n"


def test_l8_v_list_map_then_block():
    assert run_capture('V x [{"a":1}]{O(x)}') == "{a:1}\n"


def test_l8_fn_map_call_then_t_block():
    assert run_capture('F main(){O(G({"a":1},"a",0)) T 1{O(1)}}') == "1\n1\n"


# ===========================================================================
# map literal vs block: the rule "expr-start `{` = map, header-trailing `{` = block"
# ===========================================================================

def test_map_at_cond_start_then_block():
    assert run_capture('T {"a":1}["a"]==1{O("m")}:{O("n")}') == "m\n"


def test_empty_map_cond_falsy_else_block():
    # `{}` is the empty MAP (cond), the second `{` is the else body
    assert run_capture('T {}{O("e")}:{O("f")}') == "f\n"


def test_map_cond_no_else_block():
    assert run_capture('T G({"a":1},"a",0)>0{O("y")}') == "y\n"


def test_map_cond_false_takes_else_block():
    assert run_capture('T G({"a":1},"a",0)<0{O("y")}:{O("n")}') == "n\n"


def test_nested_map_in_cond_then_block():
    assert run_capture('T {"a":{"b":2}}["a"]["b"]==2{O("y")}:{O("n")}') == "y\n"


def test_v_iter_list_of_maps_then_block():
    assert run_capture('V x [{"a":1},2]{O(G(x,"a",x))}') == "1\n2\n"


def test_v_iter_nested_list_map_then_block():
    assert run_capture('V x [[{"a":1}]]{O(G(x[0],"a",0))}') == "1\n"


def test_while_header_map_in_cond():
    src = 'F main(){c=0 ~ G({"a":1},"a",0)>c{O("w") c=c+1} O("done")}'
    assert run_capture(src) == "w\ndone\n"


def test_map_expr_stmt_immediately_before_t_block():
    assert run_capture('F main(){{"a":1,"b":2} T 1{O("2")}}') == "2\n"


def test_map_in_expr_then_t_block_same_body():
    assert run_capture('F main(){O({"a":1}["a"]) T 1{O(2)}}') == "1\n2\n"


def test_two_map_cond_ifs_in_sequence():
    src = ('T G({"a":1},"a",0)>0{O("y")}:{O("n")}'
           ' T G({"b":2},"b",0)>0{O("p")}:{O("q")}')
    assert run_capture(src) == "y\np\n"


def test_bound_map_workaround_still_works():
    src = 'F main(){m={"a":1} T G(m,"a",0)>0{O("y")}:{O("n")}}'
    assert run_capture(src) == "y\n"


def test_fn_expr_body_map_used_in_t_header():
    src = 'F f()={"a":1}\nF main(){O(G(f(),"a",0)) T 1{O(2)}}'
    assert run_capture(src) == "1\n2\n"


def test_map_arg_in_call_inside_t_header():
    src = 'F f(m)=G(m,"a",0)\nF main(){T f({"a":7})>0{O("r")}:{O("no")}}'
    assert run_capture(src) == "r\n"


# ===========================================================================
# no_record gate is unchanged for NAME{...} record literals in headers
# ===========================================================================

def test_reclit_still_gated_in_t_header():
    # `x{O("y")}` in a T header must parse as cond `x` + block, not RecLit
    st = first_stmt('T x{O(1)}')
    assert isinstance(st, A.IfStmt)
    assert isinstance(st.cond, A.Name) and st.cond.id == "x"
    assert run_capture('F main(){x=1 T x{O("y")}:{O("n")}}') == "y\n"


# ===========================================================================
# AST shape + error cleanliness
# ===========================================================================

def test_map_in_t_cond_ast_shape():
    st = first_stmt('T G({"a":1},"a",0)>0{O(1)}')
    assert isinstance(st, A.IfStmt)
    assert isinstance(st.cond, A.BinOp) and st.cond.op == ">"
    call = st.cond.left
    assert isinstance(call, A.Call)
    assert isinstance(call.args[0], A.MapLit)
    assert len(st.then) == 1


def test_invalid_map_before_block_is_clean_parse_error():
    # expr-start `{` must be a map: `{1}` has no `k:v` → FTParseError, not a crash
    with pytest.raises(FTParseError):
        parse('V x {1}{O(1)}')


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
