"""Full acceptance regression for FT (VM tests, extra tests, examples, zipapp, JS)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
NODE = r"C:\Users\fangtao\AppData\Roaming\Xiaomi MiMo\resources\runtimes\win32-x64\node\node.exe"
ok = 0
fail = 0


def run(cmd, **kw):
    global ok, fail
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", **kw)
    label = " ".join(str(c) for c in cmd)[:90]
    if r.returncode == 0:
        ok += 1
        print("PASS", label)
    else:
        fail += 1
        print("FAIL", label)
        print((r.stderr or r.stdout)[:400])
    return r


run([PY, "-m", "ft_tests.test_ft"])
run([PY, "-m", "ft_tests.test_ft_extra"])
run([PY, "-m", "ft_tests.test_fmt"])
run([PY, "-m", "ft", "check", "ft_examples/fib.ft"])
run([PY, "-m", "ft", "check", "ft_examples/mod_main.ft"])
run([PY, "-m", "ft", "run", "ft_examples/fib.ft"])
run([PY, "-m", "ft", "build", "ft_examples/fib.ft", "-o", "ft_examples/fib.js"])
run([NODE, "ft_examples/fib.js"])
run([PY, "ft/dist/ft.pyz", "run", "ft_examples/sum.ft"])
run([PY, "ft_bench/run_gen.py"])


def run_out(cmd, expect):
    """Run cmd and require each expect substring in stdout."""
    global ok, fail
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
    label = " ".join(str(c) for c in cmd)[:90]
    out = r.stdout or ""
    missing = [e for e in expect if e not in out]
    if r.returncode == 0 and not missing:
        ok += 1
        print("PASS", label)
    else:
        fail += 1
        print("FAIL", label)
        if missing:
            print("missing:", missing)
        print((r.stderr or r.stdout)[:400])
    return r


# ft_apps smoke tests (VM + native + JS)
run_out([PY, "-m", "ft", "run", "ft_apps/wordstats.ft"],
        ["words:   21", "unique:  13", "longest: sleeps", "the"])
run_out([PY, "-m", "ft", "run", "ft_apps/csvsum.ft"],
        ["csvsum: 5 rows", "TOTAL", "21", "18.25"])
run_out([PY, "-m", "ft", "run", "ft_apps/todo.ft", "add", "buy milk", "list", "done", "1", "list"],
        ["added: buy milk", "1 [ ] buy milk", "done:  buy milk", "1 [x] buy milk"])
run_out([PY, "-m", "ft", "build", "ft_apps/wordstats.ft"], ["wrote"])
run_out([PY, "-m", "ft", "build", "ft_apps/csvsum.ft"], ["wrote"])
run_out([PY, "-m", "ft", "build", "ft_apps/todo.ft"], ["wrote"])
run_out([NODE, "ft_apps/wordstats.js"], ["words:   21", "longest: sleeps"])
run_out([NODE, "ft_apps/csvsum.js"], ["TOTAL", "18.25"])
run_out([NODE, "ft_apps/todo.js", "add", "buy milk", "list"], ["added: buy milk", "1 [ ] buy milk"])
run_out([PY, "-m", "ft", "fmt", "ft_examples/fib.ft"], ["F fib(n) = n < 2 ? n : fib(n - 1) + fib(n - 2)"])

# optional native if present
if (ROOT / "ft" / "codegen_c.py").exists():
    run([PY, "-m", "ft", "buildc", "ft_examples/fib.ft", "-o", "ft_examples/fib.c"])
    # uses discovered host compiler (MSVC/gcc/clang)
    run([PY, "-m", "ft", "native", "ft_examples/fib.ft"])
    run([PY, "-m", "ft", "native", "ft_examples/sum.ft"])
    run_out([PY, "-m", "ft", "native", "ft_apps/wordstats.ft"], ["words:   21", "longest: sleeps"])
    run_out([PY, "-m", "ft", "native", "ft_apps/csvsum.ft"], ["TOTAL", "18.25"])
    run_out([PY, "-m", "ft", "native", "ft_apps/todo.ft", "add", "buy milk", "list"],
            ["added: buy milk", "1 [ ] buy milk"])

print(f"\n==== {ok} passed, {fail} failed ====")
sys.exit(1 if fail else 0)
