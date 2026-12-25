"""Tests for Wc(s) / Head(s, n) — text helpers (ROADMAP30_C #77).

VM semantics first (word count, first-n-lines, edge cases, arity), then
cross-backend parity: JS (node) and C/native (compiler). Also locks the
lone-`\\r` Lines tail fix shared by C/native (VM pops the final segment
when empty AFTER the \\r strip).
"""
from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.api import run  # noqa: E402
from ft.errors import FTError  # noqa: E402


def _run(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# ---- VM semantics: Wc ------------------------------------------------------

def test_wc_basics():
    out = _run(
        'F main(){O(Wc("")) O(Wc("  ")) O(Wc("\\n\\t"))'
        ' O(Wc("a")) O(Wc("a b")) O(Wc("  a\\nb\\tc  "))}'
    )
    assert out == "0\n0\n0\n1\n2\n3\n", out


def test_wc_multibyte_words():
    # non-ASCII letters are word characters (only ASCII whitespace splits)
    out = _run('F main(){O(Wc("héllo wörld")) O(Wc("中文 词"))}')
    assert out == "2\n2\n", out


def test_wc_coerces_to_str():
    out = _run('F main(){O(Wc(123)) O(Wc(null))}')
    assert out == "1\n1\n", out


# ---- VM semantics: Head ----------------------------------------------------

def test_head_basics():
    out = _run(
        'F main(){O(Head("",3)) O(Head("a",5)) O(Head("a\\nb\\nc",2))'
        ' O(Head("a\\nb\\nc",9))}'
    )
    assert out == "\na\na\nb\na\nb\nc\n", out


def test_head_zero_and_negative():
    out = _run('F main(){O(Head("a\\nb",0)) O(Head("a\\nb",-2))}')
    assert out == "\n\n", out


def test_head_crlf_and_trailing_newline():
    # CRLF: one trailing \r stripped per line; trailing \n produces no empty line
    out = _run(
        'F main(){O(Head("a\\r\\nb\\r\\n",1)) O(Head("a\\nb\\n",2))'
        ' O(Head("a\\r\\nb",2))}'
    )
    assert out == "a\na\nb\na\nb\n", out


def test_head_truncates_float_n():
    out = _run('F main(){O(Head("a\\nb\\nc",2.7)) O(Head("a\\nb",1.2))}')
    assert out == "a\nb\na\n", out


def test_head_matches_composition():
    # Head(s,n) == J(Sl(Lines(s),0,n),"\n")
    srcs = ['"a\\nb\\nc"', '"a\\r\\nb\\r\\n"', '"x"', '"p\\n\\nq\\n"', '""']
    for s in srcs:
        out = _run(
            'F main(){s=%s n=2 O(Head(s,n)==J(Sl(Lines(s),0,n),"\\n"))}' % s
        )
        assert out == "true\n", (s, out)


def test_head_arity():
    for src in ('F main(){O(Head("a"))}', 'F main(){O(Head())}'):
        try:
            _run(src)
        except FTError:
            pass
        else:
            raise AssertionError(f"expected FTError for {src}")


def test_wc_arity():
    try:
        _run("F main(){O(Wc())}")
    except FTError:
        pass
    else:
        raise AssertionError("expected FTError for Wc()")


# ---- Lines lone-\r tail fix (shared with C/native parity) ------------------

def test_lines_lone_cr_tail():
    # VM pops the final segment when empty AFTER the \r strip — a lone
    # trailing \r (no newline) must not leave a phantom empty line.
    out = _run('F main(){O(Lines("\\r")) O(Lines("a\\n\\r")) O(Lines("a\\r"))}')
    assert out == "[]\n[a]\n[a]\n", out


# ---- cross-backend parity --------------------------------------------------

# Shared program exercising every semantic branch on string inputs only
# (Head's n stays int/float — native as_int rejects string widths, same
# as Pad).
_PARITY_SRC = (
    'F main(){'
    ' O(Wc("")) O(Wc("  ")) O(Wc("a")) O(Wc("a b"))'
    ' O(Wc("  a\\nb\\tc  ")) O(Wc("héllo wörld")) O(Wc("\\n\\t"))'
    ' O(Head("",3)) O(Head("a",5)) O(Head("a\\nb\\nc",2))'
    ' O(Head("a\\nb\\nc",9)) O(Head("a\\nb\\nc",0)) O(Head("a\\nb\\nc",-2))'
    ' O(Head("a\\r\\nb\\r\\n",1)) O(Head("a\\nb\\n",2)) O(Head("\\n",1))'
    ' O(Head("x",2.7)) O(Head("p\\nq\\nr",2))'
    ' O(Lines("\\r")) O(Lines("a\\n\\r")) O(Lines("a\\r"))'
    '}'
)


def _js_out(src: str) -> str:
    from ft.codegen_js import emit_js
    js = emit_js(src)
    with tempfile.TemporaryDirectory(prefix="ft_wchead_js_") as td:
        f = os.path.join(td, "t.js")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(js)
        r = subprocess.run(["node", f], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _c_out(src: str) -> str:
    from ft.codegen_c import emit_c, find_c_compiler, compile_c_to_exe
    comp = find_c_compiler()
    assert comp, "no C compiler"
    with tempfile.TemporaryDirectory(prefix="ft_wchead_c_") as td:
        c_path = os.path.join(td, "t.c")
        exe = os.path.join(td, "t.exe")
        with open(c_path, "w", encoding="utf-8") as fh:
            fh.write(emit_c(src))
        ok, cmd, outp = compile_c_to_exe(c_path, exe, comp)
        assert ok, f"compile failed: {cmd}\n{outp}"
        r = subprocess.run([exe], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _native_out(src: str) -> str:
    from ft.codegen_native import buildx
    from ft.codegen_c import find_c_compiler
    assert find_c_compiler(), "no C compiler"
    with tempfile.TemporaryDirectory(prefix="ft_wchead_nat_") as td:
        ft = os.path.join(td, "t.ft")
        exe = os.path.join(td, "t.exe")
        with open(ft, "w", encoding="utf-8") as fh:
            fh.write(src)
        code, exe_s = buildx(ft, exe)
        assert code == 0, "buildx failed"
        r = subprocess.run([exe_s], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def test_wchead_js_parity():
    if not shutil.which("node"):
        print("skip: no node")
        return
    vm, js = _run(_PARITY_SRC), _js_out(_PARITY_SRC)
    assert vm == js, f"vm={vm!r} js={js!r}"


def test_wchead_c_parity():
    from ft.codegen_c import find_c_compiler
    if not find_c_compiler():
        print("skip: no C compiler")
        return
    vm, c = _run(_PARITY_SRC), _c_out(_PARITY_SRC)
    assert vm == c, f"vm={vm!r} c={c!r}"


def test_wchead_native_parity():
    from ft.codegen_c import find_c_compiler
    if not find_c_compiler():
        print("skip: no C compiler")
        return
    vm, nat = _run(_PARITY_SRC), _native_out(_PARITY_SRC)
    assert vm == nat, f"vm={vm!r} native={nat!r}"


def test_wchead_gate_coverage():
    """buildc unknown-builtin gate must accept Wc/Head (registered in BI_TABLE)."""
    from ft.codegen_c import find_unsupported_builtins
    from ft.parser import parse
    src = 'F main(){O(Wc("a b")) O(Head("a\\nb",1))}\n'
    uns = find_unsupported_builtins(parse(src))
    assert not uns, uns


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
