"""`.ftc` bytecode cache tests (ROADMAP30_B #33).

Covers: cache file written + hit skips compile, source/import edits
invalidate, FT_NOCACHE and `ft run --no-cache` disable, corrupt cache
falls back, and cached output is byte-identical to uncached.
"""
from __future__ import annotations

import contextlib
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@contextlib.contextmanager
def _cache_env(cache_dir: Path, nocache: bool = False):
    """Point FT_CACHE_DIR at `cache_dir` and clear FT_NOCACHE."""
    from ft import cache
    saved_dir = os.environ.get("FT_CACHE_DIR")
    saved_nc = os.environ.pop("FT_NOCACHE", None)
    os.environ["FT_CACHE_DIR"] = str(cache_dir)
    cache.set_disabled(False)
    if nocache:
        os.environ["FT_NOCACHE"] = "1"
    try:
        yield cache
    finally:
        cache.set_disabled(False)
        if saved_dir is None:
            os.environ.pop("FT_CACHE_DIR", None)
        else:
            os.environ["FT_CACHE_DIR"] = saved_dir
        if saved_nc is not None:
            os.environ["FT_NOCACHE"] = saved_nc


def _run(path: Path) -> str:
    from ft.api import run_file
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run_file(str(path))
    return buf.getvalue()


def _ftc_files(d: Path) -> list:
    return sorted(d.glob("*.ftc")) if d.is_dir() else []


def test_cache_written_and_hit_skips_compile() -> None:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cdir, proj = td / "cache", td / "proj"
        cdir.mkdir()
        proj.mkdir()
        src = proj / "a.ft"
        src.write_text('F main(){O(6*7)}\n', encoding="utf-8")
        with _cache_env(cdir) as cache:
            out1 = _run(src)
            assert out1 == "42\n"
            assert cache.status() == "miss"
            files = _ftc_files(cdir)
            assert len(files) == 1, files
            # a hit must not touch the compiler
            import ft.api as api
            orig = api.compile_program

            def _boom(*_a, **_k):
                raise AssertionError("compiled on cache hit")

            api.compile_program = _boom
            try:
                out2 = _run(src)
            finally:
                api.compile_program = orig
            assert out2 == "42\n"
            assert cache.status() == "hit"


def test_source_edit_invalidates_cache() -> None:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cdir, proj = td / "cache", td / "proj"
        cdir.mkdir()
        proj.mkdir()
        src = proj / "a.ft"
        src.write_text('F main(){O(1)}\n', encoding="utf-8")
        with _cache_env(cdir) as cache:
            assert _run(src) == "1\n"
            assert cache.status() == "miss"
            src.write_text('F main(){O(2)}\n', encoding="utf-8")
            assert _run(src) == "2\n"
            assert cache.status() == "miss"  # recompiled, not stale hit


def test_import_edit_invalidates_cache() -> None:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cdir, proj = td / "cache", td / "proj"
        cdir.mkdir()
        proj.mkdir()
        (proj / "lib.ft").write_text("F double(x: n) n = x*2\n",
                                     encoding="utf-8")
        entry = proj / "a.ft"
        entry.write_text('I "lib.ft"\nF main(){O(double(21))}\n',
                         encoding="utf-8")
        with _cache_env(cdir) as cache:
            assert _run(entry) == "42\n"
            assert cache.status() == "miss"
            # unchanged entry re-run is a hit (import text already expanded)
            assert _run(entry) == "42\n"
            assert cache.status() == "hit"
            # editing the import changes the expanded text -> miss + new output
            (proj / "lib.ft").write_text("F double(x: n) n = x*3\n",
                                         encoding="utf-8")
            assert _run(entry) == "63\n"
            assert cache.status() == "miss"


def test_nocache_env_disables_cache() -> None:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cdir, proj = td / "cache", td / "proj"
        cdir.mkdir()
        proj.mkdir()
        src = proj / "a.ft"
        src.write_text('F main(){O(5)}\n', encoding="utf-8")
        with _cache_env(cdir, nocache=True) as cache:
            assert _run(src) == "5\n"
            assert cache.status() == "off"
            assert _ftc_files(cdir) == []


def test_corrupt_cache_falls_back_to_compile() -> None:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cdir, proj = td / "cache", td / "proj"
        cdir.mkdir()
        proj.mkdir()
        src = proj / "a.ft"
        src.write_text('F main(){O(9)}\n', encoding="utf-8")
        with _cache_env(cdir) as cache:
            assert _run(src) == "9\n"
            files = _ftc_files(cdir)
            assert len(files) == 1
            files[0].write_bytes(b"not a cache file at all")
            assert _run(src) == "9\n"
            assert cache.status() == "miss"


def test_cached_output_matches_uncached() -> None:
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cdir, proj = td / "cache", td / "proj"
        cdir.mkdir()
        proj.mkdir()
        src = proj / "a.ft"
        src.write_text(
            'F main(){xs=[1,2,3] V x xs {O(x*2)} O(J(Sp("a b c"),"|"))}\n',
            encoding="utf-8")
        with _cache_env(cdir, nocache=True):
            cold = _run(src)
        with _cache_env(cdir):
            assert _run(src) == cold  # miss (writes cache)
            assert _run(src) == cold  # hit
        assert cold == "2\n4\n6\na|b|c\n"


def test_cli_run_no_cache_flag() -> None:
    """`ft run --no-cache f.ft` runs without writing a cache file."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cdir, proj = td / "cache", td / "proj"
        cdir.mkdir()
        proj.mkdir()
        src = proj / "a.ft"
        src.write_text('F main(){O(11)}\n', encoding="utf-8")
        env = dict(os.environ, FT_CACHE_DIR=str(cdir))
        env.pop("FT_NOCACHE", None)
        r = subprocess.run(
            [sys.executable, "-m", "ft", "run", "--no-cache", str(src)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            env=env, timeout=60,
        )
        assert r.returncode == 0, r.stderr
        assert r.stdout.strip() == "11"
        assert _ftc_files(cdir) == []
        # without the flag the cache is written
        r2 = subprocess.run(
            [sys.executable, "-m", "ft", "run", str(src)],
            cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
            env=env, timeout=60,
        )
        assert r2.returncode == 0, r2.stderr
        assert r2.stdout.strip() == "11"
        assert len(_ftc_files(cdir)) == 1


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print(f"PASS {_name}")
    print("all passed")
