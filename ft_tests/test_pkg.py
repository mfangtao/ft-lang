"""Tests for the FT package manager: ft.pkg manifest, registry, ft.lock, CLI."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
ENV = {**os.environ, "PYTHONPATH": str(ROOT)}


def ft_cli(*args, cwd=None):
    return subprocess.run(
        [PY, "-m", "ft", *args],
        capture_output=True, text=True, cwd=str(cwd or ROOT), encoding="utf-8",
        env=ENV,
    )


# ---- manifest validation (item 401) ----------------------------------------

def test_manifest_valid_load(tmp_path):
    from ft.pkg import load_manifest
    (tmp_path / "ft.pkg").write_text(json.dumps({
        "name": "demo", "version": "1.2.3", "entry": "main.ft",
        "license": "MIT", "description": "d", "deps": {}, "ft_version": "1.3.1",
    }), encoding="utf-8")
    (tmp_path / "main.ft").write_text("F main()=O(1)\n", encoding="utf-8")
    m = load_manifest(tmp_path)
    assert m["name"] == "demo"
    assert m["version"] == "1.2.3"


def test_manifest_missing_fields(tmp_path):
    from ft.pkg import FTError, load_manifest
    (tmp_path / "ft.pkg").write_text("{}\n", encoding="utf-8")
    try:
        load_manifest(tmp_path)
    except FTError as e:
        msg = str(e)
        assert "name" in msg and "version" in msg and "entry" in msg
    else:
        raise AssertionError("empty manifest must fail")


def test_manifest_bad_version(tmp_path):
    from ft.pkg import FTError, load_manifest
    (tmp_path / "ft.pkg").write_text(json.dumps(
        {"name": "x", "version": "1.2", "entry": "main.ft"}), encoding="utf-8")
    (tmp_path / "main.ft").write_text("F main()=O(1)\n", encoding="utf-8")
    try:
        load_manifest(tmp_path)
    except FTError as e:
        assert "version" in str(e)
    else:
        raise AssertionError("bad version must fail")


def test_manifest_entry_must_exist(tmp_path):
    from ft.pkg import FTError, load_manifest
    (tmp_path / "ft.pkg").write_text(json.dumps(
        {"name": "x", "version": "0.1.0", "entry": "ghost.ft"}), encoding="utf-8")
    try:
        load_manifest(tmp_path)
    except FTError as e:
        assert "ghost.ft" in str(e)
    else:
        raise AssertionError("missing entry must fail")


def test_manifest_no_file(tmp_path):
    from ft.pkg import FTError, load_manifest
    try:
        load_manifest(tmp_path)
    except FTError as e:
        assert "ft.pkg" in str(e)
    else:
        raise AssertionError("missing ft.pkg must fail")


# ---- semver subset (item 403) ----------------------------------------------

def test_semver_parse_and_match():
    from ft.pkg import match_spec, parse_version
    assert parse_version("0.1.0") == (0, 1, 0)
    assert parse_version("10.20.30") == (10, 20, 30)
    assert match_spec("*", "9.9.9")
    assert match_spec("1.2.3", "1.2.3")
    assert not match_spec("1.2.3", "1.2.4")
    assert match_spec("^1.2.3", "1.9.0")
    assert not match_spec("^1.2.3", "2.0.0")
    assert not match_spec("^1.2.3", "1.2.2")
    assert match_spec("^0.1.0", "0.1.7")
    assert not match_spec("^0.1.0", "0.2.0")
    assert match_spec("~1.2.3", "1.2.9")
    assert not match_spec("~1.2.3", "1.3.0")


def test_semver_bad_spec():
    from ft.pkg import FTError, match_spec
    try:
        match_spec("1.2", "1.2.0")
    except FTError:
        pass
    else:
        raise AssertionError("bad spec must raise")


def test_best_match_picks_highest():
    from ft.pkg import best_match
    vs = ["0.1.0", "0.1.2", "0.2.0", "1.0.0"]
    assert best_match("*", vs) == "1.0.0"
    assert best_match("^0.1.0", vs) == "0.1.2"
    assert best_match("0.2.0", vs) == "0.2.0"
    assert best_match("^9.0.0", vs) is None


# ---- package hash ----------------------------------------------------------

def test_package_hash_stable_and_sensitive(tmp_path):
    from ft.pkg import make_manifest, package_hash
    import json as _json
    (tmp_path / "ft.pkg").write_text(_json.dumps(
        make_manifest("h", entry="main.ft")), encoding="utf-8")
    (tmp_path / "main.ft").write_text("F main()=O(1)\n", encoding="utf-8")
    h1 = package_hash(tmp_path)
    assert h1 == package_hash(tmp_path)
    (tmp_path / "main.ft").write_text("F main()=O(2)\n", encoding="utf-8")
    assert package_hash(tmp_path) != h1


# ---- ft pkg init (item 402) ------------------------------------------------

def test_pkg_init_scaffold(tmp_path):
    r = ft_cli("pkg", "init", "mypkg", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    root = tmp_path / "mypkg"
    data = json.loads((root / "ft.pkg").read_text(encoding="utf-8"))
    assert data["name"] == "mypkg"
    assert data["entry"] == "main.ft"
    assert data["version"] == "0.1.0"
    assert "ft_version" in data
    assert (root / "main.ft").is_file()
    assert (root / "main_test.ft").is_file()
    rt = ft_cli("test", ".", cwd=root)
    assert rt.returncode == 0, rt.stdout + rt.stderr
    assert "1 passed" in rt.stdout


def test_pkg_init_refuses_existing(tmp_path):
    (tmp_path / "ft.pkg").write_text("{}\n", encoding="utf-8")
    r = ft_cli("pkg", "init", ".", cwd=tmp_path)
    assert r.returncode == 1
    assert "already exists" in r.stderr


def test_pkg_init_custom_entry(tmp_path):
    r = ft_cli("pkg", "init", "p", "--entry", "lib.ft", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    root = tmp_path / "p"
    data = json.loads((root / "ft.pkg").read_text(encoding="utf-8"))
    assert data["entry"] == "lib.ft"
    assert (root / "lib.ft").is_file()
    assert (root / "lib_test.ft").is_file()


# ---- publish → registry layout (item 402) ----------------------------------

def test_publish_registry_layout(tmp_path):
    ft_cli("pkg", "init", "demo", cwd=tmp_path)
    reg = tmp_path / "reg"
    r = ft_cli("pkg", "publish", str(tmp_path / "demo"), "--registry", str(reg),
               cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    pkg = reg / "demo" / "0.1.0"
    assert (pkg / "ft.pkg").is_file()
    assert (pkg / "main.ft").is_file()


def test_publish_needs_registry(tmp_path):
    ft_cli("pkg", "init", "demo", cwd=tmp_path)
    r = ft_cli("pkg", "publish", str(tmp_path / "demo"), cwd=tmp_path)
    assert r.returncode == 1
    assert "--registry" in r.stderr


def test_publish_invalid_manifest(tmp_path):
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / "ft.pkg").write_text("{}\n", encoding="utf-8")
    r = ft_cli("pkg", "publish", str(tmp_path / "bad"),
               "--registry", str(tmp_path / "reg"), cwd=tmp_path)
    assert r.returncode == 1


# ---- install + ft.lock (items 400/402) -------------------------------------

def test_install_records_lock(tmp_path):
    ft_cli("pkg", "init", "demo", cwd=tmp_path)
    reg = tmp_path / "reg"
    ft_cli("pkg", "publish", str(tmp_path / "demo"), "--registry", str(reg),
           cwd=tmp_path)
    proj = tmp_path / "proj"
    proj.mkdir()
    r = ft_cli("pkg", "install", "demo", "--registry", str(reg), cwd=proj)
    assert r.returncode == 0, r.stderr
    assert (proj / "ft_packages" / "demo" / "ft.pkg").is_file()
    assert (proj / "ft_packages" / "demo" / "main.ft").is_file()
    lock = json.loads((proj / "ft.lock").read_text(encoding="utf-8"))
    assert lock["lock_version"] == 1
    ent = lock["packages"]["demo"]
    assert ent["version"] == "0.1.0"
    assert ent["source"].startswith("registry:")
    assert len(ent["hash"]) == 64  # sha256 hex


def test_install_missing_package(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    r = ft_cli("pkg", "install", "nope", "--registry", str(tmp_path / "reg"),
               cwd=proj)
    assert r.returncode == 1
    assert "nope" in r.stderr


def test_install_version_spec(tmp_path):
    """Two registry versions: spec ^0.1.0 must pick 0.1.2, not 0.2.0."""
    for v in ("0.1.0", "0.1.2", "0.2.0"):
        d = tmp_path / "src" / "demo"
        d.mkdir(parents=True, exist_ok=True)
        (d / "ft.pkg").write_text(json.dumps({
            "name": "demo", "version": v, "entry": "main.ft",
            "license": "MIT", "description": "", "deps": {}, "ft_version": "1.3.1",
        }), encoding="utf-8")
        (d / "main.ft").write_text("F main()=O(1)\n", encoding="utf-8")
        ft_cli("pkg", "publish", str(d), "--registry", str(tmp_path / "reg"),
               cwd=tmp_path)
    proj = tmp_path / "proj"
    proj.mkdir()
    r = ft_cli("pkg", "install", "demo", "--version", "^0.1.0",
               "--registry", str(tmp_path / "reg"), cwd=proj)
    assert r.returncode == 0, r.stderr
    m = json.loads((proj / "ft_packages" / "demo" / "ft.pkg").read_text(encoding="utf-8"))
    assert m["version"] == "0.1.2"


# ---- path deps (item 404) --------------------------------------------------

def _make_pkg(root: Path, name: str, version="0.1.0", deps=None, entry_src=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "ft.pkg").write_text(json.dumps({
        "name": name, "version": version, "entry": "main.ft",
        "license": "MIT", "description": "", "deps": deps or {},
        "ft_version": "1.3.1",
    }), encoding="utf-8")
    (root / "main.ft").write_text(entry_src or "F f()=0\n", encoding="utf-8")


def test_install_path_dep(tmp_path):
    """A path dep installs alongside and is recorded in ft.lock."""
    _make_pkg(tmp_path / "lib", "lib")
    _make_pkg(tmp_path / "app", "app", deps={"lib": "../lib"})
    proj = tmp_path / "proj"
    proj.mkdir()
    r = ft_cli("pkg", "install", "app", "--path", str(tmp_path / "app"),
               "--registry", str(tmp_path / "reg"), cwd=proj)
    assert r.returncode == 0, r.stderr
    assert (proj / "ft_packages" / "app" / "ft.pkg").is_file()
    assert (proj / "ft_packages" / "lib" / "ft.pkg").is_file()
    lock = json.loads((proj / "ft.lock").read_text(encoding="utf-8"))
    assert set(lock["packages"]) == {"app", "lib"}
    assert lock["packages"]["lib"]["source"].startswith("path:")


def test_install_registry_path_dep_falls_back_to_registry(tmp_path):
    """Registry install resolves a path dep by dep name from the registry."""
    _make_pkg(tmp_path / "src" / "lib", "lib")
    _make_pkg(tmp_path / "src" / "app", "app", deps={"lib": "../lib"})
    reg = tmp_path / "reg"
    ft_cli("pkg", "publish", str(tmp_path / "src" / "lib"),
           "--registry", str(reg), cwd=tmp_path)
    ft_cli("pkg", "publish", str(tmp_path / "src" / "app"),
           "--registry", str(reg), cwd=tmp_path)
    proj = tmp_path / "proj"
    proj.mkdir()
    r = ft_cli("pkg", "install", "app", "--registry", str(reg), cwd=proj)
    assert r.returncode == 0, r.stderr
    assert (proj / "ft_packages" / "lib" / "ft.pkg").is_file()
    lock = json.loads((proj / "ft.lock").read_text(encoding="utf-8"))
    assert lock["packages"]["lib"]["source"].startswith("registry:")


def test_install_version_dep_recursive(tmp_path):
    """Version specs in deps resolve recursively from the registry."""
    _make_pkg(tmp_path / "src" / "lib", "lib", version="0.1.5")
    _make_pkg(tmp_path / "src" / "app", "app", deps={"lib": "^0.1.0"})
    reg = tmp_path / "reg"
    ft_cli("pkg", "publish", str(tmp_path / "src" / "lib"),
           "--registry", str(reg), cwd=tmp_path)
    ft_cli("pkg", "publish", str(tmp_path / "src" / "app"),
           "--registry", str(reg), cwd=tmp_path)
    proj = tmp_path / "proj"
    proj.mkdir()
    r = ft_cli("pkg", "install", "app", "--registry", str(reg), cwd=proj)
    assert r.returncode == 0, r.stderr
    lock = json.loads((proj / "ft.lock").read_text(encoding="utf-8"))
    assert lock["packages"]["lib"]["version"] == "0.1.5"


# ---- list ------------------------------------------------------------------

def test_pkg_list(tmp_path):
    ft_cli("pkg", "init", "demo", cwd=tmp_path)
    reg = tmp_path / "reg"
    ft_cli("pkg", "publish", str(tmp_path / "demo"), "--registry", str(reg),
           cwd=tmp_path)
    proj = tmp_path / "proj"
    proj.mkdir()
    empty = ft_cli("pkg", "list", cwd=proj)
    assert empty.returncode == 0
    assert "no packages" in empty.stdout
    ft_cli("pkg", "install", "demo", "--registry", str(reg), cwd=proj)
    r = ft_cli("pkg", "list", cwd=proj)
    assert r.returncode == 0, r.stderr
    assert "demo" in r.stdout
    assert "0.1.0" in r.stdout
    assert "locked" in r.stdout


# ---- ft build --pkg (item 405) ---------------------------------------------

def test_build_pkg(tmp_path):
    ft_cli("pkg", "init", "demo", cwd=tmp_path)
    r = ft_cli("build", "--pkg", str(tmp_path / "demo"), cwd=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[pkg] demo 0.1.0" in r.stdout
    assert (tmp_path / "demo" / "main.js").is_file()


def test_build_pkg_check_fails(tmp_path):
    _make_pkg(tmp_path / "bad", "bad",
              entry_src="F main(){O(nope)}\n")
    r = ft_cli("build", "--pkg", str(tmp_path / "bad"), cwd=tmp_path)
    assert r.returncode == 1
    assert "nope" in r.stdout + r.stderr


def test_build_pkg_expands_imports(tmp_path):
    _make_pkg(tmp_path / "lib", "lib", entry_src="F twice(x)=x*2\n")
    _make_pkg(tmp_path / "app", "app", deps={"lib": "../lib"},
              entry_src='I "../lib/main.ft"\nF main(){O(twice(21))}\n')
    r = ft_cli("build", "--pkg", str(tmp_path / "app"), cwd=tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    js = (tmp_path / "app" / "main.js").read_text(encoding="utf-8")
    assert "twice" in js


# ---- example packages (item 407) ------------------------------------------

def test_example_packages_run():
    r = ft_cli("test", "ft_packages_examples", cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "8 passed" in r.stdout
    assert "0 failed" in r.stdout


def test_example_packages_have_manifests():
    from ft.pkg import load_manifest
    root = ROOT / "ft_packages_examples"
    names = sorted(p.name for p in root.iterdir() if p.is_dir())
    assert names == ["jsonx", "listx", "math", "path", "rand", "stat", "text", "timefmt"]
    for n in names:
        m = load_manifest(root / n)
        assert m["name"] == n
        assert (root / n / m["entry"]).is_file()
        tests = list((root / n).glob("*_test.ft"))
        assert tests, f"{n} has no *_test.ft"


def test_example_stat_depends_on_math():
    m = json.loads((ROOT / "ft_packages_examples" / "stat" / "ft.pkg")
                   .read_text(encoding="utf-8"))
    assert "math" in m["deps"]
    t = json.loads((ROOT / "ft_packages_examples" / "timefmt" / "ft.pkg")
                   .read_text(encoding="utf-8"))
    assert t["deps"]["math"].startswith("^")


if __name__ == "__main__":
    import tempfile
    sys.path.insert(0, ".")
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
