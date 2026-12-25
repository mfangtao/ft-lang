"""proptest — tiny zero-dependency property-testing engine for FT.

Hypothesis-style ``for_all``: draw deterministic samples from a generator,
check a property over them, and on the first failure shrink the input to a
smaller counterexample that fails the same way.

Determinism: case ``i`` is drawn from ``random.Random(f"{seed}:{i}")`` — a
failure is reproducible from the reported ``(seed, case)`` alone (``random``
hashes str seeds with SHA-512, independent of PYTHONHASHSEED).

No third-party dependency on purpose: CI installs only the stdlib, and FT
ships zero runtime deps.

Minimal use::

    from ft_bench.proptest import for_all

    for_all("sum < 50",
            lambda rng: [rng.randint(0, 100) for _ in range(rng.randint(1, 4))],
            lambda xs: sum(xs) < 50,
            n=200, seed=7)
    # -> PropertyFailed with the shrunk counterexample [50]
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Iterator, Optional


@dataclass
class Failure:
    """A shrunk counterexample: which case found it and what still fails."""

    label: str
    seed: int
    case: int
    value: Any
    message: str
    shrinks: int = 0

    def repro(self) -> str:
        return (
            f"property {self.label!r} failed: seed={self.seed} case={self.case}"
            f" (shrunk {self.shrinks}x)\n"
            f"  value: {self.value!r}\n"
            f"  {self.message}"
        )


class PropertyFailed(AssertionError):
    """Raised by :func:`for_all` on the first falsified property."""

    def __init__(self, failure: Failure):
        super().__init__(failure.repro())
        self.failure = failure


def _err(prop: Callable[[Any], Any], value: Any) -> Optional[str]:
    """None if the property holds for `value`; otherwise a failure message.

    A property holds when it returns ``None`` (side-effect style, e.g. a bare
    ``assert``) or any truthy value. Returning a falsy value (``False``, ``0``,
    ``""``) falsifies it; raising ``AssertionError`` or any other exception is
    also a failure.
    """
    try:
        result = prop(value)
    except AssertionError as e:
        return str(e) or "assertion failed"
    except Exception as e:  # a leaking exception is a failed property too
        return f"{type(e).__name__}: {e}"
    if result is not None and not result:
        return f"property returned {result!r}"
    return None


def shrinks(value: Any) -> Iterator[Any]:
    """Yield simpler candidates for int / str / list / tuple values.

    Ordered simplest-first: zero/empty, then halves, then single deletions,
    then element-wise shrinking. Every candidate is strictly "smaller" than
    `value`, so the shrink loop always terminates.
    """
    if isinstance(value, bool):
        return
    if isinstance(value, int):
        if value == 0:
            return
        yield 0
        half = value // 2 if value > 0 else -((-value) // 2)
        if half != value and abs(half) < abs(value):
            yield half
        if value > 1:
            yield value - 1
        elif value < -1:
            yield value + 1
    elif isinstance(value, str):
        n = len(value)
        if n == 0:
            return
        yield ""
        if n > 1:
            yield value[: n // 2]
            yield value[n // 2:]
        for i in range(n):
            yield value[:i] + value[i + 1:]
    elif isinstance(value, (list, tuple)):
        cast = type(value)
        n = len(value)
        if n == 0:
            return
        yield cast([])
        if n > 1:
            half = n // 2
            yield cast(list(value[:half]))
            yield cast(list(value[half:]))
        for i in range(n):
            yield cast(list(value[:i]) + list(value[i + 1:]))
        for i, item in enumerate(value):
            for small in shrinks(item):
                yield cast(list(value[:i]) + [small] + list(value[i + 1:]))


def _shrink(
    value: Any,
    err: str,
    prop: Callable[[Any], Any],
    shrink: Optional[Callable[[Any], Iterable[Any]]],
) -> tuple[Any, str, int]:
    """Greedy shrink: keep the first candidate that still fails, repeat."""
    cand_fn = shrink if shrink is not None else shrinks
    cur, cur_err, steps = value, err, 0
    while True:
        improved = False
        for cand in cand_fn(cur):
            if type(cand) is type(cur) and cand == cur:
                continue
            e = _err(prop, cand)
            if e is not None:
                cur, cur_err, steps = cand, e, steps + 1
                improved = True
                break
        if not improved:
            return cur, cur_err, steps


def for_all(
    label: str,
    gen: Callable[[random.Random], Any],
    prop: Callable[[Any], Any],
    *,
    n: int = 100,
    seed: int = 0,
    shrink: Optional[Callable[[Any], Iterable[Any]]] = None,
) -> int:
    """Check `prop` over `n` samples from `gen`; return the number checked.

    Raises :class:`PropertyFailed` carrying the shrunk counterexample on the
    first falsified case. `shrink` overrides the builtin int/str/list/tuple
    shrinker (pass a generator of smaller candidates for custom value types).
    """
    for case in range(n):
        value = gen(random.Random(f"{seed}:{case}"))
        err = _err(prop, value)
        if err is None:
            continue
        small, message, steps = _shrink(value, err, prop, shrink)
        raise PropertyFailed(Failure(label, seed, case, small, message, steps))
    return n
