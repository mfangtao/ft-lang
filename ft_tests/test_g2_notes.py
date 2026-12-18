"""G2/G4 pinning tests: map keys (157), G vs index miss (161), CLI no-traceback (172), doctor (176)."""
from __future__ import annotations

import contextlib
import io
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run_src(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        from ft.api import run

        run(src, base_dir=str(ROOT))
    return buf.getvalue()


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "ft", *args], capture_output=True,
                          text=True, encoding="utf-8", cwd=str(ROOT))


# ---- item 157: map key types (VM is type-strict) ----

def test_map_keys_type_strict_vm():
    out = run_src('F main(){O(G({1:0},1,"MISS")) O(G({1:0},"1","MISS")) '
                  'O(G({"1":0},1,"MISS")) O(G({"1":0},"1","MISS"))}')
    assert out.splitlines() == ["0", "MISS", "MISS", "0"]


def test_map_index_key_type_strict_vm():
    assert run_src('F main(){O({1:0}[1])}').strip() == "0"
    with pytest.raises(Exception) as ei:
        run_src('F main(){O({1:0}["1"])}')
    assert "key not found" in str(ei.value)


# ---- item 161: G default vs index miss ----

def test_G_default_on_missing_key():
    out = run_src('F main(){d={"a":1} O(G(d,"b",7)) O(G(d,"b")) O(G([10],5,"D"))}')
    assert out.splitlines() == ["7", "null", "D"]


def test_index_miss_throws_vm():
    with pytest.raises(Exception) as ei:
        run_src('F main(){d={"a":1} O(d["b"])}')
    assert "key not found" in str(ei.value)
    with pytest.raises(Exception) as ei:
        run_src('F main(){O([1,2][9])}')
    assert "out of range" in str(ei.value)


def test_guard_wraps_index_miss():
    assert run_src('F main(){O(Guard(({"a":1})["b"], "FALLBACK"))}').strip() == "FALLBACK"


# ---- item 172: no raw traceback from the CLI ----

@pytest.mark.parametrize("args", [
    ("run", "no_such_file.ft"),
    ("check", "missing.ft"),
    ("build", "missing.ft"),
    ("parse", "missing.ft"),
    ("buildc", "missing.ft"),
    ("disasm", "missing.ft"),
])
def test_cli_errors_have_no_traceback(args):
    r = run_cli(*args)
    out = (r.stdout or "") + (r.stderr or "")
    assert "Traceback" not in out
    assert "ft error:" in out
    assert r.returncode != 0


def test_cli_runtime_error_has_no_traceback(tmp_path):
    f = tmp_path / "bad.ft"
    f.write_text("F main(){O(1/0)}", encoding="utf-8")
    r = run_cli("run", str(f))
    out = (r.stdout or "") + (r.stderr or "")
    assert "Traceback" not in out
    assert "ft error:" in out


# ---- item 176: ft doctor ----

def test_doctor_prints_environment():
    r = run_cli("doctor")
    out = (r.stdout or "") + (r.stderr or "")
    assert r.returncode == 0
    for needle in ("ft version", "python", "node", "C compiler", "tests"):
        assert needle in out, out
