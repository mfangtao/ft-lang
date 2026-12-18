"""Backend parity for Rg(a,b) and scientific notation floats."""
from __future__ import annotations

import contextlib
import io
import subprocess
import tempfile
from pathlib import Path

from ft.api import run
from ft.codegen_c import emit_c, find_c_compiler, compile_c_to_exe
from ft.codegen_js import emit_js

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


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


def test_rg_two_arg_parity():
    src = "F main(){O(Rg(2,5)) O(Rg(5,2)) O(Rg(0,3))}"
    vm = run_capture(src)
    assert "[2,3,4]" in vm and "[]" in vm and "[0,1,2]" in vm
    js = _run_js(src)
    assert "[2,3,4]" in js and "[]" in js and "[0,1,2]" in js
    nat = _run_native(src)
    if nat is not None:
        assert "[2,3,4]" in nat and "[]" in nat and "[0,1,2]" in nat


def test_rg_one_arg_still_works():
    src = "F main(){O(Rg(3)) O(Rg(0))}"
    assert "[0,1,2]" in run_capture(src)
    assert "[0,1,2]" in _run_js(src)
    nat = _run_native(src)
    if nat is not None:
        assert "[0,1,2]" in nat


def test_sci_notation_parity():
    src = "F main(){O(Y(1e-3)) O(2.5E2) O(1e-3*1000)}"
    vm = run_capture(src)
    assert "f" in vm
    assert "250" in vm
    assert "1" in vm
    js = _run_js(src)
    assert "250" in js
    nat = _run_native(src)
    if nat is not None:
        assert "250" in nat


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
