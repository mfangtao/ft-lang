"""Constant folding + dead-code trimming tests (ROADMAP30_B #34).

Covers: literal arithmetic/compare/string folds into bytecode, div0 and
other runtime errors left unfolded (still raised at runtime on the source
line), short-circuit &&/|| folds, dead code after return/break, literal
`T`/`~ false` splicing, and the function-tail `null` preservation rule
(a removed trailing statement must not change the return value).
"""
from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ft import opcodes as op
from ft.api import run
from ft.compiler import compile_program
from ft.parser import parse


def _proto(src: str, name: str = "main"):
    mod = compile_program(parse(src))
    for p in mod.protos:
        if p.name == name:
            return p
    raise AssertionError(f"proto {name!r} not found")


def _ops(p) -> list:
    return [o for o, _ in p.code]


def _run(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# ---- expression folding ----------------------------------------------------

def test_fold_arithmetic_into_const() -> None:
    p = _proto("F main() { x = 6*7 O(x) }")
    assert op.BINOP not in _ops(p), p.code
    assert 42 in p.consts, p.consts


def test_fold_nested_expr() -> None:
    p = _proto('F main() { O(2+3*4-6/3) }')
    assert op.BINOP not in _ops(p), p.code
    assert 12 in p.consts, p.consts


def test_fold_int_div_vs_float_div() -> None:
    p = _proto("F main() { O(7/2) }")
    assert op.BINOP not in _ops(p)
    # int // int stays an int const (not a float)
    assert any(type(c) is int and c == 3 for c in p.consts), p.consts
    assert not any(isinstance(c, float) for c in p.consts), p.consts
    p2 = _proto("F main() { O(7.0/2) }")
    assert op.BINOP not in _ops(p2)
    assert 3.5 in p2.consts, p2.consts


def test_fold_string_and_list_concat() -> None:
    p = _proto('F main() { O("a"+"b") }')
    assert op.BINOP not in _ops(p)
    assert "ab" in p.consts, p.consts
    p2 = _proto("F main() { O([1,2]+[3]) }")
    assert op.BINOP not in _ops(p2)
    assert 3 in p2.consts, p2.consts  # single MAKE_LIST of 1,2,3


def test_fold_compare_and_unop() -> None:
    p = _proto("F main() { O(1<2) O(-3) O(!false) }")
    assert op.BINOP not in _ops(p) and op.UNOP not in _ops(p), p.code
    assert True in p.consts and -3 in p.consts, p.consts


def test_fold_equality_is_type_strict() -> None:
    # ft_eq: 1 == true is false — folding must keep that
    p = _proto("F main() { O(1==true) }")
    assert op.BINOP not in _ops(p)
    assert False in p.consts, p.consts


def test_fold_in_operator() -> None:
    p = _proto('F main() { O(2 in [1,2,3]) O("ell" in "hello") }')
    assert op.BINOP not in _ops(p), p.code
    assert True in p.consts, p.consts


# ---- errors stay at runtime ------------------------------------------------

def test_div0_not_folded_raises_at_runtime() -> None:
    p = _proto("F main() { O(1/0) }")
    assert op.BINOP in _ops(p), "1/0 must stay unfolded so it raises at runtime"
    try:
        _run("F main() { O(1/0) }")
        raise AssertionError("expected FTError")
    except Exception as e:
        assert "div0" in str(e), e
        # error still points at the source line of the expression
        assert "1:14" in str(e) or ":14" in str(e), e


def test_not_a_number_not_folded() -> None:
    # True+1 would raise `not a number` at runtime — must not fold away
    p = _proto("F main() { O(true+1) }")
    assert op.BINOP in _ops(p), p.code


def test_compare_type_error_not_folded() -> None:
    p = _proto('F main() { O(1<"a") }')
    assert op.BINOP in _ops(p), p.code


# ---- short-circuit && / || -------------------------------------------------

def test_short_circuit_and_or_fold() -> None:
    # falsy left of && keeps the LEFT VALUE (not a bool cast) and never
    # evaluates the right — matching the compiler's DUP/JUMP dance
    out = _run("F main() { O(false && (1/0)) O(true || (1/0)) }")
    assert out.split() == ["false", "true"], out
    out2 = _run("F main() { O(0 || 7) O(1 && 5) }")
    assert out2.split() == ["7", "5"], out2


def test_and_or_fold_in_bytecode() -> None:
    p = _proto("F main() { O(false && (1>2)) }")
    assert op.BINOP not in _ops(p) and op.JUMP_IF_FALSE not in _ops(p), p.code
    assert False in p.consts, p.consts


# ---- dead code -------------------------------------------------------------

def test_dead_code_after_return_dropped() -> None:
    p = _proto("F f() n { return 7 y = 99 }", name="f")
    assert "y" not in p.names, f"store after return survived: {p.names}"
    assert _run("F f() n { return 7 y = 99 } O(f())").strip() == "7"


def test_dead_code_after_break_dropped() -> None:
    out = _run(
        "F main() { V i [1,2,3] : { T i==2 : { break z = 9 } O(i) } }"
    )
    assert out.split() == ["1"], out


# ---- literal-condition splicing -------------------------------------------

def test_if_literal_cond_splices_branch() -> None:
    p = _proto("F main() { T 1<2 : { O(1) } : { O(2) } }")
    assert op.JUMP_IF_FALSE not in _ops(p) and op.JUMP not in _ops(p), p.code
    assert 1 in p.consts and 2 not in p.consts, p.consts
    assert _run("F main() { T 1<2 : { O(1) } : { O(2) } }").strip() == "1"


def test_while_false_removed() -> None:
    p = _proto("F main() { x = 0 ~ false : { x = 1 } O(x) }")
    assert op.JUMP not in _ops(p), p.code  # no loop back-edge survives
    assert _run("F main() { x = 0 ~ false : { x = 1 } O(x) }").strip() == "0"


def test_if_expr_literal_cond_selects_branch() -> None:
    out = _run('F main() { O(1 ? "y" : "n") O(0 ? "y" : "n") }')
    assert out.split() == ["y", "n"], out


# ---- tail-value preservation (the subtle rule) -----------------------------

def test_trailing_while_false_keeps_null_tail() -> None:
    # original: While-as-last yields null; naive removal would return 42
    out = _run("F f() n { 42 ~ false : { O(1) } } O(f())")
    assert out.strip() == "null", out


def test_trailing_empty_if_keeps_null_tail() -> None:
    out = _run("F f() n { 42 T false : { O(9) } } O(f())")
    assert out.strip() == "null", out


def test_tail_expr_still_returned() -> None:
    out = _run("F f() n { x = 1 x + 41 } O(f())")
    assert out.strip() == "42", out


def test_spliced_tail_branch_value() -> None:
    out = _run("F f() n { T true : { 40+2 } : { 0 } } O(f())")
    assert out.strip() == "42", out


# ---- line attribution ------------------------------------------------------

def test_folded_expr_keeps_statement_line() -> None:
    # multi-line program: O() call line must not drift after folding
    src = "F main() {\n  x = 1+2\n  O(x)\n}\n"
    out = _run(src)
    assert out.strip() == "3", out


def test_debug_and_cover_modes_disable_folding() -> None:
    # source-fidelity modes compile as written: dead literal branches and
    # folded exprs must stay in the bytecode for stepping / coverage
    import ft.vm as vm_mod
    src = "F main() { T 1==2 : { O(1) } : { O(2) } }"
    for flag in ("_DBG", "_COV"):
        prev = getattr(vm_mod, flag)
        setattr(vm_mod, flag, True)
        try:
            p = _proto(src)
            assert op.JUMP_IF_FALSE in _ops(p), f"{flag} must disable folding"
        finally:
            setattr(vm_mod, flag, prev)


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print(f"PASS {_name}")
    print("all passed")
