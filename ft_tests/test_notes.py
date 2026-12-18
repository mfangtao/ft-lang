"""Tests for # line comments and C/concat semantics (docs notes)."""
from ft.api import run
import io
import contextlib


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def test_hash_line_comment():
    out = run_capture("F main(){O(1) # trailing comment\nO(2)}")
    assert out == "1\n2\n"


def test_hash_comment_full_line():
    out = run_capture("# leading comment\nF main(){O(7)}")
    assert out == "7\n"


def test_hash_comment_after_expr():
    out = run_capture("F main(){x=1 # bind one\n O(x)}")
    assert out == "1\n"


def test_slash_comment_still_works():
    out = run_capture("F main(){O(1) // trailing\nO(2)}")
    assert out == "1\n2\n"


def test_anchor_still_ignored():
    out = run_capture("F foo#a1(x)=x+1 F main(){O(foo(41))}")
    assert out == "42\n"


def test_concat_strings():
    assert run_capture('F main(){O(C("a","b"))}') == "ab\n"
    assert run_capture('F main(){O(concat("a","b"))}') == "ab\n"


def test_concat_lists():
    assert run_capture("F main(){O(C([1,2],[3]))}") == "[1,2,3]\n"


def test_concat_num_str_stringifies():
    # either side a string -> string concat
    assert run_capture('F main(){O(C(1,"x"))}') == "1x\n"


def test_concat_numbers_error():
    err = None
    try:
        run("F main(){O(C(1,2))}")
    except Exception as e:  # noqa: BLE001
        err = e
    assert err is not None, "C(1,2) must raise (numbers are not concatenable)"


def test_numbers_need_plus_or_sv():
    assert run_capture("F main(){O(1+2)}") == "3\n"
    assert run_capture("F main(){O(C(Sv(1),Sv(2)))}") == "12\n"


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
