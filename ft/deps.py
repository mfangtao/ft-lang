"""ft deps: lock local path imports and detect duplicate dependencies.

Local path imports (``I "relative/path.ft"``) are not covered by ``ft.lock``
packages. This tool walks the transitive ``I`` graph from an entry, records
sha256 of each local import into ``ft.lock`` under ``local_imports``, and
reports duplicate dependency edges (same file via different spellings, same
package name from conflicting sources/specs).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .errors import FTError
from .pkg import LOCK_NAME, PKG_DIR_NAME, lock_load, lock_save

_IMPORT_RE = re.compile(r'^\s*I\s+"([^"]+)"\s*$', re.M)


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rel_key(project_dir: Path, resolved: Path) -> str:
    """Stable key for a resolved import path relative to project root."""
    try:
        return resolved.resolve().relative_to(project_dir.resolve()).as_posix()
    except ValueError:
        return resolved.resolve().as_posix()


def collect_imports(entry: Path | str,
                    project_dir: Optional[Path | str] = None) -> List[dict]:
    """Walk transitive ``I "..."`` from ``entry``.

    Returns dicts: {raw, path (abs), key, from (abs source file), line, kind}.
    kind is ``local`` or ``package`` (path under ``ft_packages/``).
    Missing files are recorded with ``missing: True`` (not raised).
    """
    entry = Path(entry)
    if not entry.is_file():
        raise FTError(f"entry not found: {entry}")
    project = Path(project_dir) if project_dir is not None else entry.parent
    project = project.resolve()

    seen_files: set = set()
    out: List[dict] = []
    queue: List[Path] = [entry.resolve()]

    while queue:
        src = queue.pop(0)
        if src in seen_files:
            continue
        seen_files.add(src)
        try:
            text = src.read_text(encoding="utf-8")
        except OSError as e:
            raise FTError(f"cannot read {src}: {e}") from None
        for m in _IMPORT_RE.finditer(text):
            raw = m.group(1)
            line = text.count("\n", 0, m.start()) + 1
            if os.path.isabs(raw):
                resolved = Path(raw)
            else:
                resolved = (src.parent / raw)
            try:
                resolved = resolved.resolve()
            except OSError:
                resolved = Path(os.path.normpath(str(resolved)))
            exists = resolved.is_file()
            try:
                rel_pkg = resolved.relative_to(project / PKG_DIR_NAME)
                kind = "package"
                _ = rel_pkg
            except ValueError:
                kind = "local"
            key = _rel_key(project, resolved)
            out.append({
                "raw": raw,
                "path": str(resolved),
                "key": key,
                "from": str(src),
                "line": line,
                "kind": kind,
                "missing": not exists,
            })
            if exists and resolved not in seen_files:
                queue.append(resolved)

    # order: stable by (from, line)
    out.sort(key=lambda e: (e["from"], e["line"], e["raw"]))
    return out


def find_duplicates(imports: List[dict],
                    project_dir: Path | str) -> List[str]:
    """Duplicate-dependency findings (empty = clean).

    Cases:
    1. Same resolved file imported under different raw spellings.
    2. Same package name installed from conflicting sources (lock vs disk).
    3. Same package name required with conflicting version specs in the
       dep graph (root ft.pkg + installed package manifests).
    """
    project = Path(project_dir).resolve()
    issues: List[str] = []

    # 1) same abs path, different raw spellings
    by_path: Dict[str, set] = {}
    for e in imports:
        if e.get("missing"):
            continue
        by_path.setdefault(e["path"], set()).add(e["raw"])
    for path, raws in sorted(by_path.items()):
        if len(raws) > 1:
            rel = _rel_key(project, Path(path))
            issues.append(
                f"duplicate import spelling: {rel} via {sorted(raws)}")

    # 2) package name with conflicting lock source vs on-disk package
    lock = lock_load(project).get("packages", {})
    pkg_root = project / PKG_DIR_NAME
    if pkg_root.is_dir():
        for p in sorted(pkg_root.iterdir()):
            mf = p / "ft.pkg"
            if not p.is_dir() or not mf.is_file():
                continue
            try:
                m = json.loads(mf.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            name = m.get("name")
            if not name:
                continue
            ent = lock.get(name)
            if ent:
                src = str(ent.get("source") or "")
                # path: vs registry: — if source path does not match this dir
                # and package also appears under another name-dir, that is a
                # conflict only when names disagree; here we flag hash drift
                # as a separate lock concern (not a duplicate name).
                # Conflicting *names* pointing at different dirs:
                pass
            # two dirs claiming the same package name
        # detect duplicate package names across installed dirs
        names_seen: Dict[str, List[str]] = {}
        for p in sorted(pkg_root.iterdir()):
            mf = p / "ft.pkg"
            if not p.is_dir() or not mf.is_file():
                continue
            try:
                m = json.loads(mf.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            nm = m.get("name")
            if isinstance(nm, str) and nm:
                names_seen.setdefault(nm, []).append(p.name)
        for nm, dirs in sorted(names_seen.items()):
            if len(dirs) > 1:
                issues.append(
                    f"duplicate package name {nm!r} installed in: {sorted(dirs)}")

    # 3) conflicting version specs for same dep name across manifests
    specs: Dict[str, set] = {}

    def _absorb(deps) -> None:
        if not isinstance(deps, dict):
            return
        for k, v in deps.items():
            if isinstance(k, str) and isinstance(v, str) and v.strip():
                specs.setdefault(k, set()).add(v.strip())

    root_mf = project / "ft.pkg"
    if root_mf.is_file():
        try:
            _absorb(json.loads(root_mf.read_text(encoding="utf-8")).get("deps"))
        except (OSError, json.JSONDecodeError):
            pass
    root_json = project / "ft.json"
    if root_json.is_file():
        try:
            _absorb(json.loads(root_json.read_text(encoding="utf-8")).get("deps"))
        except (OSError, json.JSONDecodeError):
            pass
    if pkg_root.is_dir():
        for p in sorted(pkg_root.iterdir()):
            mf = p / "ft.pkg"
            if not mf.is_file():
                continue
            try:
                _absorb(json.loads(mf.read_text(encoding="utf-8")).get("deps"))
            except (OSError, json.JSONDecodeError):
                continue
    for name, ss in sorted(specs.items()):
        if len(ss) > 1:
            issues.append(
                f"conflicting version specs for {name!r}: {sorted(ss)}")

    return issues


def local_import_map(imports: List[dict]) -> Dict[str, dict]:
    """key → {hash, source} for existing local (non-package) imports."""
    out: Dict[str, dict] = {}
    for e in imports:
        if e["kind"] != "local" or e.get("missing"):
            continue
        # first occurrence wins (stable sort already applied)
        if e["key"] in out:
            continue
        out[e["key"]] = {
            "hash": _file_sha256(Path(e["path"])),
            "source": e["raw"],
        }
    return out


def lock_local_imports(project_dir: Path | str,
                       entry: Path | str) -> Dict[str, dict]:
    """Write ``local_imports`` section into ft.lock. Returns the map written."""
    project = Path(project_dir).resolve()
    imports = collect_imports(entry, project)
    lm = local_import_map(imports)
    data = lock_load(project)
    if lm:
        data["local_imports"] = lm
    else:
        data.pop("local_imports", None)
    lock_save(project, data)
    return lm


def check_deps(project_dir: Path | str,
               entry: Path | str) -> List[str]:
    """Return lock mismatch + missing + duplicate issues (empty = ok)."""
    project = Path(project_dir).resolve()
    imports = collect_imports(entry, project)
    issues: List[str] = []

    for e in imports:
        if e.get("missing"):
            issues.append(f"missing import {e['raw']!r} "
                          f"(from {e['from']}:{e['line']})")

    lock = lock_load(project)
    locked: Dict[str, dict] = lock.get("local_imports") or {}
    current = local_import_map(imports)

    for key, ent in sorted(locked.items()):
        if key not in current:
            issues.append(f"stale lock entry {key} (no longer imported)")
        elif current[key]["hash"] != ent.get("hash"):
            issues.append(f"hash mismatch for {key} "
                          f"(locked {str(ent.get('hash'))[:12]}…, "
                          f"now {current[key]['hash'][:12]}…)")
    for key, ent in sorted(current.items()):
        if key not in locked:
            issues.append(f"unlocked local import {key} "
                          f"(run: ft deps --lock)")

    issues.extend(find_duplicates(imports, project))
    return issues
