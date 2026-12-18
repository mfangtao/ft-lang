"""Error-path matrix: every case asserts the error kind, message content, and
the 1-based line:col position carried by FTError (ft/errors.py)."""
from __future__ import annotations

import sys
from pathlib import Path

from ft.api import run
from ft.errors import FTError, FTLexError, FTParseError

ROOT = Path(__file__).resolve().parents[1]


# (id, source, exc class, line, col, message substring)
RUNTIME_CASES: list[tuple[str, str, type, int, int, str]] = [
    ("div0", "F main(){O(1/0)}", FTError, 1, 12, "div0"),
    ("mod0", "F main(){O(1%0)}", FTError, 1, 12, "mod0"),
    ("div0_var", "F main(){x=0 O(5/x)}", FTError, 1, 16, "div0"),
    ("undefined_name", "F main(){O(nope)}", FTError, 1, 12, "undefined name"),
    ("undefined_call", "F main(){O(nope(1))}", FTError, 1, 12, "undefined name"),
    ("index_oob", "F main(){O([1,2][9])}", FTError, 1, 12, "out of range"),
    ("index_oob_neg", "F main(){O([1,2][-9])}", FTError, 1, 12, "out of range"),
    ("str_index_oob", 'F main(){O("abc"[9])}', FTError, 1, 12, "out of range"),
    ("map_key_missing", 'F main(){O({"a":1}["z"])}', FTError, 1, 12, "key not found"),
    ("iv_bad_str", 'F main(){O(Iv("zz"))}', FTError, 1, 12, "cannot convert"),
    ("fv_bad_str", 'F main(){O(Fv("zz"))}', FTError, 1, 12, "cannot convert"),
    ("len_of_int", "F main(){O(Z(5))}", FTError, 1, 12, "no len"),
    ("len_of_null", "F main(){O(Z(null))}", FTError, 1, 12, "no len"),
    ("not_callable", "F main(){x=1 x()}", FTError, 1, 14, "not callable"),
    ("bool_plus_num", "F main(){O(true+1)}", FTError, 1, 12, "not a number"),
    ("str_minus_num", 'F main(){O("a"-1)}', FTError, 1, 12, "not a number"),
    ("list_times_num", "F main(){O([1]*2)}", FTError, 1, 12, "not a number"),
    ("sum_mixed", 'F main(){O(Sm([1,"a"]))}', FTError, 1, 12, "unsupported operand"),
    ("srt_mixed", 'F main(){O(Srt([1,"a"]))}', FTError, 1, 12, "not comparable"),
    ("srt_not_seq", "F main(){O(Srt(5))}", FTError, 1, 12, "not a sequence"),
    ("min_empty", "F main(){O(Mn())}", FTError, 1, 12, "empty sequence"),
    ("abs_of_str", 'F main(){O(Ab("x"))}', FTError, 1, 12, "abs"),
    ("pad_bad_width", 'F main(){O(Pad("x","y"))}', FTError, 1, 12, "cannot convert"),
    ("record_div", "F main(){O(Ok(1)/1)}", FTError, 1, 12, "not a number"),
    ("unwrap_err", 'F main(){O(Unwrap(Err("bad")))}', FTError, 1, 12, "Unwrap: Err bad"),
    ("assert_msg", 'F main(){Assert(0,"boom")}', FTError, 1, 10, "assert failed: boom"),
    ("assert_plain", "F main(){Assert(0)}", FTError, 1, 10, "assert failed"),
    ("set_on_null", "F main(){O(S(null,1,2))}", FTError, 1, 12, "item assignment"),
    ("push_on_int", "F main(){O(P(5,1))}", FTError, 1, 12, "append"),
    ("keys_of_int", "F main(){O(K(5))}", FTError, 1, 12, "keys"),
    ("values_of_int", "F main(){O(Vls(5))}", FTError, 1, 12, "values"),
    ("has_of_int", "F main(){O(H(5,1))}", FTError, 1, 12, "not iterable"),
    ("del_of_int", "F main(){O(D(5,1))}", FTError, 1, 12, "not iterable"),
    ("contains_of_int", "F main(){O(Cn(5,1))}", FTError, 1, 12, "not iterable"),
    ("find_of_null", "F main(){O(Fd(null,1))}", FTError, 1, 12, "not iterable"),
    ("slice_of_int", "F main(){O(Sl(5,1))}", FTError, 1, 12, "not subscriptable"),
    ("chr_of_str", 'F main(){O(Ch("x"))}', FTError, 1, 12, "invalid literal"),
    ("enum_not_seq", "F main(){O(Enum(5))}", FTError, 1, 12, "not a sequence"),
]

PARSE_CASES: list[tuple[str, str, type, int, int, str]] = [
    ("dangling_plus", "F main(){O(1+)}", FTParseError, 1, 14, "unexpected token"),
    ("extra_rparen", "F main(){O(1))}", FTParseError, 1, 14, "unexpected token"),
    ("empty_call_arg", "F main(){O(}", FTParseError, 1, 12, "unexpected token"),
    ("unterminated_str", 'F main(){O("abc)}', FTLexError, 1, 12, "unterminated string"),
    ("unclosed_block", "F main(){O(1)", FTParseError, 1, 14, "unclosed block"),
    ("fn_no_body", "F main()", FTParseError, 1, 9, "expected {"),
    ("fn_no_name", "F {O(1)}", FTParseError, 1, 3, "expected id"),
    ("double_else", "F main(){T 1>0{O(1)}:{O(2)}:{O(3)}}", FTParseError, 1, 28, "unexpected token"),
    ("unclosed_list", "F main(){O([1,2)}", FTParseError, 1, 16, "expected ]"),
    ("unclosed_map", "F main(){O({1:2)}", FTParseError, 1, 16, "expected }"),
    ("assign_no_value", "F main(){x=}", FTParseError, 1, 12, "unexpected token"),
    ("assign_no_target", "F main(){=1}", FTParseError, 1, 10, "unexpected token"),
    ("bad_char_at", "F main(){O(1@2)}", FTParseError, 1, 13, "expected )"),
    ("break_outside_loop", "F main(){break}", FTParseError, 1, 10, "break outside loop"),
    ("continue_outside_loop", "F main(){continue}", FTParseError, 1, 10, "continue outside loop"),
    ("for_no_var", "F main(){V}", FTParseError, 1, 11, "expected id"),
    ("while_no_cond", "F main(){~}", FTParseError, 1, 11, "unexpected token"),
    ("bad_char_backslash", "F main(){O(1\\2)}", FTLexError, 1, 13, "bad char"),
]


_ALL: list = []


def _mk(cid: str, src: str, exc: type, line: int, col: int, sub: str):
    def t():
        try:
            run(src)
        except exc as e:
            assert isinstance(e, FTError), e
            assert e.line == line, (cid, e.line, e.format())
            assert e.col == col, (cid, e.col, e.format())
            assert sub in (e.message or str(e)), (cid, e.message)
        else:
            raise AssertionError(f"{cid}: expected {exc.__name__} for {src!r}")
    t.__name__ = f"test_{cid}"
    return t


for _cid, _src, _exc, _ln, _cl, _sub in RUNTIME_CASES + PARSE_CASES:
    _fn = _mk(_cid, _src, _exc, _ln, _cl, _sub)
    globals()[_fn.__name__] = _fn
    _ALL.append(_fn)


def test_error_format_includes_position():
    try:
        run("F main(){O(1/0)}")
    except FTError as e:
        s = e.format()
        assert s.startswith("1:12:"), s
    else:
        raise AssertionError("expected div0")


def test_locate_keeps_innermost():
    e = FTError("x").locate(3, 4).locate(9, 9)
    assert e.line == 3 and e.col == 4


_ALL.append(test_error_format_includes_position)
_ALL.append(test_locate_keeps_innermost)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for fn in _ALL:
        fn()
        print("OK", fn.__name__)
    print(f"all passed ({len(_ALL)} tests)")
