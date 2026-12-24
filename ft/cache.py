""".ftc bytecode cache: skip parse+compile on repeat runs of unchanged sources.

Key = sha256(CACHE_VERSION + FT version + compiler-pipeline source hashes +
Python minor + expanded source text), so edits to the source, its `I`
imports, the FT version, or the lexer/parser/compiler all invalidate.
Stored under the user cache dir (`FT_CACHE_DIR` overrides); `FT_NOCACHE=1`
or `ft run --no-cache` disables. Load/save are best-effort: any failure
falls back to a normal compile.
"""
from __future__ import annotations

import hashlib
import os
import pickle
import sys
import tempfile
from typing import Any, Optional

_MAGIC = b"FTC1"
CACHE_VERSION = "ftc-v1"
_DIGEST_LEN = 32

# Files whose bytes are folded into every key: a change to any of them may
# change the bytecode produced for identical source text.
_PIPELINE = ("lexer.py", "parser.py", "ast.py", "compiler.py",
             "optimize.py", "opcodes.py", "version.py")

_disabled = False
_status = ""  # last run_file outcome: "hit" | "miss" | "off"
_pipeline_hash: Optional[str] = None


def set_disabled(v: bool = True) -> None:
    """Process-wide off switch (wired to `ft run --no-cache`)."""
    global _disabled
    _disabled = v


def enabled() -> bool:
    if _disabled:
        return False
    return not os.environ.get("FT_NOCACHE")


def note(status: str) -> None:
    global _status
    _status = status


def status() -> str:
    """Cache outcome of the most recent run_file call (hit/miss/off)."""
    return _status


def cache_dir() -> str:
    override = os.environ.get("FT_CACHE_DIR")
    if override:
        return override
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.join(
            os.path.expanduser("~"), "AppData", "Local")
        return os.path.join(base, "ft", "cache")
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(
        os.path.expanduser("~"), ".cache")
    return os.path.join(base, "ft")


def _pipeline_src_hash() -> str:
    global _pipeline_hash
    if _pipeline_hash is None:
        h = hashlib.sha256()
        pkg = os.path.dirname(os.path.abspath(__file__))
        for name in _PIPELINE:
            h.update(name.encode("utf-8"))
            try:
                with open(os.path.join(pkg, name), "rb") as f:
                    h.update(f.read())
            except OSError:
                h.update(b"?")
        _pipeline_hash = h.hexdigest()
    return _pipeline_hash


def key_for(expanded_src: str) -> str:
    from .version import __version__
    h = hashlib.sha256()
    h.update(CACHE_VERSION.encode("utf-8"))
    h.update(__version__.encode("utf-8"))
    h.update(_pipeline_src_hash().encode("utf-8"))
    h.update(f"{sys.version_info[0]}.{sys.version_info[1]}".encode("utf-8"))
    h.update(expanded_src.encode("utf-8"))
    return h.hexdigest()


def _path(key: str) -> str:
    return os.path.join(cache_dir(), key + ".ftc")


def load(key: str) -> Any:
    """Return the cached Module, or None on miss/corruption/disabled."""
    try:
        with open(_path(key), "rb") as f:
            data = f.read()
    except OSError:
        return None
    if not data.startswith(_MAGIC) or len(data) < len(_MAGIC) + _DIGEST_LEN:
        return None
    digest = data[len(_MAGIC):len(_MAGIC) + _DIGEST_LEN]
    payload = data[len(_MAGIC) + _DIGEST_LEN:]
    if hashlib.sha256(payload).digest() != digest:
        return None
    try:
        mod = pickle.loads(payload)
    except Exception:
        return None
    if not getattr(mod, "protos", None) or not hasattr(mod, "records"):
        return None
    return mod


def save(key: str, mod: Any) -> None:
    """Atomically persist the Module; never raises (cache is best-effort)."""
    try:
        payload = pickle.dumps(mod, protocol=4)
        d = cache_dir()
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(_MAGIC + hashlib.sha256(payload).digest() + payload)
            os.replace(tmp, _path(key))
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        _prune(d)
    except Exception:
        pass


def _prune(d: str, keep: int = 1000) -> None:
    """Drop the oldest half when the dir grows past `keep` entries."""
    try:
        names = [n for n in os.listdir(d) if n.endswith(".ftc")]
        if len(names) <= keep:
            return
        names.sort(key=lambda n: os.path.getmtime(os.path.join(d, n)))
        for n in names[:len(names) // 2]:
            try:
                os.unlink(os.path.join(d, n))
            except OSError:
                pass
    except OSError:
        pass
