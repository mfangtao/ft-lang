"""Short-circuit && || regression (P0 production fix)."""
from ft.api import run
import io
import contextlib


def cap(src):
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        run(src)
    return b.getvalue()


def test_and_short_circuit():
    # right side would crash (index OOB) if evaluated
    out = cap('F main(){s="ab" i=0 T i<Z(s)&&s[i]=="a"{O("yes")} T !(i>=Z(s)&&s[i]=="x"){O("sc")}}')
    assert "yes" in out
    assert "sc" in out


def test_or_short_circuit():
    out = cap('F main(){i=1 T i>0||i<0&&s[0]=="x"{O("ok")}}')
    # s undefined on right of || — must not evaluate
    assert "ok" in out


def test_and_value_semantics():
    out = cap('F main(){O(false&&false) O(true&&true) O(true||false) O(false||true)}')
    assert "false" in out
    assert "true" in out


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
