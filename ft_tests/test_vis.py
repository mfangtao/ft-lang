"""E202 module visibility tests: F _name / R _Name are file-private.

After `I "other.ft"`, another file must not call/use private names (E202);
same-file use is fine and public names stay importable.
Codes documented in ft_docs/DIAG_CODES.md.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from ft.visibility import check_visibility, collect_modules

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

LIB = """F _helper(x)=x*2
F pub(x)=_helper(x)+1
R _Pt{x,y}
"""


def vis_diags(files: dict, entry: str, include_imported: bool = True):
    """Write {name: source} to a temp dir and run the visibility pass."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for name, src in files.items():
            (d / name).write_text(src, encoding="utf-8")
        mods = collect_modules((d / entry).read_text(encoding="utf-8"),
                               str(d), root=str(d / entry))
        return check_visibility(mods, include_imported=include_imported)


def e202s(diags):
    return [d for d in diags if d.code == "E202"]


# ---- private fn use from importer → E202 ---------------------------------
def test_private_fn_use_is_e202():
    diags = vis_diags({
        "lib.ft": LIB,
        "use.ft": 'I "lib.ft"\nF main(){O(_helper(1))}\n',
    }, "use.ft")
    es = e202s(diags)
    assert len(es) == 1, diags
    assert es[0].severity == "error"
    assert "_helper" in es[0].message
    assert "lib.ft" in es[0].message
    assert (es[0].line, es[0].col) == (2, 12)  # raw coords of use.ft


def test_private_fn_use_via_call_is_e202():
    diags = vis_diags({
        "lib.ft": LIB,
        "use.ft": 'I "lib.ft"\nF main(){O(pub(1)) O(_helper(2))}\n',
    }, "use.ft")
    assert [d.col for d in e202s(diags)] == [22]


# ---- public names stay importable ----------------------------------------
def test_public_use_no_e202():
    diags = vis_diags({
        "lib.ft": LIB,
        "use.ft": 'I "lib.ft"\nF main(){O(pub(1))}\n',
    }, "use.ft")
    assert e202s(diags) == []


def test_no_import_no_e202():
    # own privates, no imports at all — nothing cross-module
    diags = vis_diags({"main.ft": 'F _helper()=1\nF main(){O(_helper())}\n'},
                      "main.ft")
    assert e202s(diags) == []


# ---- same-file private is fine -------------------------------------------
def test_same_file_private_ok():
    diags = vis_diags({
        "lib.ft": LIB,
        "use.ft": 'I "lib.ft"\nF _helper(x)=x+1\nF main(){O(_helper(1)) O(pub(2))}\n',
    }, "use.ft")
    assert e202s(diags) == []


def test_same_file_private_record_ok():
    diags = vis_diags({
        "lib.ft": LIB,
        "use.ft": 'I "lib.ft"\nR _Pt{x,y}\nF main(){p=_Pt{x:1,y:2} O(p.x)}\n',
    }, "use.ft")
    assert e202s(diags) == []


# ---- record _Pt is private -----------------------------------------------
def test_private_record_construction_is_e202():
    diags = vis_diags({
        "lib.ft": LIB,
        "use.ft": 'I "lib.ft"\nF main(){p=_Pt{x:1,y:2} O(p.x)}\n',
    }, "use.ft")
    es = e202s(diags)
    assert len(es) == 1, diags
    assert "_Pt" in es[0].message and "lib.ft" in es[0].message
    assert (es[0].line, es[0].col) == (2, 12)


def test_private_record_annotation_is_e202():
    diags = vis_diags({
        "lib.ft": LIB,
        "use.ft": 'I "lib.ft"\nF take(p:_Pt)=p.x\nF main(){O(1)}\n',
    }, "use.ft")
    es = e202s(diags)
    assert len(es) == 1, diags
    assert "_Pt" in es[0].message


def test_public_record_ok():
    diags = vis_diags({
        "lib.ft": 'R Pub{x,y}\n',
        "use.ft": 'I "lib.ft"\nF main(){p=Pub{x:1,y:2} O(p.x)}\n',
    }, "use.ft")
    assert e202s(diags) == []


# ---- locals / params shadowing -------------------------------------------
def test_local_binding_shadows_imported_private():
    diags = vis_diags({
        "lib.ft": LIB,
        "use.ft": 'I "lib.ft"\nF main(){_helper=5 O(_helper)}\n',
    }, "use.ft")
    assert e202s(diags) == []


def test_param_named_like_private_ok():
    diags = vis_diags({
        "lib.ft": LIB,
        "use.ft": 'I "lib.ft"\nF f(_helper)=_helper\nF main(){O(f(1))}\n',
    }, "use.ft")
    assert e202s(diags) == []


# ---- transitive import: privates leak through flattening, still E202 ------
def test_transitive_private_use_is_e202():
    diags = vis_diags({
        "base.ft": LIB,
        "mid.ft": 'I "base.ft"\nF twice(x)=pub(x)\n',
        "use.ft": 'I "mid.ft"\nF main(){O(_helper(1))}\n',
    }, "use.ft")
    es = e202s(diags)
    assert len(es) == 1, diags
    assert "base.ft" in es[0].message


def test_imported_module_misuse_reports_own_file():
    # mid.ft (not the entry) calls base.ft's private — message names mid.ft
    diags = vis_diags({
        "base.ft": LIB,
        "mid.ft": 'I "base.ft"\nF twice(x)=_helper(x)\n',
        "use.ft": 'I "mid.ft"\nF main(){O(twice(1))}\n',
    }, "use.ft")
    es = e202s(diags)
    assert len(es) == 1, diags
    assert es[0].message.startswith("mid.ft:")
    assert "base.ft" in es[0].message


def test_include_imported_false_entry_only():
    diags = vis_diags({
        "base.ft": LIB,
        "mid.ft": 'I "base.ft"\nF twice(x)=_helper(x)\n',
        "use.ft": 'I "mid.ft"\nF main(){O(twice(1))}\n',
    }, "use.ft", include_imported=False)
    assert e202s(diags) == []


# ---- no private decls anywhere → never flag ------------------------------
def test_unnamed_private_leak_is_ok():
    diags = vis_diags({
        "lib.ft": 'F h(x)=x\nR Pt{x,y}\n',
        "use.ft": 'I "lib.ft"\nF main(){p=Pt{x:1,y:2} O(h(p.x))}\n',
    }, "use.ft")
    assert diags == []


# ---- CLI integration ------------------------------------------------------
def _ft_cli(*args):
    return subprocess.run([PY, "-m", "ft", *args], capture_output=True,
                          text=True, cwd=str(ROOT), encoding="utf-8")


def test_cli_check_fails_on_private_use():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "lib.ft").write_text(LIB, encoding="utf-8")
        (d / "use.ft").write_text(
            'I "lib.ft"\nF main(){O(_helper(1))}\n', encoding="utf-8")
        r = _ft_cli("check", str(d / "use.ft"))
        assert r.returncode == 1, r.stdout + r.stderr
        assert "E202" in r.stdout or "_helper" in r.stdout


def test_cli_check_json_e202():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "lib.ft").write_text(LIB, encoding="utf-8")
        (d / "use.ft").write_text(
            'I "lib.ft"\nF main(){O(_helper(1)) p=_Pt{x:1,y:2} O(p.x)}\n',
            encoding="utf-8")
        r = _ft_cli("check", "--json", str(d / "use.ft"))
        assert r.returncode == 1
        data = json.loads(r.stdout)
        codes = [x["code"] for x in data]
        assert codes.count("E202") == 2, data
        for x in data:
            if x["code"] == "E202":
                assert set(x) >= {"severity", "line", "col", "code", "message"}
                assert x["severity"] == "error"


def test_cli_check_ok_on_public_import():
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "lib.ft").write_text(LIB, encoding="utf-8")
        (d / "use.ft").write_text(
            'I "lib.ft"\nF main(){O(pub(1))}\n', encoding="utf-8")
        r = _ft_cli("check", str(d / "use.ft"))
        assert r.returncode == 0, r.stdout + r.stderr
        assert "ok" in r.stdout


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if not (name.startswith("test_") and callable(fn)):
            continue
        if "tmp_path" in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
            with tempfile.TemporaryDirectory() as dd:
                fn(Path(dd))
        else:
            fn()
        print("OK", name)
    print("all passed")
