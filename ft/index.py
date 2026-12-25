"""`ft index` — retrieval-oriented program index for .ft sources.

For every indexed file: a summary (line count, imports, every `F` / `R`
declaration with signature, doc comment and line) plus a body-term set.
Across files: an inverted term index (postings) and a symbol table
(name -> definition sites). Output is deterministic JSON (sorted keys,
sorted postings, no timestamps), so it can be committed or diffed.

`search(index, query)` ranks files by matched query terms, boosting
files whose symbol names match the term (exact > sub-word > prefix >
substring), and reports the matching symbols.

CLI: `ft index [paths...] [--json] [-o FILE] [--find QUERY] [--limit N]`.
"""
from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Optional

from . import ast as A
from .doc import _doc_comment, _sig_fn, _sig_rec
from .errors import FTError
from .parser import parse
from .rename import RenameError, expand_paths

__all__ = [
    "INDEX_VERSION", "index_source", "build_index", "search",
    "render_summary", "render_hits", "index_to_json",
]

INDEX_VERSION = 1

# ASCII identifiers (covers `name#anchor` names and `_`-prefixed names) and
# CJK runs from comments/docs (kept whole: no segmenter in stdlib).
_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[\u3400-\u9fff]+")
_CAMEL_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[0-9]+")

# FT keywords + high-frequency English words: present in nearly every file,
# useless as retrieval terms.
_STOP = frozenset("""
f r v t i break continue return true false null
a an the of to in is are was be been it its this that these those
for and or not with on by from as at if else while do does did
use used using into than then when where which who what how can
""".split())


def _subwords(ident: str) -> List[str]:
    """`sortByKey` -> [sort, By, Key]; `max_len` -> [max, len]."""
    out: List[str] = []
    for part in ident.split("_"):
        if not part:
            continue
        out.extend(_CAMEL_RE.findall(part))
    return out


def _add_term(terms: set, raw: str) -> None:
    low = raw.lower()
    if len(low) < 2 and not re.match(r"[\u3400-\u9fff]", low):
        return
    if low in _STOP:
        return
    terms.add(low)


def terms_of(text: str) -> set:
    """Retrieval terms of a source/query string: whole identifiers plus
    their `_`/camel-case sub-words, lowercased, stop words dropped."""
    terms: set = set()
    for m in _WORD_RE.finditer(text):
        word = m.group(0)
        _add_term(terms, word)
        for sub in _subwords(word):
            _add_term(terms, sub)
    return terms


def _read_src(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


def index_source(disp: str, src: str) -> Dict:
    """Summary of one source: path, lines, imports, symbols, parse status."""
    lines = src.splitlines()
    entry: Dict = {
        "path": disp,
        "lines": len(lines),
        "ok": True,
        "imports": [],
        "symbols": [],
    }
    try:
        prog = parse(src)
    except FTError as e:
        entry["ok"] = False
        entry["error"] = str(e)
        return entry
    for d in prog.decls:
        if isinstance(d, A.Import):
            if d.path not in entry["imports"]:
                entry["imports"].append(d.path)
        elif isinstance(d, A.FnDef):
            if d.script:
                continue
            entry["symbols"].append({
                "kind": "F",
                "name": d.name,
                "sig": _sig_fn(d),
                "line": d.line,
                "doc": " ".join(_doc_comment(lines, d.line)),
                "private": d.name.startswith("_"),
            })
        elif isinstance(d, A.RecDef):
            entry["symbols"].append({
                "kind": "R",
                "name": d.name,
                "sig": _sig_rec(d),
                "line": d.line,
                "doc": " ".join(_doc_comment(lines, d.line)),
                "private": d.name.startswith("_"),
            })
    entry["symbols"].sort(key=lambda s: (s["line"], s["name"]))
    return entry


def _display_base(raw_paths: List[str], abs_files: List[str]) -> str:
    if len(raw_paths) == 1 and os.path.isdir(raw_paths[0]):
        return os.path.abspath(raw_paths[0])
    dirs = [os.path.dirname(f) for f in abs_files]
    if not dirs:
        return ""
    try:
        base = os.path.commonpath(dirs)
    except ValueError:  # different drives on Windows
        return ""
    return base if os.path.isdir(base) else ""


def _display(path: str, base: str) -> str:
    if base:
        try:
            rel = os.path.relpath(path, base)
        except ValueError:
            rel = os.path.basename(path)
    else:
        rel = os.path.basename(path)
    return rel.replace("\\", "/")


def build_index(paths: List[str]) -> Dict:
    """Index every .ft file under `paths` (files or directories)."""
    raw = list(paths) or ["."]
    try:
        files = expand_paths(raw)
    except RenameError as e:
        raise FTError(f"index: {e}")
    abs_files = [os.path.abspath(f) for f in files]
    base = _display_base(raw, abs_files)
    docs = sorted((( _display(p, base), p) for p in abs_files), key=lambda t: t[0])

    entries: List[Dict] = []
    postings: Dict[str, List[int]] = {}
    symtab: Dict[str, List[Dict]] = {}
    for disp, path in docs:
        src = _read_src(path)
        entry = index_source(disp, src)
        fid = len(entries)
        entries.append(entry)
        for term in sorted(terms_of(src)):
            postings.setdefault(term, []).append(fid)
        for s in entry["symbols"]:
            symtab.setdefault(s["name"], []).append({
                "file": fid, "line": s["line"], "kind": s["kind"],
                "sig": s["sig"],
            })
    return {
        "version": INDEX_VERSION,
        "files": entries,
        "postings": dict(sorted(postings.items())),
        "symbols": dict(sorted(symtab.items())),
    }


def index_to_json(index: Dict) -> str:
    return json.dumps(index, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _name_boost(name: str, term: str) -> int:
    low = name.lower()
    if low == term:
        return 6
    parts = [p.lower() for p in _subwords(name)]
    if term in parts:
        return 4
    if low.startswith(term):
        return 2
    if term in low:
        return 1
    return 0


def search(index: Dict, query: str, limit: int = 20) -> List[Dict]:
    """Ranked file hits for `query` (score desc, path asc).

    Each matched query term adds 1; every symbol whose name matches adds
    its name boost (exact 6, sub-word 4, prefix 2, substring 1), and
    symbols whose name or doc matches a term are listed.
    """
    terms = sorted(terms_of(query))
    if not terms or limit <= 0:
        return []
    files = index.get("files", [])
    postings = index.get("postings", {})
    hits: Dict[int, Dict] = {}

    def hit_for(fid: int) -> Dict:
        h = hits.get(fid)
        if h is None:
            h = {"path": files[fid]["path"], "score": 0, "terms": [],
                 "symbols": []}
            hits[fid] = h
        return h

    for term in terms:
        for fid in postings.get(term, []):
            h = hit_for(fid)
            h["score"] += 1
            h["terms"].append(term)

    for fid, f in enumerate(files):
        for s in f["symbols"]:
            best = max((_name_boost(s["name"], t) for t in terms), default=0)
            doc_low = s["doc"].lower()
            doc_hit = any(t in doc_low for t in terms)
            if best or doc_hit:
                h = hit_for(fid)
                h["score"] += best
                h["symbols"].append({
                    "kind": s["kind"], "name": s["name"],
                    "sig": s["sig"], "line": s["line"],
                })

    out = []
    for h in hits.values():
        h["terms"] = sorted(set(h["terms"]))
        h["symbols"].sort(key=lambda s: (s["line"], s["name"]))
        if h["score"] > 0:
            out.append(h)
    out.sort(key=lambda h: (-h["score"], h["path"]))
    return out[:limit]


def render_summary(index: Dict, limit: int = 50) -> str:
    files = index.get("files", [])
    nsym = sum(len(f["symbols"]) for f in files)
    out = [f"indexed {len(files)} files, {nsym} symbols, "
           f"{len(index.get('postings', {}))} terms"]
    for f in files[:max(limit, 0)]:
        nf = sum(1 for s in f["symbols"] if s["kind"] == "F")
        nr = sum(1 for s in f["symbols"] if s["kind"] == "R")
        bad = "  [parse error]" if not f.get("ok", True) else ""
        out.append(f"  {f['path']}  lines={f['lines']} F={nf} R={nr}{bad}")
    if len(files) > limit:
        out.append(f"  ... and {len(files) - limit} more files")
    return "\n".join(out)


def render_hits(hits: List[Dict], query: str = "") -> str:
    if not hits:
        return f"no hits for {query!r}"
    out = [f"{len(hits)} hit(s) for {query!r}"]
    for h in hits:
        out.append(f"  {h['score']:>3}  {h['path']}  ({', '.join(h['terms'])})")
        for s in h["symbols"]:
            out.append(f"        {s['sig']}  {h['path']}:{s['line']}")
    return "\n".join(out)
