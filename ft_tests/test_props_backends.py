"""Cross-backend property tests: VM vs JS vs C vs native ftvm.

Random FT programs (the ``test_props`` corpus generator: fuzz + fmt-oriented
templates) plus two targeted generators (comparison operand matrix, Z/Rg/Srt
edge operands) must behave identically on all backends:

  clean  - VM ok   => backend ok with byte-identical stdout
  error  - VM err  => backend also errors (kind parity; messages may differ)

JS/C/native outcomes are cached per source so the properties share one
node/compile pass per program. A backend whose toolchain is missing degrades
to the VM-side assertions only (same policy as test_floatbox /
test_diff_backend): the property still runs, the missing backend is not
asserted.

Env: FT_PROPS_BE_SEED (default 20261225), FT_PROPS_BE_N (corpus size,
default 10), FT_PROPS_BE_M (targeted cases per generator, default 12).

Run: python -m ft_tests.test_props_backends   (or pytest)
"""
from __future__ import annotations

import contextlib
import io
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ft_bench"))

from ft.api import run  # noqa: E402
from ft.codegen_c import compile_c_to_exe, emit_c, find_c_compiler  # noqa: E402
from ft.codegen_js import emit_js  # noqa: E402
from ft.codegen_native import buildx  # noqa: E402
from ft.errors import FTError  # noqa: E402
from ft.fmt import fmt_source  # noqa: E402
from ft_tests.test_props import _gen_program  # noqa: E402

SEED = int(os.environ.get("FT_PROPS_BE_SEED", "20261225"))
N = int(os.environ.get("FT_PROPS_BE_N", "10"))
M = int(os.environ.get("FT_PROPS_BE_M", "12"))

# ---- toolchain discovery ---------------------------------------------------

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

_CC = None  # lazily resolved once (None => C side skipped)


def _compiler():
    global _CC
    if _CC is None:
        _CC = find_c_compiler() or False
    return _CC or None


# ---- outcomes (cached per source) ------------------------------------------

_VM_CACHE: dict[str, tuple] = {}
_JS_CACHE: dict[str, tuple | None] = {}
_C_CACHE: dict[str, tuple | None] = {}
_NATIVE_CACHE: dict[str, tuple | None] = {}


def vm_outcome(src: str) -> tuple:
    if src not in _VM_CACHE:
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                run(src)
            _VM_CACHE[src] = ("ok", buf.getvalue())
        except FTError:
            _VM_CACHE[src] = ("err", "")
        except Exception as e:  # noqa: BLE001 - a raw leak is a bug to surface
            _VM_CACHE[src] = ("crash", f"{type(e).__name__}: {e}")
    return _VM_CACHE[src]


def js_outcome(src: str) -> tuple | None:
    """("ok", stdout) / ("err", "") / None when node is unavailable."""
    if src in _JS_CACHE:
        return _JS_CACHE[src]
    if NODE is None:
        _JS_CACHE[src] = None
        return None
    try:
        js = emit_js(src)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.js"
            p.write_text(js, encoding="utf-8")
            r = subprocess.run([NODE, str(p)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=60)
        out = ("ok", r.stdout) if r.returncode == 0 else ("err", "")
    except Exception as e:  # noqa: BLE001 - codegen crash is a test failure
        out = ("crash", f"{type(e).__name__}: {e}")
    _JS_CACHE[src] = out
    return out


def c_outcome(src: str) -> tuple | None:
    """("ok", stdout) / ("err", "") / ("crash", ...) / None without a compiler."""
    if src in _C_CACHE:
        return _C_CACHE[src]
    cc = _compiler()
    if cc is None:
        _C_CACHE[src] = None
        return None
    try:
        csrc = emit_c(src)
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            cfile = tmp / "t.c"
            exe = tmp / "t.exe"
            cfile.write_text(csrc, encoding="utf-8")
            ok, _cmd, outp = compile_c_to_exe(str(cfile), str(exe), cc)
            if not ok:
                # a C codegen/compile failure is a real finding, not a skip
                _C_CACHE[src] = ("crash", f"compile failed: {(outp or '')[:200]}")
                return _C_CACHE[src]
            r = subprocess.run([str(exe)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", cwd=d, timeout=60)
        out = ("ok", r.stdout) if r.returncode == 0 else ("err", "")
    except Exception as e:  # noqa: BLE001
        out = ("crash", f"{type(e).__name__}: {e}")
    _C_CACHE[src] = out
    return out


def native_outcome(src: str) -> tuple | None:
    """("ok", stdout) / ("err", "") / ("crash", ...) / None without a compiler."""
    if src in _NATIVE_CACHE:
        return _NATIVE_CACHE[src]
    if _compiler() is None:
        _NATIVE_CACHE[src] = None
        return None
    try:
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            ft = tmp / "t.ft"
            exe = tmp / "t.exe"
            ft.write_text(src, encoding="utf-8")
            code, exe_s = buildx(str(ft), str(exe))
            if code != 0:
                _NATIVE_CACHE[src] = ("crash", f"buildx failed: {code}")
                return _NATIVE_CACHE[src]
            r = subprocess.run([exe_s], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", cwd=d, timeout=60)
        out = ("ok", r.stdout) if r.returncode == 0 else ("err", "")
    except Exception as e:  # noqa: BLE001
        out = ("crash", f"{type(e).__name__}: {e}")
    _NATIVE_CACHE[src] = out
    return out


def _kind(o: tuple) -> str:
    return o[0] if o[0] != "ok" else "ok"


def _where(backend: str, src: str, vm: tuple, other: tuple) -> str:
    return (f"{backend} diverges from VM\n  seed={SEED}\n  src={src!r}"
            f"\n  VM={vm!r}\n  {backend}={other!r}")


# ---- case lists -------------------------------------------------------------

CORPUS: list[str] = [_gen_program(random.Random(f"{SEED}:be:{i}")) for i in range(N)]

# comparison operand strata: classes where backends historically diverged
# (JS coerced mixed compares / died on float+bool; C died on bool and list)
_CMP_STRATA = [
    lambda rng: (rng.choice(["1", "2", "7"]), rng.choice(["3", "0", "2.5"])),
    lambda rng: (rng.choice(["1", "0", "2.5"]), rng.choice(["true", "false"])),
    lambda rng: (rng.choice(["true", "false"]), rng.choice(["true", "false"])),
    lambda rng: (rng.choice(['"a"', '"b"', '"abc"']), rng.choice(['"a"', '"c"', '"ab"'])),
    lambda rng: (rng.choice(["[1]", "[2]", "[1,2]"]), rng.choice(["[1]", "[3]", "[1,2,3]"])),
    lambda rng: (rng.choice(["2.5", "0.5", "1e-3"]), rng.choice(["true", "false"])),
    lambda rng: (rng.choice(["1", "2.5"]), rng.choice(['"a"', '"b"'])),
    lambda rng: (rng.choice(["1", "true", '"a"']), "null"),
    lambda rng: (rng.choice(['"a"', "[1]", "1"]), rng.choice(["[1,2]", '{"k":1}'])),
    lambda rng: (rng.choice(['{"k":1}', '{"z":2}']), rng.choice(["1", '"a"', "[1]", "null"])),
]
_CMP_OPS = ["<", "<=", ">", ">="]


def _gen_cmp(i: int) -> str:
    rng = random.Random(f"{SEED}:cmp:{i}")
    a, b = _CMP_STRATA[i % len(_CMP_STRATA)](rng)
    op = rng.choice(_CMP_OPS)
    return f"F main(){{O({a}{op}{b})}}"


# Z / Rg / Srt / Mn edge strata (float args, non-size Z, mixed sorts)
_Z_OK = ["[1,2]", '"abc"', '{"a":1}', "Rg(3)"]
_Z_BAD = ["0", "2.5", "true", "null", "Ok(1)"]
_RG_OK = ["3", "0", "-1", "2.9", "7.1", "0.5", "true", '"3"']
_RG_BAD = ["null", '"abc"', '"3.7"', "{}"]
_SRT_OK = ["[3,1,2]", "[2.5,1.5]", '["b","a"]', "[[2],[1]]", "[1,1.5,0]"]
_SRT_BAD = ['[1,"a"]', "[1,null]", '["a",2]']
_MN = ["[3,1,2]", "[2.5,1.5]", '[1,"a"]', "[[2],[1]]"]
_IDX = ["[1,2,3][1.5]", '"abc"[3]', '"a"[1]', "[1,2][5]", '"abc"[1]']
_SRTK = ["[3,1,2]", '["bb","a"]', '[1,"a"]']

_EDGE_KINDS = [
    lambda rng: "F main(){O(Z(%s))}" % rng.choice(_Z_OK),
    lambda rng: "F main(){O(Z(%s))}" % rng.choice(_Z_BAD),
    lambda rng: "F main(){O(Rg(%s))}" % rng.choice(_RG_OK),
    lambda rng: "F main(){O(Rg(%d.5, %d.5))}" % (rng.randint(0, 3), rng.randint(4, 8)),
    lambda rng: "F main(){O(Rg(%s))}" % rng.choice(_RG_BAD),
    lambda rng: "F main(){O(Srt(%s))}" % rng.choice(_SRT_OK),
    lambda rng: "F main(){O(Srt(%s))}" % rng.choice(_SRT_BAD),
    lambda rng: "F main(){O(Mn(%s))}" % rng.choice(_MN),
    lambda rng: "F main(){O(%s)}" % rng.choice(_IDX),
    lambda rng: "F main(){O(SrtK(%s,(n)=>n))}" % rng.choice(_SRTK),
]


def _gen_edge(i: int) -> str:
    rng = random.Random(f"{SEED}:edge:{i}")
    return _EDGE_KINDS[i % len(_EDGE_KINDS)](rng)


# ---- P12 non-vacuity --------------------------------------------------------


def test_prop_be_corpus_non_vacuity() -> None:
    """The corpus must actually exercise both clean runs and clean errors."""
    kinds = [_kind(vm_outcome(src)) for src in CORPUS]
    crash = [s for s, k in zip(CORPUS, kinds) if k == "crash"]
    assert not crash, f"raw Python crash in corpus: {crash!r}"
    ok, err = kinds.count("ok"), kinds.count("err")
    assert ok >= max(1, N // 5), f"too few clean runs: {ok}/{N}"
    assert err >= 1, f"no runtime-error programs in corpus: {kinds!r}"


# ---- P13/P14 corpus: JS parity ---------------------------------------------


def test_prop_be_js_clean_stdout_matches_vm() -> None:
    if NODE is None:
        print("skip: no node")
        return
    checked = 0
    for src in CORPUS:
        vm = vm_outcome(src)
        if vm[0] != "ok":
            continue
        js = js_outcome(src)
        assert js is not None
        if js[0] != "ok" or js[1] != vm[1]:
            raise AssertionError(_where("JS", src, vm, js))
        checked += 1
    assert checked >= max(1, N // 5), f"too few clean cases checked: {checked}"


def test_prop_be_js_error_kind_matches_vm() -> None:
    if NODE is None:
        print("skip: no node")
        return
    checked = 0
    for src in CORPUS:
        vm = vm_outcome(src)
        if vm[0] != "err":
            continue
        js = js_outcome(src)
        assert js is not None
        if js[0] != "err":
            raise AssertionError(_where("JS", src, vm, js))
        checked += 1
    assert checked >= 1, "no VM-error cases checked"


# ---- P15/P16 corpus: C parity ----------------------------------------------


def test_prop_be_c_clean_stdout_matches_vm() -> None:
    if _compiler() is None:
        print("skip: no C compiler")
        return
    checked = 0
    for src in CORPUS:
        vm = vm_outcome(src)
        if vm[0] != "ok":
            continue
        c = c_outcome(src)
        assert c is not None
        if c[0] != "ok" or c[1] != vm[1]:
            raise AssertionError(_where("C", src, vm, c))
        checked += 1
    assert checked >= max(1, N // 5), f"too few clean cases checked: {checked}"


def test_prop_be_c_error_kind_matches_vm() -> None:
    if _compiler() is None:
        print("skip: no C compiler")
        return
    checked = 0
    for src in CORPUS:
        vm = vm_outcome(src)
        if vm[0] != "err":
            continue
        c = c_outcome(src)
        assert c is not None
        if c[0] != "err":
            raise AssertionError(_where("C", src, vm, c))
        checked += 1
    assert checked >= 1, "no VM-error cases checked"


# ---- native ftvm corpus parity ---------------------------------------------


def test_prop_be_native_clean_stdout_matches_vm() -> None:
    if _compiler() is None:
        print("skip: no C compiler")
        return
    checked = 0
    for src in CORPUS:
        vm = vm_outcome(src)
        if vm[0] != "ok":
            continue
        nat = native_outcome(src)
        assert nat is not None
        if nat[0] != "ok" or nat[1] != vm[1]:
            raise AssertionError(_where("native", src, vm, nat))
        checked += 1
    assert checked >= max(1, N // 5), f"too few clean cases checked: {checked}"


def test_prop_be_native_error_kind_matches_vm() -> None:
    if _compiler() is None:
        print("skip: no C compiler")
        return
    checked = 0
    for src in CORPUS:
        vm = vm_outcome(src)
        if vm[0] != "err":
            continue
        nat = native_outcome(src)
        assert nat is not None
        if nat[0] != "err":
            raise AssertionError(_where("native", src, vm, nat))
        checked += 1
    assert checked >= 1, "no VM-error cases checked"


def test_prop_be_native_idx_rg_regression() -> None:
    """Fixed native divergences: float seq index, bool seq index, Rg coerce."""
    if _compiler() is None:
        print("skip: no C compiler")
        return
    cases = [
        "F main(){O([1,2,3][1.5])}",
        "F main(){O([1,2,3][1.0])}",
        "F main(){xs=[1,2,3] xs[1.5]=9 O(xs)}",
        'F main(){O("abc"[1.5])}',
        "F main(){O([1,2,3][true])}",
        "F main(){xs=[1,2,3] xs[true]=9 O(xs)}",
        'F main(){O(Rg("3"))}',
        "F main(){O(Rg(true))}",
        'F main(){O(Rg(" 7 "))}',
        'F main(){O(Rg("0x10"))}',
    ]
    for src in cases:
        vm = vm_outcome(src)
        assert vm[0] != "crash", f"VM crash: {src!r}"
        nat = native_outcome(src)
        assert nat is not None
        if _kind(vm) != _kind(nat) or (vm[0] == "ok" and nat[1] != vm[1]):
            raise AssertionError(_where("native", src, vm, nat))


# ---- P17/P18 comparison operand matrix -------------------------------------


def _check_matrix(backend: str, runner) -> None:
    if runner("F main(){O(1<2)}") is None:
        print(f"skip: {backend} toolchain missing")
        return
    oks = errs = 0
    for i in range(M):
        src = _gen_cmp(i)
        vm = vm_outcome(src)
        assert vm[0] != "crash", f"VM crash: {src!r} {vm!r}"
        other = runner(src)
        assert other is not None
        if _kind(vm) != _kind(other) or (vm[0] == "ok" and other[1] != vm[1]):
            raise AssertionError(_where(backend, src, vm, other))
        if vm[0] == "ok":
            oks += 1
        else:
            errs += 1
    # both classes must be present so the property is not vacuous
    assert oks >= 2, f"matrix produced too few clean compares: {oks}/{M}"
    assert errs >= 2, f"matrix produced too few compare errors: {errs}/{M}"


def test_prop_be_cmp_matrix_js() -> None:
    _check_matrix("JS", js_outcome)


def test_prop_be_cmp_matrix_c() -> None:
    _check_matrix("C", c_outcome)


def test_prop_be_cmp_matrix_native() -> None:
    _check_matrix("native", native_outcome)


# ---- P19/P20 Z/Rg/Srt/index edge matrix ------------------------------------


def _check_edges(backend: str, runner) -> None:
    if runner("F main(){O(Z(1))}") is None:
        print(f"skip: {backend} toolchain missing")
        return
    oks = errs = 0
    for i in range(M):
        src = _gen_edge(i)
        vm = vm_outcome(src)
        assert vm[0] != "crash", f"VM crash: {src!r} {vm!r}"
        other = runner(src)
        assert other is not None
        if _kind(vm) != _kind(other) or (vm[0] == "ok" and other[1] != vm[1]):
            raise AssertionError(_where(backend, src, vm, other))
        if vm[0] == "ok":
            oks += 1
        else:
            errs += 1
    assert oks >= 2, f"edge matrix produced too few clean runs: {oks}/{M}"
    assert errs >= 2, f"edge matrix produced too few errors: {errs}/{M}"


def test_prop_be_edge_matrix_js() -> None:
    _check_edges("JS", js_outcome)


def test_prop_be_edge_matrix_c() -> None:
    _check_edges("C", c_outcome)


def test_prop_be_edge_matrix_native() -> None:
    _check_edges("native", native_outcome)


# ---- P21 fmt round-trip on the JS backend ----------------------------------


def test_prop_be_fmt_js_matches_vm() -> None:
    """fmt(s) compiled to JS must keep the VM outcome of the raw source."""
    if NODE is None:
        print("skip: no node")
        return
    checked = 0
    for src in CORPUS:
        vm = vm_outcome(src)
        formatted = fmt_source(src)  # raises on unparseable corpus entries
        js = js_outcome(formatted)
        assert js is not None
        if _kind(vm) != _kind(js) or (vm[0] == "ok" and js[1] != vm[1]):
            raise AssertionError(
                _where("JS(fmt)", formatted, vm, js) + f"\n  raw={src!r}")
        checked += 1
    assert checked == N


def test_prop_be_fmt_native_matches_vm() -> None:
    """fmt(s) compiled to native ftvm must keep the VM outcome of the raw source."""
    if _compiler() is None:
        print("skip: no C compiler")
        return
    checked = 0
    for src in CORPUS:
        vm = vm_outcome(src)
        formatted = fmt_source(src)
        nat = native_outcome(formatted)
        assert nat is not None
        if _kind(vm) != _kind(nat) or (vm[0] == "ok" and nat[1] != vm[1]):
            raise AssertionError(
                _where("native(fmt)", formatted, vm, nat) + f"\n  raw={src!r}")
        checked += 1
    assert checked == N


if __name__ == "__main__":
    import time

    t0 = time.time()
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed  (N=%d M=%d seed=%d, node=%s cc=%s, %.2fs)"
          % (N, M, SEED, bool(NODE), bool(_compiler()), time.time() - t0))
