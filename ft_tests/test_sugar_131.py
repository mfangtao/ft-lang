"""1.3.1 language sugar: `for i in 0..n`, `Or(a,b)` (null-based), `ft fmt --diff`."""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import tempfile
from pathlib import Path

from ft.api import run
from ft.checker import check_source
from ft.codegen_c import emit_c, find_c_compiler, compile_c_to_exe
from ft.codegen_js import emit_js
from ft.fmt import fmt_source
from ft.lexer import lex
from ft.parser import parse

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def ft_cli(*args, cwd=None):
    return subprocess.run(
        [PY, "-m", "ft", *args],
        capture_output=True, text=True, cwd=str(cwd or ROOT), encoding="utf-8",
    )


def _run_js(src: str):
    js = emit_js(src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _run_native(src: str):
    comp = find_c_compiler()
    if not comp:
        return None
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        c_path, exe_path = d / "t.c", d / "t.exe"
        c_path.write_text(emit_c(src), encoding="utf-8")
        ok, cmd, out = compile_c_to_exe(str(c_path), str(exe_path), comp)
        assert ok, f"compile failed: {cmd}\n{out}"
        r = subprocess.run([str(exe_path)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


# ---- for i in 0..n  →  V i Rg(n) ----

def test_for_range_lex():
    kinds = [(t.kind, t.val) for t in lex("for i in 0..n") if t.kind != "eof"]
    assert kinds == [
        ("id", "for"), ("id", "i"), ("id", "in"),
        ("num", "0"), ("op", ".."), ("id", "n"),
    ]


def test_for_range_matches_rg_n():
    sugar = run_capture("F main(){t=0 for i in 0..4{t=t+i} O(t)}")
    canon = run_capture("F main(){t=0 V i Rg(4){t=t+i} O(t)}")
    assert sugar == canon
    assert "6" in sugar


def test_for_range_two_bounds():
    sugar = run_capture("F main(){t=0 for i in 2..5{t=t+i} O(t)}")
    canon = run_capture("F main(){t=0 V i Rg(2,5){t=t+i} O(t)}")
    assert sugar == canon
    assert "9" in sugar


def test_for_range_zero_start_desugars_rg_n():
    from ft import ast as A
    prog = parse("F main(){for i in 0..n{O(i)}}")
    fn = prog.decls[0]
    fe = fn.body[0]
    assert isinstance(fe, A.ForEach)
    assert fe.var == "i"
    assert isinstance(fe.iterable, A.Call)
    assert fe.iterable.fn.id == "Rg"
    assert len(fe.iterable.args) == 1  # 0..n → Rg(n)


def test_for_range_general_desugars_rg_ab():
    from ft import ast as A
    prog = parse("F main(){for i in 2..5{O(i)}}")
    fe = prog.decls[0].body[0]
    assert isinstance(fe.iterable, A.Call)
    assert fe.iterable.fn.id == "Rg"
    assert len(fe.iterable.args) == 2


def test_for_in_iterable_still_works():
    out = run_capture('F main(){t=0 for x in [1,2,3]{t=t+x} O(t)}')
    assert "6" in out


def test_for_range_break_continue():
    out = run_capture(
        "F main(){t=0 for i in 0..5{T i==2{continue} T i==4{break} t=t+i} O(t)}"
    )
    assert "4" in out  # 0+1+3


def test_for_range_fmt_canonical():
    out = fmt_source("F main(){for i in 0..3{O(i)}}\n")
    assert "V i Rg(3)" in out
    assert "for i" not in out


def test_for_id_still_usable_as_name():
    # `for` is contextual — a plain assign named `for` must still parse
    src = "F main(){for=1 O(for)}"
    out = run_capture(src)
    assert "1" in out


def test_for_range_checker_ok():
    diags = check_source("F main(){for i in 0..3{O(i)}}")
    assert diags == [] or all(d.severity != "error" for d in diags)


def test_for_range_parity():
    src = "F main(){t=0 for i in 2..5{t=t+i} O(t) u=0 for j in 0..3{u=u+j} O(u)}"
    vm = run_capture(src)
    assert "9" in vm and "3" in vm
    js = _run_js(src)
    assert "9" in js and "3" in js
    nat = _run_native(src)
    if nat is not None:
        assert "9" in nat and "3" in nat


# ---- Or(a,b): null-based default ----

def test_or_null_based():
    out = run_capture("F main(){O(Or(null,5)) O(Or(1,5)) O(Or(0,5)) O(Or(false,5))}")
    lines = out.strip().splitlines()
    assert lines[0] == "5"
    assert lines[1] == "1"
    assert lines[2] == "0"       # 0 is not null — kept
    assert lines[3] == "false"   # false is not null — kept


def test_or_empty_string_kept():
    out = run_capture('F main(){O(Or("",5)) O(Or(null,"d"))}')
    lines = out.splitlines()  # keep empty first line
    assert lines[0] == ""
    assert lines[1] == "d"


def test_or_with_get():
    out = run_capture('F main(){d={} O(Or(G(d,"k"),0)) d["k"]=7 O(Or(G(d,"k"),0))}')
    lines = out.strip().splitlines()
    assert lines[0] == "0"
    assert lines[1] == "7"


def test_or_registered():
    from ft.builtins import BUILTINS, BUILTIN_ARITY
    assert "Or" in BUILTINS
    assert BUILTIN_ARITY["Or"] == (2, 2)
    assert set(BUILTINS) == set(BUILTIN_ARITY)


def test_or_arity_error():
    diags = check_source("F main(){O(Or(1))}")
    assert any("Or" in d.message for d in diags)


def test_or_parity():
    src = 'F main(){O(Or(null,5)) O(Or(1,5)) O(Or(0,5)) O(Or(false,5)) O(Or("",5))}'
    vm = run_capture(src)
    js = _run_js(src)
    assert vm.splitlines() == ["5", "1", "0", "false", ""]
    assert js.splitlines() == ["5", "1", "0", "false", ""]
    nat = _run_native(src)
    if nat is not None:
        assert nat.splitlines() == ["5", "1", "0", "false", ""]


# ---- ft fmt --diff ----

def test_fmt_diff_clean(tmp_path):
    src = "F main() = O(1)\n"
    f = tmp_path / "clean.ft"
    f.write_text(src, encoding="utf-8")
    r = ft_cli("fmt", "--diff", str(f))
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout == ""


def test_fmt_diff_dirty(tmp_path):
    src = "F main(){O(1)}\n"
    f = tmp_path / "dirty.ft"
    f.write_text(src, encoding="utf-8")
    r = ft_cli("fmt", "--diff", str(f))
    assert r.returncode == 1, r.stdout + r.stderr
    assert r.stdout.startswith("---") or "---" in r.stdout
    assert "+++" in r.stdout
    assert "@@" in r.stdout  # unified diff hunk header
    assert "-F main(){O(1)}" in r.stdout or "-F main(){O(1)}\n" in r.stdout
    assert "+F main() = O(1)" in r.stdout


def test_fmt_diff_does_not_write(tmp_path):
    src = "F main(){O(1)}\n"
    f = tmp_path / "keep.ft"
    f.write_text(src, encoding="utf-8")
    r = ft_cli("fmt", "--diff", str(f))
    assert r.returncode == 1
    assert f.read_text(encoding="utf-8") == src


def test_fmt_diff_idempotent_after_write(tmp_path):
    src = "F main(){O(1)}\n"
    f = tmp_path / "idem.ft"
    f.write_text(src, encoding="utf-8")
    r0 = ft_cli("fmt", "-w", str(f))
    assert r0.returncode == 0
    r1 = ft_cli("fmt", "--diff", str(f))
    assert r1.returncode == 0
    assert r1.stdout == ""


def test_fmt_diff_matches_fmt_source():
    src = "F main(){O(1)}\n"
    assert fmt_source(src) != src  # the --diff dirty case


if __name__ == "__main__":
    import pytest
    raise SystemExit(pytest.main([__file__, "-q"]))
