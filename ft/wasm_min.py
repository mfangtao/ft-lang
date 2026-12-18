"""Freestanding wasm32 backend: FT (compute-only) -> C (no libc) -> .wasm.

Supports a practical subset: int arith, vars, if/ternary, while/for, calls,
lists as int arrays optional (not in v1). Used to produce REAL .wasm without
emscripten/wasi-sdk when VS LLVM clang is present.
"""
from __future__ import annotations

from typing import Any, List, Optional

from . import ast as A
from .parser import parse


class WasmMinError(Exception):
    pass


class WasmMinGen:
    def __init__(self) -> None:
        self.lines: List[str] = []
        self.indent = 0
        self.fns: dict[str, A.FnDef] = {}
        self.has_main = False

    def w(self, s: str) -> None:
        self.lines.append("  " * self.indent + s)

    def emit_c(self, src: str) -> str:
        prog = parse(src)
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.fns[d.name] = d
                if d.name == "main":
                    self.has_main = True
        self.w("/* FT freestanding wasm32 */")
        self.w("__attribute__((import_module(\"env\"), import_name(\"print\")))")
        self.w("void ft_print(int x);")
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.emit_fn(d)
        # entry for tests: ft_run_main
        if self.has_main:
            self.w("__attribute__((export_name(\"ft_run_main\")))")
            self.w("int ft_run_main(void) { return (int)f_main(); }")
        return "\n".join(self.lines) + "\n"

    def emit_fn(self, d: A.FnDef) -> None:
        params = ", ".join(f"int {p[0]}" for p in d.params) or "void"
        self.w(f"__attribute__((export_name(\"f_{d.name}\")))")
        self.w(f"int f_{d.name}({params}) {{")
        self.indent += 1
        body = d.body
        if len(body) == 1:
            self.w(f"return {self.expr(body[0])};")
        else:
            for i, s in enumerate(body):
                self.stmt(s, i == len(body) - 1)
        self.indent -= 1
        self.w("}")
        self.w("")

    def stmt(self, n: A.Node, last: bool) -> None:
        if isinstance(n, A.Assign):
            if n.index is not None:
                raise WasmMinError("indexed assign not in freestanding subset")
            self.w(f"{n.name} = {self.expr(n.value)};")
            if last:
                self.w("return 0;")
        elif isinstance(n, A.While):
            self.w(f"while ({self.expr(n.cond)}) {{")
            self.indent += 1
            for s in n.body:
                self.stmt(s, False)
            self.indent -= 1
            self.w("}")
        elif isinstance(n, A.ForEach):
            # only for x in Rg(n) or Rg(a,b)
            it = n.iterable
            if isinstance(it, A.Call) and isinstance(it.fn, A.Name) and it.fn.id in ("Rg", "range"):
                args = it.args
                if len(args) == 1:
                    start, end = "0", self.expr(args[0])
                else:
                    start, end = self.expr(args[0]), self.expr(args[1])
                self.w(f"for (int {n.var} = {start}; {n.var} < {end}; {n.var}++) {{")
                self.indent += 1
                for s in n.body:
                    self.stmt(s, False)
                self.indent -= 1
                self.w("}")
            else:
                raise WasmMinError("for-each only supports Rg(range) in freestanding subset")
        elif isinstance(n, A.IfStmt):
            self.w(f"if ({self.expr(n.cond)}) {{")
            self.indent += 1
            for s in n.then:
                self.stmt(s, last and not n.other)
            self.indent -= 1
            if n.other is not None:
                self.w("} else {")
                self.indent += 1
                for s in n.other:
                    self.stmt(s, last)
                self.indent -= 1
            self.w("}")
        elif isinstance(n, A.Return):
            self.w(f"return {self.expr(n.value) if n.value is not None else '0'};")
        else:
            e = self.expr(n)
            if last:
                self.w(f"return {e};")
            else:
                self.w(f"(void)({e});")

    def expr(self, n: A.Node) -> str:
        if isinstance(n, A.Num):
            if n.is_int:
                return str(int(n.value))
            raise WasmMinError("floats not in freestanding subset")
        if isinstance(n, A.Str):
            raise WasmMinError("strings not in freestanding subset")
        if isinstance(n, A.Bool):
            return "1" if n.value else "0"
        if isinstance(n, A.Null):
            return "0"
        if isinstance(n, A.Name):
            return n.id
        if isinstance(n, A.BinOp):
            op = n.op
            if op in ("&&", "||"):
                return f"({self.expr(n.left)} {op} {self.expr(n.right)})"
            if op == "/":
                return f"({self.expr(n.left)} / {self.expr(n.right)})"
            return f"({self.expr(n.left)} {op} {self.expr(n.right)})"
        if isinstance(n, A.UnOp):
            return f"({n.op}{self.expr(n.expr)})"
        if isinstance(n, A.Call):
            if isinstance(n.fn, A.Name):
                if n.fn.id in ("O", "print"):
                    if len(n.args) != 1:
                        raise WasmMinError("O() one arg in subset")
                    return f"(ft_print({self.expr(n.args[0])}), 0)"
                if n.fn.id in self.fns:
                    args = ", ".join(self.expr(a) for a in n.args)
                    return f"f_{n.fn.id}({args})"
                raise WasmMinError(f"unknown function {n.fn.id}")
            raise WasmMinError("indirect call not in subset")
        if isinstance(n, A.IfExpr):
            return f"({self.expr(n.cond)} ? {self.expr(n.then)} : {self.expr(n.other)})"
        raise WasmMinError(f"expr not in freestanding subset: {type(n).__name__}")


def emit_freestanding_c(src: str) -> str:
    return WasmMinGen().emit_c(src)


def find_clang() -> Optional[str]:
    import os
    import shutil
    p = shutil.which("clang")
    if p:
        return p
    base = r"C:\Program Files\Microsoft Visual Studio"
    for ver in ("18", "2022"):
        for arch in ("x64", "", "ARM64"):
            cand = os.path.join(
                base, ver, "Community", "VC", "Tools", "Llvm",
                arch, "bin", "clang.exe",
            ) if arch else os.path.join(
                base, ver, "Community", "VC", "Tools", "Llvm", "bin", "clang.exe",
            )
            if os.path.isfile(cand):
                return cand
    return None


def compile_wasm(c_path: str, wasm_path: str, clang: str) -> tuple[bool, str]:
    import subprocess
    cmd = [
        clang,
        "--target=wasm32",
        "-nostdlib",
        "-O2",
        "-Wl,--no-entry",
        "-Wl,--export-dynamic",
        "-Wl,--allow-undefined",
        "-o", wasm_path,
        c_path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode == 0, (r.stderr or r.stdout or "").strip()
