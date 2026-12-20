"""REPL tests — stdin capture against the in-process session/loop."""
from __future__ import annotations

import contextlib
import io
from pathlib import Path

from ft.repl import ReplSession, run_repl


def repl_lines(lines, cwd=None) -> str:
    """Feed lines (plus :quit) to `run_repl` via captured stdin/stdout."""
    stdin = io.StringIO("\n".join(lines) + "\n")
    stdout = io.StringIO()
    old = None
    if cwd is not None:
        import os
        old = os.getcwd()
        os.chdir(cwd)
    try:
        run_repl(stdin, stdout)
    finally:
        if old is not None:
            import os
            os.chdir(old)
    return stdout.getvalue()


def eval_all(lines):
    """Evaluate lines on one session; return (values, errors, outputs)."""
    s = ReplSession()
    values, errors, outs = [], [], []
    for line in lines:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            v, e, _ = s.eval(line)
        values.append(v)
        errors.append(e)
        outs.append(buf.getvalue())
    return values, errors, outs


# ---- basic loop --------------------------------------------------------------

def test_repl_arith():
    out = repl_lines(["1+2", ":quit"])
    assert "3" in out
    assert "ft>" in out


def test_repl_stdout_from_builtin():
    out = repl_lines(['O("hi")', ":quit"])
    assert "hi" in out


def test_repl_error_is_printed_not_fatal():
    out = repl_lines(["O(nope_undefined)", "1+1", ":quit"])
    assert "2" in out
    assert "undefined" in out.lower() or "nope" in out.lower()


def test_repl_eof_exits_clean():
    stdin = io.StringIO("1+1\n")  # no :quit — EOF
    stdout = io.StringIO()
    rc = run_repl(stdin, stdout)
    assert rc == 0
    assert "2" in stdout.getvalue()


# ---- persistence -------------------------------------------------------------

def test_repl_variable_persists():
    values, errors, _ = eval_all(["x=5", "x+1"])
    assert errors[0] is None and errors[1] is None
    assert values[1] == 6


def test_repl_function_persists():
    values, errors, _ = eval_all(["F double(n)=n*2", "double(21)"])
    assert errors == [None, None]
    assert values[1] == 42


def test_repl_redefine_function():
    values, errors, _ = eval_all(["F f(x)=1", "F f(x)=2", "f(0)"])
    assert errors == [None, None, None]
    assert values[2] == 2


def test_repl_record_and_use():
    values, errors, _ = eval_all([
        "R Pt{x,y}",
        "p=Pt{x:3,y:4}",
        "p.x*p.x+p.y*p.y",
    ])
    assert errors == [None, None, None]
    assert values[2] == 25


def test_repl_list_mutation_persists():
    values, errors, outs = eval_all([
        "xs=[1]",
        "P(xs,2)",
        "xs",
    ])
    assert errors == [None, None, None]
    assert values[2] == [1, 2]


def test_repl_lambda_persists():
    # a lambda stored in a session variable must stay callable on later lines
    values, errors, _ = eval_all(["f=(a)=>a*2", "f(21)"])
    assert errors == [None, None]
    assert values[1] == 42


def test_repl_lambda_closure_factory_persists():
    # nested lambda factory: each instance keeps its own captured callee
    values, errors, _ = eval_all([
        "mk=(f)=>(x)=>f(x-1)",
        "sq=(n)=>n*n",
        "cb=(n)=>n+100",
        "h1=mk(sq)",
        "h2=mk(cb)",
        "h1(3)",
        "h2(3)",
    ])
    assert errors == [None] * 7
    assert values[5] == 4     # sq(2)
    assert values[6] == 102   # cb(2)


def test_repl_lambda_sees_redefined_function():
    # a lambda defined before a redefinition must call the new function
    values, errors, _ = eval_all([
        "F g(x)=x+1",
        "h=(x)=>g(x-1)",
        "F g(x)=x+10",
        "h(5)",
        "h(6)",
    ])
    assert errors == [None] * 5
    assert values[3] == 14    # new g(4)
    assert values[4] == 15    # new g(5)


def test_repl_failed_line_keeps_session():
    # a line that fails midway must not leave its partial stores behind
    s = ReplSession()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        v, e, _ = s.eval("x=1")
        assert e is None
        v, e, _ = s.eval("y=x z=nope_undefined")
        assert e is not None
    v2, e2, _ = s.eval("y")
    assert e2 is not None            # y was rolled back
    v3, e3, _ = s.eval("x+1")
    assert e3 is None and v3 == 2    # x is intact


# ---- commands ----------------------------------------------------------------

def test_repl_help_command():
    out = repl_lines([":help", ":quit"])
    assert ":load" in out
    assert ":quit" in out


def test_repl_quit_short_forms():
    for cmd in (":quit", ":q", ":exit"):
        out = repl_lines(["1+1", cmd])
        assert "2" in out


def test_repl_unknown_command():
    out = repl_lines([":nope", ":quit"])
    assert "unknown" in out.lower() or "nope" in out.lower()


def test_repl_load(tmp_path=None):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        lib = Path(d) / "lib.ft"
        lib.write_text("F add(a,b)=a+b\n", encoding="utf-8")
        out = repl_lines([f":load {lib}", "add(20,22)", ":quit"])
        assert "42" in out


def test_repl_load_missing_file():
    out = repl_lines([":load ./no_such_file.ft", ":quit"])
    assert "cannot read" in out or "no_such" in out


def test_repl_clear():
    values, errors, _ = eval_all(["x=1", ":clear", "x"])
    assert errors[0] is None
    # after :clear, x is gone
    assert errors[2] is not None


# ---- session API -------------------------------------------------------------

def test_repl_session_eval_returns_value():
    s = ReplSession()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        v, e, _ = s.eval("40+2")
    assert e is None
    assert v == 42


def test_repl_parse_error_stays_alive():
    s = ReplSession()
    v, e, _ = s.eval("F main(){")
    assert e is not None
    v2, e2, _ = s.eval("1+1")
    assert e2 is None and v2 == 2


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
