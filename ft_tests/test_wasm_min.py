"""Real .wasm via freestanding subset (VS LLVM clang or clang)."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.wasm_min import emit_freestanding_c, find_clang, compile_wasm

FIB = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10)) fib(20)}\n"


def test_freestanding_emits_c():
    c = emit_freestanding_c(FIB)
    assert "int f_fib(int n)" in c
    assert "ft_print" in c


def test_wasm_if_clang():
    clang = find_clang()
    if not clang:
        print("skip: no clang")
        return
    c = emit_freestanding_c(FIB)
    tmp = ROOT / "ft_examples" / "_wasm_test.c"
    w = ROOT / "ft_examples" / "_wasm_test.wasm"
    tmp.write_text(c, encoding="utf-8")
    ok, msg = compile_wasm(str(tmp), str(w), clang)
    assert ok, msg
    assert w.stat().st_size > 100
    # optional run via node
    import subprocess, json, os
    js = ROOT / "ft_examples" / "run_wasm.js"
    if js.exists():
        r = subprocess.run([r"C:\nvm4w\nodejs\node.exe", str(js), str(w)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert "55" in r.stdout and "6765" in r.stdout, r.stdout + r.stderr


if __name__ == "__main__":
    for n, fn in list(globals().items()):
        if n.startswith("test_") and callable(fn):
            fn()
            print("OK", n)
    print("all passed")
