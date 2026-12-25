"""Property-based invariants for fmt / check / run (ROADMAP30_B #44).

The "hypothesis" here is ``ft_bench/proptest.py`` — a zero-dependency mini
engine (seeded cases + shrinking), because CI installs only the stdlib.

Corpus: ``FT_PROPS_N`` (default 120) deterministic random FT programs from a
typed grammar that mixes expr-heavy fuzz-style programs (loops / foreach /
if / lists / maps / runtime error paths) with templated shapes that exercise
the formatter (functions with params + annotations, records + shorthand,
lambdas, multi-assign, long literals that go multi-line, string escapes,
floats).  Default seed is fixed, so every run checks the same corpus;
``FT_PROPS_SEED`` / ``FT_PROPS_N`` / ``FT_PROPS_SOUP_N`` override.

Properties (P1–P11):
  P1  fmt idempotent          fmt(fmt(s)) == fmt(s)
  P2  fmt parse-preserving    parse(fmt(s)) succeeds
  P3  fmt run-preserving      run(s) == run(fmt(s))  (stdout/result or error, modulo line:col)
  P4  fmt check-preserving    check(s) (code, message) list == check(fmt(s))
  P5  run deterministic       run(s) twice gives the same outcome
  P6  run never leaks a raw Python exception (clean FTError is fine)
  P7  lint idempotent         lint(lint(s)) == lint(s) and pass 2 reports no fixes
  P8  lint no-op on valid     parse(s) succeeds => lint(s) == (s, [])
  P9  soup: check_source never raises, always returns a list
  P10 soup: fmt_source raises only FTError; when it succeeds output is parseable + idempotent
  P11 soup: lint_source never raises; output is lint-idempotent

A property failure is reported as a ``PropertyFailed`` carrying seed + case
+ the failing source so it can be reproduced and minimised by hand.
"""
from __future__ import annotations

import contextlib
import io
import os
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ft_bench"))

from ft.api import run  # noqa: E402
from ft.checker import check_source  # noqa: E402
from ft.errors import FTError  # noqa: E402
from ft.fmt import fmt_source  # noqa: E402
from ft.lint import lint_source  # noqa: E402
from ft.parser import parse  # noqa: E402
from ft_bench.proptest import PropertyFailed, for_all, shrinks  # noqa: E402
from fuzz_small import Gen  # noqa: E402

SEED = int(os.environ.get("FT_PROPS_SEED", "20261224"))
N = int(os.environ.get("FT_PROPS_N", "120"))
SOUP_N = int(os.environ.get("FT_PROPS_SOUP_N", "300"))


# ---- program generator -----------------------------------------------------

def _tpl_fn(rng: random.Random) -> str:
    """Function declaration (one-liner or block) + a call site."""
    k = rng.randint(0, 3)
    names = [f"p{i}" for i in range(k)]
    params = ", ".join(x + (": n" if rng.random() < 0.3 else "") for x in names)
    op = rng.choice(["+", "-", "*"])
    if k == 0:
        body = f" {rng.randint(-5, 9)}"
    elif k == 1:
        body = f" {names[0]} {op} {rng.randint(1, 9)}"
    else:
        body = f" {names[0]} {op} {names[1]}"
        if k == 3:
            body += f" + {names[2]}"
    ret = rng.choice(["", " n"])
    if rng.random() < 0.6:
        head = f"F fn0({params}){ret} ={body}"
    else:
        head = f"F fn0({params}){ret} {{\n  return{body}\n}}"
    call = "fn0(" + ", ".join(str(rng.randint(-3, 9)) for _ in names) + ")"
    tail = rng.choice([f"O({call})", f"x = {call}\nO(x)"])
    return head + "\n" + tail


def _tpl_rec(rng: random.Random) -> str:
    """Record declaration + literal (explicit or shorthand) + field read."""
    fields = ["a", "b"] + (["c"] if rng.random() < 0.5 else [])
    decl = ", ".join(f + (": n" if rng.random() < 0.6 else "") for f in fields)
    if rng.random() < 0.5:
        pre = "a = %d\nb = %d\nc = %d\n" % tuple(rng.randint(0, 9) for _ in range(3))
        lit = "Rec0{" + ", ".join(fields) + "}"
    else:
        pre = ""
        lit = "Rec0{" + ", ".join(f"{f}: {rng.randint(-4, 9)}" for f in fields) + "}"
    read = rng.choice(fields)
    return f"R Rec0{{{decl}}}\n{pre}r = {lit}\nO(r.{read})"


def _tpl_lambda(rng: random.Random) -> str:
    k = rng.randint(0, 2)
    names = [f"q{i}" for i in range(k)]
    op = rng.choice(["+", "-", "*"])
    if k == 0:
        body = f" {rng.randint(0, 9)}"
    elif k == 1:
        body = f" {names[0]} {op} {rng.randint(1, 9)}"
    else:
        body = f" {names[0]} {op} {names[1]}"
    args = ", ".join(str(rng.randint(0, 9)) for _ in names)
    fname = rng.choice(["f", "g0"])
    return f"{fname} = ({', '.join(names)}) =>{body}\nO({fname}({args}))"


def _tpl_multi(rng: random.Random) -> str:
    n = rng.choice([2, 3])
    names = ["a", "b", "c"][:n]
    vals = [str(rng.randint(-4, 20)) for _ in names]
    return f"{', '.join(names)} = {', '.join(vals)}\nO({'+'.join(names)})"


def _tpl_long(rng: random.Random) -> str:
    """Literals past the 60-column budget, nested in many expression positions."""
    m = rng.randint(12, 30)
    xs = "[" + ", ".join(str(rng.randint(-9, 99)) for _ in range(m)) + "]"
    shape = rng.choice(["assign", "call", "binop", "map", "tern", "loop", "fn", "nested"])
    if shape == "assign":
        return f"xs = {xs}\nO(Z(xs))"
    if shape == "call":
        return f"O({xs})"
    if shape == "binop":
        return f"x = {xs} + {xs}\nO(Z(x))"
    if shape == "map":
        return 'm = {"k": %s, "z": %s}\nO(Z(m))' % (xs, xs)
    if shape == "tern":
        return f"x = 1 < 2 ? {xs} : [1]\nO(Z(x))"
    if shape == "loop":
        return f"s = 0 V x {xs}{{ s = s + x }}\nO(s)"
    if shape == "fn":
        return f"F big() = {xs}\nO(Z(big()))"
    return f"xs = [{xs}, {xs}]\nO(Z(xs))"


_TEMPLATES = [_tpl_fn, _tpl_rec, _tpl_lambda, _tpl_multi, _tpl_long]

# random token soup: valid FT fragments glued together with no grammar
_SOUP_TOKENS = [
    "F", "R", "main", "(", ")", "{", "}", "=", "O", "1", "2.5", '"s"', "[", "]",
    "+", "-", "*", "/", "%", "<", ">", "==", "&&", "||", "?", ":", "~", "T",
    "V", "x", "y", "m", "p", "I", "//c\n", "#c\n", "\n", " ", "  ", "\t",
    "P", "Rg", "Sp", "C", "J", "Srt", "Len", "<=", ">=", "!=", "..", "&", "|",
    "!", "_a", "->", ",", ".", "$", "@", "=>", "\\", "'", "return", "break",
    "continue", "true", "false", "null",
]


def _gen_program(rng: random.Random) -> str:
    if rng.random() < 0.45:
        return Gen(rng).program()
    return rng.choice(_TEMPLATES)(rng)


def _gen_soup(rng: random.Random) -> str:
    return "".join(rng.choice(_SOUP_TOKENS) for _ in range(rng.randint(1, 40)))


# ---- observation helpers ---------------------------------------------------

_LOC = re.compile(r"^\d+:\d+: ")


def _outcome(src: str) -> tuple:
    """(kind, text, detail) — stdout+result when clean, error otherwise.

    Error text is stripped of its ``line:col:`` prefix: fmt legitimately moves
    code to other lines/columns, but the error itself must stay identical.
    """
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            value = run(src)
        return ("ok", buf.getvalue(), repr(value))
    except FTError as e:
        return ("fterr", _LOC.sub("", str(e)), type(e).__name__)
    except Exception as e:  # noqa: BLE001 - a raw Python leak is a bug
        return ("crash", f"{type(e).__name__}: {e}", "")


def _diag_sig(src: str) -> list:
    return [(d.code, d.message) for d in check_source(src)]


# ---- P1–P8: program corpus -------------------------------------------------

def _prop_parseable(src: str) -> None:
    parse(src)


def _prop_fmt_idempotent(src: str) -> None:
    once = fmt_source(src)
    twice = fmt_source(once)
    assert twice == once, f"fmt not idempotent\n---once---\n{once}\n---twice---\n{twice}"


def _prop_fmt_parse_preserving(src: str) -> None:
    try:
        parse(fmt_source(src))
    except FTError as e:
        raise AssertionError(f"fmt output does not parse: {e}") from e


def _prop_fmt_preserves_run(src: str) -> None:
    before = _outcome(src)
    after = _outcome(fmt_source(src))
    assert before == after, f"run changed after fmt: {before!r} -> {after!r}"


def _prop_fmt_preserves_check(src: str) -> None:
    before = _diag_sig(src)
    after = _diag_sig(fmt_source(src))
    assert before == after, f"check changed after fmt: {before!r} -> {after!r}"


def _prop_run_deterministic(src: str) -> None:
    first = _outcome(src)
    second = _outcome(src)
    assert first == second, f"run not deterministic: {first!r} vs {second!r}"


def _prop_run_no_python_crash(src: str) -> None:
    kind, text, _ = _outcome(src)
    assert kind != "crash", f"raw Python exception leaked from run(): {text}"


def _prop_lint_idempotent(src: str) -> None:
    once, fixes = lint_source(src)
    twice, fixes2 = lint_source(once)
    assert twice == once, f"lint not idempotent\n---once---\n{once}\n---twice---\n{twice}"
    assert not fixes2, f"second lint pass still reports fixes: {[(f.rule, f.line) for f in fixes2]}"


def _prop_lint_noop_on_valid(src: str) -> None:
    parse(src)  # precondition: only well-formed programs are checked here
    out, fixes = lint_source(src)
    assert out == src, f"lint rewrote an already-valid program: {out!r}"
    assert not fixes, f"lint reported fixes on a valid program: {[(f.rule, f.line) for f in fixes]}"


def _check_corpus(label: str, prop) -> int:
    return for_all(label, _gen_program, prop, n=N, seed=SEED)


# ---- P9–P11: token soup (robustness: never crash on garbage) ---------------

def _prop_soup_check(src: str) -> None:
    diags = check_source(src)
    assert isinstance(diags, list), f"check_source returned {type(diags).__name__}"


def _prop_soup_fmt(src: str) -> None:
    try:
        once = fmt_source(src)
    except FTError:
        return  # a clean parse error is the expected outcome for garbage
    try:
        parse(once)
    except FTError as e:
        raise AssertionError(f"fmt output does not parse: {e}") from e
    assert fmt_source(once) == once, f"fmt not idempotent on its own output: {once!r}"


def _prop_soup_lint(src: str) -> None:
    once, _ = lint_source(src)
    again, fixes2 = lint_source(once)
    assert again == once, f"lint not idempotent on garbage: {once!r} -> {again!r}"
    assert not fixes2, f"second lint pass still fixes garbage: {[(f.rule, f.line) for f in fixes2]}"


# ---- engine self-tests -----------------------------------------------------

def test_engine_passes_and_counts():
    seen = []
    n = for_all("x*x >= 0", lambda rng: rng.randint(-50, 50),
                lambda x: seen.append(x) or (x * x >= 0), n=40, seed=3)
    assert n == 40 and len(seen) == 40


def test_engine_cases_are_deterministic():
    def sample():
        out = []
        for_all("collect", lambda rng: rng.randint(0, 10**6), lambda x: out.append(x) or True,
                n=25, seed=99)
        return out

    assert sample() == sample()


def test_engine_shrinks_int_to_boundary():
    try:
        for_all("sum < 50", lambda rng: [rng.randint(0, 100)], lambda xs: sum(xs) < 50,
                n=200, seed=7)
    except PropertyFailed as e:
        assert e.failure.value == [50], f"expected shrunk [50], got {e.failure.value!r}"
        assert e.failure.shrinks > 0
    else:
        raise AssertionError("property should have failed on some case")


def test_engine_shrinks_list_to_minimal_length():
    try:
        for_all("len < 4",
                lambda rng: [rng.randint(0, 50) for _ in range(rng.randint(1, 8))],
                lambda xs: len(xs) < 4, n=200, seed=11)
    except PropertyFailed as e:
        assert e.failure.value == [0, 0, 0, 0], f"expected [0, 0, 0, 0], got {e.failure.value!r}"
    else:
        raise AssertionError("property should have failed on some case")


def test_engine_string_shrinker_is_strictly_smaller():
    for s in ["", "a", "abc", "hello world"]:
        for c in shrinks(s):
            assert len(c) < len(s), (s, c)
    for xs in [[], [1], [1, 2, 3], (5, 6)]:
        for c in shrinks(xs):
            assert len(c) < len(xs) or list(c) != list(xs), (xs, c)


def test_engine_reports_unexpected_exception_as_failure():
    def boom(_):
        raise ValueError("kaboom")

    try:
        for_all("boom", lambda rng: rng.randint(0, 9), boom, n=5, seed=1)
    except PropertyFailed as e:
        assert "ValueError: kaboom" in e.failure.message
        assert isinstance(e, AssertionError)
    else:
        raise AssertionError("leaking exception must count as a failed property")


def test_engine_failure_carries_repro_info():
    gen = lambda rng: rng.randint(0, 100)  # noqa: E731
    prop = lambda x: x < 90  # noqa: E731
    try:
        for_all("x < 90", gen, prop, n=200, seed=5)
    except PropertyFailed as e:
        f = e.failure
        assert f.label == "x < 90" and f.seed == 5 and 0 <= f.case < 200
        assert f.value == 90, f"expected shrunk 90, got {f.value!r}"
        assert "seed=5" in str(e) and "case=" in str(e)
        # the reported (seed, case) reproduces a failing original sample
        original = gen(random.Random(f"{f.seed}:{f.case}"))
        assert original >= 90, original
    else:
        raise AssertionError("property should have failed on some case")


# ---- P1–P8 over the program corpus ----------------------------------------

def test_prop_corpus_is_parseable():
    assert _check_corpus("corpus parseable", _prop_parseable) == N


def test_prop_corpus_covers_success_and_clean_error():
    """Non-vacuity: the corpus exercises both clean runs and clean FTErrors."""
    kinds = [_outcome(_gen_program(random.Random(f"{SEED}:{i}")))[0] for i in range(N)]
    ok, err = kinds.count("ok"), kinds.count("fterr")
    assert kinds.count("crash") == 0, "corpus produced a raw Python crash"
    assert ok >= N // 5, f"too few clean runs: {ok}/{N}"
    assert err >= 1, f"no runtime error paths exercised: {err}/{N}"
    assert ok + err == N


def test_prop_fmt_idempotent():
    assert _check_corpus("fmt idempotent", _prop_fmt_idempotent) == N


def test_prop_fmt_parse_preserving():
    assert _check_corpus("fmt parse-preserving", _prop_fmt_parse_preserving) == N


def test_prop_fmt_preserves_run():
    assert _check_corpus("fmt run-preserving", _prop_fmt_preserves_run) == N


def test_prop_fmt_preserves_check():
    assert _check_corpus("fmt check-preserving", _prop_fmt_preserves_check) == N


def test_prop_run_deterministic():
    assert _check_corpus("run deterministic", _prop_run_deterministic) == N


def test_prop_run_no_python_crash():
    assert _check_corpus("run no raw crash", _prop_run_no_python_crash) == N


def test_prop_lint_idempotent():
    assert _check_corpus("lint idempotent", _prop_lint_idempotent) == N


def test_prop_lint_noop_on_valid():
    assert _check_corpus("lint no-op on valid", _prop_lint_noop_on_valid) == N


# ---- P9–P11 over token soup ------------------------------------------------

def test_prop_soup_check_never_crashes():
    assert for_all("soup check", _gen_soup, _prop_soup_check, n=SOUP_N, seed=SEED) == SOUP_N


def test_prop_soup_fmt_only_raises_fterror():
    assert for_all("soup fmt", _gen_soup, _prop_soup_fmt, n=SOUP_N, seed=SEED) == SOUP_N


def test_prop_soup_lint_never_crashes():
    assert for_all("soup lint", _gen_soup, _prop_soup_lint, n=SOUP_N, seed=SEED) == SOUP_N


if __name__ == "__main__":
    import time

    t0 = time.time()
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed  (N=%d soup=%d seed=%d, %.2fs)" % (N, SOUP_N, SEED, time.time() - t0))
