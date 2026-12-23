"""Performance regression gate tests (ACCEPTANCE X3 #420).

Covers the limit policy (local/CI/env override) and one real in-process
fib(22) run through the gate. The real timing is the CI regression tripwire;
its limits are catastrophic-only (local 200 ms / CI 400 ms vs ~85 ms baseline).
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "ft_bench" / "perf_gate.py"


def _load():
    spec = importlib.util.spec_from_file_location("perf_gate_t", DRIVER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_gate_limit_local_default() -> None:
    pg = _load()
    assert pg.gate_limit({}) == pg.LIMIT_LOCAL_MS == 200.0


def test_gate_limit_ci_default() -> None:
    pg = _load()
    assert pg.gate_limit({"CI": "true"}) == pg.LIMIT_CI_MS == 400.0
    assert pg.gate_limit({"GITHUB_ACTIONS": "true"}) == pg.LIMIT_CI_MS


def test_gate_limit_env_override_wins() -> None:
    pg = _load()
    assert pg.gate_limit({"FT_PERF_GATE_MS": "42.5"}) == 42.5
    # override beats CI/local detection
    assert pg.gate_limit({"FT_PERF_GATE_MS": "42.5", "CI": "true"}) == 42.5


def test_gate_pass_and_fail_exit_codes() -> None:
    pg = _load()
    with mock.patch.object(pg, "run_gate", return_value=(True, 45.0, 120.0)):
        assert pg.main([]) == 0
    with mock.patch.object(pg, "run_gate", return_value=(False, 300.0, 250.0)):
        assert pg.main([]) == 1


def test_fib22_within_gate() -> None:
    """Real run: output correct and best time under the active limit."""
    pg = _load()
    passed, best, limit = pg.run_gate(reps=3)
    print(f"OK perf_gate fib22 best={best:.1f} ms limit={limit:.1f} ms")
    assert best > 0.0
    assert passed, f"fib22 {best:.1f} ms exceeds limit {limit:.1f} ms"


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print(f"PASS {_name}")
    print("all passed")
