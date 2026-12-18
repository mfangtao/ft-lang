"""WASM path for FT: C→wasm toolchain discovery + portable JS fallback.

Pipeline (`ft buildw`):
  1. FT source → C99 (ft.codegen_c.emit_c) — the preferred WASM path.
  2. Probe a WASM C toolchain (emcc / clang --target=wasm32 / wasi-sdk).
  3. If found, compile the .c to .wasm; else fall back to the JS portable
     backend (ft.codegen_js.emit_js) which Node and browsers already run.
  4. Always emit a runner HTML that prefers .wasm and falls back to .js.

No wasm toolchain is required to *ship* artifacts; the fallback keeps the
acceptance goal "browser/node runs fib" green via JS-as-portable.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple


# ---------------------------------------------------------------------------
# Toolchain discovery
# ---------------------------------------------------------------------------

def _which(name: str) -> Optional[str]:
    return shutil.which(name)


def find_wasm_compiler() -> Optional[dict]:
    """Return {kind, cc, flags} for the first usable C→WASM compiler.

    Probes, in order:
      - emcc (Emscripten)
      - clang --target=wasm32 (needs wasm-ld; typically wasi-sdk or LLVM)
      - wasi-sdk clang (WASI_SDK_PATH / common install roots)
    """
    emcc = _which("emcc")
    if emcc:
        return {
            "kind": "emcc",
            "cc": emcc,
            "flags": ["-O2", "-s", "WASM=1", "-s", "STANDALONE_WASM=0"],
        }

    clang = _which("clang")
    if clang and _probe_wasm_target(clang):
        return {
            "kind": "clang-wasm32",
            "cc": clang,
            "flags": [
                "--target=wasm32", "-O2",
                "-nostdlib",
                # keep libc if present (wasi-sdk style); ignored when missing
            ],
        }

    wasi = _find_wasi_sdk_clang()
    if wasi:
        return {
            "kind": "wasi-sdk",
            "cc": wasi,
            "flags": ["-O2", "--sysroot", _wasi_sysroot(wasi)],
        }
    return None


def _probe_wasm_target(clang: str) -> bool:
    """True if clang accepts --target=wasm32 (and ideally links wasm-ld)."""
    try:
        r = subprocess.run(
            [clang, "--target=wasm32", "-c", "-x", "c", "-o", os.devnull, "-"],
            input="int ft_probe(void){return 0;}\n",
            capture_output=True, text=True, timeout=15,
        )
        return r.returncode == 0
    except Exception:
        return False


def _wasi_sdk_roots() -> List[Path]:
    roots: List[Path] = []
    env = os.environ.get("WASI_SDK_PATH")
    if env:
        roots.append(Path(env))
    roots.extend([
        Path(r"C:\wasi-sdk"),
        Path(r"C:\opt\wasi-sdk"),
        Path.home() / "wasi-sdk",
        Path(r"C:\Program Files\wasi-sdk"),
    ])
    return roots


def _find_wasi_sdk_clang() -> Optional[str]:
    for root in _wasi_sdk_roots():
        cand = root / "bin" / "clang.exe"
        if not cand.is_file():
            cand = root / "bin" / "clang"
        if cand.is_file():
            return str(cand)
    return None


def _wasi_sysroot(clang_path: str) -> str:
    # .../wasi-sdk/bin/clang → .../wasi-sdk/share/wasi-sysroot
    root = Path(clang_path).resolve().parent.parent
    sysroot = root / "share" / "wasi-sysroot"
    return str(sysroot)


def wasm_toolchain_report() -> dict:
    """Doctor-friendly summary of WASM capability on this machine."""
    comp = find_wasm_compiler()
    return {
        "emcc": bool(_which("emcc")),
        "clang": bool(_which("clang")),
        "wasm_ld": bool(_which("wasm-ld") or _which("wasm-ld.exe")),
        "wasi_sdk": _find_wasi_sdk_clang() is not None,
        "compiler": (comp or {}).get("kind"),
        "cc": (comp or {}).get("cc"),
    }


# ---------------------------------------------------------------------------
# Compile C → WASM
# ---------------------------------------------------------------------------

def compile_c_to_wasm(c_path: str, wasm_path: str,
                      compiler: Optional[dict] = None) -> Tuple[bool, str, str]:
    """Compile one .c file to .wasm. Returns (ok, command, output)."""
    compiler = compiler or find_wasm_compiler()
    if not compiler:
        return False, "", (
            "no WASM C toolchain found (emcc / clang --target=wasm32 / wasi-sdk). "
            "See ft_docs/WASM.md for install options."
        )
    out_dir = os.path.dirname(os.path.abspath(wasm_path)) or "."
    c_abs = os.path.abspath(c_path)
    wasm_abs = os.path.abspath(wasm_path)

    if compiler["kind"] == "emcc":
        # emcc emits both .wasm and a .js loader; we want a standalone-ish wasm
        cmd_list = [compiler["cc"], c_abs, "-o", wasm_abs, *compiler["flags"]]
    else:
        cmd_list = [compiler["cc"], *compiler["flags"], "-o", wasm_abs, c_abs]
        if compiler["kind"] == "clang-wasm32":
            # without WASI libc, link as a bare module exporting main-ish symbols
            cmd_list.extend(["-Wl,--no-entry", "-Wl,--export-all"])

    cmd = " ".join(cmd_list)
    try:
        r = subprocess.run(
            cmd_list, cwd=out_dir, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
    except Exception as e:
        return False, cmd, str(e)
    out = (r.stdout or "") + (r.stderr or "")
    return r.returncode == 0 and Path(wasm_abs).is_file(), cmd, out


# ---------------------------------------------------------------------------
# Portable JS fallback + runner HTML
# ---------------------------------------------------------------------------

def emit_js_portable(src: str) -> str:
    """JS-as-portable backend (already works in Node and browsers)."""
    from .codegen_js import emit_js
    return emit_js(src)


def emit_c_portable(src: str, base_dir: str = ".") -> str:
    from .codegen_c import emit_c
    return emit_c(src, base_dir)


def emit_runner_html(title: str, wasm_rel: str, js_rel: str,
                     has_wasm: bool) -> str:
    """Single-file runner HTML: prefer .wasm, fall back to portable .js."""
    mode = "wasm" if has_wasm else "js"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{title} — FT runner</title>
<style>
  body {{ font: 14px/1.5 ui-monospace, Consolas, monospace; margin: 2rem; background:#111; color:#ddd; }}
  h1 {{ font-size: 1.1rem; }}
  #log {{ white-space: pre-wrap; background:#1b1b1b; padding: 1rem; border-radius: 6px; min-height: 6rem; }}
  .tag {{ display:inline-block; padding: 0.15rem 0.5rem; border-radius: 4px; background:#333; margin-right:0.5rem; }}
  .ok {{ background:#1a4d1a; }} .warn {{ background:#5a4a1a; }}
</style>
</head>
<body>
<h1><span class="tag" id="mode">{mode}</span>{title}</h1>
<p>FT portable runner. WASM preferred when <code>{wasm_rel}</code> loads;
   otherwise the JS backend <code>{js_rel}</code> is used (same semantics).</p>
<div id="log">booting…</div>
<script>
const LOG = document.getElementById("log");
const MODE = document.getElementById("mode");
function log(s) {{ LOG.textContent = (LOG.textContent === "booting…" ? "" : LOG.textContent + "\\n") + s; }}
function bootJS() {{
  MODE.textContent = "js";
  MODE.className = "tag warn";
  return new Promise((resolve, reject) => {{
    const s = document.createElement("script");
    s.src = {js_rel!r};
    s.onload = resolve;
    s.onerror = () => reject(new Error("failed to load " + {js_rel!r}));
    document.body.appendChild(s);
  }}).then(() => log("[js] portable backend loaded"));
}}
async function bootWasm() {{
  const res = await fetch({wasm_rel!r});
  if (!res.ok) throw new Error("no wasm: " + res.status);
  const buf = await res.arrayBuffer();
  // Host imports expected by ft buildw C→wasm output (WASI-lite / custom).
  const imports = {{
    env: {{
      memory: new WebAssembly.Memory({{ initial: 256 }}),
      puts: (p) => log("[wasm] ptr " + p),
      emscripten_log: (p) => log("[wasm] " + p),
    }},
    wasi_snapshot_preview1: {{
      fd_write: () => 0,
      proc_exit: () => {{}},
    }},
  }};
  const {{ instance }} = await WebAssembly.instantiate(buf, imports);
  if (instance.exports.main) instance.exports.main();
  else if (instance.exports._start) instance.exports._start();
  log("[wasm] instantiated exports: " + Object.keys(instance.exports).join(", "));
}}
(async () => {{
  try {{
    await bootWasm();
  }} catch (e) {{
    log("[wasm] " + (e && e.message ? e.message : e) + " — falling back to JS");
    try {{ await bootJS(); }}
    catch (e2) {{ log("[js] failed: " + (e2 && e2.message ? e2.message : e2)); }}
  }}
}})();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# `ft buildw` orchestration
# ---------------------------------------------------------------------------

def buildw(src: str, base_dir: str, out: Path,
           emit_js_fallback: bool = True) -> dict:
    """Run the WASM build pipeline. Returns a result dict for the CLI.

    Always writes:
      - <stem>.c          C99 (preferred WASM source)
      - <stem>.js         portable JS fallback (when no wasm toolchain)
      - <stem>.html       runner HTML (wasm-if-present else JS)
      - <stem>.wasm       only when a wasm toolchain exists and compile succeeds
    """
    out = Path(out)
    stem = out.with_suffix("")
    c_path = stem.with_suffix(".c")
    js_path = stem.with_suffix(".js")
    html_path = stem.with_suffix(".html")
    wasm_path = stem.with_suffix(".wasm")

    result = {
        "ok": True,
        "wasm": None,
        "js": None,
        "c": str(c_path),
        "html": str(html_path),
        "compiler": None,
        "message": "",
        "mode": "js",  # js | wasm
    }

    # 1) Always emit C — this is the documented WASM source path.
    try:
        c_src = emit_c_portable(src, base_dir)
        c_path.write_text(c_src, encoding="utf-8")
        result["c"] = str(c_path)
    except Exception as e:
        result["ok"] = False
        result["message"] = f"C emit failed: {e}"
        return result

    # 2) Try real WASM compile.
    comp = find_wasm_compiler()
    result["compiler"] = (comp or {}).get("kind")
    wasm_ok = False
    wasm_msg = ""
    if comp:
        ok, cmd, out_txt = compile_c_to_wasm(str(c_path), str(wasm_path), comp)
        wasm_ok = ok
        wasm_msg = out_txt
        if ok:
            result["wasm"] = str(wasm_path)
            result["mode"] = "wasm"
            result["message"] = f"wasm toolchain {comp['kind']}: wrote {wasm_path}"
        else:
            result["message"] = (
                f"wasm compile failed ({comp['kind']}): {cmd}\n{out_txt}"
            )
    else:
        result["message"] = (
            "no WASM C toolchain on PATH (probed emcc, clang --target=wasm32, "
            "wasi-sdk). Falling back to JS-as-portable. See ft_docs/WASM.md."
        )

    # 3) Portable JS fallback — always when wasm is missing, optional otherwise.
    if (not wasm_ok) and emit_js_fallback:
        try:
            js_src = emit_js_portable(src)
            js_path.write_text(js_src, encoding="utf-8")
            result["js"] = str(js_path)
        except Exception as e:
            result["ok"] = False
            result["message"] += f"; JS fallback failed: {e}"
            return result

    # 4) Runner HTML always ships.
    title = out.stem
    html = emit_runner_html(
        title,
        wasm_path.name,
        js_path.name if result["js"] or wasm_ok else js_path.name,
        has_wasm=wasm_ok,
    )
    html_path.write_text(html, encoding="utf-8")
    return result
