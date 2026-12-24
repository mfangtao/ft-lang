"""Tests for Conf(path) — simple key=value config reader.

VM semantics first (missing file, comments/blank, trim, first-`=`
split, dup-last-wins, empty value, BOM, CRLF, error line numbers,
Guard), then cross-backend parity: JS (node) and C/native (compiler).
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
sys.path.insert(0, str(ROOT))

from ft.api import run  # noqa: E402
from ft.errors import FTError  # noqa: E402


def _run(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def _conf_dir(files: dict) -> str:
    """Write named files (bytes or str) into a fresh temp dir; return dir path."""
    d = tempfile.mkdtemp(prefix="ft_conf_")
    for name, content in files.items():
        mode = "wb" if isinstance(content, bytes) else "w"
        kw = {} if isinstance(content, bytes) else {"encoding": "utf-8", "newline": ""}
        with open(os.path.join(d, name), mode, **kw) as f:
            f.write(content)
    return d


def _p(d: str, name: str) -> str:
    return (Path(d) / name).as_posix()


# ---- VM semantics ----------------------------------------------------------

def test_conf_basic_parse():
    d = _conf_dir({"a.conf": "# comment\r\nhost = localhost\r\nport=8080\r\n"
                            "url=http://x?a=b\r\nempty=\r\ndup=1\r\ndup=2\r\n"})
    out = _run(
        'F main(){c=Conf("%s") O(G(c,"host")) O(G(c,"port")) O(G(c,"url"))'
        ' O(G(c,"empty")) O(G(c,"dup")) O(Z(K(c))) O(Y(c))}'
        % _p(d, "a.conf")
    )
    assert out == "localhost\n8080\nhttp://x?a=b\n\n2\n5\nm\n", out


def test_conf_missing_null():
    d = _conf_dir({})
    out = _run('F main(){O(Conf("%s")==null)}' % _p(d, "none.conf"))
    assert out == "true\n", out


def test_conf_blank_and_comment_skipped():
    d = _conf_dir({"a.conf": "\n   \n# c\n  # indented\nk=v\n"})
    out = _run('F main(){c=Conf("%s") O(Z(K(c))) O(G(c,"k"))}' % _p(d, "a.conf"))
    assert out == "1\nv\n", out


def test_conf_bad_line_error():
    d = _conf_dir({"bad.conf": "ok=1\nnoeq\n"})
    try:
        _run('F main(){Conf("%s")}' % _p(d, "bad.conf"))
    except FTError as e:
        assert "Conf: line 2: expected key=value" in e.message, e.message
    else:
        raise AssertionError("expected FTError for line without `=`")


def test_conf_empty_key_error():
    d = _conf_dir({"ek.conf": "=v\n"})
    try:
        _run('F main(){Conf("%s")}' % _p(d, "ek.conf"))
    except FTError as e:
        assert "Conf: line 1: empty key" in e.message, e.message
    else:
        raise AssertionError("expected FTError for empty key")


def test_conf_guard_catches():
    d = _conf_dir({"bad.conf": "noeq\n"})
    out = _run('F main(){O(Guard(Conf("%s"),"FB"))}' % _p(d, "bad.conf"))
    assert out == "FB\n", out


def test_conf_bom_stripped():
    d = _conf_dir({"bom.conf": b"\xef\xbb\xbfk=v\n"})
    out = _run('F main(){O(G(Conf("%s"),"k"))}' % _p(d, "bom.conf"))
    assert out == "v\n", out


def test_conf_empty_file_empty_map():
    d = _conf_dir({"e.conf": ""})
    out = _run('F main(){x=Conf("%s") O(Y(x)) O(Z(K(x)))}' % _p(d, "e.conf"))
    assert out == "m\n0\n", out


def test_conf_arity():
    try:
        _run("F main(){O(Conf())}")
    except FTError:
        pass
    else:
        raise AssertionError("expected arity error for Conf()")


# ---- cross-backend parity --------------------------------------------------

def _parity_src(d: str) -> str:
    """Shared program exercising every semantic branch; paths under `d`."""
    return (
        'F main(){'
        'c=Conf("%s")'
        ' O(G(c,"host")) O(G(c,"port")) O(G(c,"url")) O(G(c,"empty")) O(G(c,"dup"))'
        ' O(Z(K(c))) O(Y(c))'
        ' O(Conf("%s")==null)'
        ' O(Guard(Conf("%s"),"FB"))'
        ' O(Guard(Conf("%s"),"FB"))'
        ' O(G(Conf("%s"),"k"))'
        ' x=Conf("%s") O(Y(x)) O(Z(K(x)))'
        '}'
    ) % (
        _p(d, "a.conf"), _p(d, "none.conf"), _p(d, "bad.conf"),
        _p(d, "ek.conf"), _p(d, "bom.conf"), _p(d, "e.conf"),
    )


def _parity_files() -> str:
    return _conf_dir({
        "a.conf": "# c\r\nhost = localhost\r\nport=8080\r\nurl=http://x?a=b\r\n"
                  "empty=\r\ndup=1\r\ndup=2\r\n",
        "bad.conf": "ok=1\nnoeq\n",
        "ek.conf": "=v\n",
        "bom.conf": b"\xef\xbb\xbfk=v\n",
        "e.conf": "",
    })


def _vm_out(src: str) -> str:
    return _run(src)


def _js_out(src: str) -> str:
    from ft.codegen_js import emit_js
    js = emit_js(src)
    with tempfile.TemporaryDirectory(prefix="ft_conf_js_") as td:
        f = os.path.join(td, "t.js")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write(js)
        r = subprocess.run(["node", f], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _c_out(src: str) -> str:
    from ft.codegen_c import emit_c, find_c_compiler, compile_c_to_exe
    comp = find_c_compiler()
    assert comp, "no C compiler"
    with tempfile.TemporaryDirectory(prefix="ft_conf_c_") as td:
        c_path = os.path.join(td, "t.c")
        exe = os.path.join(td, "t.exe")
        with open(c_path, "w", encoding="utf-8") as fh:
            fh.write(emit_c(src))
        ok, cmd, outp = compile_c_to_exe(c_path, exe, comp)
        assert ok, f"compile failed: {cmd}\n{outp}"
        r = subprocess.run([exe], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def _native_out(src: str) -> str:
    from ft.codegen_native import buildx
    from ft.codegen_c import find_c_compiler
    assert find_c_compiler(), "no C compiler"
    with tempfile.TemporaryDirectory(prefix="ft_conf_nat_") as td:
        ft = os.path.join(td, "t.ft")
        exe = os.path.join(td, "t.exe")
        with open(ft, "w", encoding="utf-8") as fh:
            fh.write(src)
        code, exe_s = buildx(ft, exe)
        assert code == 0, "buildx failed"
        r = subprocess.run([exe_s], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        assert r.returncode == 0, r.stderr
        return r.stdout


def test_conf_js_parity():
    import shutil
    if not shutil.which("node"):
        print("skip: no node")
        return
    d = _parity_files()
    src = _parity_src(d)
    vm, js = _vm_out(src), _js_out(src)
    assert vm == js, f"vm={vm!r} js={js!r}"


def test_conf_c_parity():
    from ft.codegen_c import find_c_compiler
    if not find_c_compiler():
        print("skip: no C compiler")
        return
    d = _parity_files()
    src = _parity_src(d)
    vm, c = _vm_out(src), _c_out(src)
    assert vm == c, f"vm={vm!r} c={c!r}"


def test_conf_native_parity():
    from ft.codegen_c import find_c_compiler
    if not find_c_compiler():
        print("skip: no C compiler")
        return
    d = _parity_files()
    src = _parity_src(d)
    vm, nat = _vm_out(src), _native_out(src)
    assert vm == nat, f"vm={vm!r} native={nat!r}"


def test_conf_error_message_parity():
    """Uncaught bad-line message contains the same Conf: line N text in VM/JS/C/native."""
    import shutil
    from ft.codegen_c import find_c_compiler
    d = _conf_dir({"bad.conf": "ok=1\nnoeq\n"})
    src = 'F main(){Conf("%s")}' % _p(d, "bad.conf")
    needle = "Conf: line 2: expected key=value"
    try:
        _vm_out(src)
        raise AssertionError("VM should raise")
    except FTError as e:
        assert needle in e.message, e.message
    if shutil.which("node"):
        # JS: uncaught error -> node exits non-zero; message on stderr
        from ft.codegen_js import emit_js
        with tempfile.TemporaryDirectory(prefix="ft_conf_err_") as td:
            f = os.path.join(td, "t.js")
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(emit_js(src))
            r = subprocess.run(["node", f], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            assert r.returncode != 0, "JS should fail"
            assert needle in (r.stderr + r.stdout), r.stderr
    if find_c_compiler():
        from ft.codegen_c import emit_c, compile_c_to_exe
        with tempfile.TemporaryDirectory(prefix="ft_conf_erc_") as td:
            c_path = os.path.join(td, "t.c")
            exe = os.path.join(td, "t.exe")
            with open(c_path, "w", encoding="utf-8") as fh:
                fh.write(emit_c(src))
            comp = find_c_compiler()
            ok, cmd, outp = compile_c_to_exe(c_path, exe, comp)
            assert ok, outp
            r = subprocess.run([exe], capture_output=True, text=True,
                               encoding="utf-8", errors="replace")
            assert r.returncode != 0, "C should fail"
            assert needle in r.stderr, r.stderr


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
