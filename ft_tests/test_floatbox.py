"""Float boxing parity tests (items 271-276): JS ≡ VM on float tagging.

Covers:
  271/272. FT_fl boxing: non-int literals and Fv() are boxed floats.
  273. `/` floor-divides only two unboxed ints; otherwise true divide,
       and a boxed float operand makes the result a boxed float.
  274. `Y` tagging: boxed float -> "f", unboxed int -> "n"; the tag
       survives parameter passing and list/map storage.
  275. print / Sv / JsonS / comparisons treat a box like a VM float
       (integral floats print without a trailing ".0").
  276. codegen: `2.0` / `1.5` literals emit FT_fl(...).

Parity: VM always, JS when node exists.
"""
from __future__ import annotations

import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ft.api import run

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    import pytest
except ImportError:  # allow non-pytest runners
    class _PytestStub:
        @staticmethod
        def fixture(*a, **k):
            def deco(f):
                return f
            return deco

        @staticmethod
        def skip(msg=""):
            raise RuntimeError(f"skip: {msg}")

    pytest = _PytestStub()


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def _run_js(src: str) -> str:
    from ft.codegen_js import emit_js
    js = emit_js(src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _parity(src: str, expect: str):
    out = run_capture(src)
    assert expect in out, ("vm", src, out)
    if shutil.which("node") is None:
        return
    js_out = _run_js(src)
    assert expect in js_out, ("js", src, js_out)


# 273 + 274: division and Y tagging on literals
def test_div_and_tag():
    _parity('F main(){O(7/2) O(7/2.0) O(Y(2.0)) O(Y(2))}', "3\n3.5\nf\nn")


# 273: division through the parameter path (runtime check, no static kind)
def test_div_param_path():
    _parity('F f(a,b){a/b}\nF main(){O(f(7,2)) O(f(7,2.0)) O(f(7,2))}', "3\n3.5\n3")


# 271/272: Fv() boxes; float literal times int re-boxes
def test_fv_boxes():
    _parity('F main(){O(Fv(3)) O(Y(Fv(3))) O(1.5*2) O(Y(1.5*2))}', "3\nf\n3\nf")


# 274: Y tag survives parameter pass
def test_type_tag_param():
    _parity('F g(a){Y(a)}\nF main(){O(g(2.0)) O(g(2)) O(g(Fv(3)))}', "f\nn\nf")


# 271/273: + - * % unbox for math and re-box when either side is boxed
def test_arith_rebox():
    _parity('F main(){O(2.0+1) O(Y(2.0+1)) O(2.0-1) O(2.0%3) O(-2.0) O(Y(-2.0)) O(1.5+1.5)}',
            "3\nf\n1\n2\n-2\nf\n3")


# 273: mixed int/float division and modulo
def test_div_mod_mixed():
    _parity('F main(){O(7%2.0) O((0-7)/2.0) O((0-7)%2.0) O(Y(7%2.0)) O((0-7)/2)}',
            "1\n-3.5\n1\nf\n-4")


# 274: tag survives float return from a function
def test_div_fn_float_result():
    _parity('F f(a,b){a/b}\nF main(){O(f(Fv(7),2)) O(Y(f(Fv(7),2))) O(f(7,2.0)) O(Y(f(7,2.0)))}',
            "3.5\nf\n3.5\nf")


# 274: list storage keeps float tags
def test_list_storage():
    _parity('F main(){xs=[2.0,1.5] O(xs) O(Y(xs[0])) O(Y(xs[1])) O(xs[0]+1) O(xs[0]/xs[1])}',
            "[2,1.5]\nf\nf\n3\n1.3333333333333333")


# 274: map storage keeps float tags; int and float keys collide (VM dict)
def test_map_storage():
    _parity('F main(){d={} d[1.5]=2.0 O(d) O(Y(d[1.5])) O(G(d,1.5,0)) O(Y(G(d,1.5,0)))}',
            "{1.5:2}\nf\n2\nf")
    _parity('F main(){d={} d[1]=10 d[1.0]=20 O(Z(d)) O(d) O(Y(K(d)[0]))}', "1\n{1:20}\nn")


# 275: print / Sv / JsonS / list print treat box like VM float
def test_print_str_jsons():
    _parity('F main(){O(2.0==2) O(2.0<3) O(Sv(2.0)) O(JsonS(2.0)) O(JsonS([2.0,1.5])) O([2.0,1.5])}',
            "true\ntrue\n2\n2\n[2,1.5]\n[2,1.5]")


# 275: truthiness of boxed 0.0 is false
def test_truthy_boxed_zero():
    _parity('F main(){O(Bv(0.0)) O(Bv(0)) O(Bv(2.0)) T 0.0{O("y")}:{O("n")}}',
            "false\nfalse\ntrue\nn")


# 275: comparisons on boxed floats
def test_compare_boxed():
    _parity('F main(){O(2.0>1) O(2.0>=2) O(1.5<=1.5) O(1.5!=2.5) O(!(2.0==3))}',
            "true\ntrue\ntrue\ntrue\ntrue")


# 272: Sm/Mn/Mx/Srt preserve element tags
def test_agg_sort_tags():
    _parity('F main(){O(Sm([1,2])) O(Y(Sm([1,2]))) O(Y(Sm([1,2.5]))) O(Sm([1.5,2.5])) O(Y(Sm([1.5,2.5])))}',
            "3\nn\nf\n4\nf")
    _parity('F main(){O(Srt([2.0,1.5,3])) O(Mn(2.0,1.5)) O(Y(Mn(2.0,1.5))) O(Mx(1.5,2)) O(Y(Mx(1.5,2)))}',
            "[1.5,2,3]\n1.5\nf\n2\nn")


# 272: Fd/Cn/Uniq use ft_eq so distinct boxes with one value match
def test_find_contains_uniq():
    _parity('F main(){O(Fd([2.0,1.5],1.5)) O(Cn([2.0,1.5],2.0)) O(Cn([2.0,1.5],2)) O(Uniq([2.0,2.0,1.5]))}',
            "1\ntrue\ntrue\n[2,1.5]")


# 272: Pow/Sqrt/Abs tag like the VM (int**int stays int; Sqrt always float)
def test_pow_sqrt_abs():
    _parity('F main(){O(Pow(2.0,2)) O(Y(Pow(2.0,2))) O(Pow(2,2.0)) O(Y(Pow(2,2.0)))'
            ' O(Pow(2,0-1)) O(Y(Pow(2,0-1))) O(Pow(2,0)) O(Y(Pow(2,0)))}',
            "4\nf\n4\nf\n0.5\nf\n1\nn")
    _parity('F main(){O(Sqrt(4.0)) O(Y(Sqrt(4.0))) O(Sqrt(4)) O(Y(Sqrt(4)))'
            ' O(Ab(0-2.5)) O(Y(Ab(0-2.5))) O(Ab(2)) O(Y(Ab(2)))}',
            "2\nf\n2\nf\n2.5\nf\n2\nn")


# 272: Floor/Ceil/Round return ints; Clamp returns the bound verbatim
def test_round_clamp():
    _parity('F main(){O(Floor(2.7)) O(Y(Floor(2.7))) O(Ceil(2.1)) O(Round(2.5))'
            ' O(Clamp(5.5,0,3)) O(Y(Clamp(5.5,0,3))) O(Clamp(0.5,1,3)) O(Y(Clamp(0.5,1,3)))'
            ' O(Clamp(1.5,0.5,3)) O(Y(Clamp(1.5,0.5,3)))}',
            "2\nn\n3\n3\n3\nn\n1\nn\n1.5\nf")


# 272: Iv truncates boxed floats to unboxed ints
def test_iv_unbox():
    _parity('F main(){O(Iv(2.7)) O(Y(Iv(2.7))) O(G([10,20,30],2.0,0))}', "2\nn\n30")


# 275: JsonP boxes non-integer JSON numbers
def test_jsonp_floats():
    _parity('F main(){d=JsonP("{\\"a\\":[1,2.5],\\"b\\":{}}") O(Y(d)) O(Y(d["a"]))'
            ' O(Y(d["a"][1])) O(d["a"][1]) O(Z(d)) O(Y(G(d,"b")))}',
            "m\nl\nf\n2.5\n2\nm")


# JsonP keeps VM/C form for float-text numbers and NaN/Infinity (JS
# JSON.parse collapses 2.0→2 and rejects NaN/Infinity — FT_jpre marks them).
def test_jsonp_float_text_tag():
    _parity('F main(){O(Y(JsonP("2.0"))) O(Y(JsonP("1e2"))) O(Y(JsonP("-0.5")))}',
            "f\nf\nf")
    _parity('F main(){O(Y(JsonP("42"))) O(Y(JsonP("-42")))}', "n\nn")


def test_jsonp_nan_inf():
    _parity('F main(){O(Y(JsonP("NaN"))) O(Y(JsonP("Infinity"))) O(Y(JsonP("-Infinity")))}',
            "f\nf\nf")
    _parity('F main(){O(JsonP("Infinity")>1000000) O(JsonP("-Infinity")<0)'
            ' O(JsonP("NaN")!=JsonP("NaN"))}',
            "true\ntrue\ntrue")


def test_jsonp_nested_float_text():
    _parity('F main(){d=JsonP("{\\"a\\":[1.0,2.5,\\"3.0\\"]}")'
            ' O(Y(d["a"][0])) O(Y(d["a"][1])) O(Y(d["a"][2]))}',
            "f\nf\ns")


def test_jsonp_string_value_stays_string():
    # a string "2.0" must not be boxed even though its text looks float-form
    _parity('F main(){O(Y(JsonP("\\"2.0\\""))) O(JsonP("\\"2.0\\""))}', "s\n2.0")


# 273: compound assignment keeps tags through the op helpers
def test_op_assign_float():
    _parity('F main(){x=1.5 x+=2 O(x) O(Y(x)) x=2 x*=3 O(x) O(Y(x)) x=1 x/=2 O(x) O(Y(x))}',
            "3.5\nf\n6\nn\n0\nn")


# NUMPOLICY §6: JS double limits — exact integers only to ±2^53-1.
# This is a deliberate divergence from the VM (unbounded bigint) and from
# native ftvm (int64 wrap). Cross-backend parity is SKIPPED for these values.
def test_js_double_limits():
    # VM: 2^53+1 stays exact (bigint)
    vm = run_capture("F main(){O(9007199254740993) O(9007199254740992+1)}")
    assert vm.split() == ["9007199254740993", "9007199254740993"], f"vm 2^53: {vm!r}"
    if shutil.which("node") is None:
        return
    # JS: 2^53+1 is not representable — rounds to 2^53 (NOT int64 wrap)
    js = _run_js("F main(){O(9007199254740993) O(9007199254740992+1)}")
    assert js.split() == ["9007199254740992", "9007199254740992"], f"js 2^53: {js!r}"
    # JS does NOT wrap like int64: 2^70 is a power of two and stays exact
    js2 = _run_js("F main(){x=1 i=0 ~i<70{x=x*2 i=i+1} O(x)}")
    assert js2.strip() == "1180591620717411303424", f"js 2^70: {js2!r}"
    # JS 2^53+3 rounds up to 2^53+4; VM keeps +3 (parity skip)
    js3 = _run_js("F main(){O(9007199254740992+3)}")
    assert js3.strip() == "9007199254740996", f"js 2^53+3: {js3!r}"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
