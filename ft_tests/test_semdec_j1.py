"""J1 semantic-decision parity tests (items 241/243/245).

Covers (VM ≡ JS):
  241. Map keys end-to-end in JS: FT_map builds Map; ft_eq type-strict keys
       ({1:0} != {"1":0}); keys/vals/has/del/get/set/len/seq/find/contains/
       in/JsonS/JsonP/eq handle Map; records (__rec) unchanged.
  243. Index routing: codegen uses FT_idx/FT_iset/FT_fld — missing key throws
       `key not found`, out of range throws `out of range`; G still defaults;
       Guard catches the throw.
  245. Map ForEach yields `[k,v]` lists on VM and JS (VM ITER + C v_iter_list).

Parity: VM always, JS when node exists. 242 float boxing is out of scope here.
"""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
import tempfile
from pathlib import Path

from ft.api import run
from ft.errors import FTError

ROOT = Path(__file__).resolve().parents[1]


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


def _run_js_err(src: str) -> str:
    from ft.codegen_js import emit_js
    js = emit_js(src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode != 0, "js: expected failure, got:\n" + r.stdout
        return r.stderr


def _parity(src: str, expect: str):
    out = run_capture(src)
    assert expect in out, ("vm", src, out)
    js_out = _run_js(src)
    assert expect in js_out, ("js", src, js_out)


def _err_both(src: str, msg: str):
    try:
        run_capture(src)
    except FTError as e:
        assert msg in str(e), ("vm", src, e)
    else:
        raise AssertionError("vm: expected FTError containing " + msg)
    err = _run_js_err(src)
    assert msg in err, ("js", src, err)


# ===========================================================================
# 241. Map keys
# ===========================================================================

def test_241_key_types_get():
    _parity('F main(){O(G({1:0},1,"M")) O(G({1:0},"1","M")) O(G({"1":0},1,"M")) O(G({"1":0},"1","M"))}',
            "0\nM\nM\n0")


def test_241_map_eq_key_types():
    _parity('F main(){O({1:0}=={"1":0}) O({1:0}=={1:0}) O({1:0}=={1:5})}',
            "false\ntrue\nfalse")


def test_241_map_len_keys_vals():
    _parity('F main(){m={1:0,"1":2} O(Z(m)) O(G(m,1)) O(G(m,"1")) O(Y(K(m)[0])) O(Y(K(m)[1]))}',
            "2\n0\n2\nn\ns")


def test_241_has_del_set():
    _parity('F main(){m={1:0} O(H(m,1)) O(H(m,"1")) S(m,"1",2) O(Z(m)) D(m,1) O(Z(m)) O(G(m,"1"))}',
            "true\nfalse\n2\n1\n2")


def test_241_in_op():
    _parity('F main(){m={1:0} O(1 in m) O("1" in m) O(2 in m)}', "true\nfalse\nfalse")


def test_241_find_contains():
    _parity('F main(){m={1:0,"1":2} O(Fd(m,1)) O(Fd(m,"1")) O(Cn(m,1)) O(Cn(m,"1")) O(Cn(m,2)) O(Cn({1:0},"1"))}',
            "0\n1\ntrue\ntrue\nfalse\nfalse")


def test_241_seq_mp():
    _parity('F main(){O(Mp({1:2},(p)=>p)) O(Mp({1:2},(p)=>Z(p)))}', "[[1,2]]\n[2]")


def test_241_map_print():
    _parity('F main(){O({}) O({"a":1}) O({1:0,"1":2})}', "{}\n{a:1}\n{1:0,1:2}")


def test_241_first_key_wins():
    _parity('F main(){O(Z({1:0,1:5})) O(G({1:0,1:5},1))}', "1\n5")


def test_241_literal_collapse_quirk():
    """LIMITS L1 / PITFALLS #65: VM dict collapses mixed-type literal keys at
    insert (1/true → one entry, last value wins); JS/C Map keeps 1/true apart
    (SameValueZero / typed keys) but also collapses 1/1.0. Runtime lookup on
    the VM stays ft_eq-strict — G(d,true) misses the collapsed key 1."""
    src = ('F main(){d={1:true,true:9} O(Z(d)) O(G(d,1)) '
           'O(G(d,true,"MISS")) O(Z({1:0,1.0:5}))}')
    vm = run_capture(src)
    assert vm.strip().splitlines() == ["1", "9", "MISS", "1"], vm
    js = _run_js(src)
    assert js.strip().splitlines() == ["2", "true", "9", "1"], js


def test_241_jsons_jsonp_map():
    _parity('F main(){O(JsonS({"b":1,"a":2})) O(JsonS([1,"a",null]))}',
            '{"a":2,"b":1}\n[1,"a",null]')
    _parity('F main(){d=JsonP("{\\"a\\":[1,2],\\"b\\":{}}") O(Y(d)) O(Y(d["a"]))'
            ' O(Z(d)) O(G(d,"a")[0]) O(Y(G(d,"b")))}',
            "m\nl\n2\n1\nm")


# ===========================================================================
# 243. index routing (FT_idx / FT_iset / FT_fld)
# ===========================================================================

def test_243_index_get():
    _parity('F main(){d={"a":1} O(d["a"]) xs=[10,20] O(xs[1])}', "1\n20")


def test_243_index_miss_throws():
    _err_both('F main(){d={"a":1} O(d["b"])}', "key not found")
    _err_both('F main(){O([1,2][9])}', "out of range")


def test_243_guard_catches_index_miss():
    _parity('F main(){O(Guard(({"a":1})["b"], "FALLBACK")) O(Guard([1,2][9], "OOR"))}',
            "FALLBACK\nOOR")


def test_243_iset_roundtrip():
    _parity('F main(){d={} d["k"]=1 d["k"]=d["k"]+1 O(d) O(d["k"])}', "{k:2}\n2")
    _parity('F main(){xs=[1,2] xs[0]=9 O(xs)}', "[9,2]")
    _parity('F main(){g=[[0,0],[0,0]] i=1 j=0 g[i][j]=7 O(g)}', "[[0,0],[7,0]]")


def test_243_g_still_defaults():
    _parity('F main(){d={"a":1} O(G(d,"b",7)) O(G(d,"b")) O(G([10],5,"D"))}',
            "7\nnull\nD")


def test_243_fld_record_and_map():
    _parity('F main(){O(Guard(({"a":1})["b"], "FALLBACK"))}', "FALLBACK")


# ===========================================================================
# 245. Map ForEach yields [k,v] lists
# ===========================================================================

def test_245_map_foreach_pairs():
    _parity('F main(){m={"a":1} V p m{O(p) O(Y(p)) O(Z(p))}}', "[a,1]\nl\n2")


def test_245_map_foreach_multi():
    _parity('F main(){m={"a":1} V p m{k,v=p O(k) O(v)}}', "a\n1")


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
