"""FT command-line interface: run / build / check / disasm / parse / fmt / new / pack."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .errors import FTError


def cmd_run(args: argparse.Namespace) -> int:
    from .api import run_file
    from . import builtins as B
    from . import cache
    if getattr(args, "no_cache", False):
        cache.set_disabled()
    B.ARGS = list(getattr(args, "args", []) or [])
    if args.file == "-":
        src = _read_stdin_text()
        if src is None:
            return 1
        from .api import run
        from .errors import FTError
        try:
            run(src)  # no path → no .ftc cache; imports resolve against cwd
        except FTError as e:
            print("ft error: " + e.format("<stdin>"), file=sys.stderr)
            return 1
        return 0
    path = Path(args.file)
    if _is_pack(path):
        with _open_pack(path) as (tmp, entry):
            run_file(str(entry))
        return 0
    run_file(args.file)
    return 0


def _is_pack(path: Path) -> bool:
    """True for .ftpack / .zip bundles (or any zip with a .ft member)."""
    if path.suffix.lower() in (".ftpack", ".zip"):
        return True
    if not path.is_file():
        return False
    try:
        import zipfile
        return zipfile.is_zipfile(path)
    except Exception:
        return False


class _open_pack:
    """Context manager: extract a .ftpack zip to a temp dir and resolve the entry.

    Entry order: ft.json "entry" → main.ft → the single .ft file → error.
    """

    def __init__(self, pack_path: Path):
        self.pack_path = Path(pack_path)
        self._tmp = None

    def __enter__(self):
        import json
        import tempfile
        import zipfile
        if not zipfile.is_zipfile(self.pack_path):
            raise FTError(f"not a pack: {self.pack_path}")
        self._tmp = Path(tempfile.mkdtemp(prefix="ftpack_"))
        with zipfile.ZipFile(self.pack_path) as z:
            z.extractall(self._tmp)
        entry_name = None
        meta = self._tmp / "ft.json"
        if meta.is_file():
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
                entry_name = data.get("entry") or None
            except Exception:
                entry_name = None
        candidates = []
        if entry_name:
            candidates.append(self._tmp / entry_name)
        candidates.append(self._tmp / "main.ft")
        entry = None
        for c in candidates:
            if c.is_file():
                entry = c
                break
        if entry is None:
            fts = sorted(self._tmp.rglob("*.ft"))
            if len(fts) == 1:
                entry = fts[0]
            elif not fts:
                raise FTError(f"pack has no .ft files: {self.pack_path}")
            else:
                raise FTError(
                    f"pack has no ft.json entry and no main.ft ({len(fts)} .ft files): "
                    f"{self.pack_path}")
        return self._tmp, entry

    def __exit__(self, *exc):
        import shutil
        if self._tmp is not None:
            shutil.rmtree(self._tmp, ignore_errors=True)
        return False


def cmd_new(args: argparse.Namespace) -> int:
    """Scaffold a project: main.ft, ft.json, README snippet, main_test.ft."""
    import json
    name = Path(args.name).name
    root = Path(args.name)
    if root.exists():
        print(f"ft error: {root} already exists", file=sys.stderr)
        return 1
    root.mkdir(parents=True)
    (root / "main.ft").write_text(
        'F greet(name)="Hello, "+name+"!"\n'
        'F main(){\n'
        '  O(greet("FT"))\n'
        '  O(Fmt("sum={}", 1+2))\n'
        '}\n',
        encoding="utf-8",
    )
    (root / "ft.json").write_text(
        json.dumps({"name": name, "entry": "main.ft", "version": "0.1.0"},
                   indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    (root / "README.md").write_text(
        f"# {name}\n\n"
        f"FT project scaffolded by `ft new {args.name}`.\n\n"
        f"```bash\n"
        f"python -m ft run main.ft       # run\n"
        f"python -m ft test .            # run main_test.ft\n"
        f"python -m ft pack . -o {name}.ftpack   # bundle\n"
        f"python -m ft run {name}.ftpack\n"
        f"```\n\n"
        f"Fields in `ft.json`: `name`, `entry`, `version`.\n",
        encoding="utf-8",
    )
    (root / "main_test.ft").write_text(
        'F main(){\n'
        '  Assert(1+2==3, "arith")\n'
        '  O("ok")\n'
        '}\n',
        encoding="utf-8",
    )
    print(f"created {root}/")
    for n in ("main.ft", "ft.json", "README.md", "main_test.ft"):
        print(f"  {n}")
    return 0


def cmd_pack(args: argparse.Namespace) -> int:
    """Bundle a directory of .ft files into a .ftpack (zip).

    Layout inside the archive:
      ft.json   (if present) — name / entry / version
      *.ft      every .ft source file (relative paths preserved)
    `ft run app.ftpack` extracts to a temp dir and runs the entry
    (ft.json entry → main.ft → the sole .ft file).
    """
    import json
    import zipfile
    src = Path(args.path)
    if not src.is_dir():
        print(f"ft error: not a directory: {src}", file=sys.stderr)
        return 1
    fts = sorted(p for p in src.rglob("*.ft") if p.is_file())
    if not fts:
        print(f"ft error: no .ft files under {src}", file=sys.stderr)
        return 1
    out = Path(args.out) if args.out else src.with_suffix(".ftpack")
    # validate entry
    meta_path = src / "ft.json"
    entry = None
    if meta_path.is_file():
        try:
            entry = (json.loads(meta_path.read_text(encoding="utf-8")) or {}).get("entry")
        except Exception:
            entry = None
    if not entry:
        if (src / "main.ft").is_file():
            entry = "main.ft"
        elif len(fts) == 1:
            entry = fts[0].name
        else:
            print("ft error: no ft.json entry and no main.ft; add \"entry\" to ft.json",
                  file=sys.stderr)
            return 1
    if not (src / entry).is_file() and not any(
            p.name == Path(entry).name and p.parent == src for p in fts):
        # allow nested entry like lib/app.ft
        if not (src / entry).is_file():
            print(f"ft error: entry {entry!r} not found under {src}", file=sys.stderr)
            return 1
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if meta_path.is_file():
            z.write(meta_path, "ft.json")
        for p in fts:
            z.write(p, p.relative_to(src).as_posix())
    n = len(zipfile.ZipFile(out).namelist())
    print(f"wrote {out} ({out.stat().st_size} bytes, {n} files, entry={entry})")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    from .codegen_js import emit_js
    if getattr(args, "release", False):
        return _build_release(args)
    if getattr(args, "pkg", None) is not None:
        return _build_pkg(args)
    if not args.file:
        print("ft error: build needs a .ft file (or --pkg [dir])", file=sys.stderr)
        return 1
    src = Path(args.file).read_text(encoding="utf-8")
    js = emit_js(src)
    out = Path(args.out) if args.out else Path(args.file).with_suffix(".js")
    out.write_text(js, encoding="utf-8")
    print(f"wrote {out}")
    return 0


def _build_release(args: argparse.Namespace) -> int:
    """`ft build --release`: one-shot three-backend release build.

    Writes sibling `.js` (JS backend), `.c` (C99 backend), and `.exe`
    (that same C compiled at fixed O2). `-o` is a stem path (extensions
    `.js`/`.c`/`.exe` are applied); default stem is the input without `.ft`.
    """
    from .codegen_c import compile_c_to_exe, emit_c, find_c_compiler
    from .codegen_js import emit_js
    import os

    if not args.file:
        print("ft error: build --release needs a .ft file", file=sys.stderr)
        return 1
    src_path = Path(args.file)
    if not src_path.is_file():
        print(f"ft error: no such file: {args.file}", file=sys.stderr)
        return 1

    if args.out:
        stem = Path(args.out)
        for suf in (".js", ".c", ".exe", ".ft"):
            if stem.suffix.lower() == suf:
                stem = stem.with_suffix("")
                break
    else:
        stem = src_path.with_suffix("")
    js_out = stem.with_suffix(".js")
    c_out = stem.with_suffix(".c")
    exe_out = stem.with_suffix(".exe")

    text = src_path.read_text(encoding="utf-8")
    base = os.path.dirname(os.path.abspath(args.file)) or "."

    try:
        js_out.write_text(emit_js(text), encoding="utf-8")
    except Exception as e:
        print(f"ft error: JS backend failed: {e}", file=sys.stderr)
        return 1
    print(f"wrote {js_out}")

    try:
        c_out.write_text(emit_c(text, base), encoding="utf-8")
    except Exception as e:
        print(f"ft error: C backend failed: {e}", file=sys.stderr)
        return 1
    print(f"wrote {c_out}")

    compiler = find_c_compiler()
    if not compiler:
        print("ft error: no C compiler found; wrote .js and .c only "
              "(install gcc/clang/MSVC for .exe)", file=sys.stderr)
        return 1
    ok, cmd, out = compile_c_to_exe(str(c_out), str(exe_out), compiler)
    if not ok:
        print(f"ft error: C compile failed: {cmd}\n{out}", file=sys.stderr)
        return 1
    print(f"wrote {exe_out}")
    print(f"[release] js={js_out} c={c_out} exe={exe_out}")
    return 0


def _build_pkg(args: argparse.Namespace) -> int:
    """`ft build --pkg [dir]`: check + build the ft.pkg entry."""
    from .api import _expand_text
    from .checker import check_source
    from .codegen_js import emit_js
    from .pkg import load_manifest

    pkg_dir = Path(args.pkg or ".")
    try:
        m = load_manifest(pkg_dir)
    except FTError as e:
        print("ft error: " + str(e), file=sys.stderr)
        return 1
    entry = pkg_dir / m["entry"]
    src = entry.read_text(encoding="utf-8")
    base = str(entry.parent.resolve())
    try:
        expanded = _expand_text(src, base, set(), root=str(entry))
    except FTError as e:
        print("ft error: " + e.format(str(entry)), file=sys.stderr)
        return 1
    diags = check_source(expanded)
    errs = [d for d in diags if d.severity == "error"]
    for d in diags:
        print(f"{d.severity}:{d.line}:{d.col}: {d.message}")
    if errs:
        return 1
    js = emit_js(expanded)
    out = Path(args.out) if args.out else entry.with_suffix(".js")
    out.write_text(js, encoding="utf-8")
    print(f"[pkg] {m['name']} {m['version']} entry={m['entry']}")
    print(f"wrote {out}")
    return 0


# ---- ft pkg ----------------------------------------------------------------

def cmd_pkg(args: argparse.Namespace) -> int:
    return args.pkg_func(args)


def cmd_pkg_init(args: argparse.Namespace) -> int:
    """Scaffold a package: ft.pkg + entry .ft + *_test.ft."""
    import json
    from .pkg import MANIFEST_NAME, make_manifest

    root = Path(args.dir or ".")
    root.mkdir(parents=True, exist_ok=True)
    if (root / MANIFEST_NAME).is_file():
        print(f"ft error: {root / MANIFEST_NAME} already exists", file=sys.stderr)
        return 1
    name = args.name or root.resolve().name
    entry = args.entry or "main.ft"
    manifest = make_manifest(name, entry=entry, description=args.description or "")
    (root / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    stem = Path(entry).stem
    (root / entry).write_text(
        f"F add(a,b)=a+b\n",
        encoding="utf-8")
    (root / f"{stem}_test.ft").write_text(
        f'I "{entry}"\n'
        f'Assert(add(2,3)==5,"add")\n',
        encoding="utf-8")
    print(f"initialized package {name} in {root} ({MANIFEST_NAME}, {entry}, {stem}_test.ft)")
    return 0


def cmd_pkg_publish(args: argparse.Namespace) -> int:
    from .pkg import publish

    registry = args.registry
    if not registry:
        print("ft error: publish needs --registry <dir>", file=sys.stderr)
        return 1
    try:
        name, version = publish(args.dir or ".", registry)
    except FTError as e:
        print("ft error: " + str(e), file=sys.stderr)
        return 1
    print(f"published {name} {version} -> {Path(registry) / name / version}")
    return 0


def cmd_pkg_install(args: argparse.Namespace) -> int:
    from .pkg import DEFAULT_REGISTRY, install

    registry = args.registry or DEFAULT_REGISTRY
    try:
        if args.path:
            installed = install(args.name or Path(args.path).resolve().name,
                                registry, ".", path=args.path)
        else:
            if not args.name:
                print("ft error: install needs a package name (or --path <dir>)",
                      file=sys.stderr)
                return 1
            installed = install(args.name, registry, ".",
                                spec=getattr(args, "version", None) or "*")
    except FTError as e:
        print("ft error: " + str(e), file=sys.stderr)
        return 1
    for n in installed:
        print(f"installed {n}")
    print(f"recorded ft.lock ({len(installed)} package(s))")
    return 0


def cmd_pkg_list(args: argparse.Namespace) -> int:
    from .pkg import installed_packages

    pkgs = installed_packages(args.dir or ".")
    if not pkgs:
        print("no packages installed")
        return 0
    for p in pkgs:
        lock = f"locked:{p['lock_version']}" if p["locked"] else "unlocked"
        print(f"{p['name']:<16} {p['version']:<10} {lock} hash={p['hash'][:12]}")
    return 0


def cmd_buildx(args: argparse.Namespace) -> int:
    """Compile .ft to bytecode-embedded C and link a native exe via ftvm."""
    from .codegen_native import buildx
    code, exe = buildx(args.file, args.out, keep_c=bool(getattr(args, "keep_c", False)))
    if code == 0 and exe:
        print(f"wrote {exe}")
    return code


def cmd_nativevm(args: argparse.Namespace) -> int:
    """Build the native bytecode VM exe in a temp dir and run it."""
    from .codegen_native import nativevm
    return nativevm(args.file, list(getattr(args, "args", []) or []))


def cmd_buildc(args: argparse.Namespace) -> int:
    from .codegen_c import emit_c
    import os
    src = Path(args.file).read_text(encoding="utf-8")
    base = os.path.dirname(os.path.abspath(args.file)) or "."
    c = emit_c(src, base)
    out = Path(args.out) if args.out else Path(args.file).with_suffix(".c")
    out.write_text(c, encoding="utf-8")
    print(f"wrote {out}")
    return 0


def cmd_native(args: argparse.Namespace) -> int:
    from .codegen_c import emit_c, find_c_compiler, compile_c_to_exe
    import os
    import subprocess
    src = Path(args.file).read_text(encoding="utf-8")
    base = os.path.dirname(os.path.abspath(args.file)) or "."
    c = emit_c(src, base)
    stem = Path(args.file).with_suffix("")
    c_path = Path(args.out + ".c") if args.out else stem.with_suffix(".c")
    exe_path = Path(args.out) if args.out else stem.with_suffix(".exe")
    c_path.write_text(c, encoding="utf-8")
    compiler = find_c_compiler()
    if not compiler:
        print("ft error: no C compiler found (gcc/clang/MSVC); wrote %s only" % c_path,
              file=sys.stderr)
        return 1
    ok, cmd, out = compile_c_to_exe(str(c_path), str(exe_path), compiler)
    if not ok:
        print(f"ft error: C compile failed: {cmd}\n{out}", file=sys.stderr)
        return 1
    r = subprocess.run([str(exe_path), *(getattr(args, "args", []) or [])], check=False)
    return r.returncode


def cmd_buildw(args: argparse.Namespace) -> int:
    """WASM path: FT → C → .wasm (if toolchain) else JS-as-portable + runner HTML."""
    from .wasm import buildw, find_wasm_compiler
    import os
    if not args.file:
        print("ft error: buildw needs a .ft file", file=sys.stderr)
        return 1
    src = Path(args.file).read_text(encoding="utf-8")
    base = os.path.dirname(os.path.abspath(args.file)) or "."
    out = Path(args.out) if args.out else Path(args.file).with_suffix(".wasm")
    res = buildw(src, base, out, emit_js_fallback=True)
    if res.get("c"):
        print(f"wrote {res['c']}  (C99 WASM source)")
    if not res.get("wasm"):
        # Freestanding subset via VS LLVM clang / clang (no emcc required)
        try:
            from .wasm_min import emit_freestanding_c, find_clang, compile_wasm
            clang = find_clang()
            if clang:
                c_path = str(out.with_suffix(".freestanding.c"))
                w_path = str(out) if str(out).endswith(".wasm") else str(out) + ".wasm"
                Path(c_path).write_text(emit_freestanding_c(src), encoding="utf-8")
                ok, msg = compile_wasm(c_path, w_path, clang)
                if ok:
                    res["wasm"] = w_path
                    res["compiler"] = f"freestanding:{clang}"
                    res["ok"] = True
                    print(f"wrote {c_path}  (freestanding wasm32 C)")
                else:
                    res["message"] = (res.get("message") or "") + f" | freestanding: {msg[:200]}"
        except Exception as e:
            res["message"] = (res.get("message") or "") + f" | freestanding: {e}"
    if res.get("wasm"):
        print(f"wrote {res['wasm']}  (toolchain: {res.get('compiler')})")
    if res.get("js"):
        print(f"wrote {res['js']}  (JS-as-portable fallback)")
    if res.get("html"):
        print(f"wrote {res['html']}  (runner HTML)")
    if not res.get("ok"):
        print(f"ft error: buildw failed: {res.get('message', '')}", file=sys.stderr)
        return 1
    if not res.get("wasm"):
        # Fall back is a documented, supported mode — not a hard error.
        print(f"note: {res.get('message', '')}")
        if not find_wasm_compiler():
            print("note: JS-as-portable is the supported runtime (node file.js / browser runner).")
        return 0
    return 0


def cmd_gen(args: argparse.Namespace) -> int:
    """Generation pipeline: check → fmt --check → run. Non-zero on first failure.

    With --fix, run `fmt -w` first so the fmt --check step passes.
    With --stats, print per-step timings and the total after the pipeline.
    """
    stats_on = getattr(args, "stats", False)
    t0 = time.perf_counter()
    durations: dict = {}
    code = _gen_pipeline(args, durations)
    if stats_on:
        total = (time.perf_counter() - t0) * 1000.0
        parts = " ".join(f"{k}={v:.1f}ms" for k, v in durations.items())
        print(f"[gen] stats {parts} total={total:.1f}ms rc={code}")
    return code


def _gen_pipeline(args: argparse.Namespace, durations: dict) -> int:
    p = Path(args.file)
    if not p.is_file():
        print(f"ft error: no such file: {p}", file=sys.stderr)
        return 1

    # 0) optional auto-format
    if getattr(args, "fix", False):
        print(f"[gen] fmt -w {p}")
        ns = argparse.Namespace(file=str(p), check=False, write=True)
        t = time.perf_counter()
        code = cmd_fmt(ns)
        durations["fmt -w"] = (time.perf_counter() - t) * 1000.0
        if code != 0:
            print("[gen] FAIL fmt -w", file=sys.stderr)
            return code

    # 1) static check
    print(f"[gen] check {p}")
    ns = argparse.Namespace(file=str(p), json=False)
    t = time.perf_counter()
    code = cmd_check(ns)
    durations["check"] = (time.perf_counter() - t) * 1000.0
    if code != 0:
        print("[gen] FAIL check", file=sys.stderr)
        return code

    # 2) fmt --check (canonical source only)
    print(f"[gen] fmt --check {p}")
    ns = argparse.Namespace(file=str(p), check=True, write=False)
    t = time.perf_counter()
    code = cmd_fmt(ns)
    durations["fmt"] = (time.perf_counter() - t) * 1000.0
    if code != 0:
        print("[gen] FAIL fmt --check", file=sys.stderr)
        return code

    # 3) run
    print(f"[gen] run {p}")
    t = time.perf_counter()
    try:
        from .api import run_file
        from . import builtins as B
        B.ARGS = list(getattr(args, "args", []) or [])
        if _is_pack(p):
            with _open_pack(p) as (tmp, entry):
                run_file(str(entry))
        else:
            run_file(str(p))
    except FTError as e:
        durations["run"] = (time.perf_counter() - t) * 1000.0
        print("ft error: " + e.format(str(p)), file=sys.stderr)
        print("[gen] FAIL run", file=sys.stderr)
        return 1
    except Exception as e:
        durations["run"] = (time.perf_counter() - t) * 1000.0
        print(f"ft error: {e}", file=sys.stderr)
        print("[gen] FAIL run", file=sys.stderr)
        return 1
    durations["run"] = (time.perf_counter() - t) * 1000.0
    print("[gen] ok")
    return 0


def _read_stdin_text() -> Optional[str]:
    """Read all of stdin as UTF-8 text (`-` path marker for run/fmt/check/lint).

    Uses the binary buffer so Windows console codepages never reinterpret the
    bytes; non-UTF-8 input prints `ft error:` and returns None.
    """
    try:
        buf = getattr(sys.stdin, "buffer", None)
        data = buf.read() if buf is not None else sys.stdin.read()
    except OSError as e:
        print(f"ft error: cannot read stdin: {e}", file=sys.stderr)
        return None
    if isinstance(data, str):
        return data
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        print(f"ft error: stdin is not valid UTF-8 (byte {e.start}: {e.reason})",
              file=sys.stderr)
        return None


def _multi_targets(args) -> Optional[list]:
    """Resolve fmt/lint/check positionals to a concrete file list.

    Accepts several files and/or directories (directories expand to their
    ``*.ft`` files, hidden/junk dirs skipped). Falls back to ``args.file``
    for internal Namespace callers (``ft gen``). Returns None after printing
    a usage error to stderr.
    """
    raw = getattr(args, "paths", None)
    if not raw:
        raw = [args.file]  # internal/legacy: Namespace(file=...)
    from .rename import RenameError, expand_paths
    out: list = []
    seen = set()
    for r in raw:
        p = Path(r)
        if p.is_dir():
            try:
                found = expand_paths([r])
            except RenameError as e:
                print(f"ft error: {e}", file=sys.stderr)
                return None
        elif p.is_file():
            found = [r]
        else:
            print(f"ft error: no such file or directory: {r}", file=sys.stderr)
            return None
        for f in found:
            key = str(Path(f))
            if key not in seen:
                seen.add(key)
                out.append(key)
    if not out:
        print("ft error: no .ft files found", file=sys.stderr)
        return None
    return out


def _check_one(entry: str) -> list:
    """Static-check one entry file; diags carry absolute ``file`` + source line."""
    import os
    raw = Path(entry).read_text(encoding="utf-8")
    return _check_text(raw, os.path.abspath(entry),
                       os.path.dirname(os.path.abspath(entry)) or ".")


def _check_text(raw: str, entry: str, base: str) -> list:
    """Check raw source; ``entry`` labels diagnostics, ``base`` resolves imports."""
    from .checker import check_source, Diag
    from .api import _expand_text, LineMap
    from .errors import FTParseError
    lmap = LineMap()
    try:
        src = _expand_text(raw, base, set(), root=entry, line_map=lmap,
                           src_path=entry)
    except OSError as e:
        return [Diag("error", 0, 0, "E004", f"import failed: {e}", file=entry)]
    except FTParseError as e:
        # import cycle / bad import path — line is in the *importing* file
        return [Diag("error", e.line or 0, e.col or 0, "E004", e.message,
                     file=entry)]
    diags = check_source(src)
    # Map expanded coordinates back to (file, original line).
    for d in diags:
        if d.line:
            origin = lmap.origin(d.line)
            if origin:
                d.file, d.line = origin[0], origin[1]
        if d.file is None:
            d.file = entry
    # E202 module visibility: needs raw per-file sources (flattening loses them)
    from .visibility import check_visibility, collect_modules
    diags += check_visibility(collect_modules(raw, base, root=entry))
    return diags


def cmd_check(args: argparse.Namespace) -> int:
    import os
    paths = list(getattr(args, "paths", None) or [])
    if "-" in paths:
        if paths != ["-"]:
            print("ft error: '-' (stdin) cannot be combined with other paths",
                  file=sys.stderr)
            return 2
        raw = _read_stdin_text()
        if raw is None:
            return 1
        diags = _check_text(raw, "<stdin>", os.getcwd())
        return _emit_diags(diags, args, entry="<stdin>")
    files = _multi_targets(args)
    if files is None:
        return 2
    diags = []
    seen = set()
    for f in files:
        for d in _check_one(f):
            key = (d.file, d.line, d.col, d.code, d.message)
            if key in seen:
                continue  # shared import lib checked via several entries
            seen.add(key)
            diags.append(d)
    if len(files) == 1:
        entry_out = files[0]
    else:
        # Directory entry → every diag shows a path relative to it.
        try:
            common = os.path.commonpath([os.path.abspath(f) for f in files])
        except ValueError:
            common = os.path.dirname(os.path.abspath(files[0]))
        entry_out = common if os.path.isdir(common) else os.path.dirname(common)
    return _emit_diags(diags, args, entry=entry_out)


def _rel_diag_file(path: Optional[str], entry: Optional[str]) -> Optional[str]:
    """Path for JSON `file`: relative to entry (dir entries keep their subtree)."""
    import os
    if not path:
        return None
    if not entry:
        return os.path.basename(path)
    eabs = os.path.abspath(entry)
    try:
        if os.path.isdir(eabs):
            rel = os.path.relpath(path, eabs)
        else:
            rel = os.path.relpath(path, os.path.dirname(eabs) or ".")
    except ValueError:
        return os.path.basename(path)
    return rel


def _emit_diags(diags, args: argparse.Namespace,
                entry: Optional[str] = None) -> int:
    import json
    import os
    err = 0
    for d in diags:
        if d.severity == "error":
            err = 1
    if getattr(args, "json", False):
        payload = []
        for d in diags:
            item = {"severity": d.severity, "line": d.line, "col": d.col,
                    "code": d.code, "message": d.message}
            rel = _rel_diag_file(getattr(d, "file", None), entry)
            if rel is not None:
                item["file"] = rel
            payload.append(item)
        print(json.dumps(payload, ensure_ascii=False))
        return err
    entry_abs = os.path.abspath(entry) if entry else None
    entry_is_dir = bool(entry_abs and os.path.isdir(entry_abs))
    for d in diags:
        loc = f"{d.line}:{d.col}"
        f = getattr(d, "file", None)
        if f and entry_is_dir:
            try:
                disp = os.path.relpath(f, entry_abs)
            except ValueError:
                disp = os.path.basename(f)
            loc = f"{disp}:{d.line}:{d.col}"
        elif f and entry_abs and os.path.normpath(f) != entry_abs:
            loc = f"{os.path.basename(f)}:{d.line}:{d.col}"
        print(f"{d.severity}:{loc}: {d.message}")
    if not diags:
        print("ok")
    return err


def cmd_disasm(args: argparse.Namespace) -> int:
    from .api import compile_source, disasm
    src = Path(args.file).read_text(encoding="utf-8")
    print(disasm(compile_source(src)))
    return 0


def cmd_parse(args: argparse.Namespace) -> int:
    from .parser import parse
    src = Path(args.file).read_text(encoding="utf-8")
    parse(src)
    print("ok")
    return 0


def cmd_fmt(args: argparse.Namespace) -> int:
    from .fmt import fmt_source
    paths = list(getattr(args, "paths", None) or [])
    if "-" in paths:
        if paths != ["-"]:
            print("ft error: '-' (stdin) cannot be combined with other paths",
                  file=sys.stderr)
            return 2
        if getattr(args, "write", False):
            print("ft error: -w cannot be used with stdin ('-')",
                  file=sys.stderr)
            return 2
        files = ["-"]
    else:
        files = _multi_targets(args)
        if files is None:
            return 2
    check = getattr(args, "check", False)
    diff = getattr(args, "diff", False)
    write = getattr(args, "write", False)
    if len(files) > 1 and not (check or diff or write):
        print("ft error: pass -w/--check/--diff when formatting multiple files",
              file=sys.stderr)
        return 2
    dirty = 0
    for fp in files:
        if fp == "-":
            src = _read_stdin_text()
            if src is None:
                return 1
            label = "<stdin>"
        else:
            p = Path(fp)
            src = p.read_text(encoding="utf-8")
            label = fp
        out = fmt_source(src)
        if diff:
            if out == src:
                continue
            dirty += 1
            import difflib
            dlines = difflib.unified_diff(
                src.splitlines(keepends=True), out.splitlines(keepends=True),
                fromfile=label, tofile=f"{label} (formatted)",
            )
            sys.stdout.writelines(dlines)
        elif check:
            if out == src:
                continue
            dirty += 1
            print(f"would reformat {label}", file=sys.stderr)
            a = src.splitlines()
            b = out.splitlines()
            shown = 0
            for i in range(max(len(a), len(b))):
                la = a[i] if i < len(a) else ""
                lb = b[i] if i < len(b) else ""
                if la != lb:
                    print(f"  line {i + 1}:", file=sys.stderr)
                    print(f"    - {la}", file=sys.stderr)
                    print(f"    + {lb}", file=sys.stderr)
                    shown += 1
                    if shown >= 5:
                        print("  ...", file=sys.stderr)
                        break
        elif write:
            if out != src:
                p.write_text(out, encoding="utf-8")
                print(f"formatted {p}")
        else:
            # single file, no mode → formatted source on stdout
            sys.stdout.write(out)
            return 0
    if check or diff:
        return 1 if dirty else 0
    return 0


def cmd_rename(args: argparse.Namespace) -> int:
    """Scope-aware rename; `--anchor ID` locates `name#ID` first (ROADMAP30 #25)."""
    from .rename import (
        RenameError, expand_paths, find_by_anchor, read_ft, rename_symbol,
        write_ft,
    )
    names = list(args.names or [])
    if args.anchor:
        if not names:
            print("ft error: rename: --anchor needs NEW [paths...]",
                  file=sys.stderr)
            return 1
        new, paths = names[0], names[1:]
        old = None
    else:
        if len(names) < 2:
            print("ft error: rename: need OLD NEW [paths...] "
                  "(or --anchor ID NEW [paths...])", file=sys.stderr)
            return 1
        old, new, paths = names[0], names[1], names[2:]
    try:
        files = expand_paths(paths or ["."])
        if not files:
            raise RenameError("no .ft files found")
        docs = {p: read_ft(p) for p in files}
        if args.anchor:
            _path, name = find_by_anchor(docs, args.anchor)
        else:
            name = old
        changed = rename_symbol(docs, name, new)
    except RenameError as e:
        print(f"ft error: rename: {e}", file=sys.stderr)
        return 1
    verb = "would rename" if args.dry else "renamed"
    for p in sorted(changed):
        print(f"{verb} {name} → {new} in {p}")
    if not args.dry:
        for p, text in changed.items():
            write_ft(p, text)
    print(f"{len(changed)} file(s) {'checked' if args.dry else 'updated'}")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    """Run FT assertion tests: *_test.ft, files with Assert, or // test: markers."""
    from .api import run_file
    from .errors import FTError
    root = Path(args.path) if args.path else Path(".")
    files = _collect_test_files(root)
    if not files:
        print("no test files")
        return 0
    passed = failed = 0
    for f in files:
        try:
            run_file(str(f))
            print(f"ok   {f}")
            passed += 1
        except FTError as e:
            print(f"fail {f}: {e.format(str(f))}")
            failed += 1
        except Exception as e:
            print(f"fail {f}: {e}")
            failed += 1
    print(f"{passed} passed, {failed} failed")
    return 1 if failed else 0


def _collect_test_files(root: Path):
    """Test files: *_test.ft, *.ft with Assert(, or a // test: marker line."""
    if root.is_file():
        return [root]
    out = []
    for pth in sorted(root.rglob("*.ft")):
        if pth.name.endswith("_test.ft"):
            out.append(pth)
            continue
        try:
            text = pth.read_text(encoding="utf-8")
        except OSError:
            continue
        if "Assert(" in text or "assert(" in text:
            out.append(pth)
            continue
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("// test:") or s.startswith("//test:"):
                out.append(pth)
                break
    return out


def cmd_lint(args: argparse.Namespace) -> int:
    from .lint import lint_source
    paths = list(getattr(args, "paths", None) or [])
    if "-" in paths:
        if paths != ["-"]:
            print("ft error: '-' (stdin) cannot be combined with other paths",
                  file=sys.stderr)
            return 2
        if getattr(args, "write", False):
            print("ft error: -w cannot be used with stdin ('-')",
                  file=sys.stderr)
            return 2
        files = ["-"]
    else:
        files = _multi_targets(args)
        if files is None:
            return 2
    fix = getattr(args, "fix", False)
    write = getattr(args, "write", False)
    if fix and not write and len(files) > 1:
        print("ft error: --fix without --write supports a single file only",
              file=sys.stderr)
        return 2
    if not fix:
        total = 0
        for fp in files:
            if fp == "-":
                src = _read_stdin_text()
                if src is None:
                    return 1
                label = "<stdin>"
            else:
                p = Path(fp)
                src = p.read_text(encoding="utf-8")
                label = fp
            _out, fixes = lint_source(src)
            for f in fixes:
                print(f"{label}:{f.line}:{f.col}: {f.rule}: {f.message}")
            total += len(fixes)
        if total == 0:
            print("ok")
        return 0
    for fp in files:
        if fp == "-":
            src = _read_stdin_text()
            if src is None:
                return 1
            p = None
        else:
            p = Path(fp)
            src = p.read_text(encoding="utf-8")
        out, fixes = lint_source(src)
        if write:
            if out != src:
                p.write_text(out, encoding="utf-8")
                print(f"fixed {p} ({len(fixes)} fix(es))")
            else:
                print(f"ok {p}")
        else:
            sys.stdout.write(out)  # single file (guarded above)
    return 0


def _o200k_count(text: str):
    """o200k token count via tiktoken or node gpt-tokenizer; None if unavailable."""
    try:
        import tiktoken  # type: ignore
        return len(tiktoken.get_encoding("o200k_base").encode(text))
    except Exception:
        pass
    try:
        import json
        import subprocess
        import tempfile
        import os
        js = (
            "const t=require('gpt-tokenizer');"
            "const fs=require('fs');"
            "const s=fs.readFileSync(process.argv[1],'utf8');"
            "process.stdout.write(String(t.encode(s).length));"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False,
                                         encoding="utf-8") as f:
            f.write(js)
            js_path = f.name
        try:
            r = subprocess.run(["node", js_path], capture_output=True, text=True,
                               timeout=30)
            if r.returncode == 0 and r.stdout.strip().isdigit():
                return int(r.stdout.strip())
        finally:
            os.unlink(js_path)
    except Exception:
        pass
    return None


def cmd_tok(args: argparse.Namespace) -> int:
    from .lexer import lex
    for path in args.files:
        src = Path(path).read_text(encoding="utf-8")
        n_chars = len(src)
        toks = lex(src)
        n_toks = len([t for t in toks if t.kind != "eof"])
        n_o200k = _o200k_count(src)
        o200k = str(n_o200k) if n_o200k is not None else "skipped (no gpt-tokenizer)"
        print(f"{path}: chars={n_chars} lexer_tokens={n_toks} o200k={o200k}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    """Environment self-check: ft version, Python, node, C compiler, test count."""
    import platform
    import re
    import shutil
    from .version import __version__
    print("ft doctor")
    print(f"  ft version:  {__version__}")
    print(f"  python:      {platform.python_version()} ({sys.executable})")
    node = shutil.which("node")
    if node:
        import subprocess
        try:
            v = subprocess.run([node, "--version"], capture_output=True, text=True,
                               timeout=10).stdout.strip()
        except Exception:
            v = "?"
        print(f"  node:        {v} ({node})")
    else:
        print("  node:        not found (JS backend unavailable)")
    try:
        from .codegen_c import find_c_compiler
        cc = find_c_compiler()
    except Exception:
        cc = None
    if cc:
        print(f"  C compiler:  {cc['kind']} ({cc['cc']})")
    else:
        print("  C compiler:  not found (native backend unavailable)")
    try:
        from .wasm import wasm_toolchain_report
        wt = wasm_toolchain_report()
    except Exception:
        wt = {}
    if wt.get("compiler"):
        print(f"  WASM:        {wt['compiler']} ({wt.get('cc')})")
    else:
        print("  WASM:        no C→wasm toolchain (buildw falls back to JS-as-portable)")
    root = Path(__file__).resolve().parent.parent
    tdir = root / "ft_tests"
    n_files = n_tests = 0
    if tdir.is_dir():
        for p in sorted(tdir.glob("test_*.py")):
            n_files += 1
            try:
                n_tests += len(re.findall(r"^def test_", p.read_text(encoding="utf-8"),
                                          flags=re.M))
            except OSError:
                pass
    print(f"  tests:       {n_tests} in {n_files} files (ft_tests/)")
    # Gate summary: counts only (no heavy suites). Commands are the release gates.
    bench = root / "ft_bench"
    n_diff = 0
    diff_src = tdir / "test_diff_backend.py"
    if diff_src.is_file():
        try:
            n_diff = len(re.findall(r'^\s+\("', diff_src.read_text(encoding="utf-8"), flags=re.M))
        except OSError:
            pass
    n_inv = 0
    inv = root / "ft_docs" / "INVARIANTS.md"
    if inv.is_file():
        try:
            n_inv = len(re.findall(r"^\|\s*\d+\s*\|", inv.read_text(encoding="utf-8"), flags=re.M))
        except OSError:
            pass
    print("  gates:")
    print(f"    run_diff.py         {n_diff} programs")
    print(f"    run_invariants.py   {n_inv} invariants")
    print(f"    fuzz_small.py       --seed 50 --n 200")
    print(f"    acceptance2.py      full suite")
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    """Summarize ft_bench/*results_firstpass.json first-pass rates + token sums.

    For each bench suite (gen/med/med2/...), print FT-vs-Python first-pass rates
    and o200k token sums when the matching *_tokens.json exists.
    """
    import json
    from pathlib import Path

    bench = Path(__file__).resolve().parent.parent / "ft_bench"
    if not bench.is_dir():
        print("ft stats: no ft_bench/ directory found")
        return 0

    def suite_of(name, suffix):
        return name[: -len(suffix)] if name.endswith(suffix) else None

    # Discover suites from first-pass (fallback: final) results files.
    suites = {}
    for p in sorted(bench.glob("*_results_firstpass.json")):
        suites[suite_of(p.name, "_results_firstpass.json")] = p
    for p in sorted(bench.glob("*_results.json")):
        s = suite_of(p.name, "_results.json")
        suites.setdefault(s, p)
    if not suites:
        print("ft stats: no ft_bench/*results*.json found")
        return 0

    # Collect the union of languages across suites (order: ft, python, rest).
    lang_order = []
    rows = []
    for s in sorted(suites):
        res = json.loads(suites[s].read_text(encoding="utf-8"))
        summary = res.get("summary", {})
        toks_path = bench / f"{s}_tokens.json"
        tot = {}
        if toks_path.is_file():
            tot = json.loads(toks_path.read_text(encoding="utf-8")).get("tot", {})
        for lang in summary:
            if lang not in lang_order:
                lang_order.append(lang)
        for lang in tot:
            if lang not in lang_order:
                lang_order.append(lang)
        rows.append((s, summary, tot))

    # stable language ordering: ft first, then python, then others alpha
    def lang_key(l):
        return (0 if l == "ft" else 1 if l == "python" else 2, l)

    lang_order.sort(key=lang_key)

    # Table: suite | <lang> first-pass | ... | <lang> o200k | ...
    pass_hdr = "  ".join(f"{l} pass".rjust(10) for l in lang_order)
    tok_hdr = "  ".join(f"{l} o200k".rjust(10) for l in lang_order)
    print("suite".ljust(8) + pass_hdr + "  " + tok_hdr)
    print("-" * (8 + 12 * len(lang_order) * 2))
    for s, summary, tot in rows:
        cells = []
        for l in lang_order:
            v = summary.get(l)
            cells.append((f"{v['ok']}/{v['total']}" if v else "-").rjust(10))
        for l in lang_order:
            v = tot.get(l)
            cells.append((str(v.get("o200k", 0)) if v else "-").rjust(10))
        print(s.ljust(8) + "  ".join(cells))

    # Totals
    print("-" * (8 + 12 * len(lang_order) * 2))
    tot_cells = []
    for l in lang_order:
        ok = sum(rows_i[1].get(l, {}).get("ok", 0) for rows_i in rows)
        tt = sum(rows_i[1].get(l, {}).get("total", 0) for rows_i in rows)
        tot_cells.append((f"{ok}/{tt}" if tt else "-").rjust(10))
    for l in lang_order:
        tk = sum(rows_i[2].get(l, {}).get("o200k", 0) for rows_i in rows)
        tot_cells.append((str(tk) if tk else "-").rjust(10))
    print("ALL".ljust(8) + "  ".join(tot_cells))
    return 0


def cmd_translate(args: argparse.Namespace) -> int:
    """Heuristic Python → FT translation (def/return/if/for/print ...)."""
    from .translate import translate_file, TranslateError
    p = Path(args.file)
    if not p.is_file():
        print(f"ft error: no such file: {p}", file=sys.stderr)
        return 1
    out_path = args.out
    if out_path is None and getattr(args, "in_place", False):
        out_path = str(p.with_suffix(".ft"))
    try:
        ft_src, _ = translate_file(str(p), out_path)
    except TranslateError as e:
        print(f"ft error: translate: {e}", file=sys.stderr)
        return 1
    if out_path:
        print(f"translated {p} -> {out_path}")
    else:
        sys.stdout.write(ft_src)
    return 0


def cmd_doc(args: argparse.Namespace) -> int:
    """Generate API docs (Markdown/HTML) from an entry .ft and its imports."""
    from .doc import default_entry, generate

    entry = args.entry or default_entry()
    if not entry:
        print("ft error: doc needs an entry .ft (or ft.json entry / main.ft)",
              file=sys.stderr)
        return 1
    text = generate(entry, fmt=args.format, include_private=args.all)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"wrote {args.output}")
    else:
        try:
            sys.stdout.write(text)
        except UnicodeEncodeError:
            sys.stdout.buffer.write(text.encode("utf-8"))
    return 0


def cmd_docs(args: argparse.Namespace) -> int:
    """One-page agent-readable card (`ft docs --card`, <= 8000 chars)."""
    from .card import build_card

    if not getattr(args, "card", False):
        print("ft error: docs needs --card (one-page agent card); "
              "for API docs use `ft doc`", file=sys.stderr)
        return 2
    try:
        text = build_card()
    except Exception as e:  # FTError: card over budget / uncovered diagnostic code
        print(f"ft error: {e}", file=sys.stderr)
        return 1
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"wrote {args.output}")
    else:
        # always UTF-8 on the wire: a legacy Windows codepage (cp1252) would
        # otherwise emit cp1252 bytes for the card's · and — characters
        try:
            buf = sys.stdout.buffer
        except AttributeError:
            sys.stdout.write(text)
        else:
            buf.write(text.encode("utf-8"))
            buf.flush()
    return 0


def cmd_lsp(args: argparse.Namespace) -> int:
    """Language Server Protocol server on stdio (JSON-RPC, Content-Length)."""
    from .lsp import serve_stdio
    return serve_stdio()


def cmd_repl(args: argparse.Namespace) -> int:
    """Interactive REPL with a persistent session."""
    from .repl import run_repl
    return run_repl()


def cmd_debug(args: argparse.Namespace) -> int:
    """Run a .ft file under the interactive line debugger."""
    from .debug import debug_run
    path = Path(args.file)
    if _is_pack(path):
        print("ft debug does not support packs; unpack first", file=sys.stderr)
        return 1
    # argparse REMAINDER swallows options after the file positional (and
    # strips `--`), so pull `-b N` / `--break N` out of the remainder by
    # hand; everything else is passed to the program as Argv().
    breaks = [int(x) for x in (getattr(args, "brk", None) or [])]
    prog_args: list = []
    rest = list(getattr(args, "args", None) or [])
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok in ("-b", "--break") and i + 1 < len(rest):
            breaks.append(int(rest[i + 1]))
            i += 1
        elif tok.startswith("--break="):
            breaks.append(int(tok.split("=", 1)[1]))
        elif tok.startswith("-b") and len(tok) > 2 and tok[2:].isdigit():
            breaks.append(int(tok[2:]))
        else:
            prog_args.append(tok)
        i += 1
    return debug_run(args.file, breaks=breaks, argv=prog_args)


def cmd_watch(args: argparse.Namespace) -> int:
    """Rerun a .ft file whenever its sources change (poll-based)."""
    from .watch import watch_loop
    path = Path(args.file)
    if _is_pack(path):
        print("ft watch does not support packs; unpack first", file=sys.stderr)
        return 1
    if not path.is_file():
        print(f"ft error: entry not found: {args.file}", file=sys.stderr)
        return 1
    # argparse REMAINDER swallows options after the file positional, so
    # pull `-i SEC` / `--interval SEC` out of the remainder by hand;
    # everything else is passed to the program as Argv().
    interval = getattr(args, "interval", None)
    if interval is None:
        interval = 0.3
    prog_args: list = []
    rest = list(getattr(args, "args", None) or [])
    i = 0
    try:
        while i < len(rest):
            tok = rest[i]
            if tok in ("-i", "--interval") and i + 1 < len(rest):
                interval = float(rest[i + 1])
                i += 1
            elif tok.startswith("--interval="):
                interval = float(tok.split("=", 1)[1])
            elif tok.startswith("-i") and len(tok) > 2:
                try:
                    interval = float(tok[2:])
                except ValueError:
                    prog_args.append(tok)
            else:
                prog_args.append(tok)
            i += 1
    except ValueError:
        print("ft error: bad --interval (expected seconds, e.g. 0.3)",
              file=sys.stderr)
        return 1
    if interval <= 0:
        print("ft error: --interval must be > 0", file=sys.stderr)
        return 1
    try:
        return watch_loop(args.file, prog_args, interval=interval)
    except KeyboardInterrupt:
        return 0


def cmd_cover(args: argparse.Namespace) -> int:
    """Run a .ft file once and report per-file line coverage."""
    from .cover import cover_file
    path = Path(args.file)
    if _is_pack(path):
        print("ft cover does not support packs; unpack first", file=sys.stderr)
        return 1
    return cover_file(args.file, min_pct=args.min)


def _deps_resolve_entry(args: argparse.Namespace) -> Path:
    """Entry for ft deps: explicit arg, ft.json entry, or main.ft."""
    if getattr(args, "entry", None):
        return Path(args.entry)
    for name in ("ft.json", "ft.pkg"):
        mf = Path(name)
        if mf.is_file():
            try:
                import json
                data = json.loads(mf.read_text(encoding="utf-8"))
                ent = data.get("entry")
                if ent and Path(ent).is_file():
                    return Path(ent)
            except Exception:
                pass
    if Path("main.ft").is_file():
        return Path("main.ft")
    raise FTError("deps needs an entry .ft (pass a file, or have ft.json/main.ft)")


def cmd_deps(args: argparse.Namespace) -> int:
    """Lock local path imports + detect duplicate dependencies."""
    from .deps import check_deps, collect_imports, find_duplicates, \
        lock_local_imports

    project = Path(args.dir or ".").resolve()
    entry = _deps_resolve_entry(args)
    if not entry.is_file():
        cand = project / entry
        if cand.is_file():
            entry = cand
    if not entry.is_file():
        print(f"ft error: entry not found: {entry}", file=sys.stderr)
        return 1

    try:
        if args.lock:
            lm = lock_local_imports(project, entry)
            dups = find_duplicates(collect_imports(entry, project), project)
            print(f"locked {len(lm)} local import(s) in "
                  f"{project / 'ft.lock'}")
            for k, ent in sorted(lm.items()):
                print(f"  {k}  hash={ent['hash'][:12]}")
            for msg in dups:
                print(f"warning: {msg}", file=sys.stderr)
            return 1 if dups else 0

        imports = collect_imports(entry, project)
        local = [e for e in imports if e["kind"] == "local"]
        pkgs = [e for e in imports if e["kind"] == "package"]
        missing = [e for e in imports if e.get("missing")]
        dups = find_duplicates(imports, project)

        # --list: only inventory + duplicates (no lock gate)
        # default/--check: full lock verification (mismatch/stale/unlocked)
        if args.list:
            issues = list(dups) + [
                f"missing import {e['raw']!r}" for e in missing]
        else:
            issues = check_deps(project, entry)

        if args.json:
            import json as _json
            print(_json.dumps({
                "entry": str(entry),
                "local": local,
                "packages": pkgs,
                "missing": missing,
                "duplicates": dups,
                "issues": issues,
            }, indent=2, ensure_ascii=False))
            return 1 if issues else 0

        print(f"entry: {entry}")
        print(f"local imports: {len(local)}")
        for e in local:
            mark = " MISSING" if e.get("missing") else ""
            print(f"  {e['key']}  <- {e['raw']}  ({e['from']}:{e['line']}){mark}")
        if pkgs:
            print(f"package imports: {len(pkgs)}")
            for e in pkgs:
                print(f"  {e['key']}")
        if dups:
            print(f"duplicates: {len(dups)}")
            for msg in dups:
                print(f"  ! {msg}")
        else:
            print("duplicates: none")
        if issues and not args.list:
            # avoid re-printing pure missing/dup lines already shown
            extra = [m for m in issues
                     if m not in dups and not m.startswith("missing import")]
            if extra:
                print(f"lock issues: {len(extra)}")
                for msg in extra:
                    print(f"  ! {msg}")
        return 1 if issues else 0
    except FTError as e:
        print("ft error: " + str(e), file=sys.stderr)
        return 1


def cmd_index(args: argparse.Namespace) -> int:
    """Build a retrieval index (summary + inverted terms + symbols)."""
    import json as _json
    from .index import build_index, index_to_json, render_hits, \
        render_summary, search

    def emit(text: str) -> None:
        try:
            sys.stdout.write(text + "\n")
        except UnicodeEncodeError:
            sys.stdout.buffer.write((text + "\n").encode("utf-8"))

    try:
        index = build_index(args.paths or ["."])
    except FTError as e:
        print(f"ft error: {e}", file=sys.stderr)
        return 1

    if args.find is not None:
        hits = search(index, args.find, limit=args.limit)
        if args.json:
            emit(_json.dumps({"query": args.find, "hits": hits}, indent=2,
                             sort_keys=True, ensure_ascii=False))
        else:
            emit(render_hits(hits, args.find))
        return 0

    if args.output:
        Path(args.output).write_text(index_to_json(index), encoding="utf-8")
        print(f"wrote {args.output}")
        return 0
    if args.json:
        emit(index_to_json(index).rstrip("\n"))
        return 0
    emit(render_summary(index, limit=args.limit))
    return 0


def cmd_changelog(args: argparse.Namespace) -> int:
    """Release history from CHANGELOG.md or a git-log notes draft."""
    import json as _json
    from .version import __version__ as _cur_version
    from .changelog import build_draft, check_changelog, find_release, \
        parse_changelog, releases_to_json, render_list

    def emit(text: str) -> None:
        try:
            sys.stdout.write(text + "\n")
        except UnicodeEncodeError:
            sys.stdout.buffer.write((text + "\n").encode("utf-8"))

    def finish(text: str) -> int:
        if args.output:
            Path(args.output).write_text(text if text.endswith("\n")
                                         else text + "\n", encoding="utf-8")
            print(f"wrote {args.output}")
        else:
            emit(text.rstrip("\n"))
        return 0

    if args.from_git is not None:
        draft = build_draft(args.dir, args.from_git or None,
                            release=args.release, date=args.date,
                            title=args.title, bump=args.bump)
        if args.json:
            return finish(_json.dumps(draft, indent=2, sort_keys=True,
                                      ensure_ascii=False))
        return finish(draft["markdown"])

    path = Path(args.file)
    if not path.is_file():
        raise FTError(f"changelog: no such file: {args.file}")
    text = path.read_text(encoding="utf-8", errors="replace")
    releases = parse_changelog(text)

    if args.check:
        issues = check_changelog(releases)
        if args.json:
            emit(_json.dumps({"ok": not issues, "issues": issues,
                              "top": releases[0]["version"] if releases else None,
                              "current": _cur_version},
                             indent=2, sort_keys=True, ensure_ascii=False))
        elif issues:
            emit(f"changelog issues: {len(issues)}")
            for msg in issues:
                emit(f"  ! {msg}")
        else:
            emit(f"changelog ok: {len(releases)} release(s), top {releases[0]['version']}")
        return 1 if issues else 0

    if args.version is not None:
        rel = find_release(releases, args.version)
        if rel is None:
            raise FTError(f"changelog: release not found: {args.version}")
        if args.json:
            return finish(_json.dumps(rel, indent=2, sort_keys=True,
                                      ensure_ascii=False))
        return finish(rel["notes"])

    if args.json:
        return finish(releases_to_json(releases))
    return finish(render_list(releases, limit=args.limit))


def cmd_completion(args) -> int:
    from .completion import emit
    text = emit(args.shell, build_parser())
    buf = getattr(sys.stdout, "buffer", None)
    if buf is not None:
        buf.write(text.encode("utf-8"))
        buf.flush()
    else:
        sys.stdout.write(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    from .version import __version__
    ap = argparse.ArgumentParser(prog="ft", description="FT language toolchain")
    ap.add_argument("-V", "--version", action="version", version=f"ft {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("run", help="run .ft with the stack VM")
    p.add_argument("file", help=".ft file path, or '-' to read source from stdin")
    p.add_argument("--no-cache", action="store_true",
                   help="skip the .ftc bytecode cache (also FT_NOCACHE=1)")
    p.add_argument("args", nargs=argparse.REMAINDER,
                   help="arguments exposed to the program as Argv()")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("build", help="compile .ft to standalone .js")
    p.add_argument("file", nargs="?", default=None)
    p.add_argument("-o", "--out", default=None,
                   help="output path (or stem with --release)")
    p.add_argument("--pkg", nargs="?", const=".", default=None,
                   help="build the package in DIR (default .): check + build ft.pkg entry")
    p.add_argument("--release", action="store_true",
                   help="one-shot three-backend release build: .js + .c + .exe (O2)")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("buildc", help="compile .ft to standalone C99 .c")
    p.add_argument("file")
    p.add_argument("-o", "--out", default=None)
    p.set_defaults(func=cmd_buildc)

    p = sub.add_parser("buildx",
                       help="compile .ft bytecode into a native exe (ftvm C interpreter)")
    p.add_argument("file")
    p.add_argument("-o", "--out", default=None, help="output exe path (default: file.exe)")
    p.add_argument("--keep-c", action="store_true",
                   help="keep the generated bytecode .bc.c beside the exe")
    p.set_defaults(func=cmd_buildx)

    p = sub.add_parser("nativevm",
                       help="run .ft on the native bytecode VM (build to temp exe)")
    p.add_argument("file")
    p.add_argument("args", nargs=argparse.REMAINDER,
                   help="arguments exposed to the program as Argv()")
    p.set_defaults(func=cmd_nativevm)

    p = sub.add_parser("native", help="compile .ft to a native exe and run it")
    p.add_argument("file")
    p.add_argument("-o", "--out", default=None)
    p.add_argument("args", nargs=argparse.REMAINDER,
                   help="arguments exposed to the program as Argv()")
    p.set_defaults(func=cmd_native)

    p = sub.add_parser("buildw",
                       help="compile .ft to WASM (C path) with JS portable fallback + runner HTML")
    p.add_argument("file")
    p.add_argument("-o", "--out", default=None,
                   help="output stem (.wasm/.js/.html are written beside it)")
    p.set_defaults(func=cmd_buildw)

    p = sub.add_parser("check", help="static check")
    p.add_argument("paths", nargs="+", metavar="path",
                   help=".ft file(s) or directories (each file checked as an "
                        "entry); '-' reads source from stdin")
    p.add_argument("--json", action="store_true",
                   help="machine-readable diagnostics as a JSON array")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("gen", help="generation pipeline: check → fmt --check → run")
    p.add_argument("file")
    p.add_argument("--fix", action="store_true",
                   help="fmt -w the file before the pipeline")
    p.add_argument("--stats", action="store_true",
                   help="print per-step timings and the total after the pipeline")
    p.add_argument("args", nargs=argparse.REMAINDER,
                   help="arguments exposed to the program as Argv()")
    p.set_defaults(func=cmd_gen)

    p = sub.add_parser("translate",
                       help="heuristic Python → FT translation of a .py file")
    p.add_argument("file", help="Python source file to translate")
    p.add_argument("-o", "--out", default=None,
                   help="write FT source here (default: stdout)")
    p.set_defaults(func=cmd_translate)

    p = sub.add_parser("disasm", help="print bytecode")
    p.add_argument("file")
    p.set_defaults(func=cmd_disasm)

    p = sub.add_parser("parse", help="parse only")
    p.add_argument("file")
    p.set_defaults(func=cmd_parse)

    p = sub.add_parser("fmt", help="pretty-print .ft source")
    p.add_argument("paths", nargs="+", metavar="path",
                   help=".ft file(s) or directories; '-' reads source from stdin")
    p.add_argument("-w", "--write", action="store_true",
                   help="write the formatted source back to the file(s)")
    p.add_argument("--check", action="store_true",
                   help="exit 1 if any file would change (CI mode)")
    p.add_argument("--diff", action="store_true",
                   help="print a unified diff if any file would change; exit 1 if dirty")
    p.set_defaults(func=cmd_fmt)

    p = sub.add_parser(
        "rename",
        help="scope-aware rename (stable-anchor aware: `ft rename --anchor a1 NEW`)")
    p.add_argument("names", nargs="*",
                   help="OLD NEW [paths...]  or  --anchor ID NEW [paths...]")
    p.add_argument("--anchor", default=None, metavar="ID",
                   help="rename the symbol carrying the stable anchor #ID")
    p.add_argument("--dry", action="store_true",
                   help="print what would change without writing files")
    p.set_defaults(func=cmd_rename)

    p = sub.add_parser("test", help="run .ft assertion tests")
    p.add_argument("path", nargs="?", default=".",
                   help="directory or .ft file (default: .)")
    p.set_defaults(func=cmd_test)

    p = sub.add_parser("lint", help="report / fix common authoring mistakes")
    p.add_argument("paths", nargs="+", metavar="path",
                   help=".ft file(s) or directories; '-' reads source from stdin")
    p.add_argument("--fix", action="store_true", help="apply safe rewrites")
    p.add_argument("-w", "--write", action="store_true",
                   help="with --fix, write the result back to the file(s)")
    p.set_defaults(func=cmd_lint)

    p = sub.add_parser("tok", help="token counts: chars, lexer tokens, o200k")
    p.add_argument("files", nargs="+", help=".ft files (multiple ok)")
    p.set_defaults(func=cmd_tok)

    p = sub.add_parser("doctor", help="environment self-check (versions, compilers, tests)")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("stats", help="summarize ft_bench first-pass rates + token sums")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("new", help="scaffold a project (main.ft, ft.json, README, test)")
    p.add_argument("name", help="project directory name")
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("pack", help="bundle a directory of .ft files into a .ftpack")
    p.add_argument("path", help="project directory")
    p.add_argument("-o", "--out", default=None,
                   help="output .ftpack path (default: <path>.ftpack)")
    p.set_defaults(func=cmd_pack)

    p = sub.add_parser("pkg", help="package manager (init/publish/install/list)")
    pkgsub = p.add_subparsers(dest="pkg_cmd", required=True)

    q = pkgsub.add_parser("init", help="scaffold ft.pkg + entry + test")
    q.add_argument("dir", nargs="?", default=".")
    q.add_argument("--name", default=None, help="package name (default: dir name)")
    q.add_argument("--entry", default=None, help="entry .ft name (default: main.ft)")
    q.add_argument("--description", default=None)
    q.set_defaults(func=cmd_pkg_init, pkg_func=cmd_pkg_init)

    q = pkgsub.add_parser("publish", help="copy package into registry layout")
    q.add_argument("dir", nargs="?", default=".", help="package dir (default: .)")
    q.add_argument("--registry", default=None, help="registry directory (required)")
    q.set_defaults(func=cmd_pkg, pkg_func=cmd_pkg_publish)

    q = pkgsub.add_parser("install", help="install into ft_packages/ + ft.lock")
    q.add_argument("name", nargs="?", default=None, help="package name in the registry")
    q.add_argument("--registry", default=None,
                   help="registry directory (default: ./ft_registry)")
    q.add_argument("--version", default=None, help="version spec (e.g. ^0.1.0, 0.1.0)")
    q.add_argument("--path", default=None,
                   help="install a local package directory instead of the registry")
    q.set_defaults(func=cmd_pkg, pkg_func=cmd_pkg_install)

    q = pkgsub.add_parser("list", help="list installed packages")
    q.add_argument("dir", nargs="?", default=".", help="project dir (default: .)")
    q.set_defaults(func=cmd_pkg, pkg_func=cmd_pkg_list)

    p = sub.add_parser("doc", help="generate API docs (Markdown/HTML) from .ft sources")
    p.add_argument("entry", nargs="?", default=None,
                   help="entry .ft (default: ft.json entry or main.ft)")
    p.add_argument("-o", "--output", default=None,
                   help="write to file instead of stdout")
    p.add_argument("--format", choices=("md", "html"), default="md",
                   help="output format (default: md)")
    p.add_argument("--all", action="store_true",
                   help="include private (_-prefixed) declarations")
    p.set_defaults(func=cmd_doc)

    p = sub.add_parser("docs",
                       help="one-page agent card for LLMs (ft docs --card, <= 8000 chars)")
    p.add_argument("--card", action="store_true",
                   help="print the single-page agent card")
    p.add_argument("-o", "--output", default=None,
                   help="write to file instead of stdout")
    p.set_defaults(func=cmd_docs)

    p = sub.add_parser("lsp", help="Language Server over stdio (JSON-RPC)")
    p.add_argument("--stdio", action="store_true",
                   help="use stdio transport (default; accepted for editor configs)")
    p.set_defaults(func=cmd_lsp)

    p = sub.add_parser("repl", help="interactive REPL with persistent session")
    p.set_defaults(func=cmd_repl)

    p = sub.add_parser("debug",
                       help="run .ft under the interactive line debugger")
    p.add_argument("file")
    p.add_argument("-b", "--break", dest="brk", action="append", default=[],
                   metavar="LINE", help="break at source line (repeatable)")
    p.add_argument("args", nargs=argparse.REMAINDER,
                   help="arguments exposed to the program as Argv()")
    p.set_defaults(func=cmd_debug)

    p = sub.add_parser("watch",
                       help="rerun .ft when its sources change (poll)")
    p.add_argument("file")
    p.add_argument("-i", "--interval", type=float, default=None,
                   metavar="SEC",
                   help="poll interval seconds (default 0.3; also accepted "
                        "after the file)")
    p.add_argument("args", nargs=argparse.REMAINDER,
                   help="arguments exposed to the program as Argv()")
    p.set_defaults(func=cmd_watch)

    p = sub.add_parser("cover",
                       help="run .ft once and report line coverage")
    p.add_argument("file")
    p.add_argument("--min", type=float, default=None, metavar="PCT",
                   help="exit 1 if total coverage is below PCT (e.g. 80)")
    p.set_defaults(func=cmd_cover)

    p = sub.add_parser("deps",
                       help="lock local path imports + detect duplicate deps")
    p.add_argument("entry", nargs="?", default=None,
                   help="entry .ft (default: ft.json entry or main.ft)")
    p.add_argument("--dir", default=".", help="project dir (default .)")
    p.add_argument("--lock", action="store_true",
                   help="write local import hashes into ft.lock")
    p.add_argument("--check", dest="check", action="store_true",
                   help="exit 1 on lock mismatch / missing / duplicates (default)")
    p.add_argument("--list", action="store_true",
                   help="only list imports and duplicates (no lock check)")
    p.add_argument("--json", action="store_true", help="JSON output")
    p.set_defaults(func=cmd_deps)

    p = sub.add_parser("index",
                       help="retrieval index: summaries + inverted terms + symbols")
    p.add_argument("paths", nargs="*", default=["."],
                   help=".ft files or directories (default .)")
    p.add_argument("--json", action="store_true", help="JSON output")
    p.add_argument("-o", "--output", metavar="FILE",
                   help="write the JSON index to FILE")
    p.add_argument("--find", metavar="QUERY", default=None,
                   help="rank files/symbols in the index for QUERY")
    p.add_argument("--limit", type=int, default=20,
                   help="max hits / files listed (default 20)")
    p.set_defaults(func=cmd_index)

    p = sub.add_parser("changelog",
                       help="release history from CHANGELOG.md / git notes draft")
    p.add_argument("file", nargs="?", default="CHANGELOG.md",
                   help="changelog file (default CHANGELOG.md)")
    p.add_argument("--version", dest="version", default=None, metavar="VER",
                   help="show one release section from FILE")
    p.add_argument("--json", action="store_true", help="JSON output")
    p.add_argument("--limit", type=int, default=20,
                   help="max releases listed (default 20)")
    p.add_argument("--check", action="store_true",
                   help="exit 1 if FILE is inconsistent with ft.version")
    p.add_argument("--from-git", nargs="?", const="", default=None,
                   metavar="RANGE",
                   help="draft release notes from git log (default: last tag..HEAD)")
    p.add_argument("--release", default=None, metavar="VER",
                   help="draft version heading (default: next patch)")
    p.add_argument("--date", default=None, metavar="YYYY-MM-DD",
                   help="draft date (default: today)")
    p.add_argument("--title", default="", help="draft title in parentheses")
    p.add_argument("--bump", choices=["major", "minor", "patch"], default="patch",
                   help="bump part for the default draft version (default patch)")
    p.add_argument("--dir", default=".", help="git repo dir for --from-git")
    p.add_argument("-o", "--output", metavar="FILE", help="write output to FILE")
    p.set_defaults(func=cmd_changelog)

    p = sub.add_parser(
        "completion",
        help="print a shell completion script (bash / powershell)")
    p.add_argument("shell", choices=("bash", "powershell"),
                   help="shell dialect to emit")
    p.set_defaults(func=cmd_completion)

    return ap


def main(argv=None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except FTError as e:
        print("ft error: " + e.format(getattr(args, "file", None)), file=sys.stderr)
        return 1
    except Exception as e:
        print(f"ft error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
