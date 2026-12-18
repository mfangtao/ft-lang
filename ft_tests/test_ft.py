"""FT language tests."""
from ft.api import run
import io
import contextlib


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def test_arith():
    out = run_capture("F main(){O(1+2*3)}")
    assert "7" in out


def test_fib():
    out = run_capture("F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10))}")
    assert "55" in out


def test_sum_for():
    out = run_capture("F sum(xs){t=0 V x xs{t=t+x} t}F main(){O(sum([1,2,3,4,5]))}")
    assert "15" in out


def test_while():
    out = run_capture("F main(){i=0 t=0 ~i<5{i=i+1 t=t+i} O(t)}")
    assert "15" in out


def test_ternary_if():
    out = run_capture("F main(){x=3 O(x>2?\"big\":\"small\") T x>2{O(\"yes\")}}")
    assert "big" in out
    assert "yes" in out


def test_lambda():
    out = run_capture("F main(){add=(a,b)=>a+b O(add(20,22))}")
    assert "42" in out


def test_list_map():
    out = run_capture('F main(){d={} d["a"]=1 d["a"]=d["a"]+1 O(d["a"]) O([1,2,3])}')
    assert "2" in out
    assert "[1,2,3]" in out


def test_record():
    out = run_capture("R Pt{x,y}\nF main(){p=Pt{x:3,y:4} O(p.x*p.x+p.y*p.y)}")
    assert "25" in out


def test_string():
    out = run_capture('F main(){O("x"+"y") O(Sp("a,b",","))}')
    assert "xy" in out
    assert "a" in out


def test_wordcount():
    out = run_capture(
        'F main(){d={} V w Sp("a b a"," "){T w!=""{d[w]=G(d,w,0)+1}} O(d)}'
    )
    assert "a" in out


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
