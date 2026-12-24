"""Tests for stdlib v3 builtins (IO/JSON/time/glob/text) and `+=` / `in` sugar."""
from ft.api import run
from ft.errors import FTError
import contextlib
import io
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# ---- file IO ----

def test_write_read_exist_app():
    with tempfile.TemporaryDirectory() as d:
        p = (Path(d) / "t.txt").as_posix()
        out = run_capture(
            'F main(){O(Exist("%s")) O(Write("%s","hi")) O(Exist("%s")) O(Read("%s"))'
            ' O(App("%s","!")) O(Read("%s"))}' % (p, p, p, p, p, p))
    assert "false" in out
    assert "true" in out
    assert "hi" in out
    assert "hi!" in out


def test_read_missing_null():
    out = run_capture('F main(){O(Read("no_such_file_xyz.txt"))}')
    assert "null" in out


# ---- JSON ----

def test_jsonp_subset():
    out = run_capture(
        'F main(){d=JsonP("{\\"a\\":[1,2,true,null],\\"b\\":\\"x\\"}")'
        ' O(d["a"][0]) O(d["a"][2]) O(d["a"][3]) O(d["b"])}')
    assert "1" in out
    assert "true" in out
    assert "null" in out
    assert "x" in out


def test_jsons_stable_key_order():
    out = run_capture('F main(){O(JsonS({"b":1,"a":2})) O(JsonS([1,"a",null]))}')
    assert '{"a":2,"b":1}' in out
    assert '[1,"a",null]' in out


def test_jsonp_bad():
    try:
        run('F main(){O(JsonP("{bad"))}')
    except FTError as e:
        assert "JsonP" in e.message
    else:
        raise AssertionError("expected FTError")


# ---- time ----

def test_now_fmttime_since():
    out = run_capture('F main(){O(FmtTime(0)) t=Now() O(t>1600000000) O(Since(t-10)>=9)}')
    assert "1970-01-01T00:00:00Z" in out
    assert "true" in out


def test_ftver():
    from ft.version import __version__
    out = run_capture('F main(){O(FtVer())}')
    assert out.strip() == __version__
    # arity: 0 args only
    try:
        run('F main(){O(FtVer(1))}')
    except FTError as e:
        assert "FtVer" in e.message or "arg" in e.message.lower()
    else:
        raise AssertionError("expected arity error for FtVer(1)")


def test_js_ftver():
    from ft.version import __version__
    out = _run_js('F main(){O(FtVer())}')
    assert out.strip() == __version__


# ---- Log(level, msg) + FT_LOG_LEVEL threshold ----

def _run_log(src: str, level: str | None) -> str:
    """Run `src` on the VM with FT_LOG_LEVEL=level; return captured stderr."""
    import os
    saved = os.environ.get("FT_LOG_LEVEL")
    if level is None:
        os.environ.pop("FT_LOG_LEVEL", None)
    else:
        os.environ["FT_LOG_LEVEL"] = level
    buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(buf):
            run(src)
    finally:
        if saved is None:
            os.environ.pop("FT_LOG_LEVEL", None)
        else:
            os.environ["FT_LOG_LEVEL"] = saved
    return buf.getvalue()


def test_log_default_info_threshold():
    # default threshold "info": debug hidden, info/warn/error on stderr
    err = _run_log(
        'F main(){Log("debug","d") Log("info","i") Log("warn","w") Log("error","e")}',
        None)
    assert "[info] i" in err
    assert "[warn] w" in err
    assert "[error] e" in err
    assert "[debug] d" not in err
    # stdout stays clean (Log goes to stderr only)
    out = run_capture('F main(){Log("info","x") O("prog")}')
    assert out.strip() == "prog"


def test_log_env_levels():
    assert "[debug] d" in _run_log('F main(){Log("debug","d")}', "debug")
    err = _run_log('F main(){Log("info","i") Log("error","e")}', "error")
    assert "[info] i" not in err and "[error] e" in err
    assert _run_log('F main(){Log("error","e")}', "off") == ""
    # unknown threshold falls back to default (info)
    err = _run_log('F main(){Log("debug","d") Log("info","i")}', "bogus")
    assert "[debug] d" not in err and "[info] i" in err


def test_log_bad_level_and_arity():
    try:
        run('F main(){Log("trace","x")}')
    except FTError as e:
        assert "unknown level" in e.message and "Log" in e.message
    else:
        raise AssertionError("expected FTError for unknown level")
    try:
        run('F main(){Log("info")}')
    except FTError as e:
        assert "arg" in e.message.lower() or "Log" in e.message
    else:
        raise AssertionError("expected arity error for Log(1 arg)")


def _run_js_log(src: str, level: str | None):
    """Run `src` under node with FT_LOG_LEVEL=level; return (stdout, stderr)."""
    from ft.codegen_js import emit_js
    js = emit_js(src)
    env = dict(os.environ)
    if level is None:
        env.pop("FT_LOG_LEVEL", None)
    else:
        env["FT_LOG_LEVEL"] = level
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env)
    return r.returncode, r.stdout, r.stderr


def test_js_log_parity():
    rc, out, err = _run_js_log(
        'F main(){Log("debug","d") Log("info","i") O("prog")}', None)
    assert rc == 0, err
    assert "[info] i" in err and "[debug] d" not in err
    assert out == "prog\n"
    rc, out, err = _run_js_log('F main(){Log("debug","d")}', "debug")
    assert rc == 0, err
    assert "[debug] d" in err
    rc, _, err = _run_js_log('F main(){Log("trace","x")}', None)
    assert rc != 0 and "unknown level" in err


# ---- glob / text ----

def test_match():
    out = run_capture(
        'F main(){O(Match("hello","h*o")) O(Match("hello","h?llo"))'
        ' O(Match("hello","x*")) O(Match("abc","*")) O(Match("a.c","a.c")) O(Match("ab","a?"))}')
    assert out.count("true") == 5
    assert "false" in out


def test_lines_pad():
    out = run_capture('F main(){O(Lines("a\\nb\\n")) O(Lines("")) O(Pad("7",3)) O(Pad("abcd",2))}')
    assert "[a,b]" in out
    assert "[]" in out
    assert "  7" in out
    assert "abcd" in out


# ---- sugar: += family ----

def test_op_assign_name():
    out = run_capture('F main(){x=1 x+=2 x*=3 x-=1 x/=2 O(x)}')
    assert "4" in out


def test_op_assign_index():
    out = run_capture('F main(){xs=[1,2] xs[0]+=10 xs[1]*=5 O(xs)}')
    assert "[11,10]" in out


def test_op_assign_str():
    out = run_capture('F main(){s="a" s+="b" O(s)}')
    assert "ab" in out


# ---- sugar: in ----

def test_in_list():
    out = run_capture('F main(){O(1 in [1,2]) O("c" in ["a","b"]) O("b" in ["a","b"])}')
    assert "true" in out
    assert "false" in out


def test_in_string():
    out = run_capture('F main(){O("be" in "abc") O("b" in "abc")}')
    assert "true" in out
    assert "false" in out


def test_in_map_keys():
    out = run_capture('F main(){m={"k":1} O("k" in m) O("z" in m)}')
    assert "true" in out
    assert "false" in out


def test_in_precedence():
    out = run_capture('F main(){O(1+2 in [3]) O(!(2 in [3]))}')
    assert "true" in out


# ---- import cycle ----

def test_import_cycle_error():
    from ft.api import run_file
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "a.ft").write_text('I "b.ft"\nF main(){O(1)}', encoding="utf-8")
        (d / "b.ft").write_text('I "a.ft"', encoding="utf-8")
        try:
            run_file(str(d / "a.ft"))
        except FTError as e:
            assert "cycle" in e.message
            assert "a.ft" in e.message and "b.ft" in e.message
        else:
            raise AssertionError("expected FTError for import cycle")


# ---- JS backend parity (node) ----

JS_CASES = [
    ('F main(){x=1 x+=2 x*=3 O(x)}', "9"),
    ('F main(){xs=[1,2] xs[0]+=10 O(xs)}', "[11,2]"),
    ('F main(){O(1 in [1,2]) O("b" in "abc") O("z" in {"k":1})}', "true\ntrue\nfalse"),
    ('F main(){O(Match("hello","h*o")) O(Pad("7",3))}', "true\n  7"),
    ('F main(){O(Lines("a\\nb")) O(JsonS({"b":1,"a":2}))}', '[a,b]\n{"a":2,"b":1}'),
    ('F main(){O(FmtTime(0))}', "1970-01-01T00:00:00Z"),
]


def _run_js(src: str):
    from ft.codegen_js import emit_js
    js = emit_js(src)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.js"
        p.write_text(js, encoding="utf-8")
        r = subprocess.run(["node", str(p)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def test_js_backend_sugar_builtins():
    for src, expect in JS_CASES:
        out = _run_js(src)
        assert expect in out, (src, out)


def test_js_file_io():
    with tempfile.TemporaryDirectory() as d:
        p = (Path(d) / "t.txt").as_posix()
        out = _run_js('F main(){O(Write("%s","hi")) O(Read("%s")) O(Exist("%s"))}'
                      % (p, p, p))
    assert "true" in out and "hi" in out


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
