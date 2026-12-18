"""FT package manager: ft.pkg manifests, local registry, ft.lock.

Layout conventions
------------------
- Package dir holds ``ft.pkg`` (JSON manifest) + ``.ft`` sources.
- Registry: ``<registry>/<name>/<version>/`` mirrors a package dir.
- Installed: ``<project>/ft_packages/<name>/`` + ``<project>/ft.lock``.
- Sibling imports (``I "../<dep>/<entry>"``) work in both layouts because
  installed packages sit side by side under ``ft_packages/``.

Manifest spec: ft_docs/PKG.md.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .errors import FTError
from .version import __version__ as FT_VERSION

MANIFEST_NAME = "ft.pkg"
LOCK_NAME = "ft.lock"
PKG_DIR_NAME = "ft_packages"
DEFAULT_REGISTRY = "ft_registry"

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
_VER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")

# fields users may put in ft.pkg
KNOWN_FIELDS = ("name", "version", "entry", "license", "description", "deps",
                "ft_version")


# ---- semver subset (item 403) ----------------------------------------------

def parse_version(s: str) -> Tuple[int, int, int]:
    """Parse strict ``MAJOR.MINOR.PATCH``. Raises FTError on bad input."""
    m = _VER_RE.match((s or "").strip())
    if not m:
        raise FTError(f"bad version {s!r} (want MAJOR.MINOR.PATCH)")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _spec_is_path(value: str) -> bool:
    """True when a deps value is a file path, not a version spec."""
    v = (value or "").strip()
    if not v:
        return False
    return not (v[0].isdigit() or v[0] in "^~*")


def match_spec(spec: str, version: str) -> bool:
    """Semver subset: ``*`` any · ``1.2.3`` exact · ``^1.2.3`` caret · ``~1.2.3``.

    Caret keeps the leftmost non-zero component: ^1.2.3 → [1.2.3, 2.0.0),
    ^0.2.3 → [0.2.3, 0.3.0), ^0.0.3 → [0.0.3, 0.0.4).
    Tilde keeps major.minor: ~1.2.3 → [1.2.3, 1.3.0).
    """
    s = (spec or "*").strip()
    if s in ("*", "any", "latest"):
        return True
    ver = parse_version(version)
    if s[0] == "^":
        base = parse_version(s[1:])
        if ver < base:
            return False
        if base[0] > 0:
            return ver[0] == base[0]
        if base[1] > 0:
            return ver[:2] == base[:2]
        return ver == base
    if s[0] == "~":
        base = parse_version(s[1:])
        return base <= ver < (base[0], base[1] + 1, 0)
    return ver == parse_version(s)


def best_match(spec: str, versions: List[str]) -> Optional[str]:
    """Highest version in ``versions`` satisfying ``spec``, else None."""
    ok = [v for v in versions if match_spec(spec, v)]
    if not ok:
        return None
    return max(ok, key=parse_version)


# ---- manifest ---------------------------------------------------------------

def load_manifest(pkg_dir: Path | str) -> dict:
    """Load + validate ``ft.pkg`` from ``pkg_dir``. Returns the raw dict."""
    pkg_dir = Path(pkg_dir)
    path = pkg_dir / MANIFEST_NAME
    if not path.is_file():
        raise FTError(f"no {MANIFEST_NAME} in {pkg_dir}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise FTError(f"{MANIFEST_NAME} is not valid JSON: {e}") from None
    errors = validate_manifest(data, pkg_dir)
    if errors:
        raise FTError(f"{MANIFEST_NAME}: " + "; ".join(errors))
    return data


def validate_manifest(data, pkg_dir: Optional[Path] = None) -> List[str]:
    """Return a list of problems (empty = valid)."""
    errs: List[str] = []
    if not isinstance(data, dict):
        return ["manifest must be a JSON object"]
    name = data.get("name")
    if not isinstance(name, str) or not _NAME_RE.match(name):
        errs.append(f"bad name {name!r} (want {_NAME_RE.pattern})")
    try:
        parse_version(data.get("version", ""))
    except FTError as e:
        errs.append(str(e))
    entry = data.get("entry")
    if not isinstance(entry, str) or not entry.endswith(".ft"):
        errs.append(f"bad entry {entry!r} (want a .ft path)")
    elif pkg_dir is not None and not (Path(pkg_dir) / entry).is_file():
        errs.append(f"entry {entry!r} not found under {pkg_dir}")
    deps = data.get("deps", {})
    if not isinstance(deps, dict):
        errs.append("deps must be an object {name: spec-or-path}")
    else:
        for k, v in deps.items():
            if not _NAME_RE.match(str(k)):
                errs.append(f"bad dep name {k!r}")
            if not isinstance(v, str) or not v.strip():
                errs.append(f"dep {k!r} needs a version spec or path")
            elif not _spec_is_path(v):
                try:
                    if v.strip() not in ("*", "any", "latest"):
                        spec = v.strip()
                        parse_version(spec[1:] if spec[0] in "^~" else spec)
                except FTError:
                    errs.append(f"dep {k!r} has bad version spec {v!r}")
    for field in ("license", "description", "ft_version"):
        if field in data and not isinstance(data[field], str):
            errs.append(f"{field} must be a string")
    return errs


def make_manifest(name: str, entry: str = "main.ft", version: str = "0.1.0",
                  license_: str = "MIT", description: str = "",
                  deps: Optional[Dict[str, str]] = None) -> dict:
    return {
        "name": name,
        "version": version,
        "entry": entry,
        "license": license_,
        "description": description,
        "deps": deps or {},
        "ft_version": FT_VERSION,
    }


# ---- content hash (ft.lock) -------------------------------------------------

def package_hash(pkg_dir: Path | str) -> str:
    """sha256 over ft.pkg + every .ft file (sorted relpath, path+bytes)."""
    pkg_dir = Path(pkg_dir)
    h = hashlib.sha256()
    for p in sorted(pkg_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(pkg_dir).as_posix()
        if rel == MANIFEST_NAME or p.suffix == ".ft":
            h.update(rel.encode("utf-8"))
            h.update(b"\0")
            h.update(p.read_bytes())
            h.update(b"\0")
    return h.hexdigest()


def copy_package(src: Path, dst: Path) -> None:
    """Copy ft.pkg + .ft tree from src to dst (fresh)."""
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    shutil.copy2(src / MANIFEST_NAME, dst / MANIFEST_NAME)
    for p in sorted(src.rglob("*.ft")):
        if p.is_file():
            rel = p.relative_to(src)
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst / rel)


# ---- registry ---------------------------------------------------------------

def registry_versions(registry: Path | str, name: str) -> List[str]:
    root = Path(registry) / name
    if not root.is_dir():
        return []
    return [p.name for p in root.iterdir()
            if p.is_dir() and (p / MANIFEST_NAME).is_file()]


def publish(pkg_dir: Path | str, registry: Path | str) -> Tuple[str, str]:
    """Copy package into ``<registry>/<name>/<version>/``. Returns (name, version)."""
    pkg_dir = Path(pkg_dir)
    m = load_manifest(pkg_dir)
    name, version = m["name"], m["version"]
    parse_version(version)  # strict, already validated but keep explicit
    dst = Path(registry) / name / version
    copy_package(pkg_dir, dst)
    return name, version


def resolve_in_registry(registry: Path | str, name: str,
                        spec: str = "*") -> Path:
    """Path of the best registry copy of ``name`` matching ``spec``."""
    versions = registry_versions(registry, name)
    best = best_match(spec, versions)
    if best is None:
        raise FTError(
            f"package {name!r} matching {spec!r} not found in registry "
            f"{registry} (have: {versions or 'none'})")
    return Path(registry) / name / best


# ---- ft.lock ----------------------------------------------------------------

def lock_load(project_dir: Path | str) -> dict:
    path = Path(project_dir) / LOCK_NAME
    if not path.is_file():
        return {"lock_version": 1, "packages": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise FTError(f"{LOCK_NAME} is not valid JSON: {e}") from None
    if not isinstance(data, dict) or not isinstance(data.get("packages"), dict):
        raise FTError(f"{LOCK_NAME} must be {{\"lock_version\": 1, \"packages\": {{...}}}}")
    return data


def lock_save(project_dir: Path | str, data: dict) -> Path:
    path = Path(project_dir) / LOCK_NAME
    text = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def lock_record(project_dir: Path | str, name: str, version: str,
                source: str, digest: str) -> None:
    data = lock_load(project_dir)
    data.setdefault("packages", {})[name] = {
        "version": version,
        "source": source,
        "hash": digest,
    }
    lock_save(project_dir, data)


# ---- install ----------------------------------------------------------------

def install(name: str, registry: Path | str, project_dir: Path | str,
            spec: str = "*", path: Optional[Path | str] = None,
            _seen: Optional[set] = None) -> List[str]:
    """Install ``name`` (registry match, or ``path`` package) into
    ``<project>/ft_packages/<name>`` and record ``ft.lock``.

    Recurses into manifest deps: version specs resolve in the registry;
    path deps copy from the path (local install) or fall back to the registry
    by dep name (registry install). Returns installed names in order.
    """
    project_dir = Path(project_dir)
    seen = _seen if _seen is not None else set()
    if name in seen:
        return []
    seen.add(name)

    if path is not None:
        src = Path(path)
        source = f"path:{src}"
    else:
        src = resolve_in_registry(registry, name, spec)
        source = f"registry:{registry}"

    m = load_manifest(src)
    if m["name"] != name:
        raise FTError(f"package name mismatch: manifest says {m['name']!r}, want {name!r}")

    dst = project_dir / PKG_DIR_NAME / name
    copy_package(src, dst)
    digest = package_hash(dst)
    lock_record(project_dir, name, m["version"], source, digest)
    installed = [name]

    for dep, dep_spec in (m.get("deps") or {}).items():
        if _spec_is_path(dep_spec):
            if path is not None:
                dep_path = (src / dep_spec).resolve()
                if not (dep_path / MANIFEST_NAME).is_file():
                    raise FTError(f"{name}: path dep {dep!r} -> {dep_spec} has no {MANIFEST_NAME}")
                installed += install(dep, registry, project_dir,
                                     path=dep_path, _seen=seen)
            else:
                installed += install(dep, registry, project_dir,
                                     spec="*", _seen=seen)
        else:
            installed += install(dep, registry, project_dir,
                                 spec=dep_spec, _seen=seen)
    return installed


def installed_packages(project_dir: Path | str) -> List[dict]:
    """Summaries of ``<project>/ft_packages/*`` (name, version, hash, locked)."""
    root = Path(project_dir) / PKG_DIR_NAME
    lock = lock_load(project_dir).get("packages", {})
    out: List[dict] = []
    if not root.is_dir():
        return out
    for p in sorted(root.iterdir()):
        if not p.is_dir() or not (p / MANIFEST_NAME).is_file():
            continue
        m = load_manifest(p)
        ent = lock.get(m["name"], {})
        out.append({
            "name": m["name"],
            "version": m["version"],
            "hash": package_hash(p),
            "locked": bool(ent),
            "lock_version": ent.get("version"),
            "source": ent.get("source"),
        })
    return out
