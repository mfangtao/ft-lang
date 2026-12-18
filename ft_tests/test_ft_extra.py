"""Extra tests: modules, anchors, checker, JS codegen."""
from ft.api import run, run_file, compile_source
from ft.checker import check_source
from ft.codegen_js import emit_js
import io
import contextlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_module_import():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        run_file(str(ROOT / "ft_examples" / "mod_main.ft"))
    assert "5" in out.getvalue()
    assert "6" in out.getvalue()


def test_anchor_parses():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        run_file(str(ROOT / "ft_examples" / "anchor.ft"))
    assert "5" in out.getvalue()


def test_checker_ok():
    diags = check_source("F main(){O(1)}")
    assert all(d.severity != "error" for d in diags)


def test_checker_undefined():
    diags = check_source("F main(){O(nope(1))}")
    assert any("nope" in d.message for d in diags)


def test_checker_arity():
    diags = check_source("F add(a,b)=a+b\nF main(){O(add(1))}")
    assert any("expects" in d.message for d in diags)


def test_js_codegen_runs():
    js = emit_js("F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10))}")
    assert "function FTfn_fib" in js
    assert "function FTfn_main" in js


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
