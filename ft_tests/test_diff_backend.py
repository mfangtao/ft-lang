"""Differential tests: 52 tiny programs must print identical stdout on VM, JS, and C.

- VM: ft.api.run_file (always available)
- JS: `python -m ft build` + node (skipped if node missing)
- C: `python -m ft buildc` + a C compiler (skipped if no compiler)

Run: python -m pytest ft_tests/test_diff_backend.py -q

NOTE (NUMPOLICY §6): overflow / large-int programs are intentionally NOT in
this list. VM ints are unbounded, native/C wraps at int64, JS loses precision
past 2^53 — those divergences are pinned per-backend in
`ft_tests/test_native_vm.py` and `ft_tests/test_floatbox.py`, not here.
"""
from __future__ import annotations

import contextlib
import io
import shutil
import subprocess
import sys
from pathlib import Path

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

        class mark:
            @staticmethod
            def parametrize(*a, **k):
                def deco(f):
                    return f
                return deco

    pytest = _PytestStub()


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# (name, source) — 52 tiny deterministic programs
PROGRAMS = [
    ("arith", 'F main(){O(2+3*4) O(1+2)}'),
    ("floordiv", 'F main(){O(7/2) O((0-7)/2) O(7/2.0)}'),
    ("mod", 'F main(){O(7%3) O((0-1)%26)}'),
    ("strcat", 'F main(){O(C("a","b")) O("x"+"y") O(C(Sv(1),Sv(2)))}'),
    ("listcat", 'F main(){O(C([1,2],[3])) O([1]+[2])}'),
    ("len", 'F main(){O(Z("abc")) O(Z([1,2,3])) O(Z("中"))}'),
    ("ifelse", 'F main(){T 1>2{O("a")}:{O("b")} T 2>1{O("c")}:{O("d")}}'),
    ("while", 'F main(){i=0 t=0 ~i<5{t=t+i i=i+1} O(t)}'),
    ("foreach", 'F main(){t=0 V x [1,2,3,4]{t=t+x} O(t)}'),
    ("func_expr", 'F sq(x)=x*x\nF main(){O(sq(7))}'),
    ("func_block", 'F f(){a=1 b=2 a+b}\nF main(){O(f())}'),
    ("fib", 'F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10))}'),
    ("ternary", 'F main(){O(1>2?"a":"b") O(1<2?"a":"b")}'),
    ("list_index", 'F main(){xs=[10,20,30] O(xs[1]) O(xs[Z(xs)-1])}'),
    ("list_push", 'F main(){xs=[] P(xs,1) P(xs,2) P(xs,3) O(xs)}'),
    ("slice", 'F main(){O(Sl([1,2,3,4],1,3)) O(Sl("hello",2))}'),
    ("split_join", 'F main(){O(J(Sp("a,b,c",","),"|"))}'),
    ("dict_get", 'F main(){d={} d["k"]=1 O(G(d,"k",0)) O(G(d,"x",9))}'),
    ("dict_keys", 'F main(){d={"a":1} O(K(d)) O(Vls(d))}'),
    ("has_del", 'F main(){d={"a":1,"b":2} O(H(d,"a")) D(d,"a") O(H(d,"a"))}'),
    ("sort", 'F main(){O(Srt([3,1,2])) O(Srt(["b","a","c"]))}'),
    ("map_filter", 'F main(){O(Mp([1,2,3],(x)=>x*2)) O(Flt([1,2,3,4],(x)=>x>2))}'),
    ("str_ops", 'F main(){O(Upr("ab")) O(Lwr("AB")) O(Trim(" x ")) O(Rep("aaa","a","b"))}'),
    ("preds", 'F main(){O(Starts("abc","a")) O(Ends("abc","c")) O(Cn("abc","b"))}'),
    ("ord_chr", 'F main(){O(Od("A")) O(Ch(66))}'),
    ("agg", 'F main(){O(Sm([1,2,3])) O(Mn(4,2)) O(Mx([1,9])) O(Ab(0-5))}'),
    ("guard", 'F main(){O(Guard(1/0,7)) O(Guard(Iv("x"),0))}'),
    ("convert", 'F main(){O(Iv("42")) O(Fv("2.5")) O(Sv(3)) O(Bv(1))}'),
    ("range_rev", 'F main(){O(Rg(3)) O(Rv([1,2,3]))}'),
    ("fmt", 'F main(){O(Fmt("{}-{}",1,2)) O(Fmt("{2}{1}","a","b"))}'),
    # --- nested maps/lists + parse-sensitive shapes (diff 31-40) ---
    ("nested_list_index", 'F main(){xs=[[1,2],[3,4],[5,6]] O(xs[0][1]) O(xs[2][0]) O(Z(xs[1]))}'),
    ("nested_list_assign", 'F main(){xs=[[0,0],[0,0]] xs[0][1]=9 xs[1][0]=7 O(xs) O(xs[0][1]+xs[1][0])}'),
    ("map_of_lists", 'F main(){d={} d["a"]=[1,2] d["b"]=[3] P(d["a"],4) O(d["a"]) O(Z(d["b"])) O(Sm(d["a"]))}'),
    ("list_of_maps", 'F main(){rows=[{"n":"a","v":1},{"n":"b","v":2}] O(rows[0]["n"]) O(rows[1]["v"]) O(Z(rows))}'),
    ("nested_map", 'F main(){d={} d["m"]={} d["m"]["x"]=1 O(d["m"]["x"]) d["m"]["y"]=2 O(Z(d["m"]))}'),
    ("depth3", 'F main(){xs=[[[1,2],[3]],[[4]]] O(xs[0][0][1]) O(xs[1][0][0])}'),
    ("chunk_ops", 'F main(){O(Chunk([1,2,3,4,5],2)) O(Uniq([1,2,2,3,1])) O(Flatten([[1,2],[3]]))}'),
    ("map_then_block", 'F main(){m={"a":1} T G(m,"a",0)>0{O("yes")}:{O("no")} O(G(m,"b",0))}'),
    ("listmap_block", 'F main(){xs=[{"k":5}] T xs[0]["k"]>0{O("pos")}:{O("neg")} O(Z(xs))}'),
    ("nested_fn", 'F s(xs){T Z(xs)==0{0}:{xs[0]+s(Sl(xs,1))}}\nF main(){O(s([1,2,3,4]))}'),
    # map-key type strictness + float boxing (LIMITS L2/L3/L7; VM/JS/C parity lock)
    ("mapkey_float", 'F main(){O(G({1:0},1,"M")) O(G({1:0},"1","M")) '
                     'O(G({"1":0},1,"M")) O(Y(2.0)) O(Y(1e-3)) O(G({"a":1},"b",9))}'),
    # --- records / Result / closures / JSON / builtins (diff 42-50) ---
    ("records", 'R Pt{x:n,y:n}\nF main(){p=Pt{x:3,y:4} O(p.x+p.y) O(p)}'),
    ("nested_rec", 'R In{v:n}\nR Out{in:In,tag:s}\n'
                   'F main(){o=Out{in:In{v:4},tag:"t"} O(o.in.v) O(o.tag) O(Y(o))}'),
    ("result_ok", 'F main(){r=Ok(5) O(Y(r)) O(Unwrap(r)) e=Err("bad") '
                  'O(IsErr(e)) O(e.e)}'),
    ("or_default", 'F main(){O(Or(null,5)) O(Or(0,5)) O(Or(false,7))}'),
    ("sortby_lambda", 'F main(){O(SrtK(["bb","a","ccc"],(s)=>Z(s))) '
                      'O(SrtK([3,1,2],(n)=>0-n))}'),
    ("rounding", 'F main(){O(Floor(2.7)) O(Ceil(2.1)) O(Round(2.5)) O(Round(3.5)) '
                 'O(Sqrt(16)) O(Pow(2,10)) O(Clamp(15,0,10)) O(Clamp(0-3,0,10))}'),
    ("jsons", 'F main(){O(JsonS(JsonP("{\\"a\\":[1,2],\\"b\\":true}"))) '
              'O(JsonS([1,"x",null]))}'),
    ("for_sugar", 'F main(){t=0 for i in 0..5{t=t+i} O(t) O(Rg(2,6)) '
                  's="" for x in ["a","b"]{s=C(s,x)} O(s)}'),
    ("closure", 'F mk(n){(x)=>x+n}\nF main(){f=mk(3) g=mk(10) O(f(4)) O(g(4))}'),
    # --- deciding-operand logic + list compare vs VM (diff 51-52) ---
    # &&/|| return the deciding operand (Python and/or), not bool; list < is
    # lexicographic incl. equal map/null elements (equality-first, VM parity)
    ("andor", 'F land(a,b)=a&&b\nF lor(a,b)=a||b\n'
              'F main(){O(land(0,5)) O(land(2,5)) O(lor(0,5)) O(lor(2,5)) '
              'O(Y(land(2,5))) O(land("",5)) O(lor("x","y")) O(land(null,5))}'),
    ("listcmp", 'F lt(a,b)=a<b\n'
                'F main(){O(lt([1,2],[1,3])) O(lt([2],[1,3])) O(lt([1,2],[1,2])) '
                'O(lt(["a"],["b"])) O(lt([[1]],[[2]])) O(lt([1],[1,0])) '
                'O(lt([{"a":1}],[{"a":1}])) O(lt([null],[null])) '
                'O(lt([1],[true,0]))}'),
]


def run_vm(path: Path) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        from ft.api import run_file

        run_file(str(path))
    return buf.getvalue()


def _sh(args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", cwd=str(cwd))


def run_js(path: Path, tmp: Path) -> str:
    r = _sh([sys.executable, "-m", "ft", "build", str(path)], ROOT)
    if r.returncode != 0:
        raise RuntimeError(r.stderr or r.stdout)
    js = path.with_suffix(".js")
    r = _sh(["node", str(js)], tmp)
    if r.returncode != 0:
        raise RuntimeError(r.stderr or r.stdout)
    return r.stdout


def run_c(path: Path, tmp: Path) -> str:
    from ft.codegen_c import compile_c_to_exe, find_c_compiler

    r = _sh([sys.executable, "-m", "ft", "buildc", str(path)], ROOT)
    if r.returncode != 0:
        raise RuntimeError(r.stderr or r.stdout)
    src = path.with_suffix(".c")
    exe = path.with_suffix(".exe")
    ok, cmd, outp = compile_c_to_exe(str(src), str(exe), find_c_compiler())
    if not ok:
        raise RuntimeError(outp or cmd)
    r = _sh([str(exe)], tmp)
    if r.returncode != 0:
        raise RuntimeError(r.stderr or r.stdout)
    return r.stdout


@pytest.fixture(scope="session")
def node_ok() -> bool:
    return shutil.which("node") is not None


@pytest.fixture(scope="session")
def c_ok() -> bool:
    from ft.codegen_c import find_c_compiler

    return find_c_compiler() is not None


@pytest.mark.parametrize("name,src", PROGRAMS, ids=[p[0] for p in PROGRAMS])
def test_vm_baseline(name: str, src: str, tmp_path: Path) -> None:
    p = tmp_path / f"{name}.ft"
    p.write_text(src, encoding="utf-8")
    out = run_vm(p)
    assert out.strip(), f"{name}: empty VM output"


@pytest.mark.parametrize("name,src", PROGRAMS, ids=[p[0] for p in PROGRAMS])
def test_js_matches_vm(name: str, src: str, tmp_path: Path, node_ok: bool) -> None:
    if not node_ok:
        pytest.skip("node not available")
    p = tmp_path / f"{name}.ft"
    p.write_text(src, encoding="utf-8")
    vm = run_vm(p)
    js = run_js(p, tmp_path)
    assert js == vm, f"{name}: JS != VM\nJS: {js!r}\nVM: {vm!r}"


@pytest.mark.parametrize("name,src", PROGRAMS, ids=[p[0] for p in PROGRAMS])
def test_c_matches_vm(name: str, src: str, tmp_path: Path, c_ok: bool) -> None:
    if not c_ok:
        pytest.skip("no C compiler available")
    p = tmp_path / f"{name}.ft"
    p.write_text(src, encoding="utf-8")
    vm = run_vm(p)
    c = run_c(p, tmp_path)
    assert c == vm, f"{name}: C != VM\nC: {c!r}\nVM: {vm!r}"


def test_program_count() -> None:
    assert len(PROGRAMS) == 52
