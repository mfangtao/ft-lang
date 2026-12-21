"""FT native bytecode VM pipeline: Module → embedded C data → exe via MSVC/gcc.

Design
------
Reuses `ft.compiler` bytecode (list of (op, arg) + consts + names). The
codegen flattens each proto into a C `Ins` array (op, a0, a1, a2) plus a
tagged `Const` table and interned name pointers, then links against
`ft_native/ftvm.c` — a stack interpreter matching `ft/vm.py` semantics
(floor div, Python `%` sign, type-strict `==`).

CLI:
    python -m ft buildx file.ft -o prog     # write .c and compile to prog.exe
    python -m ft nativevm file.ft           # buildx to a temp exe and run it
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import opcodes as op
from .api import compile_source
from .codegen_c import compile_c_to_exe, find_c_compiler
from .compiler import Module, Proto

NATIVE_DIR = Path(__file__).resolve().parent.parent / "ft_native"


def _native_dir() -> Path:
    """Locate ft_native/: beside the package (repo/extracted portable zip),
    then beside the entry script (zipapp: ft.pyz + ft_native/ side by side)."""
    candidates = [
        NATIVE_DIR,
        Path(sys.argv[0]).resolve().parent / "ft_native",
        Path.cwd() / "ft_native",
    ]
    for d in candidates:
        if (d / "ftvm.c").is_file():
            return d
    return NATIVE_DIR

# BINOP string → C enum (keep in sync with ftvm.h)
_BINOP_CODE = {
    "+": 0, "-": 1, "*": 2, "/": 3, "%": 4,
    "==": 5, "!=": 6, "<": 7, ">": 8, "<=": 9, ">=": 10,
    "&&": 11, "||": 12, "in": 13,
}
_UNOP_CODE = {"-": 0, "!": 1}

# Python opcode name → numeric (keep in sync with ft/opcodes.py)
_OP_NUM = {
    "LOAD_CONST": 1, "LOAD_NAME": 2, "STORE_NAME": 3, "LOAD_INDEX": 4,
    "STORE_INDEX": 5, "LOAD_FIELD": 6, "BINOP": 7, "UNOP": 8, "CALL": 9,
    "MAKE_LIST": 10, "MAKE_MAP": 11, "MAKE_REC": 12, "MAKE_LAMBDA": 13,
    "JUMP": 14, "JUMP_IF_FALSE": 15, "JUMP_IF_TRUE": 16, "RETURN": 17,
    "POP": 18, "DUP": 19, "ITER_NEW": 20, "ITER_NEXT": 21, "ITER_POP": 22,
    "BUILD_FN": 23,
}


def c_str(s: str) -> str:
    """Escape a Python str as a C string literal (UTF-8 bytes)."""
    data = s.encode("utf-8")
    out = ['"']
    for b in data:
        if b == 0x22:  # "
            out.append('\\"')
        elif b == 0x5C:  # \
            out.append("\\\\")
        elif b == 0x0A:
            out.append("\\n")
        elif b == 0x0D:
            out.append("\\r")
        elif b == 0x09:
            out.append("\\t")
        elif 0x20 <= b < 0x7F:
            out.append(chr(b))
        else:
            out.append("\\x%02x" % b)
            # prevent hex-escape swallowing the next char
            out.append('" "')
    out.append('"')
    return "".join(out)


def _const_c(c: Any) -> str:
    if c is None:
        return "{C_NUL, 0, 0, 0}"
    if isinstance(c, bool):
        return "{C_BOL, %d, 0, 0}" % (1 if c else 0)
    if isinstance(c, int):
        return "{C_INT, %d, 0, 0}" % c
    if isinstance(c, float):
        return "{C_FLT, 0, %.17g, 0}" % c
    if isinstance(c, str):
        return "{C_STR, 0, 0, %s}" % c_str(c)
    raise ValueError(f"unsupported const type: {type(c).__name__}")


def _flatten_ins(p: Proto, rec_keys: List[str]) -> List[Tuple[int, int, int, int]]:
    """Flatten (op, arg) into (opnum, a0, a1, a2) rows.

    `op` is already an int (ft/opcodes.py); accept the name form too.
    """
    rows: List[Tuple[int, int, int, int]] = []
    for o, arg in p.code:
        if isinstance(o, int):
            n = o
        else:
            n = _OP_NUM.get(o)
            if n is None:
                raise ValueError(f"unknown opcode {o!r}")
        if n in (1, 2, 3, 6):  # LOAD_CONST, LOAD_NAME, STORE_NAME, LOAD_FIELD
            rows.append((n, int(arg), 0, 0))
        elif n == 5:  # STORE_INDEX (name_idx, cnt)
            name_idx, cnt = arg
            rows.append((n, int(name_idx), int(cnt), 0))
        elif n == 7:  # BINOP
            code = _BINOP_CODE.get(arg)
            if code is None:
                raise ValueError(f"unknown binop {arg!r}")
            rows.append((n, code, 0, 0))
        elif n == 8:  # UNOP
            code = _UNOP_CODE.get(arg)
            if code is None:
                raise ValueError(f"unknown unop {arg!r}")
            rows.append((n, code, 0, 0))
        elif n == 12:  # MAKE_REC (name_idx, n, keys)
            name_idx, cnt, keys = arg
            off = len(rec_keys)
            rec_keys.extend(keys)
            rows.append((n, int(name_idx), int(cnt), off))
        elif n in (9, 10, 11, 13, 14, 15, 16, 21, 23):
            # CALL argc / MAKE_LIST / MAKE_MAP / MAKE_LAMBDA / JUMP* / ITER_NEXT / BUILD_FN
            rows.append((n, int(arg) if arg is not None else 0, 0, 0))
        else:
            # POP, DUP, RETURN, ITER_NEW, ITER_POP, LOAD_INDEX
            rows.append((n, 0, 0, 0))
    return rows


def emit_module_c(mod: Module, src_name: str = "ft") -> str:
    """Emit a C translation unit with the module bytecode + main()."""
    rec_keys: List[str] = []
    proto_parts: List[str] = []
    proto_rows: List[str] = []

    for pi, p in enumerate(mod.protos):
        rows = _flatten_ins(p, rec_keys)
        lines_name = f"P{pi}_names"
        lines_par = f"P{pi}_params"
        lines_ins = f"P{pi}_code"
        lines_cst = f"P{pi}_consts"

        # names
        name_lits = ", ".join(c_str(n) for n in p.names) or "0"
        param_lits = ", ".join(c_str(n) for n in p.params) or "0"
        proto_parts.append(
            "static const char *const %s[] = {%s};\n" % (lines_name, name_lits)
            if p.names else
            "static const char *const %s[1] = {0};\n" % lines_name
        )
        proto_parts.append(
            "static const char *const %s[] = {%s};\n" % (lines_par, param_lits)
            if p.params else
            "static const char *const %s[1] = {0};\n" % lines_par
        )
        if rows:
            ins_body = ",\n".join(
                "  {%d, 0, %d, %d, %d}" % r for r in rows
            )
            proto_parts.append("static const Ins %s[] = {\n%s\n};\n" % (lines_ins, ins_body))
        else:
            proto_parts.append("static const Ins %s[1] = {{0,0,0,0,0}};\n" % lines_ins)
        # per-instruction source positions (1-based), len == ncode
        ncode = len(rows)
        pos_lines = list(p.lines[:ncode]) + [0] * max(0, ncode - len(p.lines))
        pos_cols = list(p.cols[:ncode]) + [0] * max(0, ncode - len(p.cols))
        lines_loc = f"P{pi}_lines"
        cols_loc = f"P{pi}_cols"
        if ncode:
            proto_parts.append(
                "static const int32_t %s[] = {%s};\n"
                % (lines_loc, ", ".join(str(x) for x in pos_lines))
            )
            proto_parts.append(
                "static const int32_t %s[] = {%s};\n"
                % (cols_loc, ", ".join(str(x) for x in pos_cols))
            )
        else:
            proto_parts.append("static const int32_t %s[1] = {0};\n" % lines_loc)
            proto_parts.append("static const int32_t %s[1] = {0};\n" % cols_loc)
        if p.consts:
            cst_body = ",\n".join("  " + _const_c(c) for c in p.consts)
            proto_parts.append("static const Const %s[] = {\n%s\n};\n" % (lines_cst, cst_body))
        else:
            proto_parts.append("static const Const %s[1] = {{C_NUL,0,0,0}};\n" % lines_cst)

        proto_rows.append(
            "  {%s, %d, %s, %d, %s, %d, %s, %d, %s, %s, %s}" % (
                c_str(p.name),
                len(p.params),
                lines_par,
                len(rows),
                lines_ins,
                len(p.consts),
                lines_cst,
                len(p.names),
                lines_name,
                lines_loc,
                cols_loc,
            )
        )

    if rec_keys:
        rk = ",\n".join("  " + c_str(k) for k in rec_keys)
        rec_keys_decl = "static const char *const REC_KEYS[] = {\n%s\n};\n" % rk
    else:
        rec_keys_decl = "static const char *const REC_KEYS[1] = {0};\n"

    if mod.records:
        rec_rows = []
        for rname, fields in mod.records.items():
            fl = ",\n".join("  " + c_str(f) for f in fields) if fields else "  0"
            rec_rows.append(
                "static const char *const RF_%s[] = {\n%s\n};\n" % (
                    "".join(ch if ch.isalnum() else "_" for ch in rname), fl
                )
            )
        rec_defs = "".join(rec_rows)
        rec_table_rows = []
        for rname, fields in mod.records.items():
            ident = "".join(ch if ch.isalnum() else "_" for ch in rname)
            rec_table_rows.append(
                "  {%s, %d, RF_%s}" % (c_str(rname), len(fields), ident)
            )
        rec_table = "static const RecDef RECS[] = {\n%s\n};\n" % ",\n".join(rec_table_rows)
        nrecs = len(mod.records)
    else:
        rec_defs = ""
        rec_table = "static const RecDef RECS[1] = {{0,0,0}};\n"
        nrecs = 0

    proto_table = "static const Proto PROTOS[] = {\n%s\n};\n" % ",\n".join(proto_rows)

    header = (
        "/* Generated by ft buildx — FT native bytecode program. */\n"
        "#include \"ftvm.h\"\n"
        "#include <stdio.h>\n\n"
        "/* source: %s */\n\n" % src_name
    )

    main_fn = """
int main(int argc, char **argv) {
    ModuleDef mod;
    mod.nprotos = %d;
    mod.protos = PROTOS;
    mod.nrecs = %d;
    mod.recs = RECS;
    mod.nrec_keys = %d;
    mod.rec_keys = REC_KEYS;
    return ftvm_main(&mod, argc, argv);
}
""" % (len(mod.protos), nrecs, len(rec_keys))

    return header + "".join(proto_parts) + rec_keys_decl + rec_defs + proto_table + rec_table + main_fn


# ccall: the native ftvm has no host FFI registry. Refuse at compile time with
# a clear error instead of failing at runtime. Concurrency (Go/Wait/Sleep/
# Chan/Put/Take/Par) is implemented in ft_native/ftvm.c (Win32 / pthreads).
_NATIVE_UNSUPPORTED = (
    "ccall",
)


def _refuse_unsupported(mod: Module) -> None:
    """Raise FTError when the program references native-unsupported builtins.

    Scans proto name tables; shadowed names (params / stores / user defs) pass.
    """
    from .errors import FTError

    bound: set = set()
    for p in mod.protos:
        bound.update(p.params)
        if p.name and not p.name.startswith("<"):
            bound.add(p.name)
    for p in mod.protos:
        for o, arg in p.code:
            if o == op.STORE_NAME:
                bound.add(p.names[arg])
    bad = set()
    for p in mod.protos:
        for o, arg in p.code:
            if o == op.LOAD_NAME:
                nm = p.names[arg]
                if nm in _NATIVE_UNSUPPORTED and nm not in bound:
                    bad.add(nm)
    if bad:
        raise FTError("not supported in native ftvm: " + ", ".join(sorted(bad)))


def compile_to_c(src: str, base_dir: str = ".", root: Optional[str] = None,
                 src_name: str = "ft") -> str:
    mod = compile_source(src, base_dir, root=root)
    _refuse_unsupported(mod)
    return emit_module_c(mod, src_name=src_name)


def compile_file_to_c(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        src = f.read()
    base = os.path.dirname(os.path.abspath(path)) or "."
    return compile_to_c(src, base_dir=base, root=path, src_name=os.path.basename(path))


def _vt_path() -> Path:
    p = _native_dir() / "ftvm.c"
    if not p.is_file():
        raise FileNotFoundError(f"missing native runtime: {p}")
    return p


def compile_multi_to_exe(c_paths: List[str], exe_path: str,
                         compiler: Optional[dict] = None,
                         include_dirs: Optional[List[str]] = None
                         ) -> Tuple[bool, str, str]:
    """Compile several .c files into one executable. Returns (ok, cmd, output)."""
    compiler = compiler or find_c_compiler()
    if not compiler:
        return False, "", "no C compiler found (install gcc/clang/MSVC)"
    out_dir = os.path.dirname(os.path.abspath(exe_path)) or "."
    exe_abs = os.path.abspath(exe_path)
    abs_cs = [os.path.abspath(p) for p in c_paths]
    incs = [os.path.abspath(d) for d in (include_dirs or [])]
    if compiler["kind"] == "cl":
        vcvars = compiler.get("vcvars")
        esc = lambda p: p.replace('"', '""')
        files = " ".join('"%s"' % esc(c) for c in abs_cs)
        incflags = " ".join('/I"%s"' % esc(d) for d in incs)
        if vcvars:
            cmd = 'cmd /c ""%s" >nul 2>&1 && cl /nologo /O2 /utf-8 /std:c11 %s %s /Fe:"%s""' % (
                esc(vcvars), incflags, files, esc(exe_abs))
        else:
            cmd = 'cmd /c "cl /nologo /O2 /utf-8 /std:c11 %s %s /Fe:"%s""' % (
                incflags, files, esc(exe_abs))
    else:
        files = " ".join('"%s"' % c for c in abs_cs)
        incflags = " ".join('-I"%s"' % d for d in incs)
        # gnu99 + _GNU_SOURCE: glibc pthread/strdup are not in strict c99
        cmd = '"%s" -O2 -std=gnu99 -D_GNU_SOURCE %s -o "%s" %s -lm -lpthread' % (
            compiler["cc"], incflags, exe_abs, files)
    try:
        r = subprocess.run(cmd, shell=True, cwd=out_dir, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
    except Exception as e:
        return False, cmd, str(e)
    out = (r.stdout or "") + (r.stderr or "")
    if compiler["kind"] == "cl":
        import glob as _g
        for obj in _g.glob(os.path.join(out_dir, "*.obj")):
            try:
                os.remove(obj)
            except OSError:
                pass
        # also clean objs beside the sources
        for c_abs in abs_cs:
            for obj in _g.glob(os.path.join(os.path.dirname(c_abs), "*.obj")):
                try:
                    os.remove(obj)
                except OSError:
                    pass
    return r.returncode == 0, cmd, out


def buildx(file: str, out: Optional[str] = None,
           keep_c: bool = False) -> Tuple[int, str]:
    """Compile .ft → bytecode C + ftvm → native exe.

    Returns (exit_code, exe_path). On failure exit_code != 0 and exe_path is "".
    """
    src_path = Path(file)
    if not src_path.is_file():
        print(f"ft error: no such file: {file}", file=sys.stderr)
        return 1, ""
    if out:
        exe_path = Path(out)
    else:
        exe_path = src_path.with_suffix(".exe")
    c_path = exe_path.with_suffix(".bc.c") if out else src_path.with_suffix(".bc.c")
    if keep_c is False and out:
        # keep generated C next to the exe for debugging unless it collides
        c_path = exe_path.with_suffix(".bc.c")

    try:
        c_src = compile_file_to_c(str(src_path))
    except Exception as e:
        print(f"ft error: compile failed: {e}", file=sys.stderr)
        return 1, ""

    try:
        c_path.write_text(c_src, encoding="utf-8")
    except OSError as e:
        print(f"ft error: cannot write {c_path}: {e}", file=sys.stderr)
        return 1, ""

    compiler = find_c_compiler()
    if not compiler:
        print(f"ft error: no C compiler found; wrote {c_path} only", file=sys.stderr)
        return 1, ""

    ok, cmd, outtxt = compile_multi_to_exe(
        [str(_vt_path()), str(c_path)], str(exe_path), compiler,
        include_dirs=[str(_native_dir())],
    )
    if not ok:
        print(f"ft error: C compile failed: {cmd}\n{outtxt}", file=sys.stderr)
        return 1, ""
    return 0, str(exe_path)


def nativevm(file: str, args: Optional[List[str]] = None) -> int:
    """Build a native exe for `file` in a temp dir and run it."""
    src_path = Path(file)
    if not src_path.is_file():
        print(f"ft error: no such file: {file}", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="ft_nativevm_") as td:
        exe = Path(td) / (src_path.stem + ".exe")
        code, exe_s = buildx(str(src_path), str(exe))
        if code != 0:
            return code
        r = subprocess.run([exe_s, *(args or [])], check=False)
        return r.returncode
