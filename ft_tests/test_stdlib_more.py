"""Remaining builtin coverage beyond test_stdlib: conversions, glob/lines/pad,
math edges, Result, Guard/Or/Fmt, type tags, and the AGENT_CARD long aliases."""
from __future__ import annotations

import contextlib
import io
import sys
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

from ft.api import run
from ft.errors import FTError

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# (id, expr, expected printed line)
EXPR_CASES: list[tuple[str, str, str]] = [
    # ---- conversions ----
    ("iv_hex", 'Iv("0x1f")', "31"),
    ("iv_trunc", 'Iv("3.9")', "3"),
    ("iv_ws", 'Iv(" 42 ")', "42"),
    ("iv_int", "Iv(7)", "7"),
    ("iv_float_trunc", "Iv(2.9)", "2"),
    ("fv_int_str", 'Fv("7")', "7"),
    ("fv_float", "Fv(2.5)", "2.5"),
    ("fv_ws", 'Fv(" 1.5 ")', "1.5"),
    ("sv_float_whole", "Sv(1.5)", "1.5"),
    ("sv_true", "Sv(true)", "true"),
    ("sv_list", "Sv([1,2])", "[1,2]"),
    ("bv_num", "Bv(1)", "true"),
    ("bv_zero", "Bv(0)", "false"),
    ("bv_empty_str", 'Bv("")', "false"),
    ("bv_str", 'Bv("x")', "true"),
    ("bv_empty_list", "Bv([])", "false"),
    ("bv_null", "Bv(null)", "false"),
    # ---- type tags ----
    ("y_int", "Y(1)", "n"),
    ("y_float", "Y(1.5)", "f"),
    ("y_str", 'Y("a")', "s"),
    ("y_list", "Y([1])", "l"),
    ("y_map", 'Y({"a":1})', "m"),
    ("y_bool", "Y(true)", "b"),
    ("y_null", "Y(null)", "u"),
    ("y_lambda", "Y((x)=>x)", "F"),
    ("y_ok", "Y(Ok(1))", "Ok"),
    ("y_err", 'Y(Err("e"))', "Err"),
    # ---- math edges ----
    ("sm_empty", "Sm([])", "0"),
    ("sm_ints", "Sm([1,2,3])", "6"),
    ("sm_floats", "Sm([1.5,2.5])", "4"),
    ("mn_args", "Mn(3,1,2)", "1"),
    ("mn_list", "Mn([5])", "5"),
    ("mn_two", "Mn(2,7)", "2"),
    ("mx_list", "Mx([3,1,2])", "3"),
    ("mx_args", "Mx(2.5,1.5)", "2.5"),
    ("mx_neg", "Mx((0-5),(0-1))", "-1"),
    ("ab_int", "Ab(-4)", "4"),
    ("ab_float", "Ab(-2.5)", "2.5"),
    ("ab_zero", "Ab(0)", "0"),
    ("floor_neg", "Floor(-2.1)", "-3"),
    ("floor_pos", "Floor(2.7)", "2"),
    ("ceil_neg", "Ceil(-2.1)", "-2"),
    ("ceil_pos", "Ceil(2.1)", "3"),
    ("round_half", "Round(0.5)", "1"),
    ("round_half_away", "Round(2.5)", "3"),
    ("round_neg_half", "Round(-2.5)", "-3"),
    ("round_plain", "Round(2.4)", "2"),
    ("pow_int", "Pow(2,10)", "1024"),
    ("pow_one", "Pow(5,1)", "5"),
    ("pow_zero", "Pow(5,0)", "1"),
    ("pow_sqrt", "Pow(9,0.5)", "3"),
    ("sqrt_ok", "Sqrt(16)", "4"),
    ("clamp_hi", "Clamp(5,0,3)", "3"),
    ("clamp_lo", "Clamp((0-1),0,3)", "0"),
    ("clamp_mid", "Clamp(2,0,3)", "2"),
    ("clamp_edge", "Clamp(3,0,3)", "3"),
    # ---- seq ops edges ----
    ("srt_empty", "Srt([])", "[]"),
    ("srt_nums", "Srt([2,1])", "[1,2]"),
    ("srt_floats", "Srt([1.5,0.5])", "[0.5,1.5]"),
    ("srt_str", 'Srt("cba")', "[a,b,c]"),
    ("srt_single", "Srt([9])", "[9]"),
    ("srtk_desc", "SrtK([1,2,3],(x)=>0-x)", "[3,2,1]"),
    ("flt_none", "Flt([1,3],(x)=>x%2==0)", "[]"),
    ("flt_all", "Flt([2,4],(x)=>x%2==0)", "[2,4]"),
    ("flt_empty", "Flt([],(x)=>true)", "[]"),
    ("mp_square", "Mp([1,2,3],(x)=>x*x)", "[1,4,9]"),
    ("mp_empty", "Mp([],(x)=>x)", "[]"),
    ("enum_str", 'Enum("ab")', "[[0,a],[1,b]]"),
    ("enum_empty", "Enum([])", "[]"),
    ("zip_shorter", 'Zip([1,2,3],["a","b"])', "[[1,a],[2,b]]"),
    ("zip_empty", "Zip([],[])", "[]"),
    ("chunk_exact", "Chunk([1,2,3,4],2)", "[[1,2],[3,4]]"),
    ("chunk_rest", "Chunk([1,2,3],2)", "[[1,2],[3]]"),
    ("chunk_one", "Chunk([1,2],1)", "[[1],[2]]"),
    ("chunk_empty", "Chunk([],2)", "[]"),
    ("uniq_nums", "Uniq([1,2,1,3,2])", "[1,2,3]"),
    ("uniq_empty", "Uniq([])", "[]"),
    ("uniq_str", 'Uniq(["a","a","b"])', "[a,b]"),
    ("flatten_deep", "Flatten([[1,[2]],3])", "[1,2,3]"),
    ("flatten_empty", "Flatten([])", "[]"),
    ("flatten_flat", "Flatten([1,2])", "[1,2]"),
    # ---- string ops edges ----
    ("starts_empty_pat", 'Starts("ab","")', "true"),
    ("starts_full", 'Starts("abc","abc")', "true"),
    ("starts_f", 'Starts("abc","b")', "false"),
    ("ends_full", 'Ends("abc","abc")', "true"),
    ("ends_f", 'Ends("abc","b")', "false"),
    ("ends_empty_pat", 'Ends("ab","")', "true"),
    ("trim_empty", 'Trim("")', ""),
    ("trim_mid", 'Trim("  a  ")', "a"),
    ("trim_noop", 'Trim("a")', "a"),
    ("upr_empty", 'Upr("")', ""),
    ("lwr_mixed", 'Lwr("AbC")', "abc"),
    ("rep_all", 'Rep("a-b-c","-","+")', "a+b+c"),
    ("rep_none", 'Rep("abc","z","y")', "abc"),
    ("rep_empty_pat", 'Rep("abc","","x")', "abc"),
    ("sp_default_ws", 'Sp("a b")', "[a,b]"),
    ("sp_sep", 'Sp("a,b",",")', "[a,b]"),
    ("sp_char", 'Sp("abc","")', "[a,b,c]"),
    ("j_default", 'J(["a","b"])', "ab"),
    ("j_sep", 'J([1,2],"-")', "1-2"),
    ("j_one", 'J(["a"],",")', "a"),
    ("sl_neg_start", "Sl([1,2,3],(0-2))", "[2,3]"),
    ("sl_neg_str", 'Sl("hello",(0-3))', "llo"),
    ("sl_full", "Sl([1,2],0,10)", "[1,2]"),
    # ---- range / get / has / find edges ----
    ("rg_zero", "Rg(0)", "[]"),
    ("rg_empty_span", "Rg(2,2)", "[]"),
    ("rg_desc", "Rg(5,2)", "[]"),
    ("rg_ab", "Rg(1,4)", "[1,2,3]"),
    ("rg_n", "Rg(3)", "[0,1,2]"),
    ("fd_missing", "Fd([1,2],3)", "-1"),
    ("fd_map_key", 'Fd({"a":1,"b":2},"b")', "1"),
    ("cn_map", 'Cn({"a":1},"a")', "true"),
    ("cn_missing", "Cn([1,2],3)", "false"),
    ("cn_str", 'Cn("abc","b")', "true"),
    ("has_str", 'H("abc","b")', "true"),
    # ---- Fmt / Guard / Or / Result ----
    ("fmt_pos", 'Fmt("{}-{}",1,2)', "1-2"),
    ("fmt_index", 'Fmt("{2} {1}",1,2)', "2 1"),
    ("fmt_repeat", 'Fmt("{1} {1}",7)', "7 7"),
    ("fmt_literal_braces", 'Fmt("{{}}")', "{}"),
    ("fmt_concat", 'Fmt("{}{}",1,2)', "12"),
    ("guard_div0", "Guard(1/0,42)", "42"),
    ("guard_ok", "Guard(3,42)", "3"),
    ("guard_assert", "Guard(Assert(0),42)", "42"),
    ("guard_coerce", 'Guard(Upr(5),"fallback")', "5"),
    ("or_null", "Or(null,5)", "5"),
    ("or_zero_kept", "Or(0,5)", "0"),
    ("or_empty_str", 'Or("",7)', ""),
    ("ok_unwrap", "Unwrap(Ok(7))", "7"),
    ("ok_not_err", "IsErr(Ok(7))", "false"),
    ("err_is_err", 'IsErr(Err("bad"))', "true"),
    ("err_payload", 'Err("bad").e', "bad"),
    ("ok_payload", "Ok(7).v", "7"),
    # ---- glob Match ----
    ("mt_star", 'Match("abc","a*")', "true"),
    ("mt_question", 'Match("abc","?bc")', "true"),
    ("mt_star_all", 'Match("abc","*")', "true"),
    ("mt_literal_dot", 'Match("a.c","a.c")', "true"),
    ("mt_mid_q", 'Match("abc","a?c")', "true"),
    ("mt_star_mid", 'Match("abc","a*c")', "true"),
    ("mt_empty_s", 'Match("","*")', "true"),
    ("mt_empty_p", 'Match("abc","")', "false"),
    ("mt_sub_only", 'Match("abc","b")', "false"),
    # ---- lines / pad / argv ----
    ("ln_single", 'Lines("ab")', "[ab]"),
    ("ln_empty", 'Lines("")', "[]"),
    ("pad_spaces", 'Pad("7",3)', "  7"),
    ("pad_noop", 'Pad("7",1)', "7"),
    ("pad_wide", 'Pad("abc",2)', "abc"),
    ("argv_empty", "Argv()", "[]"),
]


# (id, full source, exact stdout)
SRC_CASES: list[tuple[str, str, str]] = [
    ("res_pattern", 'F main(){r=Ok(7) T IsErr(r){O(r.e)}:{O(Unwrap(r))}}', "7\n"),
    ("res_err_pattern", 'F main(){r=Err("bad") T IsErr(r){O(r.e)}:{O(Unwrap(r))}}', "bad\n"),
    ("assert_ok", "F main(){Assert(1,\"fine\") O(\"ok\")}", "ok\n"),
    ("assert_true", "F main(){Assert(true) O(\"ok\")}", "ok\n"),
    ("for_sugar_sum", "F main(){s=0 for i in 0..3{s=s+i} O(s)}", "3\n"),
    ("for_sugar_ab", "F main(){s=0 for i in 1..4{s=s+i} O(s)}", "6\n"),
    ("for_sugar_items", 'F main(){s=0 for x in [1,2,3]{s=s+x} O(s)}', "6\n"),
    ("foreach_sum", "F main(){s=0 V x [1,2,3]{s=s+x} O(s)}", "6\n"),
    ("while_sum", "F main(){s=0 i=0 ~i<3{i=i+1 s=s+i} O(s)}", "6\n"),
    ("lambda_bin", "F main(){f=(x,y)=>x*y O(f(3,4))}", "12\n"),
    ("lambda_id", "F main(){f=(x)=>x+1 O(f(2))}", "3\n"),
    ("block_fn_return", "F g(a){T a>0{return 1}:{return 0}}\nF main(){O(g(5)) O(g((0-1)))}", "1\n0\n"),
    ("record_lit", "R Pt{x:n,y:n}\nF main(){p=Pt{x:1,y:2} O(p.x+p.y)}", "3\n"),
    ("multi_return", "F g()=[1,2]\nF main(){a,b=g() O(a+b)}", "3\n"),
    ("lines_two", 'F main(){O(Lines("ab\\ncd"))}', "[ab,cd]\n"),
    ("exit_guardable_false", "F main(){O(Guard(1,2))}", "1\n"),
]


_ALL: list = []


def _mk_expr(cid: str, e: str, expected: str):
    def t():
        out = run_capture(f"F main(){{O({e})}}")
        assert out == expected + "\n", (e, out, expected)
    t.__name__ = f"test_{cid}"
    return t


def _mk_src(cid: str, src: str, expected: str):
    def t():
        out = run_capture(src)
        assert out == expected, (src, out, expected)
    t.__name__ = f"test_{cid}"
    return t


for _cid, _e, _ex in EXPR_CASES:
    _fn = _mk_expr(_cid, _e, _ex)
    globals()[_fn.__name__] = _fn
    _ALL.append(_fn)

for _cid, _s, _ex in SRC_CASES:
    _fn = _mk_src(_cid, _s, _ex)
    globals()[_fn.__name__] = _fn
    _ALL.append(_fn)


def test_exit_raises_system_exit():
    with pytest.raises(SystemExit):
        run_capture("F main(){Exit(0)}")


def test_unwrap_err_not_swallowed():
    try:
        run_capture('F main(){O(Unwrap(Err("bad")))}')
    except FTError as e:
        assert "Unwrap" in e.message
    else:
        raise AssertionError("Unwrap(Err) must raise")


_ALL.append(test_exit_raises_system_exit)
_ALL.append(test_unwrap_err_not_swallowed)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for fn in _ALL:
        fn()
        print("OK", fn.__name__)
    print(f"all passed ({len(_ALL)} tests)")
