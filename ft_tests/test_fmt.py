"""FT pretty-printer tests: formatting rules, idempotence, round-trip."""
from ft.fmt import fmt_source
from ft.parser import parse
from ft.api import run
import io
import contextlib


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def check(src: str) -> str:
    """fmt once; must parse and be idempotent."""
    out = fmt_source(src)
    parse(out)
    assert fmt_source(out) == out, f"not idempotent:\n{out!r}\nvs\n{fmt_source(out)!r}"
    return out


# 1. short function stays one line, spaces around = and ternary
SRC_FIB = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10))}"


def test_one_liner():
    out = check(SRC_FIB)
    assert out == (
        "F fib(n) = n < 2 ? n : fib(n - 1) + fib(n - 2)\n"
        "\n"
        "F main() = O(fib(10))\n"
    )
    assert "55" in run_capture(out)


# 2. statements / loops / if-else, blank line between items
SRC_LOOPS = (
    "F sum(xs){t=0 V x xs{t=t+x} t}\n"
    "F main(){i=0 ~i<5{i=i+1} T i>3{O(sum([1,2,3]))}:O(0)}"
)


def test_blocks():
    out = check(SRC_LOOPS)
    assert "\n\n" in out  # blank line between the two functions
    assert "V x xs {" in out
    assert "~ i < 5 {" in out
    assert "} : {" in out
    assert "6" in run_capture(out)


# 3. long function body wraps to { } block instead of one line
SRC_LONG = (
    "F helper(alpha,beta,gamma,delta)=alpha+beta*gamma-delta/2+alpha*beta+gamma*delta+alpha*7\n"
    "F main(){O(helper(1,2,3,4))}"
)


def test_long_fn_becomes_block():
    out = check(SRC_LONG)
    assert "F helper(alpha, beta, gamma, delta) {" in out
    assert out.count("F helper") == 1
    assert " = " not in out.split("F helper")[1].split("\n")[0]


# 4. lists / maps: one line if short, multi-line if long; nested literals
SRC_LISTS = (
    'F main(){\n'
    '  a=[1,2,3]\n'
    '  b={"x":1,"y":2}\n'
    '  c=[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24]\n'
    '  a[0]=9\n'
    '  b["x"]=G(b,"x",0)+1\n'
    '  O(a) O(b) O(c)\n'
    '}'
)


def test_lists_maps():
    out = check(SRC_LISTS)
    assert "a = [1, 2, 3]" in out
    assert 'b = {"x": 1, "y": 2}' in out
    assert "a[0] = 9" in out
    assert 'b["x"] = G(b, "x", 0) + 1' in out
    assert ",\n" in out  # the long list broke across lines
    parse(out)


# 5. records, typed params, import, lambdas, comments dropped
SRC_MIX = (
    '// header comment\n'
    'I "lib.ft"\n'
    'R Pt{x,y}\n'
    'R Seg{a: Pt, b: Pt}\n'
    'F dot(p: Pt) n = p.x*p.x+p.y*p.y\n'
    'F apply(f,x)=f(x)\n'
    'F main(){p=Pt{x:3,y:4} O(dot(p)) O(apply((z)=>z*z,7))}'
)


def test_records_import_lambda():
    out = check(SRC_MIX)
    assert "I \"lib.ft\"" in out
    assert "R Pt{x, y}" in out
    assert "R Seg{a: Pt, b: Pt}" in out
    assert "F dot(p: Pt) n = p.x * p.x + p.y * p.y" in out
    assert "(z) => z * z" in out
    assert "//" not in out  # comments are dropped (documented)
    assert "25" in run_capture(out.replace('I "lib.ft"\n', ""))


def test_empty():
    assert check("") == ""


# 6. top-level script keeps its shape (no forced F main wrap)
SRC_SCRIPT = "O(1)\nx=2\nO(x+1)\n"


def test_top_level_script_no_main_wrap():
    out = check(SRC_SCRIPT)
    assert "F main" not in out
    assert out.startswith("O(1)")
    assert "x = 2" in out
    assert "O(x + 1)" in out
    # still runs as a script (implicit main)
    assert "1" in run_capture(out)
    assert "3" in run_capture(out)


def test_script_plus_fn():
    src = "F foo()=1\nO(foo())\n"
    out = check(src)
    assert "F foo() = 1" in out
    assert "F main" not in out
    assert "O(foo())" in out
    assert "1" in run_capture(out)


def test_explicit_main_still_wrapped():
    src = "F main(){O(1)}"
    out = check(src)
    assert "F main" in out
    assert "1" in run_capture(out)


def test_script_semantics_preserved():
    assert run_capture(SRC_SCRIPT) == run_capture(fmt_source(SRC_SCRIPT))


# 7. top-level script + multi-return destructure stays bare and idempotent
# (ROADMAP30_C #65: fmt(脚本) 幂等 / 多返回与 fmt 对顶层脚本一致性)
SRC_SCRIPT_MULTI = (
    "F g()=[1,2]\n"
    "F h()=[3,4]\n"
    "a,b=g()\n"
    "c,d=h()\n"
    "O(a+c)\n"
    "O(b*d)\n"
)


def test_script_multi_return_fmt_idempotent():
    out = check(SRC_SCRIPT_MULTI)
    assert "F main" not in out  # top-level script stays bare
    assert "a, b = g()" in out
    assert "c, d = h()" in out
    # semantics preserved after fmt
    assert run_capture(SRC_SCRIPT_MULTI) == run_capture(out)
    assert "4" in run_capture(out)
    assert "8" in run_capture(out)


def test_script_multi_return_swap_and_rhs():
    src = "a, b = 1, 2\na, b = b, a\nO(a)\nO(b)\n"
    out = check(src)
    assert "F main" not in out
    assert run_capture(src) == run_capture(out)
    assert "2\n1" in run_capture(out)


def test_script_multi_return_record_fields():
    src = 'F g()={"x":5,"y":7}\np=g()\nO(p.x+p.y)\n'
    out = check(src)
    assert "F main" not in out
    assert run_capture(src) == run_capture(out)
    assert "12" in run_capture(out)


def test_semantics_preserved():
    # fmt does not change what the program prints
    for src in (SRC_FIB, SRC_LOOPS, SRC_LISTS):
        assert run_capture(src) == run_capture(fmt_source(src))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
