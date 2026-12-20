"""Contract tests for the JSON persistence mini-app pattern.

Covers the `load`/`save` recipe from `ft_docs/cookbook/43_json_store.ft` and
`ft_examples/cli/todo.ft`: Read/Write + Guard(JsonP) + shape validation.
Each case runs in a scratch cwd so first-run (file missing) is real.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ft.api import run  # noqa: E402

# Shared store helpers — same recovery rules as cookbook 43 / todo.ft load().
HELPERS = r"""
F blank(){
  {"v":1,"notes":[],"next":1}
}

F load(p){
  T Exist(p)==false{return blank()}
  raw=Read(p)
  T raw==null{return blank()}
  d=Guard(JsonP(raw),null)
  T d==null{return blank()}
  T Y(d)!="m"{return blank()}
  T H(d,"v")==false{return blank()}
  T Y(d["v"])!="n"{return blank()}
  T H(d,"notes")==false{return blank()}
  T Y(d["notes"])!="l"{return blank()}
  T H(d,"next")==false{return blank()}
  T Y(d["next"])!="n"{return blank()}
  d
}

F save(p,d){
  Write(p,JsonS(d))
}

F add(d,text){
  id=d["next"]
  notes=d["notes"]
  P(notes,{"id":id,"text":text})
  d["notes"]=notes
  d["next"]=id+1
  id
}
"""


def run_ft(src: str, cwd: Path) -> str:
    # Write/Read resolve against the process cwd (base_dir is imports only).
    prev = os.getcwd()
    os.chdir(cwd)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            run(src, base_dir=str(cwd))
    finally:
        os.chdir(prev)
    return buf.getvalue()


def test_first_run_missing_file_is_blank():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        src = HELPERS + r"""
F main(){
  d=load("store.json")
  O(Fmt("notes={}",Z(d["notes"])))
  O(Fmt("next={}",d["next"]))
}
"""
        out = run_ft(src, cwd)
        assert "notes=0" in out and "next=1" in out
        assert not (cwd / "store.json").exists()


def test_save_reload_roundtrip():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        src = HELPERS + r"""
F main(){
  p="store.json"
  d=load(p)
  add(d,"alpha")
  add(d,"beta")
  save(p,d)
  d2=load(p)
  O(Fmt("notes={}",Z(d2["notes"])))
  O(Fmt("first={}",d2["notes"][0]["text"]))
  O(Fmt("next={}",d2["next"]))
}
"""
        out = run_ft(src, cwd)
        assert "notes=2" in out
        assert "first=alpha" in out
        assert "next=3" in out
        data = json.loads((cwd / "store.json").read_text(encoding="utf-8"))
        assert data["v"] == 1
        assert data["next"] == 3
        assert [it["text"] for it in data["notes"]] == ["alpha", "beta"]


def test_corrupt_json_falls_back():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        (cwd / "store.json").write_text("{not json", encoding="utf-8")
        src = HELPERS + r"""
F main(){
  d=load("store.json")
  O(Fmt("notes={}",Z(d["notes"])))
}
"""
        out = run_ft(src, cwd)
        assert "notes=0" in out


def test_bad_shape_falls_back():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        (cwd / "store.json").write_text(
            '{"v":1,"notes":"oops","next":1}', encoding="utf-8"
        )
        src = HELPERS + r"""
F main(){
  d=load("store.json")
  O(Fmt("notes={}",Z(d["notes"])))
}
"""
        out = run_ft(src, cwd)
        assert "notes=0" in out


def test_missing_key_falls_back():
    with tempfile.TemporaryDirectory() as d:
        cwd = Path(d)
        (cwd / "store.json").write_text('{"v":1,"next":1}', encoding="utf-8")
        src = HELPERS + r"""
F main(){
  d=load("store.json")
  O(Fmt("notes={}",Z(d["notes"])))
}
"""
        out = run_ft(src, cwd)
        assert "notes=0" in out


def test_cookbook_43_recipe_runs():
    recipe = ROOT / "ft_docs" / "cookbook" / "43_json_store.ft"
    assert recipe.exists()
    src = recipe.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as d:
        out = run_ft(src, Path(d))
    exp = [
        line.strip()[len("// expect:"):].strip()
        for line in src.splitlines()
        if line.strip().startswith("// expect:")
    ]
    assert exp, "cookbook 43 must carry // expect: lines"
    assert out.splitlines() == exp


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
