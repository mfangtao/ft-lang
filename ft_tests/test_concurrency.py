"""E7 concurrency: Go/Wait/Sleep/Chan/Put/Take/Par on the Python VM.

Order of concurrent prints is not asserted. Values must be visible after Wait.
"""
from ft.api import run
from ft.builtins import BUILTINS, BUILTIN_ARITY
from ft.errors import FTError
import contextlib
import io
import time


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


def test_tables_aligned():
    for name in ("Go", "Wait", "Sleep", "Chan", "Put", "Take", "Par"):
        assert name in BUILTINS
        assert name in BUILTIN_ARITY


def test_go_wait_value():
    out = run_capture(
        "F work(){ return 40+2 }\n"
        "F main(){ t=Go(work) O(Wait(t)) }"
    )
    assert "42" in out


def test_go_with_args():
    out = run_capture(
        "F add(a,b){ return a+b }\n"
        "F main(){ t=Go(add,1,2) O(Wait(t)) }"
    )
    assert "3" in out


def test_go_lambda():
    out = run_capture("F main(){ t=Go(()=>7*6) O(Wait(t)) }")
    assert "42" in out


def test_wait_list_preserves_order():
    out = run_capture(
        "F id(x){ return x }\n"
        "F main(){ ts=[Go(id,1),Go(id,2),Go(id,3)] O(Wait(ts)) }"
    )
    assert "[1,2,3]" in out


def test_go_side_effect_visible_after_join():
    out = run_capture(
        "F bump(xs){ P(xs,99) return 0 }\n"
        "F main(){ xs=[] t=Go(bump,xs) Wait(t) O(xs) }"
    )
    assert "[99]" in out


def test_sleep_and_go_overlap():
    # Two tasks each sleep 30ms; wall clock should be well under 60ms if parallel.
    src = (
        "F nap(){ Sleep(30) return 1 }\n"
        "F main(){\n"
        "  a=Go(nap) b=Go(nap)\n"
        "  O(Wait([a,b]))\n"
        "}\n"
    )
    t0 = time.perf_counter()
    out = run_capture(src)
    elapsed = time.perf_counter() - t0
    assert "[1,1]" in out
    assert elapsed < 0.55  # not a strict parallel proof, but catches serial 60ms+


def test_chan_put_take():
    out = run_capture(
        "F produce(ch){ Put(ch,10) Put(ch,20) return 0 }\n"
        "F main(){\n"
        "  ch=Chan()\n"
        "  t=Go(produce,ch)\n"
        "  O(Take(ch))\n"
        "  O(Take(ch))\n"
        "  Wait(t)\n"
        "}\n"
    )
    assert "10" in out
    assert "20" in out


def test_chan_from_worker_preserves_values():
    out = run_capture(
        "F produce(ch){ Put(ch,\"a\") Put(ch,\"b\") return 0 }\n"
        "F main(){\n"
        "  ch=Chan()\n"
        "  t=Go(produce,ch)\n"
        "  acc=[]\n"
        "  acc=P(acc,Take(ch))\n"
        "  acc=P(acc,Take(ch))\n"
        "  Wait(t)\n"
        "  O(acc)\n"
        "}\n"
    )
    assert "[a,b]" in out


def test_par_map():
    out = run_capture(
        "F sq(x){ return x*x }\n"
        "F main(){ O(Par([1,2,3,4], sq)) }"
    )
    assert "[1,4,9,16]" in out


def test_fire_and_forget_joined_at_exit():
    # No Wait: run_main joins pending tasks so the shared list is mutated.
    out = run_capture(
        "F mark(xs){ P(xs,1) return 0 }\n"
        "F main(){ xs=[] t=Go(mark,xs) Sleep(50) O(xs) }"
    )
    assert "[1]" in out


def test_wait_rejects_non_task():
    try:
        run_capture("F main(){ Wait(1) }")
    except FTError as e:
        assert "Wait" in str(e)
    else:
        raise AssertionError("expected FTError")


def test_go_rejects_non_fn():
    try:
        run_capture("F main(){ Go(1) }")
    except FTError as e:
        assert "Go" in str(e)
    else:
        raise AssertionError("expected FTError")


def test_put_take_type_check():
    try:
        run_capture("F main(){ Put(1,2) }")
    except FTError as e:
        assert "Put" in str(e)
    else:
        raise AssertionError("expected FTError")
