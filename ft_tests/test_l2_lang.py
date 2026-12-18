"""L2 language sweets: Rg(a,b), scientific notation, recursion limit (items 277/280/281)."""
from __future__ import annotations

import contextlib
import io

from ft.api import run
from ft.checker import check_source
from ft.errors import FTError
from ft.lexer import lex
from ft.parser import parse


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# ---- Rg(a,b) ----

def test_rg_one_arg():
    out = run_capture("F main(){O(Rg(3)) O(Rg(0)) O(Rg(1))}")
    assert "[0,1,2]" in out
    assert "[]" in out
    assert "[0]" in out


def test_rg_two_arg_matches_python_range():
    out = run_capture("F main(){O(Rg(2,5)) O(Rg(0,3)) O(Rg(5,2)) O(Rg(3,3))}")
    assert "[2,3,4]" in out
    assert "[0,1,2]" in out
    assert "[]" in out  # empty when a >= b


def test_rg_two_arg_negative():
    out = run_capture("F main(){O(Rg(0-2,3)) O(Rg(0,0-3))}")
    assert "[-2,-1,0,1,2]" in out
    assert "[]" in out


def test_rg_for_loop():
    out = run_capture("F main(){t=0 V i Rg(2,5){t=t+i} O(t)}")
    assert "9" in out  # 2+3+4


def test_rg_alias_range():
    out = run_capture("F main(){O(range(1,4)) O(range(3))}")
    assert "[1,2,3]" in out
    assert "[0,1,2]" in out


def test_rg_checker_accepts_one_or_two():
    diags = check_source("F main(){O(Rg(1)) O(Rg(1,2))}")
    assert diags == [] or all("Rg" not in d.message for d in diags)
    diags2 = check_source("F main(){O(Rg(1,2,3))}")
    assert any("Rg" in d.message for d in diags2)


# ---- scientific notation floats ----

def test_sci_notation_values():
    out = run_capture("F main(){O(1e-3) O(2.5E2) O(1e+2) O(1.5e2)}")
    assert "0.001" in out
    assert "250" in out
    assert "100" in out
    assert "150" in out


def test_sci_notation_is_float_type():
    out = run_capture("F main(){O(Y(1e-3)) O(Y(2.5E2)) O(Y(1e+2)) O(Y(2))}")
    assert "f" in out
    assert out.strip().endswith("n") or "n" in out.split()[-1]


def test_sci_notation_arithmetic():
    out = run_capture("F main(){O(1e-3*1000) O(2.5E2/2)}")
    assert "1" in out
    assert "125" in out


def test_sci_lex_tokens():
    kinds = [(t.kind, t.val) for t in lex("1e-3") if t.kind != "eof"]
    assert kinds == [("num", "1e-3")]
    kinds2 = [(t.kind, t.val) for t in lex("2.5E2") if t.kind != "eof"]
    assert kinds2 == [("num", "2.5E2")]


def test_sci_incomplete_not_number():
    # `1e` / `1e-` are NOT scientific literals (exponent digits required)
    kinds = [(t.kind, t.val) for t in lex("1e") if t.kind != "eof"]
    assert kinds[0] == ("num", "1")
    kinds2 = [(t.kind, t.val) for t in lex("1e-") if t.kind != "eof"]
    assert kinds2[0] == ("num", "1")


def test_sci_parse_is_float():
    prog = parse("F main(){x=1e-3 y=2.5E2}")
    fn = prog.decls[0]
    # body: Assign x=..., Assign y=...  — inspect Num nodes
    from ft import ast as A
    nums = []
    for s in fn.body:
        if isinstance(s, A.Assign):
            nums.append(s.value)
    assert len(nums) == 2
    assert all(isinstance(n, A.Num) and not n.is_int for n in nums)
    assert abs(nums[0].value - 0.001) < 1e-12
    assert abs(nums[1].value - 250.0) < 1e-12


# ---- recursion depth ----

def test_recursion_limit_readable():
    try:
        run_capture("F f(n)=f(n+1)\nF main(){O(f(0))}")
    except FTError as e:
        assert "recursion limit: " in e.message, e.message
        assert "RuntimeError" not in e.message
        assert "RecursionError" not in e.message
    else:
        raise AssertionError("expected FTError")


def test_recursion_limit_message_has_n():
    try:
        run_capture("F f(n)=f(n+1)\nF main(){O(f(0))}")
    except FTError as e:
        # `recursion limit: N` with a positive integer N
        assert "recursion limit: " in e.message
        n = e.message.split("recursion limit: ")[1].strip()
        assert n.isdigit() and int(n) > 0
    else:
        raise AssertionError("expected FTError")


def test_shallow_recursion_ok():
    out = run_capture("F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10))}")
    assert "55" in out


def test_mutual_recursion_limit():
    src = (
        "F a(n)=b(n+1)\n"
        "F b(n)=a(n+1)\n"
        "F main(){O(a(0))}"
    )
    try:
        run_capture(src)
    except FTError as e:
        assert "recursion limit: " in e.message
    else:
        raise AssertionError("expected FTError")


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
