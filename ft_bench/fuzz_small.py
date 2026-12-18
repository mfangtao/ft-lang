"""Fuzz 100: generate 100 tiny random FT programs and run them on the VM.

Grammar-based (typed) generator over expressions, bounded loops, lists and maps.
Programs are deterministic given a seed. Each run is classified as:

  clean      - ran to completion, no exception
  clean_err  - raised ft.errors.FTError (or subclass)  -> acceptable
  crash      - any other Python exception leaked out   -> NOT acceptable

Goal: crash == 0 (FTError is a clean error, not a crash).

Usage:
    python ft_bench/fuzz_small.py            # default seed, 100 programs
    python ft_bench/fuzz_small.py --seed 7 --n 40
    python ft_bench/fuzz_small.py --report   # also write ft_bench/fuzz_report.md

Dumps any crashing program to ft_bench/fuzz_small/<idx>.ft for repro.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.api import run  # noqa: E402
from ft.errors import FTError  # noqa: E402

DUMP = ROOT / "ft_bench" / "fuzz_small"

# type tags
NUM, STR, BOOL, LIST, MAP = "num", "str", "bool", "list", "map"


class Gen:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.vars: dict[str, str] = {}  # name -> type
        self._n = 0
        self._w = 0  # while-counter namespace

    def fresh(self, t: str) -> str:
        self._n += 1
        name = f"v{self._n}"
        self.vars[name] = t
        return name

    def of(self, t: str) -> list[str]:
        return [n for n, ty in self.vars.items() if ty == t]

    def scoped(self, fn):
        """Run fn in a child scope: inner assigns don't leak out."""
        saved = dict(self.vars)
        out = fn()
        self.vars = saved
        return out

    # ---- atoms -----------------------------------------------------------
    def atom(self, t: str) -> str:
        r = self.rng
        pool = self.of(t)
        if t == NUM:
            c = [str(r.randint(-5, 20)), str(r.randint(0, 9)), "0",
                 f"{r.randint(0,9)}.{r.randint(1,9)}"]
            if pool and r.random() < 0.5:
                return r.choice(pool)
            return r.choice(c)
        if t == STR:
            c = ['"a"', '"bb"', '"hi"', '"x y"', '""']
            if pool and r.random() < 0.5:
                return r.choice(pool)
            return r.choice(c)
        if t == BOOL:
            c = ["1==1", "1<2", "0>1"]
            if pool and r.random() < 0.4:
                return r.choice(pool)
            return r.choice(c)
        if t == LIST:
            c = ["[1,2,3]", "[0,1,2]", "[7,7,7]", "[4]", "[]"]
            if pool and r.random() < 0.5:
                return r.choice(pool)
            return r.choice(c)
        if t == MAP:
            c = ['{"a":1}', '{"k":2,"z":3}', "{}"]
            if pool and r.random() < 0.5:
                return r.choice(pool)
            return r.choice(c)
        return "0"

    # ---- expressions -----------------------------------------------------
    def expr(self, t: str, depth: int = 3) -> str:
        r = self.rng
        if depth <= 0 or r.random() < 0.25:
            return self.atom(t)
        if t == NUM:
            return self.num(depth)
        if t == STR:
            return self.str_(depth)
        if t == BOOL:
            return self.bool_(depth)
        if t == LIST:
            return self.list_(depth)
        return self.atom(t)

    def num(self, d: int) -> str:
        r = self.rng
        op = r.choice(["+", "-", "*", "/", "%", "builtin", "index", "tern", "paren"])
        if op == "+":
            return f"({self.expr(NUM,d-1)}+{self.expr(NUM,d-1)})"
        if op == "-":
            return f"({self.expr(NUM,d-1)}-{self.expr(NUM,d-1)})"
        if op == "*":
            return f"({self.expr(NUM,d-1)}*{self.expr(NUM,d-1)})"
        if op == "/":
            # mostly nonzero divisor; occasionally 0 -> div0 (clean error)
            rhs = str(r.randint(1, 9)) if r.random() < 0.9 else "0"
            return f"({self.expr(NUM,d-1)}/{rhs})"
        if op == "%":
            rhs = str(r.randint(1, 9)) if r.random() < 0.9 else "0"
            return f"({self.expr(NUM,d-1)}%{rhs})"
        if op == "builtin":
            b = r.choice(["Sm", "Mn", "Mx", "Ab", "Floor", "Z", "Len"])
            if b in ("Ab", "Floor"):
                return f"{b}({self.expr(NUM,d-1)})"
            if b in ("Z", "Len"):
                which = r.choice(["num", "str", "list"])
                return f"Z({self.expr(which, d-1)})"
            if b == "Sm":
                return f"Sm({self.expr(LIST,d-1)})"
            return f"{b}({self.expr(NUM,d-1)},{self.expr(NUM,d-1)})"
        if op == "index":
            # list index (mostly in-range; occasionally wild -> clean error) or map get
            if r.random() < 0.6:
                lst = self.of(LIST)
                base = r.choice(lst) if lst else "[1,2,3]"
                idx = str(r.randint(0, 2)) if r.random() < 0.85 else self.expr(NUM, d - 1)
                return f"({base}[{idx}])"
            mp = self.of(MAP)
            base = r.choice(mp) if mp else '{"a":1}'
            return f"G({base},{self.expr(STR,d-1)},{self.expr(NUM,d-1)})"
        if op == "tern":
            return f"({self.expr(BOOL,d-1)}?{self.expr(NUM,d-1)}:{self.expr(NUM,d-1)})"
        return f"({self.expr(NUM,d-1)})"

    def str_(self, d: int) -> str:
        r = self.rng
        op = r.choice(["+", "C", "Sv", "case", "index", "J"])
        if op == "+":
            return f"({self.expr(STR,d-1)}+{self.expr(STR,d-1)})"
        if op == "C":
            return f"C({self.expr(STR,d-1)},{self.expr(STR,d-1)})"
        if op == "Sv":
            return f"Sv({self.expr(NUM,d-1)})"
        if op == "case":
            return f"{r.choice(['Upr','Lwr','Trim'])}({self.expr(STR,d-1)})"
        if op == "index":
            idx = str(r.randint(0, 2)) if r.random() < 0.85 else self.expr(NUM, d - 1)
            return f"({self.expr(STR,d-1)}[{idx}])"
        return f"J({self.expr(LIST,d-1)},\",\")"

    def bool_(self, d: int) -> str:
        r = self.rng
        op = r.choice(["cmp_num", "cmp_str", "cmp_cross", "logic", "eq"])
        if op == "cmp_num":
            return f"({self.expr(NUM,d-1)}{r.choice(['<','>','<=','>='])}{self.expr(NUM,d-1)})"
        if op == "cmp_str":
            return f"({self.expr(STR,d-1)}{r.choice(['<','>','<=','>='])}{self.expr(STR,d-1)})"
        if op == "cmp_cross":
            # cross-type compare -> FTError after fix (clean error)
            return f"({self.expr(NUM,d-1)}{r.choice(['<','>'])}{self.expr(STR,d-1)})"
        if op == "logic":
            return f"({self.expr(BOOL,d-1)}{r.choice(['&&','||'])}{self.expr(BOOL,d-1)})"
        return f"({self.expr(NUM,d-1)}=={self.expr(NUM,d-1)})"

    def list_(self, d: int) -> str:
        r = self.rng
        op = r.choice(["lit", "Rg", "Sp", "concat", "Srt"])
        if op == "lit":
            return f"[{self.expr(NUM,d-1)},{self.expr(NUM,d-1)}]"
        if op == "Rg":
            return f"Rg({self.expr(NUM,d-1)})"
        if op == "Sp":
            return f"Sp({self.expr(STR,d-1)},\",\")"
        if op == "concat":
            return f"({self.expr(LIST,d-1)}+{self.expr(LIST,d-1)})"
        return f"Srt({self.expr(LIST,d-1)})"

    # ---- statements ------------------------------------------------------
    def stmt(self, d: int = 2) -> str:
        r = self.rng
        kind = r.choice(["assign", "print", "while", "foreach", "if", "ifelse",
                         "push", "setidx", "mapset"])
        if kind == "assign":
            t = r.choice([NUM, STR, BOOL, LIST, MAP])
            e = self.expr(t, d)          # RHS first (no self-reference)
            v = self.fresh(t)            # then bind a fresh name
            return f"{v}={e}"
        if kind == "print":
            return f"O({self.expr(r.choice([NUM, STR, LIST]), d)})"
        if kind == "while":
            w = f"w{self._w}"; self._w += 1
            n = r.randint(0, 4)
            body = self.scoped(lambda: " ".join(
                self.stmt(d - 1) for _ in range(r.randint(0, 2))))
            # initialize counter, increment last -> guaranteed termination
            return f"{w}=0 ~{w}<{n}{{{body} {w}={w}+1}}"
        if kind == "foreach":
            x = f"x{self._w}"; self._w += 1
            coll = self.expr(LIST, d)

            def body():
                self.vars[x] = NUM  # loop var in scope for the body
                return " ".join(self.stmt(d - 1) for _ in range(r.randint(0, 2)))
            return f"V {x} {coll}{{{self.scoped(body)}}}"
        if kind == "if":
            return f"T {self.expr(BOOL, d)}{{{self.scoped(lambda: self.stmt(d-1))}}}"
        if kind == "ifelse":
            return (f"T {self.expr(BOOL,d)}{{{self.scoped(lambda: self.stmt(d-1))}}}"
                    f":{{{self.scoped(lambda: self.stmt(d-1))}}}")
        if kind == "push":
            lst = self.of(LIST)
            base = r.choice(lst) if lst else "xs"
            pre = "" if lst else "xs=[] "
            return f"{pre}P({base},{self.expr(NUM, d)})"
        if kind == "setidx":
            lst = self.of(LIST)
            base = r.choice(lst) if lst else "xs"
            pre = "" if lst else "xs=[1,2,3] "
            idx = str(r.randint(0, 2)) if r.random() < 0.85 else self.expr(NUM, d)
            return f"{pre}{base}[{idx}]={self.expr(NUM,d)}"
        # mapset
        mp = self.of(MAP)
        base = r.choice(mp) if mp else "m"
        pre = "" if mp else "m={} "
        return f'{pre}{base}[{self.expr(STR,d)}]={self.expr(NUM,d)}'

    def program(self) -> str:
        body = " ".join(self.stmt() for _ in range(self.rng.randint(3, 6)))
        return f"F main(){{{body}}}"


def categorize(detail: str) -> str:
    d = detail.lower()
    if "div0" in d or "mod0" in d:
        return "arithmetic (div0/mod0)"
    if "cannot compare" in d or "not supported between" in d:
        return "comparison (type mismatch)"
    if "index get" in d or "index set" in d or "not indexable" in d or "not assignable" in d:
        return "index (range/shape)"
    if "key not found" in d:
        return "map key missing"
    if "undefined name" in d:
        return "name resolution"
    if "recursion limit" in d:
        return "recursion limit"
    return "other"


def classify(code: str) -> tuple[str, str]:
    """Return (kind, detail). kind in {clean, clean_err, crash}."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            run(code)
        return "clean", ""
    except FTError as e:
        return "clean_err", str(e)[:80]
    except Exception as e:  # noqa: BLE001 - classify any leak as crash
        return "crash", f"{type(e).__name__}: {e}"[:120]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261218)
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--report", action="store_true",
                    help="write ft_bench/fuzz_report.md")
    args = ap.parse_args()

    rng = random.Random(args.seed)
    rows = []
    for i in range(args.n):
        g = Gen(rng)
        code = g.program()
        kind, detail = classify(code)
        rows.append((i, kind, detail, code))

    clean = sum(1 for _, k, _, _ in rows if k == "clean")
    cerr = sum(1 for _, k, _, _ in rows if k == "clean_err")
    crash = sum(1 for _, k, _, _ in rows if k == "crash")

    print(f"fuzz_small  seed={args.seed}  n={args.n}")
    print(f"  clean     {clean}")
    print(f"  clean_err {cerr}   (FTError -- acceptable)")
    print(f"  crash     {crash}   (non-FTError leak -- must be 0)")

    # dump crashes for repro
    if crash:
        DUMP.mkdir(parents=True, exist_ok=True)
        for i, k, detail, code in rows:
            if k == "crash":
                (DUMP / f"{i}.ft").write_text(code + "\n", encoding="utf-8")
        print(f"  crash programs dumped to {DUMP}")

    # show a few clean_err samples + all crashes
    samples = [(i, d) for i, k, d, _ in rows if k == "clean_err"][:5]
    if samples:
        print("  sample clean errors:")
        for i, d in samples:
            print(f"    [{i}] {d}")
    for i, k, d, _ in rows:
        if k == "crash":
            print(f"  CRASH [{i}] {d}")

    if args.report:
        report = ROOT / "ft_bench" / "fuzz_report.md"
        # bucket clean errors by category
        hist: dict[str, int] = {}
        for _, k, d, _ in rows:
            if k == "clean_err":
                hist[categorize(d)] = hist.get(categorize(d), 0) + 1
        lines = [
            "# FT fuzz_small report (100 tiny random programs)",
            "",
            f"- **seed:** `{args.seed}`  ·  **n:** `{args.n}`",
            f"- **clean (ran to completion):** {clean}",
            f"- **clean_err (FTError, acceptable):** {cerr}",
            f"- **crash (non-FTError leak, must be 0):** {crash}",
            "",
            f"**Verdict:** {'PASS — 0 crashes' if crash == 0 else f'FAIL — {crash} crashes'}",
            "",
            "Generator: typed grammar over expressions, bounded `~` loops, `V` foreach,",
            "lists and maps (`ft_bench/fuzz_small.py`). Deliberate error paths (division &",
            "modulo by zero, out-of-range index, missing map key, cross-type comparison)",
            "are exercised on purpose and must surface as `FTError` — never a raw Python",
            "exception. `ft.errors.FTError` and its subclasses count as clean errors.",
            "",
        ]
        if hist:
            lines += ["## Clean errors by kind", "", "| kind | count |", "|---|---|"]
            for kind, cnt in sorted(hist.items(), key=lambda kv: -kv[1]):
                lines.append(f"| {kind} | {cnt} |")
            lines.append("")
        if crash:
            lines += ["## Crashes", ""]
            for i, k, d, code in rows:
                if k == "crash":
                    lines += [f"### [{i}] `{d}`", "", "```", code, "```", ""]
        errs = [(i, d, c) for i, k, d, c in rows if k == "clean_err"]
        if errs:
            lines += ["## Clean errors (sample)", ""]
            for i, d, c in errs[:15]:
                lines += [f"- [{i}] `{d}`", f"  - `{c}`"]
        report.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"  wrote {report}")

    return 1 if crash else 0


if __name__ == "__main__":
    raise SystemExit(main())
