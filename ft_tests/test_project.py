"""Tests for `ft new` scaffold and `ft pack` / `ft run .ftpack`."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import zipfile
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


# ---- ft new ----------------------------------------------------------------

def test_new_creates_files(tmp_path):
    r = ft_cli("new", "demo_app", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    root = tmp_path / "demo_app"
    assert root.is_dir()
    assert (root / "main.ft").is_file()
    assert (root / "ft.json").is_file()
    assert (root / "README.md").is_file()
    assert (root / "main_test.ft").is_file()


def test_new_ft_json_fields(tmp_path):
    ft_cli("new", "demo_app", cwd=tmp_path)
    data = json.loads((tmp_path / "demo_app" / "ft.json").read_text(encoding="utf-8"))
    assert set(data) >= {"name", "entry", "version"}
    assert data["name"] == "demo_app"
    assert data["entry"] == "main.ft"
    assert isinstance(data["version"], str) and data["version"]


def test_new_project_runs(tmp_path):
    ft_cli("new", "demo_app", cwd=tmp_path)
    r = ft_cli("run", "main.ft", cwd=tmp_path / "demo_app")
    assert r.returncode == 0, r.stderr
    assert "Hello, FT!" in r.stdout
    assert "sum=3" in r.stdout


def test_new_project_tests(tmp_path):
    ft_cli("new", "demo_app", cwd=tmp_path)
    r = ft_cli("test", ".", cwd=tmp_path / "demo_app")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "1 passed" in r.stdout


def test_new_refuses_existing(tmp_path):
    (tmp_path / "demo_app").mkdir()
    r = ft_cli("new", "demo_app", cwd=tmp_path)
    assert r.returncode == 1
    assert "already exists" in r.stderr


# ---- ft pack ---------------------------------------------------------------

def test_pack_bundles_ft_files(tmp_path):
    ft_cli("new", "demo_app", cwd=tmp_path)
    proj = tmp_path / "demo_app"
    (proj / "lib.ft").write_text("F double(x)=x*2\n", encoding="utf-8")
    out = tmp_path / "demo_app.ftpack"
    r = ft_cli("pack", str(proj), "-o", str(out), cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert out.is_file()
    names = zipfile.ZipFile(out).namelist()
    assert "main.ft" in names
    assert "lib.ft" in names
    assert "ft.json" in names


def test_pack_default_out_name(tmp_path):
    ft_cli("new", "demo_app", cwd=tmp_path)
    r = ft_cli("pack", "demo_app", cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "demo_app.ftpack").is_file()


def test_pack_run_roundtrip(tmp_path):
    ft_cli("new", "demo_app", cwd=tmp_path)
    pack = tmp_path / "demo_app.ftpack"
    ft_cli("pack", "demo_app", "-o", str(pack), cwd=tmp_path)
    r = ft_cli("run", str(pack), cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert "Hello, FT!" in r.stdout


def test_pack_entry_from_ft_json(tmp_path):
    proj = tmp_path / "pkg"
    proj.mkdir()
    (proj / "alt.ft").write_text("F main(){O(\"alt\")}\n", encoding="utf-8")
    (proj / "main.ft").write_text("F main(){O(\"main\")}\n", encoding="utf-8")
    (proj / "ft.json").write_text(
        json.dumps({"name": "pkg", "entry": "alt.ft", "version": "0.1.0"}),
        encoding="utf-8")
    pack = tmp_path / "pkg.ftpack"
    ft_cli("pack", str(proj), "-o", str(pack), cwd=tmp_path)
    r = ft_cli("run", str(pack), cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert "alt" in r.stdout
    assert "main" not in r.stdout


def test_pack_requires_entry_when_ambiguous(tmp_path):
    proj = tmp_path / "amb"
    proj.mkdir()
    (proj / "a.ft").write_text("F main(){O(1)}\n", encoding="utf-8")
    (proj / "b.ft").write_text("F main(){O(2)}\n", encoding="utf-8")
    r = ft_cli("pack", str(proj), cwd=tmp_path)
    assert r.returncode == 1
    assert "entry" in r.stderr.lower()


def test_pack_single_ft_no_json(tmp_path):
    proj = tmp_path / "solo"
    proj.mkdir()
    (proj / "solo.ft").write_text("F main(){O(\"solo\")}\n", encoding="utf-8")
    pack = tmp_path / "solo.ftpack"
    ft_cli("pack", str(proj), "-o", str(pack), cwd=tmp_path)
    r = ft_cli("run", str(pack), cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    assert "solo" in r.stdout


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
