"""JS backend parity batch: every snippet runs on the VM and under node with
`ft.codegen_js.emit_js`; outputs must match the pinned expectation on both."""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import tempfile
from pathlib import Path

from ft.api import run
from ft.codegen_js import emit_js

ROOT = Path(__file__).resolve().parents[1]

_NODE_CANDIDATES = [
    r"C:\Users\fangtao\AppData\Roaming\Xiaomi MiMo\resources\runtimes\win32-x64\node\node.exe",
    "node",
]
NODE = None
for _n in _NODE_CANDIDATES:
    try:
        r = subprocess.run([_n, "--version"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            NODE = _n
            break
    except Exception:
        continue


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def _run_js(src: str) -> str:
    js = emit_js(src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run([NODE, str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


# (id, source, exact stdout on both backends)
CASES: list[tuple[str, str, str]] = [
    ("arith_int", "F main(){O(1+2*3) O(7/2) O(7%3) O((2+3)*4)}", "7\n3\n1\n20\n"),
    ("arith_floor_neg", "F main(){O((0-7)/2) O((0-1)/2) O((0-7)%3)}", "-4\n-1\n2\n"),
    ("arith_float", "F main(){O(1.5+1) O(3.0/2) O(1/2.0) O(0.5*4)}", "2.5\n1.5\n0.5\n2\n"),
    ("compare_nums", "F main(){O(1<2) O(2<=2) O(3>2) O(1==1) O(1!=2)}", "true\ntrue\ntrue\ntrue\ntrue\n"),
    ("compare_strict", "F main(){O(1==true) O(\"3\"==3) O(3==3.0)}", "false\nfalse\ntrue\n"),
    ("compare_strings", 'F main(){O("a"<"b") O("abc"=="abc") O("ab"<"abc")}', "true\ntrue\ntrue\n"),
    ("logic_ops", "F main(){O(!true) O(1&&5) O(0||3) O(3|4) O(0&5)}", "false\n5\n3\n3\n0\n"),
    ("ternary", 'F main(){O(1>0?"y":"n") O(0?"a":"b")}', "y\nb\n"),
    ("string_ops", 'F main(){O("a"+"b") O(Z("abc")) O("abc"[1]) O(Upr("hi")) O(Trim("  x  "))}', "ab\n3\nb\nHI\nx\n"),
    ("string_split_join", 'F main(){O(Sp("a,b",",")) O(J(["a","b"],"-")) O(Sl("hello",1,3))}', "[a,b]\na-b\nel\n"),
    ("string_search", 'F main(){O(Cn("abc","b")) O(Fd("abc","c")) O(Starts("abc","a")) O(Ends("abc","c"))}', "true\n2\ntrue\ntrue\n"),
    ("list_ops", "F main(){O([1,2]+[3]) O(Z([1,2,3])) O(G([1,2],0)) O(Rv([1,2,3])) O(Sl([1,2,3],1))}", "[1,2,3]\n3\n1\n[3,2,1]\n[2,3]\n"),
    ("list_stdlib", "F main(){O(Srt([3,1,2])) O(Uniq([1,1,2])) O(Flatten([[1,[2]],3])) O(Chunk([1,2,3],2))}", "[1,2,3]\n[1,2]\n[1,2,3]\n[[1,2],[3]]\n"),
    ("map_ops", 'F main(){m={"a":1} m["b"]=2 O(m) O(K(m)) O(Vls(m)) O(H(m,"a")) O(G(m,"z",0))}', "{a:1,b:2}\n[a,b]\n[1,2]\ntrue\n0\n"),
    ("map_alias_values", 'F main(){O(values({"a":1,"b":2}))}', "[1,2]\n"),
    ("map_alias_del", 'F main(){m={"a":1,"b":2} O(del(m,"a"))}', "{b:2}\n"),
    ("alias_contains_find", "F main(){O(contains([1,2],2)) O(find([1,2],2)) O(contains([1],9))}", "true\n1\nfalse\n"),
    ("alias_slice_ord_chr", 'F main(){O(slice([1,2,3],1)) O(ord("A")) O(chr(98))}', "[2,3]\n65\nb\n"),
    ("conversions", 'F main(){O(Iv("42")) O(Fv("2.5")) O(Sv(1.5)) O(Bv(1)) O(Y(1)) O(Y("a"))}', "42\n2.5\n1.5\ntrue\nn\ns\n"),
    ("math_builtins", "F main(){O(Pow(2,10)) O(Sqrt(9)) O(Floor(2.7)) O(Ceil(2.1)) O(Round(2.5)) O(Clamp(9,0,5)) O(Ab((0-4)))}", "1024\n3\n2\n3\n3\n5\n4\n"),
    ("min_max_sum", "F main(){O(Sm([1,2,3])) O(Mn(3,1,2)) O(Mx([3,1,2])) O(Sm([]))}", "6\n1\n3\n0\n"),
    ("fmt_guard_or", 'F main(){O(Fmt("{}-{}",1,2)) O(Guard(1/0,42)) O(Or(null,5)) O(Or(0,5))}', "1-2\n42\n5\n0\n"),
    ("result_api", 'F main(){r=Ok(7) O(Unwrap(r)) O(IsErr(r)) O(IsErr(Err("b")))}', "7\nfalse\ntrue\n"),
    ("glob_match", 'F main(){O(Match("abc","a*")) O(Match("abc","b")) O(Match("abc","?bc"))}', "true\nfalse\ntrue\n"),
    ("foreach", "F main(){s=0 V x [1,2,3]{s=s+x} O(s)}", "6\n"),
    ("for_sugar", "F main(){s=0 for i in 0..3{s=s+i} O(s)}", "3\n"),
    ("while_loop", "F main(){s=0 i=0 ~i<3{i=i+1 s=s+i} O(s)}", "6\n"),
    ("lambda", "F main(){f=(x,y)=>x*y O(f(3,4)) O(((x)=>x*x)(5))}", "12\n25\n"),
    ("if_stmt", 'F main(){T 1>0{O("y")}:{O("n")}}', "y\n"),
    ("fn_recursion", "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10))}", "55\n"),
    ("nested_data", 'F main(){O({"a":[1,{"b":2}]}) O([1,[2,[3]]])}', "{a:[1,{b:2}]}\n[1,[2,[3]]]\n"),
]


_ALL: list = []


def _mk(cid: str, src: str, expected: str):
    def t():
        if NODE is None:
            print("skip: no node")
            return
        vm = run_capture(src)
        assert vm == expected, ("vm", src, vm, expected)
        js = _run_js(src)
        assert js == expected, ("js", src, js, expected)
    t.__name__ = f"test_{cid}"
    return t


for _cid, _src, _ex in CASES:
    _fn = _mk(_cid, _src, _ex)
    globals()[_fn.__name__] = _fn
    _ALL.append(_fn)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for fn in _ALL:
        fn()
        print("OK", fn.__name__)
    print(f"all passed ({len(_ALL)} tests)")
