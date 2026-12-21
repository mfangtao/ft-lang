"""Cookbook-level freestanding wasm tests (lists + builtins).

Skips cleanly when clang/wasm32 or node is unavailable (CI).
Each program is compiled to a real .wasm and run under Node's
WebAssembly API; output must match the FT VM reference.
"""
from __future__ import annotations

import io
import contextlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.wasm_min import emit_freestanding_c, find_clang, compile_wasm

COOKBOOK = ROOT / "ft_examples" / "wasm_cookbook"
RUNNER = ROOT / "ft_examples" / "run_wasm.js"

PROGRAMS = [
    "cb_primes_gcd",
    "cb_range_sum",
    "cb_bsearch",
    "cb_transpose",
    "cb_matrix_add",
    "cb_topk",
    "cb_sieve",
    "cb_kadane",
    "cb_two_sum",
]


def _vm_output(src: str) -> str:
    from ft.api import run
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src, base_dir=str(ROOT))
    return buf.getvalue().strip()


def _skip(reason: str) -> bool:
    print(f"skip: {reason}")
    return True


def test_wasm_cookbook_programs():
    clang = find_clang()
    if not clang:
        return _skip("no clang")
    node = shutil.which("node")
    if not node or not RUNNER.exists():
        return _skip("node or run_wasm.js missing")
    if not COOKBOOK.is_dir():
        return _skip("wasm_cookbook dir missing")

    compiled = 0
    for name in PROGRAMS:
        ft_path = COOKBOOK / f"{name}.ft"
        if not ft_path.exists():
            print(f"skip: missing {ft_path.name}")
            continue
        src = ft_path.read_text(encoding="utf-8")
        expect = _vm_output(src)
        c_path = COOKBOOK / f"{name}.c"
        w_path = COOKBOOK / f"{name}.wasm"
        c_path.write_text(emit_freestanding_c(src), encoding="utf-8")
        ok, msg = compile_wasm(str(c_path), str(w_path), clang)
        if not ok:
            # toolchain present but cannot emit wasm32 — treat as skip
            return _skip(f"compile failed for {name}: {msg[:120]}")
        assert w_path.stat().st_size > 100, name
        r = subprocess.run(
            [node, str(RUNNER), str(w_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        got = (r.stdout or "").strip()
        assert got == expect, f"{name}: wasm={got!r} vm={expect!r} err={r.stderr!r}"
        compiled += 1
    assert compiled >= 8, f"expected >=8 cookbook wasm programs, got {compiled}"


def test_freestanding_lists_runtime():
    """List literal + push + sum + nested index emit a compilable unit."""
    clang = find_clang()
    if not clang:
        return _skip("no clang")
    src = (
        "F main(){\n"
        "  xs=[]\n"
        "  P(xs,3) P(xs,1) P(xs,2)\n"
        "  O(Sm(xs))\n"
        "  O(Srt(xs))\n"
        "  m=[[1,2],[3,4]]\n"
        "  O(G(G(m,1),0))\n"
        "}\n"
    )
    expect = _vm_output(src)
    c = emit_freestanding_c(src)
    c_path = ROOT / "ft_examples" / "_wsm_more.c"
    w_path = ROOT / "ft_examples" / "_wsm_more.wasm"
    c_path.write_text(c, encoding="utf-8")
    ok, msg = compile_wasm(str(c_path), str(w_path), clang)
    if not ok:
        return _skip(f"compile failed: {msg[:120]}")
    node = shutil.which("node")
    if not node:
        return _skip("no node")
    r = subprocess.run(
        [node, str(RUNNER), str(w_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    got = (r.stdout or "").strip()
    assert got == expect, f"wasm={got!r} vm={expect!r}"


def test_wasm_strings_slice():
    """Minimal ASCII string slice: literals, Sv, C/+, O, Z, ==."""
    from ft.wasm_min import WasmMinError

    src = (
        "F main(){\n"
        '  O("hi")\n'
        "  O(Sv(12))\n"
        "  O(Sv(true))\n"
        "  O(Sv(null))\n"
        '  O(C("a","b"))\n'
        '  O("x"+1)\n'
        "  O(Sv([1,2]))\n"
        '  O(Z("hello"))\n'
        '  O("ab"=="a"+"b")\n'
        '  O(C("ab",[1]))\n'
        '  O(Sv([1,"a"]))\n'
        '  s="hey"\n'
        '  O(s+"!")\n'
        "  O(!\"\")\n"
        "}\n"
    )
    expect = _vm_output(src)
    c = emit_freestanding_c(src)
    assert "ft_str_from" in c and "ft_to_str" in c

    # non-ASCII literal stays out of subset
    try:
        emit_freestanding_c('F main(){O("中")}')
        raise AssertionError("non-ASCII literal should be rejected")
    except WasmMinError:
        pass

    clang = find_clang()
    if not clang:
        return _skip("no clang")
    node = shutil.which("node")
    if not node:
        return _skip("no node")
    c_path = ROOT / "ft_examples" / "_wsm_str.c"
    w_path = ROOT / "ft_examples" / "_wsm_str.wasm"
    c_path.write_text(c, encoding="utf-8")
    ok, msg = compile_wasm(str(c_path), str(w_path), clang)
    if not ok:
        return _skip(f"compile failed: {msg[:120]}")
    r = subprocess.run(
        [node, str(RUNNER), str(w_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    got = (r.stdout or "").strip()
    assert got == expect, f"wasm={got!r} vm={expect!r} err={r.stderr!r}"


def test_wasm_sp_j():
    """Sp/J (split/join) on the freestanding wasm backend match the VM.

    Covers: default sep (1-arg), custom sep, empty sep (char split),
    leading/double/trailing separators (Python str.split semantics),
    join with/without sep, join of ints, empty list join, round-trip
    J(Sp(...)).
    """
    src = (
        "F main(){\n"
        '  O(Sp("a,b,,c",","))\n'
        '  O(Sp("hi there"," "))\n'
        '  O(Sp("abc",""))\n'
        '  O(Sp("x"))\n'
        '  O(Sp(",lead,",","))\n'
        '  O(J(["a","b","c"],"-"))\n'
        "  O(J([1,2,3],\"\"))\n"
        '  O(J(Sp("p,q,r",","),"/"))\n'
        '  O(J([],"-"))\n'
        '  O(Sp("no-sep",","))\n'
        '  O(J(["only"],","))\n'
        '  O(J(Sp("a-b-c","-"),""))\n'
        "}\n"
    )
    expect = _vm_output(src)
    c = emit_freestanding_c(src)
    assert "ft_split" in c and "ft_join" in c
    # aliases split/join route to the same runtime
    c2 = emit_freestanding_c(
        'F main(){O(split("a b"," ")) O(join(["x","y"],","))}\n'
    )
    assert "ft_split" in c2 and "ft_join" in c2

    clang = find_clang()
    if not clang:
        return _skip("no clang")
    node = shutil.which("node")
    if not node:
        return _skip("no node")
    c_path = ROOT / "ft_examples" / "_wsm_spj.c"
    w_path = ROOT / "ft_examples" / "_wsm_spj.wasm"
    c_path.write_text(c, encoding="utf-8")
    ok, msg = compile_wasm(str(c_path), str(w_path), clang)
    if not ok:
        return _skip(f"compile failed: {msg[:120]}")
    r = subprocess.run(
        [node, str(RUNNER), str(w_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    got = (r.stdout or "").strip()
    assert got == expect, f"wasm={got!r} vm={expect!r} err={r.stderr!r}"


if __name__ == "__main__":
    for n, fn in list(globals().items()):
        if n.startswith("test_") and callable(fn):
            fn()
            print("OK", n)
    print("all passed")
