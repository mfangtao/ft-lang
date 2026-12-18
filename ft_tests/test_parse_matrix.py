"""Parser matrix: valid snippets must parse AND run to their expected output;
invalid snippets must raise FTParseError/FTLexError at parse time."""
from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

from ft.api import run
from ft.errors import FTError, FTLexError, FTParseError
from ft.parser import parse

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# (id, source, exact stdout)
VALID_CASES: list[tuple[str, str, str]] = [
    ("expr_fn", "F double(x)=x*2\nF main(){O(double(21))}", "42\n"),
    ("block_fn", "F g(){O(1) 2}\nF main(){O(g())}", "1\n2\n"),
    ("fn_typed_params", "F f(x:n)=x+1\nF main(){O(f(1))}", "2\n"),
    ("fn_typed_str", 'F f(x:s)=x+"!"\nF main(){O(f("hi"))}', "hi!\n"),
    ("fn_anchor_ignored", "F f#anchor(x)=x*2\nF main(){O(f(21))}", "42\n"),
    ("comments_all_forms", "// c1\n# c2\nF main(){O(1) // tail\n}", "1\n"),
    ("lambda_unary", "F main(){f=(x)=>x+1 O(f(2))}", "3\n"),
    ("lambda_binary", "F main(){f=(x,y)=>x*y O(f(3,4))}", "12\n"),
    ("lambda_inline_call", "F main(){O(((x)=>x*x)(5))}", "25\n"),
    ("record_decl_lit", "R Pt{x:n,y:n}\nF main(){p=Pt{x:1,y:2} O(p.x+p.y)}", "3\n"),
    ("multi_assign", "F main(){a,b=[1,2] O(a) O(b)}", "1\n2\n"),
    ("multi_return", "F g()=[1,2]\nF main(){a,b=g() O(a+b)}", "3\n"),
    ("index_assign", "F main(){xs=[1,2] xs[0]=9 O(xs)}", "[9,2]\n"),
    ("index_assign_2d", "F main(){xs=[[1,2],[3]] xs[0][1]=9 O(xs)}", "[[1,9],[3]]\n"),
    ("map_key_assign", 'F main(){m={} m["k"]=1 O(m)}', "{k:1}\n"),
    ("map_field_read", 'F main(){p={"x":1} O(p.x)}', "1\n"),
    ("if_stmt", 'F main(){T 1>0{O("y")}:{O("n")}}', "y\n"),
    ("if_no_else", "F main(){T 1>0{O(1)}}", "1\n"),
    ("if_else_expr", 'F main(){T 0{O("y")}:{O("n")}}', "n\n"),
    ("while_stmt", "F main(){s=0 i=0 ~i<3{i=i+1 s=s+i} O(s)}", "6\n"),
    ("foreach_stmt", "F main(){s=0 V x [1,2,3]{s=s+x} O(s)}", "6\n"),
    ("foreach_range", "F main(){s=0 V i Rg(3){s=s+i} O(s)}", "3\n"),
    ("for_sugar_range", "F main(){s=0 for i in 0..3{s=s+i} O(s)}", "3\n"),
    ("for_sugar_ab", "F main(){s=0 for i in 1..4{s=s+i} O(s)}", "6\n"),
    ("for_sugar_items", "F main(){s=0 for x in [1,2,3]{s=s+x} O(s)}", "6\n"),
    ("break_in_loop", "F main(){y=0 V x [1,2,3]{T x>1{break} y=x} O(y)}", "1\n"),
    ("continue_in_loop", "F main(){s=0 V x [1,2,3]{T x==2{continue} s=s+x} O(s)}", "4\n"),
    ("return_in_block", "F g(a){T a>0{return 1}:{return 0}}\nF main(){O(g(5)) O(g((0-1)))}", "1\n0\n"),
    ("ternary_expr", 'F main(){O(1>0?"y":"n")}', "y\n"),
    ("nested_map_lit", 'F main(){O({"a":{"b":[1,2]}})}', "{a:{b:[1,2]}}\n"),
    ("several_stmts_one_line", "F main(){dx=5 dy=3 O(dx-dy)}", "2\n"),
    ("newlines_between_stmts", "F main(){x=1\ny=2\nO(x+y)}", "3\n"),
    ("call_in_call", "F main(){O(Z(Sp(\"a,b\",\",\")))}", "2\n"),
    ("paren_expr", "F main(){O((1+2)*(3-1))}", "6\n"),
    ("unary_chain", "F main(){O(-(0-3))}", "3\n"),
    ("str_concat_chain", 'F main(){O("a"+"b"+"c")}', "abc\n"),
    ("list_lit_trailing_expr", "F main(){O([1,2][1])}", "2\n"),
    ("map_in_cond", 'F main(){T H({"a":1},"a"){O("y")}:{O("n")}}', "y\n"),
    ("fn_call_stmt_result", "F g(){O(\"side\") 1}\nF main(){x=g() O(x)}", "side\n1\n"),
    ("nested_ternary", "F main(){O(true?(false?1:2):3)}", "2\n"),
]

# (id, source, exc class)
INVALID_CASES: list[tuple[str, str, type]] = [
    ("dangling_operator", "F main(){O(1*)}", FTParseError),
    ("two_colons_else", "F main(){T 1>0{O(1)}:{O(2)}:{O(3)}}", FTParseError),
    ("unterminated_string", 'F main(){O("abc)}', FTLexError),
    ("unclosed_paren", "F main(){O((1)}", FTParseError),
    ("unclosed_brace", "F main(){O(1)", FTParseError),
    ("empty_fn_name", "F (){O(1)}", FTParseError),
    ("stray_close_brace", "F main(){O(1)}}", FTParseError),
    ("assign_rhs_missing", "F main(){x=}", FTParseError),
    ("call_no_close", "F main(){O(1}", FTParseError),
    ("lambda_no_body", "F main(){f=(x)=>}", FTParseError),
    ("map_no_value", "F main(){O({\"a\":})}", FTParseError),
    ("list_no_close", "F main(){O([1,2}", FTParseError),
    ("bad_at_char", "F main(){O(1@2)}", FTParseError),
    ("bad_dollar", "F main(){$x}", FTLexError),
    ("break_outside", "F main(){break}", FTParseError),
    ("continue_outside", "F main(){continue}", FTParseError),
    ("for_no_vars", "F main(){for in 0..2{O(1)}}", FTParseError),
    ("while_empty", "F main(){~{O(1)}}", FTParseError),
    ("if_else_missing_colon", "F main(){T 1>0{O(1)}{O(2)}}", FTParseError),
    ("juxtaposed_call_args", "F main(){O(1 2)}", FTParseError),
]


_ALL: list = []


def _mk_valid(cid: str, src: str, expected: str):
    def t():
        parse(src)  # must parse
        out = run_capture(src)
        assert out == expected, (src, out, expected)
    t.__name__ = f"test_valid_{cid}"
    return t


def _mk_invalid(cid: str, src: str, exc: type):
    def t():
        try:
            parse(src)
        except exc as e:
            assert isinstance(e, FTError), e
        else:
            raise AssertionError(f"{cid}: expected {exc.__name__} for {src!r}")
    t.__name__ = f"test_invalid_{cid}"
    return t


for _cid, _src, _ex in VALID_CASES:
    _fn = _mk_valid(_cid, _src, _ex)
    globals()[_fn.__name__] = _fn
    _ALL.append(_fn)

for _cid, _src, _exc in INVALID_CASES:
    _fn = _mk_invalid(_cid, _src, _exc)
    globals()[_fn.__name__] = _fn
    _ALL.append(_fn)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for fn in _ALL:
        fn()
        print("OK", fn.__name__)
    print(f"all passed ({len(_ALL)} tests)")
