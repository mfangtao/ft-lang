"""Run the tests mapped in ft_docs/INVARIANTS.md.

Greps the INVARIANTS.md table for `test_<mod>` / `test_<mod>.<test>` references
and executes each with pytest. Prints a PASS/FAIL line per invariant row.

Usage: python ft_bench/run_invariants.py [-v]
Exit code: 0 when every mapped test passes (0 mapped tests is a failure).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INV = ROOT / "ft_docs" / "INVARIANTS.md"
TESTS = ROOT / "ft_tests"
PY = sys.executable

ROW = re.compile(r"^\|\s*(\d+)\s*\|(.+?)\|(.+?)\|\s*$")
# `test_mod.test_name` or bare `test_mod` (file-level reference)
TESTREF = re.compile(r"\btest_[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)?")


def parse_rows(text: str):
    rows = []
    for line in text.splitlines():
        m = ROW.match(line.strip())
        if not m:
            continue
        num, invariant, tests = m.group(1), m.group(2).strip(), m.group(3)
        if not num.isdigit():
            continue
        refs = []
        for ref in TESTREF.findall(tests):
            # Drop the `.name` part when it is a helper, not a test function.
            if "." in ref and not ref.split(".", 1)[1].startswith("test_"):
                ref = ref.split(".", 1)[0]
            if ref not in refs:
                refs.append(ref)
        rows.append((int(num), invariant, refs))
    return rows


def run_ref(ref: str, verbose: bool) -> tuple[bool, str]:
    """Run one test reference without pytest (import + call test_* functions)."""
    import importlib
    import io
    import contextlib

    if "." in ref:
        mod, name = ref.split(".", 1)
    else:
        mod, name = ref, None
    path = TESTS / f"{mod}.py"
    if not path.is_file():
        return False, f"missing suite ft_tests/{mod}.py"
    sys.path.insert(0, str(ROOT))
    # test_diff_backend is pytest-parametrized; use the standalone runner
    if mod == "test_diff_backend":
        r = subprocess.run([PY, str(ROOT / "ft_bench" / "run_diff.py")],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=str(ROOT))
        tail = (r.stdout or "").strip().splitlines()
        ok = r.returncode == 0
        return ok, tail[-1] if tail else ("ok" if ok else "fail")
    try:
        m = importlib.import_module(f"ft_tests.{mod}")
        if name and name.startswith("test_"):
            fns = [getattr(m, name)]
        else:
            fns = [getattr(m, n) for n in dir(m) if n.startswith("test_") and callable(getattr(m, n))]
            if name:
                fns = [f for f in fns if f.__name__ == name] or fns
        if not fns:
            return False, f"no test callables in {mod}"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            for fn in fns:
                fn()
        return True, f"{len(fns)} passed"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    verbose = "-v" in argv or "--verbose" in argv
    if not INV.is_file():
        print(f"run_invariants: no {INV}")
        return 1
    rows = parse_rows(INV.read_text(encoding="utf-8"))
    if not rows:
        print("run_invariants: no invariant rows parsed")
        return 1

    failed_rows = 0
    for num, invariant, refs in rows:
        if not refs:
            print(f"INV {num:2d}  SKIP  no mapped tests")
            continue
        oks, details = [], []
        for ref in refs:
            ok, detail = run_ref(ref, verbose)
            oks.append(ok)
            details.append(f"{ref}: {detail}")
        ok = all(oks)
        if not ok:
            failed_rows += 1
        tag = "PASS" if ok else "FAIL"
        print(f"INV {num:2d}  {tag}  {invariant[:56]}")
        if verbose or not ok:
            for d in details:
                print(f"           {d}")
    print(f"---- {len(rows) - failed_rows}/{len(rows)} invariants green")
    return 1 if failed_rows else 0


if __name__ == "__main__":
    raise SystemExit(main())
