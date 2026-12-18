"""Result API tests: Ok/Err records + Unwrap/IsErr builtins (VM + JS parity)."""
from __future__ import annotations

import contextlib
import io
import shutil
import subprocess
import sys
from pathlib import Path

try:
    import pytest
except ImportError:
    class _Raises:
        def __init__(self, exc):
            self.exc = exc
            self.value = None
        def __enter__(self):
            return self
        def __exit__(self, et, ev, tb):
            if et is None:
                raise AssertionError(f"expected {self.exc}")
            if not issubclass(et, self.exc):
                return False
            self.value = ev
            return True

    class _PytestStub:
        @staticmethod
        def raises(exc):
            return _Raises(exc)

        class mark:
            @staticmethod
            def parametrize(*a, **k):
                def deco(f):
                    return f
                return deco

    pytest = _PytestStub()


from ft.api import compile_source, run
from ft.builtins import BUILTINS, BUILTIN_ARITY
from ft.errors import FTError

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# ---- registry --------------------------------------------------------------
def test_result_builtins_registered():
    for name in ("Ok", "Err", "Unwrap", "IsErr"):
        assert name in BUILTINS
        assert BUILTIN_ARITY[name] == (1, 1)


# ---- VM semantics ----------------------------------------------------------
def test_ok_unwrap():
    assert run_capture("F main(){O(Unwrap(Ok(42)))}") .strip() == "42"


def test_err_iserr():
    out = run_capture('F main(){r=Err("boom") O(IsErr(r)) O(IsErr(Ok(1)))}')
    assert out.split() == ["true", "false"]


def test_ok_fields_and_type():
    out = run_capture('F main(){r=Ok(7) O(Y(r)) O(r.v) e=Err("x") O(Y(e)) O(e.e)}')
    assert out.split() == ["Ok", "7", "Err", "x"]


def test_print_record_repr():
    assert run_capture("F main(){O(Ok(1))}").strip() == "Ok{v:1}"
    assert run_capture('F main(){O(Err("e"))}').strip() == "Err{e:e}"


def test_unwrap_err_raises():
    with pytest.raises(FTError) as ei:
        run_capture('F main(){O(Unwrap(Err("boom")))}')
    assert "Unwrap: Err boom" in str(ei.value)


def test_unwrap_not_result_raises():
    with pytest.raises(FTError) as ei:
        run_capture("R Pt{x}\nF main(){O(Unwrap(Pt{x:1}))}")
    assert "not a Result" in str(ei.value)


def test_guard_catches_unwrap_err():
    out = run_capture('F main(){O(Guard(Unwrap(Err("boom")),"caught"))}')
    assert out.strip() == "caught"


def test_unwrap_ok_payload_any_type():
    out = run_capture("F main(){O(Unwrap(Ok([1,2]))) O(Unwrap(Ok(null)))}")
    assert out.splitlines()[0] == "[1,2]"
    assert out.splitlines()[1] == "null"


def test_result_flow():
    src = """
F div(a,b){T b==0{Err("div0")}:{Ok(a/b)}}
F main(){
  r=div(10,2)
  T IsErr(r){O(r.e)}:{O(Unwrap(r))}
  r2=div(1,0)
  T IsErr(r2){O(r2.e)}:{O(Unwrap(r2))}
}
"""
    out = run_capture(src)
    assert out.split() == ["5", "div0"]


def test_eq_ok_err():
    out = run_capture("F main(){O(Ok(1)==Ok(1)) O(Ok(1)==Err(1)) O(Err(1)==Err(1))}")
    assert out.split() == ["true", "false", "true"]


# ---- JS backend parity -----------------------------------------------------
def _node() -> str | None:
    cand = [
        r"C:\Users\fangtao\AppData\Roaming\Xiaomi MiMo\resources\runtimes\win32-x64\node\node.exe",
        "node",
    ]
    for n in cand:
        try:
            r = subprocess.run([n, "--version"], capture_output=True, timeout=10)
            if r.returncode == 0:
                return n
        except Exception:
            continue
    return None


def _run_js(src: str, tmp: Path) -> str:
    from ft.codegen_js import emit_js
    node = _node()
    if not node:
        pytest.skip("node not available")
    js = tmp / "res.js"
    js.write_text(emit_js(src), encoding="utf-8")
    r = subprocess.run([node, str(js)], capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_js_ok_unwrap(tmp_path):
    out = _run_js("F main(){O(Unwrap(Ok(42))) O(IsErr(Err(1)))}", tmp_path)
    assert out.split() == ["42", "true"]


def test_js_unwrap_err_guard(tmp_path):
    out = _run_js('F main(){O(Guard(Unwrap(Err("boom")),"caught")) O(Ok(7).v)}', tmp_path)
    assert out.split() == ["caught", "7"]


# ---- checker sees the names ------------------------------------------------
def test_checker_accepts_result_api():
    from ft.checker import check_source
    diags = check_source('F main(){r=Ok(1) O(Unwrap(r)) O(IsErr(Err("e")))}')
    assert all(d.severity != "error" for d in diags), [d.message for d in diags]


def test_compile_sees_result_builtins():
    mod = compile_source("F main(){O(Unwrap(Ok(1)))}")
    assert mod.protos


if __name__ == "__main__":
    import tempfile
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            import inspect
            if len(inspect.signature(fn).parameters) == 0:
                fn()
            else:
                fn(Path(tempfile.mkdtemp()))
            print("OK", name)
    print("all passed")
