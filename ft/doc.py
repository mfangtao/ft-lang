"""`ft doc` — generate API documentation (Markdown / HTML) from .ft sources.

Walks the entry file's transitive imports (same resolution as `I "…"` via
visibility.collect_modules), parses each module, and documents every public
top-level decl (`F` functions / `R` records without a leading `_`). Doc
comments are the contiguous `//` or `#` lines directly above the decl.

Title/description come from `ft.pkg` / `ft.json` next to the entry when
present. `--all` includes private decls (for package maintainers).
"""
from __future__ import annotations

import html
import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import ast as A
from .errors import FTError
from .parser import parse
from .visibility import collect_modules


@dataclass
class DocItem:
    kind: str  # "F" | "R"
    name: str
    sig: str
    doc: List[str] = field(default_factory=list)
    line: int = 0


@dataclass
class DocModule:
    path: str  # display path relative to the entry's directory
    items: List[DocItem] = field(default_factory=list)


def _sig_fn(d: A.FnDef) -> str:
    params = ",".join(n if not t else f"{n}:{t}" for n, t in d.params)
    ret = f" {d.ret}" if d.ret else ""  # canonical: `F f(a) n = …`
    return f"F {d.name}({params}){ret}"


def _sig_rec(d: A.RecDef) -> str:
    fields = ",".join(n if not t else f"{n}:{t}" for n, t in d.fields)
    return f"R {d.name}{{{fields}}}"


def _doc_comment(lines: List[str], decl_line: int) -> List[str]:
    """Contiguous `//` / `#` comment lines immediately above decl_line (1-based).

    Stops at the first non-comment line (including a blank line), so a
    trailing comment of the previous decl never attaches to the next one.
    """
    out: List[str] = []
    i = decl_line - 2  # 0-based index of the line above the decl
    while i >= 0:
        raw = lines[i].strip()
        if raw.startswith("//"):
            text = raw[2:].strip()
        elif raw.startswith("#"):
            text = raw[1:].strip()
        else:
            break
        out.append(text)
        i -= 1
    out.reverse()
    return out


def default_entry(cwd: str = ".") -> Optional[str]:
    """ft.json/ft.pkg `entry`, else main.ft, else None (mirrors `ft run`)."""
    for mf in ("ft.json", "ft.pkg"):
        p = os.path.join(cwd, mf)
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    meta = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(meta, dict) and isinstance(meta.get("entry"), str):
                cand = os.path.join(cwd, meta["entry"])
                if os.path.isfile(cand):
                    return cand
    main_ft = os.path.join(cwd, "main.ft")
    return main_ft if os.path.isfile(main_ft) else None


def collect_api(entry: str, include_private: bool = False) -> List[DocModule]:
    """Public decls of the entry and its transitive imports, entry first."""
    path = os.path.abspath(entry)
    if not os.path.isfile(path):
        raise FTError(f"doc: no such file {entry}")
    with open(path, encoding="utf-8") as f:
        src = f.read()
    modules = collect_modules(src, base_dir=os.path.dirname(path), root=path)
    base = os.path.dirname(path)
    out: List[DocModule] = []
    for mpath, msrc in modules.items():
        try:
            prog = parse(msrc)
        except FTError:
            continue  # syntax errors surface from `ft check`, not `ft doc`
        src_lines = msrc.splitlines()
        items: List[DocItem] = []
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                if d.script:  # synthetic top-level main — no real decl line
                    continue
                if not include_private and d.name.startswith("_"):
                    continue
                items.append(DocItem("F", d.name, _sig_fn(d),
                                     _doc_comment(src_lines, d.line), d.line))
            elif isinstance(d, A.RecDef):
                if not include_private and d.name.startswith("_"):
                    continue
                items.append(DocItem("R", d.name, _sig_rec(d),
                                     _doc_comment(src_lines, d.line), d.line))
        if not items:
            continue
        try:
            disp = os.path.relpath(mpath, base)
        except ValueError:  # different drive on Windows
            disp = os.path.basename(mpath)
        out.append(DocModule(disp.replace("\\", "/"), items))
    return out


def _meta(entry: str) -> Dict[str, str]:
    """Package name/description/version from ft.pkg / ft.json beside entry."""
    d = os.path.dirname(os.path.abspath(entry))
    for name in ("ft.pkg", "ft.json"):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and data.get("name"):
                return {
                    "name": str(data.get("name") or ""),
                    "description": str(data.get("description") or ""),
                    "version": str(data.get("version") or ""),
                }
    return {
        "name": os.path.splitext(os.path.basename(entry))[0],
        "description": "",
        "version": "",
    }


def render_md(modules: List[DocModule], meta: Dict[str, str], entry: str) -> str:
    title = meta["name"] or "FT API"
    if meta["version"]:
        title += f" {meta['version']}"
    lines: List[str] = [f"# {title}", ""]
    if meta["description"]:
        lines += [meta["description"], ""]
    lines += [f"Generated by `ft doc` from `{entry}`.", ""]
    if not modules:
        lines += ["_No public declarations._", ""]
        return "\n".join(lines)
    for mod in modules:
        lines += [f"## {mod.path}", ""]
        for it in mod.items:
            lines += [f"### `{it.sig}`", ""]
            if it.doc:
                lines += [" ".join(it.doc), ""]
            lines += [f"`{mod.path}:{it.line}`", ""]
    return "\n".join(lines)


def render_html(modules: List[DocModule], meta: Dict[str, str], entry: str) -> str:
    esc = html.escape
    title = esc(meta["name"] or "FT API")
    if meta["version"]:
        title += " " + esc(meta["version"])
    parts: List[str] = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>{title}</title>",
        "<style>",
        "body{font-family:system-ui,sans-serif;max-width:48em;margin:2em auto;"
        "padding:0 1em;line-height:1.5;color:#222}",
        "code{background:#f4f4f4;padding:.1em .3em;border-radius:3px}",
        "pre{background:#f4f4f4;padding:.75em;border-radius:6px;overflow:auto}",
        "h2{border-bottom:1px solid #ddd;padding-bottom:.2em}",
        ".src{color:#888;font-size:.85em}",
        "</style>",
        "</head>",
        "<body>",
        f"<h1>{title}</h1>",
    ]
    if meta["description"]:
        parts.append(f"<p>{esc(meta['description'])}</p>")
    parts.append(f"<p>Generated by <code>ft doc</code> from <code>{esc(entry)}</code>.</p>")
    if not modules:
        parts.append("<p><em>No public declarations.</em></p>")
    for mod in modules:
        parts.append(f"<h2>{esc(mod.path)}</h2>")
        for it in mod.items:
            parts.append(f"<h3><code>{esc(it.sig)}</code></h3>")
            if it.doc:
                parts.append(f"<p>{esc(' '.join(it.doc))}</p>")
            parts.append(f'<p class="src">{esc(mod.path)}:{it.line}</p>')
    parts += ["</body>", "</html>", ""]
    return "\n".join(parts)


def generate(entry: str, fmt: str = "md", include_private: bool = False) -> str:
    if fmt not in ("md", "html"):
        raise FTError(f"doc: unknown format {fmt!r} (want md or html)")
    modules = collect_api(entry, include_private=include_private)
    meta = _meta(entry)
    if fmt == "html":
        return render_html(modules, meta, entry)
    return render_md(modules, meta, entry)
