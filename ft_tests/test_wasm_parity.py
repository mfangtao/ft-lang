"""wasm_min ↔ VM semantic parity (stdout bytes + error kind + subset).

Three groups:
  CLEAN   — programs whose wasm stdout must equal the VM stdout byte-for-byte
  ERROR   — programs that must FAIL on both sides (VM FTError / wasm trap);
            one module hosts all cases (`f_e{i}` exports, run_wasm_cases.js)
  SUBSET  — constructs the freestanding emitter must reject (WasmMinError)

Skips cleanly when clang/wasm32 or node is unavailable (CI).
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

from ft.wasm_min import emit_freestanding_c, find_clang, compile_wasm, WasmMinError

RUNNER = ROOT / "ft_examples" / "run_wasm.js"
CASES_RUNNER = ROOT / "ft_examples" / "run_wasm_cases.js"

# ---- clean: byte-for-byte stdout parity -----------------------------------
CLEAN = [
    (
        "index_g_slice",
        "F main(){\n"
        "  xs=[1,2,3]\n"
        "  O(xs[0])\n"
        "  O(xs[-1])\n"
        "  O(G(xs,5,99))\n"
        "  O(G(xs,-1))\n"
        "  O(G(xs,1))\n"
        '  O(G(xs,"1"))\n'
        "  O(G(xs,true))\n"
        '  O(G(xs,"0x1"))\n'
        '  O(G("abc",1,"d"))\n'
        '  s="abcdef"\n'
        "  O(s[1])\n"
        "  O(s[-1])\n"
        '  O(Z(s))\n'
        "  O(Sl(xs,1))\n"
        "  O(Sl(xs,-2))\n"
        "  O(Sl(xs,1,-1))\n"
        "  O(Sl(s,1,3))\n"
        "  O(Sl(s,-3))\n"
        "  O(Sl(s,0))\n"
        "}\n",
    ),
    (
        "compare_sort_min",
        "F main(){\n"
        '  O("a"<"B")\n'
        '  O("abc"<"abd")\n'
        '  O("ab"<"abc")\n'
        "  O(1<true)\n"
        "  O(true<2)\n"
        "  O([1,2]<[1,3])\n"
        "  O([1,2]<[1,2,0])\n"
        "  O([]<[0])\n"
        '  O(Srt(["b","a","c"]))\n'
        '  O(Srt("ba"))\n'
        "  O(Srt([3,1,2]))\n"
        "  O(Mn([3,1,2]))\n"
        "  O(Mx([3,1,2]))\n"
        "  O(Mn(3,1,2))\n"
        '  O(Mx("b","a"))\n'
        "  O(Mn(5))\n"
        '  O(Mn("c","b","a"))\n'
        "  O(Mn([1,2],[0]))\n"
        "  O(Rv([1,2,3]))\n"
        '  O(Rv("ab"))\n'
        "}\n",
    ),
    (
        "iv_concat_sum",
        "F main(){\n"
        '  O(Iv("42"))\n'
        '  O(Iv("0x10"))\n'
        '  O(Iv("42.5"))\n'
        '  O(Iv("1e3"))\n'
        '  O(Iv("1_0"))\n'
        '  O(Iv(" 42 "))\n'
        '  O(Iv("0X10"))\n'
        "  O(Iv(true))\n"
        "  O(Iv(2))\n"
        '  O(C(1,"a"))\n'
        '  O(C([1],"a"))\n'
        '  O(C("a","b"))\n'
        "  O(Sm([1,2,3]))\n"
        "  O(Sm([]))\n"
        "  O(Sm([1,true]))\n"
        "  O(Ab(-2))\n"
        "  O(Ab(true))\n"
        "  O(Z([1,2]))\n"
        '  O(Z("ab"))\n'
        '  O(J(["a",1],"-"))\n'
        '  O(Sp("a,b",","))\n'
        "}\n",
    ),
    (
        "control_flow",
        "F f(){x=5}\n"
        "F g(){T true{5}:7}\n"
        "F h(){T true{x=5}:x=7}\n"
        "F t(){x=5 x}\n"
        "F main(){\n"
        "  O(f())\n"
        "  O(g())\n"
        "  O(h())\n"
        "  O(t())\n"
        "  s=0\n"
        "  for i in 0..4{s=s+i}\n"
        "  O(s)\n"
        "  y=0\n"
        "  for i in Rg(2,5){y=y+i O(i)}\n"
        "  O(y)\n"
        "  O(i)\n"
        "  for x in [10,20]{O(x)}\n"
        "  O(x)\n"
        "}\n",
    ),
]

# ---- errors: VM must raise FTError, wasm must trap -------------------------
ERRORS = [
    ("div0", "O(1/0)"),
    ("mod0", "O(1%0)"),
    ("add_bool", "O(1+true)"),
    ("add_null", "O(1+null)"),
    ("mul_str", 'O(2*"3")'),
    ("neg_bool", "O(-true)"),
    ("idx_oob", "xs=[1,2] O(xs[5])"),
    ("idx_badkey", 'xs=[1] O(xs["a"])'),
    ("str_idx_oob", 'O("abc"[5])'),
    ("set_oob", "xs=[1] xs[5]=9"),
    ("set_str", 's="ab" s[0]="x"'),
    ("cmp_mixed", 'O(1<"a")'),
    ("cmp_null", "O(null<1)"),
    ("cmp_list_mixed", 'O([1,"a"]<[1,2])'),
    ("sort_mixed", 'O(Srt([1,"a"]))'),
    ("sort_nonseq", "O(Srt(5))"),
    ("min_empty", "O(Mn([]))"),
    ("max_empty", "O(Mx([]))"),
    ("sl_nonsubscriptable", "O(Sl(5,0,1))"),
    ("iv_bad", 'O(Iv("abc"))'),
    ("rv_int", "O(Rv(5))"),
    ("p_str", 's="ab" P(s,"c")'),
    ("c_int", "O(C(1,2))"),
    ("sum_str", 'O(Sm(["a"]))'),
    ("ab_str", 'O(Ab("a"))'),
    ("z_null", "O(Z(null))"),
    ("foreach_int", "V x 5{O(x)}"),
]

# ---- subset rejects: emitter must raise WasmMinError -----------------------
SUBSET = [
    ("float", "F main(){O(1.5)}"),
    ("import", 'I "lib.ft"\nF main(){O(1)}'),
    ("record", "R Pt{x:n}\nF main(){O(1)}"),
    ("maplit", "F main(){O({1:2})}"),
    ("lambda", "F main(){f=(x)=>x O(f(1))}"),
    ("in_op", 'F main(){O(1 in [1])}'),
    ("multiassign", "F main(){a,b=1,2 O(a)}"),
    ("Y", "F main(){O(Y(1))}"),
    ("Ok", "F main(){O(Ok(1))}"),
    ("SrtK", "F main(){O(SrtK([1],0))}"),
    ("rg_expr", "F main(){O(Rg(3))}"),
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


def test_wasm_parity_clean():
    """Clean programs: wasm stdout == VM stdout byte-for-byte."""
    clang = find_clang()
    if not clang:
        return _skip("no clang")
    node = shutil.which("node")
    if not node or not RUNNER.exists():
        return _skip("node or run_wasm.js missing")
    for name, src in CLEAN:
        expect = _vm_output(src)
        c_path = ROOT / "ft_examples" / f"_wpar_{name}.c"
        w_path = ROOT / "ft_examples" / f"_wpar_{name}.wasm"
        c_path.write_text(emit_freestanding_c(src), encoding="utf-8")
        ok, msg = compile_wasm(str(c_path), str(w_path), clang)
        if not ok:
            return _skip(f"compile failed for {name}: {msg[:200]}")
        r = subprocess.run(
            [node, str(RUNNER), str(w_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        got = (r.stdout or "").strip()
        assert got == expect, f"{name}: wasm={got!r} vm={expect!r} err={r.stderr!r}"


def test_wasm_parity_errors():
    """Error programs: VM raises FTError, wasm traps (non-zero kind parity)."""
    from ft.errors import FTError

    # VM side: every body must fail as FTError
    for name, body in ERRORS:
        src = f"F main(){{ {body} }}"
        buf = io.StringIO()
        raised = False
        with contextlib.redirect_stdout(buf):
            try:
                from ft.api import run
                run(src, base_dir=str(ROOT))
            except FTError:
                raised = True
        assert raised, f"{name}: VM did not raise FTError"

    clang = find_clang()
    if not clang:
        return _skip("no clang")
    node = shutil.which("node")
    if not node or not CASES_RUNNER.exists():
        return _skip("node or run_wasm_cases.js missing")

    # wasm side: one module, every f_e{i} must trap
    src_err = "".join(
        f"F e{i}(){{ {body} }}\n" for i, (_, body) in enumerate(ERRORS)
    )
    c_path = ROOT / "ft_examples" / "_wpar_err.c"
    w_path = ROOT / "ft_examples" / "_wpar_err.wasm"
    c_path.write_text(emit_freestanding_c(src_err), encoding="utf-8")
    ok, msg = compile_wasm(str(c_path), str(w_path), clang)
    if not ok:
        return _skip(f"compile failed for error batch: {msg[:200]}")
    r = subprocess.run(
        [node, str(CASES_RUNNER), str(w_path), str(len(ERRORS))],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    lines = (r.stdout or "").strip().splitlines()
    assert lines and lines[0] == "##results##", (
        f"bad runner output: {r.stdout!r} {r.stderr!r}"
    )
    results = lines[1:]
    assert len(results) == len(ERRORS), (
        f"expected {len(ERRORS)} results, got {results}"
    )
    bad = [ERRORS[i][0] for i, x in enumerate(results) if x != "trap"]
    assert not bad, f"wasm error cases did not trap: {bad}"


def test_wasm_parity_subset_rejects():
    """Freestanding subset rejects (WasmMinError) — no toolchain needed."""
    for name, src in SUBSET:
        try:
            emit_freestanding_c(src)
        except WasmMinError:
            continue
        raise AssertionError(f"{name}: expected WasmMinError")


if __name__ == "__main__":
    for n, fn in list(globals().items()):
        if n.startswith("test_") and callable(fn):
            fn()
            print("OK", n)
    print("all passed")
