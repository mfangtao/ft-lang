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


def test_nested_lambda():
    # A lambda whose body is another lambda: MAKE_LAMBDA must reference the
    # outer lambda's proto, not whatever proto was appended last.
    out = run_capture(
        "F main(){mk=(f)=>(x)=>f(x-1) sq=(n)=>n*n h=mk(sq) O(h(4))}"
    )
    assert "9" in out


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


def test_fn_arg_reuse():
    # SP_CALL1 must not pin the callee across calls (name_cache staleness).
    out = run_capture(
        "F inc(x)=x+1\nF dec(x)=x-1\nF apply(f,x)=f(x-1)\n"
        "F main(){a=apply(inc,10) b=apply(dec,10) O(a) O(b)}"
    )
    assert out == "10\n8\n"


def test_closure_capture_reuse():
    # A lambda capturing a call-scoped param must see the per-call value.
    out = run_capture(
        "F inc(x)=x+1\nF dec(x)=x-1\nF make(k)=(x)=>k(x-1)\n"
        "F main(){a=make(inc) b=make(dec) O(a(10)) O(b(10))}"
    )
    assert out == "10\n8\n"


def test_tern_shape_fib():
    # fc.shape == 1 whole-body path (fib / divide-and-conquer ternary).
    out = run_capture("F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(22))}")
    assert out == "17711\n"


def test_tern_shape_mixed_calls():
    # left/right callees differ — the recycled child frame must rebind layout.
    out = run_capture(
        "F a(n)=n*2\nF b(n)=n+1\nF f(n)=n<2?n:a(n-1)+b(n-2)\nF main(){O(f(4))}"
    )
    assert out == "9\n"


def test_tern_shape_call_arg_forms():
    # f(x OP c) / f(x) / f(c) — all three call1 shapes in the else-branch.
    out = run_capture(
        "F s(x)=x+1\nF t(x)=x*2\nF u(x)=x-1\n"
        "F f(n)=n<2?n:s(n-1)+t(n-2)\n"
        "F g(n)=n<2?n:s(n)+t(n-2)\n"
        "F h(n)=n<2?n:s(3)+t(n-2)\n"
        "F main(){O(f(4)) O(g(4)) O(h(4))}"
    )
    assert out == "8\n9\n8\n"


def test_tern_shape_nonint():
    # cond and combine fall back to apply_binop for non-int operands.
    out = run_capture(
        'F g(x)=x\nF f(n)=n=="a"?n:g(n)+g(n)\n'
        "F h(n)=n<2.5?n:h(n-1)+h(n-2)\n"
        'F main(){O(f("a")) O(f("b")) O(h(10))}'
    )
    assert out == "a\nbb\n89\n"


def test_tern_shape_closure_callee():
    # callee body captures its frame (MAKE_LAMBDA) — frame must not be reused.
    out = run_capture(
        "F g(x)=((y)=>y+x)(1)\nF f(n)=n<2?n:g(n-1)+g(n-2)\nF main(){O(f(4))}"
    )
    assert out == "7\n"


def test_tern_shape_depth_limit():
    try:
        run_capture("F f(n)=n<2?n:f(n-1)+f(n-2)\nF main(){O(f(300))}")
    except Exception as e:
        assert "recursion limit" in str(e), e
    else:
        assert False, "expected recursion limit error"


def test_shape2_nocond_two_calls():
    # fc.shape == 2: no-cond `f1(..) OP3 f2(..)` tail return.
    out = run_capture(
        "F l(n)=n*2\nF r(n)=n+1\nF f(n)=l(n-1)+r(n-2)\n"
        "F e(n)=n<2?n:e(n-1)\nF g(n)=e(n-1)+e(n-2)\nF main(){O(f(4)) O(g(4))}"
    )
    assert out == "9\n2\n"


def test_shape3_single_call_ternary():
    # fc.shape == 3: single-call ternary, incl. f(x OP c) / f(x) / f(c) forms.
    out = run_capture(
        "F f(n)=n<2?n:f(n-1)\nF h(x)=x*10\n"
        "F a(n)=n<2?n:h(n)\nF b(n)=n<2?n:h(3)\nF c(n)=n<2?n:h(n-1)\n"
        "F main(){O(f(4)) O(a(4)) O(b(4)) O(c(4))}"
    )
    assert out == "1\n40\n30\n30\n"


def test_shape4_tos_op_call():
    # fc.shape == 4: no-cond `t OP3 f(..)` tail return.
    out = run_capture(
        "F h(x)=x+1\nF a(n)=n+h(n)\nF b(n)=n+h(2)\nF c(n)=n+h(n-1)\n"
        "F main(){O(a(4)) O(b(4)) O(c(4))}"
    )
    assert out == "9\n7\n8\n"


def test_shape5_ternary_tos_op_call():
    # fc.shape == 5: ternary + `t OP3 f(..)` tail (the accumulator pattern).
    out = run_capture(
        "F s(n)=n<1?n:n+s(n-1)\nF h(x)=x*2\n"
        "F g(n)=n<2?n:n+h(n-1)\nF main(){O(s(5)) O(s(10)) O(g(4))}"
    )
    assert out == "15\n55\n10\n"


def test_shape_nonint_fallback():
    # new shapes fall back to apply_binop for non-int cond/operands.
    out = run_capture(
        'F g(x)=x\nF f(n)=n=="a"?n:g(n)+g(n)\n'
        "F s(n)=n<1?n:n+s(n-1)\nF main(){O(f(\"a\")) O(f(\"b\")) O(s(3))}"
    )
    assert out == "a\nbb\n6\n"


def test_shape_closure_callee():
    # callee body captures its frame (MAKE_LAMBDA) — frame must not be reused.
    out = run_capture(
        "F g(x)=((y)=>y+x)(1)\nF f(n)=n<2?n:g(n-1)\nF main(){O(f(4))}"
    )
    assert out == "4\n"


def test_shape_depth_limit_single():
    try:
        run_capture("F f(n)=n<2?n:f(n-1)\nF main(){O(f(300))}")
    except Exception as e:
        assert "recursion limit" in str(e), e
    else:
        assert False, "expected recursion limit error"


def test_call1_sentinel_generic():
    # SP_CALL1_RETURN / SP_CALL1_BINOP_RETURN in the generic loop (bodies too
    # big for shape recognition) with all three call1 arg forms.
    out = run_capture(
        "F h(x)=x+1\n"
        "F f(n){t=0 return n+h(n-1)}\nF g(n){t=0 return n+h(n)}\n"
        "F k(n){t=0 return n+h(2)}\n"
        "F p(n){t=0 return h(n-1)}\nF q(n){t=0 return h(n)}\n"
        "F r(n){t=0 return h(2)}\n"
        "F main(){O(f(4)) O(g(4)) O(k(4)) O(p(4)) O(q(4)) O(r(4))}"
    )
    assert out == "8\n9\n7\n4\n5\n3\n"


def test_shape_detection():
    # shape recognition actually fires (not a silent generic fallback).
    from ft.api import compile_source
    from ft.vm import _fast_code

    def sh(src):
        mod = compile_source(src)
        return {p.name: _fast_code(p).shape for p in mod.protos}

    assert sh("F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(3))}")["fib"] == 1
    assert sh("F f(n)=l(n-1)+r(n-2)\nF main(){O(f(1))}")["f"] == 2
    assert sh("F f(n)=n<2?n:f(n-1)\nF main(){O(f(1))}")["f"] == 3
    assert sh("F f(n)=n+g(n-1)\nF main(){O(f(1))}")["f"] == 4
    assert sh("F s(n)=n<1?n:n+s(n-1)\nF main(){O(s(1))}")["s"] == 5
    # f(x) / f(c) single-call forms fuse into shape 3 too
    assert sh("F f(n)=n<2?n:f(n)\nF main(){O(f(1))}")["f"] == 3
    assert sh("F f(n)=n<2?n:f(3)\nF main(){O(f(1))}")["f"] == 3


def test_call1_arg_name_error_pos():
    # Fused single-call superops must keep the arg name's own column for
    # undefined-name errors (the fused op's own position is the group start).
    from ft.errors import FTError

    for src, col in (
        ("F main(){O(nope)}", 12),                              # SP_CALL1_RETURN f(x)
        ("F h(x)=x\nF main(){return h(nope)}", 19),             # fused f(x)
        ("F h(x)=x\nF main(){return h(nope-1)}", 19),           # fused f(x OP c)
        ("F h(x)=x\nF f(n)=n+h(nope)\nF main(){O(f(1))}", 12),  # shape 4 path
        ("F h(x)=x\nF f(n){t=0 return h(nope-1)}\nF main(){O(f(1))}", 21),
        ("F main(){O(nope-h(1))}", 12),                         # plain LOAD_NAME
    ):
        try:
            run_capture(src)
        except FTError as e:
            assert e.col == col, (src, e.col, e.format())
            assert "undefined name" in e.message, e.message
        else:
            assert False, "expected undefined-name error: " + src



def test_generic_frame_reuse_locals():
    # generic-path child frames are recycled too — slots/locals must reset.
    out = run_capture(
        "F f(n){x=n*10 T n<2{return x} return f(n-1)+f(n-2)}\nF main(){O(f(6))}"
    )
    assert out == "80\n"


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
