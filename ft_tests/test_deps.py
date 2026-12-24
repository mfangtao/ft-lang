"""Tests for ft deps: local path import locking + duplicate dependency detection."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
ENV = {
    **os.environ,
    "PYTHONPATH": str(ROOT),
    "PYTHONIOENCODING": "utf-8",
    "PYTHONUTF8": "1",
}


def ft_cli(*args, cwd=None):
    return subprocess.run(
        [PY, "-m", "ft", *args],
        capture_output=True, text=True, cwd=str(cwd or ROOT),
        encoding="utf-8", errors="replace",
        env=ENV,
    )


def _proj(tmp_path: Path) -> Path:
    """Minimal project: main.ft imports lib.ft which imports deep.ft."""
    p = tmp_path / "proj"
    p.mkdir()
    (p / "deep.ft").write_text("F deep()=1\n", encoding="utf-8")
    (p / "lib.ft").write_text('I "deep.ft"\nF lib()=2\n', encoding="utf-8")
    (p / "main.ft").write_text(
        'I "lib.ft"\nF main(){O(lib()+deep())}\n', encoding="utf-8")
    return p


# ---- collect_imports -------------------------------------------------------

def test_collect_transitive_local_imports(tmp_path):
    from ft.deps import collect_imports
    p = _proj(tmp_path)
    imps = collect_imports(p / "main.ft", p)
    keys = [e["key"] for e in imps]
    assert keys == ["deep.ft", "lib.ft"]  # sorted by from,line — deep first?
    # main imports lib; lib imports deep. Sort is (from, line):
    # lib.ft:1 before main.ft:1 → deep from lib, lib from main
    # Actually: entries are (from=lib, line=1, deep), (from=main, line=1, lib)
    # sorted: lib.ft then main.ft → deep.ft then lib.ft. Yes.
    assert all(e["kind"] == "local" for e in imps)
    assert not any(e.get("missing") for e in imps)


def test_collect_missing_import(tmp_path):
    from ft.deps import collect_imports
    p = tmp_path / "p"
    p.mkdir()
    (p / "main.ft").write_text('I "ghost.ft"\nF main()=0\n', encoding="utf-8")
    imps = collect_imports(p / "main.ft", p)
    assert len(imps) == 1
    assert imps[0]["missing"] is True
    assert imps[0]["raw"] == "ghost.ft"


def test_collect_package_kind(tmp_path):
    from ft.deps import collect_imports
    p = _proj(tmp_path)
    (p / "ft_packages").mkdir()
    (p / "ft_packages" / "math").mkdir()
    (p / "ft_packages" / "math" / "math.ft").write_text(
        "F sq(x)=x*x\n", encoding="utf-8")
    (p / "main.ft").write_text(
        'I "lib.ft"\nI "ft_packages/math/math.ft"\nF main()=0\n',
        encoding="utf-8")
    imps = collect_imports(p / "main.ft", p)
    kinds = {e["key"]: e["kind"] for e in imps}
    assert kinds.get("ft_packages/math/math.ft") == "package"
    assert kinds.get("lib.ft") == "local"


def test_collect_missing_entry(tmp_path):
    from ft.deps import collect_imports
    from ft.errors import FTError
    try:
        collect_imports(tmp_path / "nope.ft", tmp_path)
    except FTError as e:
        assert "entry not found" in str(e)
    else:
        raise AssertionError("missing entry must fail")


# ---- duplicate detection ---------------------------------------------------

def test_duplicate_import_spelling(tmp_path):
    from ft.deps import collect_imports, find_duplicates
    p = tmp_path / "p"
    p.mkdir()
    (p / "lib.ft").write_text("F lib()=1\n", encoding="utf-8")
    # same file via ./lib.ft and lib.ft
    (p / "main.ft").write_text(
        'I "./lib.ft"\nI "lib.ft"\nF main()=0\n', encoding="utf-8")
    imps = collect_imports(p / "main.ft", p)
    dups = find_duplicates(imps, p)
    assert any("duplicate import spelling" in d for d in dups)
    assert any("lib.ft" in d for d in dups)


def test_no_duplicates_clean_project(tmp_path):
    from ft.deps import collect_imports, find_duplicates
    p = _proj(tmp_path)
    imps = collect_imports(p / "main.ft", p)
    assert find_duplicates(imps, p) == []


def test_duplicate_package_name_installed(tmp_path):
    from ft.deps import find_duplicates
    p = tmp_path / "p"
    p.mkdir()
    (p / "main.ft").write_text("F main()=0\n", encoding="utf-8")
    for dirname in ("math", "math-copy"):
        d = p / "ft_packages" / dirname
        d.mkdir(parents=True)
        (d / "ft.pkg").write_text(json.dumps({
            "name": "math", "version": "0.1.0", "entry": "math.ft",
        }), encoding="utf-8")
        (d / "math.ft").write_text("F sq(x)=x*x\n", encoding="utf-8")
    dups = find_duplicates([], p)
    assert any("duplicate package name 'math'" in d for d in dups)


def test_conflicting_version_specs(tmp_path):
    from ft.deps import find_duplicates
    p = tmp_path / "p"
    p.mkdir()
    (p / "main.ft").write_text("F main()=0\n", encoding="utf-8")
    (p / "ft.pkg").write_text(json.dumps({
        "name": "app", "version": "0.1.0", "entry": "main.ft",
        "deps": {"math": "^0.1.0"},
    }), encoding="utf-8")
    # installed package requires different spec for same dep
    pkg = p / "ft_packages" / "other"
    pkg.mkdir(parents=True)
    (pkg / "ft.pkg").write_text(json.dumps({
        "name": "other", "version": "0.1.0", "entry": "other.ft",
        "deps": {"math": "1.2.3"},
    }), encoding="utf-8")
    (pkg / "other.ft").write_text("F o()=0\n", encoding="utf-8")
    dups = find_duplicates([], p)
    assert any("conflicting version specs for 'math'" in d for d in dups)


# ---- lock / check ----------------------------------------------------------

def test_lock_writes_local_imports(tmp_path):
    from ft.deps import lock_local_imports
    p = _proj(tmp_path)
    lm = lock_local_imports(p, p / "main.ft")
    assert set(lm) == {"deep.ft", "lib.ft"}
    assert all("hash" in v and len(v["hash"]) == 64 for v in lm.values())
    lock = json.loads((p / "ft.lock").read_text(encoding="utf-8"))
    assert lock["local_imports"]["lib.ft"]["hash"] == lm["lib.ft"]["hash"]


def test_check_clean_after_lock(tmp_path):
    from ft.deps import check_deps, lock_local_imports
    p = _proj(tmp_path)
    lock_local_imports(p, p / "main.ft")
    assert check_deps(p, p / "main.ft") == []


def test_check_hash_mismatch(tmp_path):
    from ft.deps import check_deps, lock_local_imports
    p = _proj(tmp_path)
    lock_local_imports(p, p / "main.ft")
    (p / "lib.ft").write_text('I "deep.ft"\nF lib()=999\n', encoding="utf-8")
    issues = check_deps(p, p / "main.ft")
    assert any("hash mismatch" in i and "lib.ft" in i for i in issues)


def test_check_unlocked_local_import(tmp_path):
    from ft.deps import check_deps
    p = _proj(tmp_path)
    issues = check_deps(p, p / "main.ft")
    assert any("unlocked local import" in i for i in issues)


def test_check_stale_lock_entry(tmp_path):
    from ft.deps import check_deps, lock_local_imports
    p = _proj(tmp_path)
    lock_local_imports(p, p / "main.ft")
    # drop lib import from main — deep no longer reachable either
    (p / "main.ft").write_text("F main()=0\n", encoding="utf-8")
    issues = check_deps(p, p / "main.ft")
    assert any("stale lock entry" in i for i in issues)


def test_check_missing_import(tmp_path):
    from ft.deps import check_deps
    p = tmp_path / "p"
    p.mkdir()
    (p / "main.ft").write_text('I "ghost.ft"\nF main()=0\n', encoding="utf-8")
    issues = check_deps(p, p / "main.ft")
    assert any("missing import" in i for i in issues)


# ---- CLI -------------------------------------------------------------------

def test_cli_deps_list_and_lock(tmp_path):
    p = _proj(tmp_path)
    r = ft_cli("deps", str(p / "main.ft"), "--dir", str(p), "--list",
               cwd=ROOT)
    assert r.returncode == 0, r.stderr
    assert "lib.ft" in r.stdout
    assert "duplicates: none" in r.stdout

    r2 = ft_cli("deps", str(p / "main.ft"), "--dir", str(p), "--lock",
                cwd=ROOT)
    assert r2.returncode == 0, r2.stderr
    assert "locked 2 local import(s)" in r2.stdout
    assert (p / "ft.lock").is_file()

    r3 = ft_cli("deps", str(p / "main.ft"), "--dir", str(p), cwd=ROOT)
    assert r3.returncode == 0, r3.stdout + r3.stderr


def test_cli_deps_check_fails_on_drift(tmp_path):
    p = _proj(tmp_path)
    r = ft_cli("deps", str(p / "main.ft"), "--dir", str(p), "--lock",
               cwd=ROOT)
    assert r.returncode == 0, r.stderr
    (p / "lib.ft").write_text('I "deep.ft"\nF lib()=changed\n',
                              encoding="utf-8")
    r2 = ft_cli("deps", str(p / "main.ft"), "--dir", str(p), cwd=ROOT)
    assert r2.returncode == 1
    assert "hash mismatch" in r2.stdout


def test_cli_deps_json(tmp_path):
    p = _proj(tmp_path)
    r = ft_cli("deps", str(p / "main.ft"), "--dir", str(p), "--list",
               "--json", cwd=ROOT)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["local"] and "duplicates" in data
    assert data["issues"] == [] or all(
        "missing" in i or "duplicate" in i for i in data["issues"])


def test_cli_deps_missing_entry(tmp_path):
    r = ft_cli("deps", str(tmp_path / "nope.ft"), "--dir", str(tmp_path),
               cwd=ROOT)
    assert r.returncode == 1
    assert "ft error" in (r.stderr + r.stdout)


def test_cli_deps_duplicate_spelling_exit1(tmp_path):
    p = tmp_path / "p"
    p.mkdir()
    (p / "lib.ft").write_text("F lib()=1\n", encoding="utf-8")
    (p / "main.ft").write_text(
        'I "./lib.ft"\nI "lib.ft"\nF main()=0\n', encoding="utf-8")
    r = ft_cli("deps", str(p / "main.ft"), "--dir", str(p), "--list",
               cwd=ROOT)
    assert r.returncode == 1
    assert "duplicate import spelling" in r.stdout


if __name__ == "__main__":
    import tempfile
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if not (name.startswith("test_") and callable(fn)):
            continue
        if "tmp_path" in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
            with tempfile.TemporaryDirectory() as d:
                fn(Path(d))
        else:
            fn()
        print("OK", name)
    print("all passed")
