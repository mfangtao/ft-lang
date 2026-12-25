"""FT native builtins — short abstract names (AI surface)."""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

# Program arguments (Argv()). The CLI fills this from the command line;
# JS/C backends read process.argv / main(argc, argv) instead.
ARGS: List[str] = []


def ft_eq(a: Any, b: Any) -> bool:
    """Type-strict structural equality: a number never equals a bool (1 != true)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) or isinstance(b, str):
        return isinstance(a, str) and isinstance(b, str) and a == b
    if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
        return (type(a) is type(b) and len(a) == len(b)
                and all(ft_eq(x, y) for x, y in zip(a, b)))
    if isinstance(a, dict) and isinstance(b, dict):
        if len(a) != len(b):
            return False
        for ka, va in a.items():
            for kb, vb in b.items():
                if ft_eq(ka, kb):
                    if not ft_eq(va, vb):
                        return False
                    break
            else:
                return False
        return True
    from .vm import Record
    if isinstance(a, Record) or isinstance(b, Record):
        return (isinstance(a, Record) and isinstance(b, Record)
                and a.type_name == b.type_name and ft_eq(a.fields, b.fields))
    return bool(a == b)


def _seq_find(xs: Any, x: Any) -> int:
    """Index of x under ft_eq, or -1 (parity with C v_eq / JS strict find)."""
    for i, y in enumerate(xs):
        if ft_eq(x, y):
            return i
    return -1


def _to_str(x: Any) -> str:
    from .vm import VM
    return VM.to_str(x)


def _out(x: Any = None) -> Any:
    print(_to_str(x))
    return None


def _get(d: Any, k: Any, default: Any = None) -> Any:
    if isinstance(d, dict):
        for k2, v2 in d.items():
            if ft_eq(k, k2):
                return v2
        return default
    if isinstance(d, list):
        try:
            return d[int(k)]
        except Exception:
            return default
    return default


def _set(d: Any, k: Any, v: Any) -> Any:
    d[k] = v
    return d


def _push(xs: list, x: Any) -> Any:
    xs.append(x)
    return xs


def _len(x: Any) -> int:
    return len(x)


def _cat(a: Any, b: Any) -> Any:
    if isinstance(a, str) or isinstance(b, str):
        return _to_str(a) + _to_str(b)
    return list(a) + list(b)


def _range(a: Any, b: Any = None) -> list:
    """Rg(n) -> [0..n); Rg(a,b) -> [a..b) (Python range(a,b))."""
    if b is None:
        return list(range(int(a)))
    return list(range(int(a), int(b)))


def _split(s: Any, sep: Any = " ") -> list:
    s = _to_str(s)
    sep = _to_str(sep)
    return s.split(sep) if sep else list(s)


def _join(xs: Any, sep: Any = "") -> Any:
    return _to_str(sep).join(_to_str(x) for x in xs)


def _keys(d: dict) -> list:
    return list(d.keys())


def _vals(d: dict) -> list:
    return list(d.values())


def _has(d: Any, k: Any) -> bool:
    if isinstance(d, dict):
        return any(ft_eq(k, k2) for k2 in d)
    if isinstance(d, list):
        return any(ft_eq(k, y) for y in d)
    return k in d


def _del(d: dict, k: Any) -> Any:
    for k2 in list(d):
        if ft_eq(k, k2):
            del d[k2]
            break
    return d


def _type(x: Any) -> str:
    from .vm import Function, Record
    if isinstance(x, bool):
        return "b"
    if isinstance(x, int):
        return "n"
    if isinstance(x, float):
        return "f"
    if isinstance(x, str):
        return "s"
    if isinstance(x, list):
        return "l"
    if isinstance(x, dict):
        return "m"
    if isinstance(x, Record):
        return x.type_name
    if isinstance(x, Function):
        return "F"
    if isinstance(x, Task):
        return "t"
    if isinstance(x, Chan):
        return "c"
    return "u"


def _int(x: Any) -> int:
    from .errors import FTError
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, int):
        return x
    if isinstance(x, float):
        return int(x)
    s = _to_str(x).strip()
    try:
        return int(s, 10)
    except ValueError:
        pass
    if s[:2].lower() == "0x":
        try:
            return int(s, 16)
        except ValueError:
            pass
    try:
        return int(float(s))
    except ValueError:
        raise FTError(f"Iv: cannot convert {s!r} to int") from None


def _float(x: Any) -> float:
    from .errors import FTError
    if isinstance(x, bool):
        return float(int(x))
    if isinstance(x, (int, float)):
        return float(x)
    s = _to_str(x).strip()
    try:
        return float(s)
    except ValueError:
        raise FTError(f"Fv: cannot convert {s!r} to float") from None


def _str(x: Any) -> str:
    return _to_str(x)


def _bool(x: Any) -> bool:
    return bool(x)


def _sum(xs: Any) -> Any:
    return sum(xs)


def _min(*a: Any) -> Any:
    from .errors import FTError
    if len(a) == 1 and isinstance(a[0], list):
        if not a[0]:
            raise FTError("min: empty sequence")
        return min(a[0])
    if not a:
        raise FTError("min: empty sequence")
    return min(a)


def _max(*a: Any) -> Any:
    from .errors import FTError
    if len(a) == 1 and isinstance(a[0], list):
        if not a[0]:
            raise FTError("max: empty sequence")
        return max(a[0])
    if not a:
        raise FTError("max: empty sequence")
    return max(a)


def _abs(x: Any) -> Any:
    return abs(x)


def _rev(xs: list) -> list:
    return list(reversed(xs))


def _contains(xs: Any, x: Any) -> bool:
    return _has(xs, x)


def _find(xs: Any, x: Any) -> int:
    return _seq_find(list(xs), x)  # dict → keys, str → chars


def _slice(xs: Any, a: Any, b: Any = None) -> Any:
    if b is None:
        return xs[a:]
    return xs[a:b]


def _ord(s: Any) -> int:
    return ord(_to_str(s)[0])


def _chr(n: Any) -> str:
    return chr(int(n))


def _argv() -> list:
    return list(ARGS)


def _invoke(f: Any, *a: Any) -> Any:
    from .vm import vm_call
    return vm_call(f, list(a))


def _seq(x: Any, what: str) -> list:
    """Materialize a sequence: list→copy, str→chars, map→[[k,v],…]."""
    from .errors import FTError
    if isinstance(x, list):
        return list(x)
    if isinstance(x, str):
        return list(x)
    if isinstance(x, dict):
        return [[k, v] for k, v in x.items()]
    raise FTError(f"{what}: not a sequence")


def _sort_items(xs: list, what: str) -> list:
    from .errors import FTError
    try:
        return sorted(xs)  # stable
    except TypeError:
        raise FTError(f"{what}: elements not comparable") from None


def _srt(xs: Any) -> list:
    return _sort_items(_seq(xs, "Srt"), "Srt")


def _srtk(xs: Any, f: Any) -> list:
    from .errors import FTError
    items = _seq(xs, "SrtK")
    try:
        return sorted(items, key=lambda x: _invoke(f, x))  # stable
    except TypeError:
        raise FTError("SrtK: keys not comparable") from None


def _flt(xs: Any, f: Any) -> list:
    return [x for x in _seq(xs, "Flt") if _invoke(f, x)]


def _mp(xs: Any, f: Any) -> list:
    return [_invoke(f, x) for x in _seq(xs, "Mp")]


def _enum(xs: Any) -> list:
    return [[i, x] for i, x in enumerate(_seq(xs, "Enum"))]


def _zip(a: Any, b: Any) -> list:
    return [[x, y] for x, y in zip(_seq(a, "Zip"), _seq(b, "Zip"))]


def _chunk(xs: Any, n: Any) -> list:
    from .errors import FTError
    k = _int(n)
    if k <= 0:
        raise FTError("Chunk: size must be > 0")
    items = _seq(xs, "Chunk")
    if isinstance(xs, str):
        return ["".join(items[i:i + k]) for i in range(0, len(items), k)]
    return [items[i:i + k] for i in range(0, len(items), k)]


def _uniq(xs: Any) -> list:
    out: list = []
    for x in _seq(xs, "Uniq"):
        if _seq_find(out, x) < 0:
            out.append(x)
    return out


def _flatten(xs: Any) -> list:
    out: list = []

    def walk(x: Any) -> None:
        if isinstance(x, list):
            for y in x:
                walk(y)
        else:
            out.append(x)

    walk(xs)
    return out


def _starts(s: Any, p: Any) -> bool:
    return _to_str(s).startswith(_to_str(p))


def _ends(s: Any, p: Any) -> bool:
    return _to_str(s).endswith(_to_str(p))


def _trim(s: Any) -> str:
    return _to_str(s).strip(" \t\n\r\f\v")


def _upr(s: Any) -> str:
    return _to_str(s).upper()


def _lwr(s: Any) -> str:
    return _to_str(s).lower()


def _rep(s: Any, a: Any, b: Any) -> str:
    s2, a2, b2 = _to_str(s), _to_str(a), _to_str(b)
    return s2 if a2 == "" else s2.replace(a2, b2)


def _env(k: Any) -> Any:
    import os
    return os.environ.get(_to_str(k))


def _exit(code: Any = 0) -> Any:
    raise SystemExit(_int(code))


# Log level ranks; FT_LOG_LEVEL sets the threshold ("off" silences all).
_LOG_RANKS = {"debug": 0, "info": 1, "warn": 2, "error": 3}


def _log(level: Any, msg: Any) -> None:
    """Log(level, msg): emit `[level] msg` to stderr when level >= FT_LOG_LEVEL
    threshold (default "info"; "off" silences everything)."""
    import os
    import sys
    from .errors import FTError
    lv = _to_str(level).lower()
    if lv not in _LOG_RANKS:
        raise FTError(
            f"Log: unknown level {_to_str(level)!r} (want debug|info|warn|error)")
    env = (os.environ.get("FT_LOG_LEVEL") or "info").strip().lower()
    thr = 4 if env == "off" else _LOG_RANKS.get(env, 1)
    if _LOG_RANKS[lv] >= thr:
        print(f"[{lv}] {_to_str(msg)}", file=sys.stderr)
    return None


def _assert(cond: Any, msg: Any = "assert failed") -> Any:
    from .errors import FTError
    if cond:
        return None
    raise FTError(f"assert failed: {_to_str(msg)}")


def _floor(x: Any) -> int:
    import math
    return int(math.floor(_float(x)))


def _ceil(x: Any) -> int:
    import math
    return int(math.ceil(_float(x)))


def _round(x: Any) -> int:
    """Round half away from zero (matches C round())."""
    import math
    v = _float(x)
    return int(math.copysign(math.floor(abs(v) + 0.5), v))


def _pow(a: Any, b: Any) -> Any:
    from .errors import FTError
    import math
    if isinstance(a, int) and isinstance(b, int) and not isinstance(a, bool) \
            and not isinstance(b, bool) and b >= 0:
        return a ** b
    x, y = _float(a), _float(b)
    if x < 0 and y != int(y):
        raise FTError("Pow: negative base with non-integer exponent")
    return math.pow(x, y)


def _sqrt(x: Any) -> float:
    from .errors import FTError
    import math
    v = _float(x)
    if v < 0:
        raise FTError("Sqrt: negative input")
    return math.sqrt(v)


def _clamp(x: Any, lo: Any, hi: Any) -> Any:
    from .errors import FTError
    v, a, b = _float(x), _float(lo), _float(hi)
    if a > b:
        raise FTError("Clamp: lo > hi")
    if v < a:
        return lo
    if v > b:
        return hi
    return x


def _fmt(template: Any, *args: Any) -> str:
    """Fmt(template, ...args): `{}` fills args in order, `{n}` is 1-indexed.
    `{{` / `}}` are literal braces. A `{n}` sets where `{}` continues."""
    from .errors import FTError
    s = _to_str(template)
    out: List[str] = []
    auto = 0
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch == "{":
            if i + 1 < n and s[i + 1] == "{":
                out.append("{")
                i += 2
                continue
            j = s.find("}", i + 1)
            if j < 0:
                raise FTError("Fmt: unmatched '{'")
            spec = s[i + 1:j]
            if spec == "":
                idx = auto
                auto += 1
            else:
                if not spec.isdigit():
                    raise FTError(f"Fmt: bad placeholder {{{spec}}}")
                k = int(spec)
                if k < 1:
                    raise FTError("Fmt: index must be >= 1")
                idx = k - 1
                if auto < k:
                    auto = k
            if idx >= len(args):
                raise FTError(f"Fmt: not enough arguments (need {idx + 1})")
            out.append(_to_str(args[idx]))
            i = j + 1
            continue
        if ch == "}":
            if i + 1 < n and s[i + 1] == "}":
                out.append("}")
                i += 2
                continue
            raise FTError("Fmt: unmatched '}'")
        out.append(ch)
        i += 1
    return "".join(out)


def _read(p: Any) -> Any:
    try:
        # newline="" preserves CRLF/LF exactly (no universal-newline translation)
        with open(_to_str(p), encoding="utf-8", newline="") as f:
            return f.read()
    except OSError:
        return None


def _write(p: Any, s: Any) -> bool:
    try:
        with open(_to_str(p), "w", encoding="utf-8", newline="") as f:
            f.write(_to_str(s))
        return True
    except OSError:
        return False


def _exist(p: Any) -> bool:
    import os
    return os.path.exists(_to_str(p))


def _app(p: Any, s: Any) -> bool:
    try:
        with open(_to_str(p), "a", encoding="utf-8", newline="") as f:
            f.write(_to_str(s))
        return True
    except OSError:
        return False


def _conf(p: Any) -> Any:
    """Conf(path): simple key=value config file -> map<str,str>.

    Missing/unreadable file -> null (like Read). Lines are split on \\n
    (trailing \\r stripped); blank lines and full-line `#` comments are
    skipped; key and value are trimmed of space/tab/CR; the FIRST `=`
    separates them (value may contain `=`); duplicate keys: last wins;
    a non-comment line without `=` (or with an empty key) raises FTError
    with the 1-based line number (Guard-catchable). Values are strings —
    convert with Iv/Fv/Bv. A leading UTF-8 BOM is stripped.
    """
    from .errors import FTError
    try:
        # newline="" keeps CRLF/LF as-is (same as Read)
        with open(_to_str(p), encoding="utf-8", newline="") as f:
            text = f.read()
    except OSError:
        return None
    if text.startswith("\ufeff"):
        text = text[1:]
    out: dict = {}
    for i, raw in enumerate(text.split("\n"), 1):
        t = raw.strip(" \t\r")
        if not t or t[0] == "#":
            continue
        eq = t.find("=")
        if eq < 0:
            raise FTError(f"Conf: line {i}: expected key=value")
        k = t[:eq].strip(" \t\r")
        if not k:
            raise FTError(f"Conf: line {i}: empty key")
        out[k] = t[eq + 1:].strip(" \t\r")
    return out


def _jsonp(s: Any) -> Any:
    import json
    from .errors import FTError
    try:
        return json.loads(_to_str(s))
    except Exception:
        raise FTError("JsonP: invalid JSON") from None


def _jsons(v: Any) -> str:
    import json
    import math
    from .errors import FTError
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            raise FTError("JsonS: non-finite number")
        return str(int(v)) if v.is_integer() else repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list):
        return "[" + ",".join(_jsons(x) for x in v) + "]"
    if isinstance(v, dict):
        items = sorted(v.items(), key=lambda kv: _to_str(kv[0]))
        return "{" + ",".join(
            json.dumps(_to_str(k), ensure_ascii=False) + ":" + _jsons(val)
            for k, val in items) + "}"
    raise FTError("JsonS: unsupported type")


def _now() -> int:
    import time
    return int(time.time())


def _fmttime(t: Any) -> str:
    import time
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_float(t)))


def _since(t: Any) -> float:
    import time
    return time.time() - _float(t)


def _ftver() -> str:
    """Runtime FT version string (single source: ft/version.py)."""
    from .version import __version__
    return __version__


def _match(s: Any, pat: Any) -> bool:
    """Glob match: `*` any run, `?` one char, whole string."""
    s, pat = _to_str(s), _to_str(pat)
    i = j = 0
    star = -1
    mark = 0
    ns, np = len(s), len(pat)
    while i < ns:
        if j < np and pat[j] == "?":
            i += 1
            j += 1
        elif j < np and pat[j] == s[i]:
            i += 1
            j += 1
        elif j < np and pat[j] == "*":
            star, mark = j, i
            j += 1
        elif star >= 0:
            j = star + 1
            mark += 1
            i = mark
        else:
            return False
    while j < np and pat[j] == "*":
        j += 1
    return j == np


def _lines(s: Any) -> list:
    s = _to_str(s)
    if s == "":
        return []
    # split on \n; CRLF leaves a trailing \r that is stripped per line
    parts = [p[:-1] if p.endswith("\r") else p for p in s.split("\n")]
    if parts and parts[-1] == "":
        parts.pop()
    return parts


def _wc(s: Any) -> int:
    """Wc(s): word count — maximal runs of non-ASCII-whitespace characters."""
    s = _to_str(s)
    count = 0
    in_word = False
    for ch in s:
        if ch in " \t\n\v\f\r":
            in_word = False
        elif not in_word:
            in_word = True
            count += 1
    return count


def _head(s: Any, n: Any) -> str:
    """Head(s, n): first n lines joined by \\n (no trailing newline)."""
    s = _to_str(s)
    k = _int(n)
    if k <= 0 or s == "":
        return ""
    return "\n".join(_lines(s)[:k])


def _pad(s: Any, n: Any) -> str:
    s = _to_str(s)
    w = _int(n)
    return s if w <= len(s) else " " * (w - len(s)) + s


def _guard(thunk: Any, fallback: Any) -> Any:
    """Guard(thunk, fallback): run the thunk; on any runtime error return
    fallback. Wired as a special form — the compiler wraps the first argument
    in a zero-arg thunk so its errors are catchable."""
    from .errors import FTError
    from .vm import vm_call
    try:
        return vm_call(thunk, [])
    except SystemExit:
        raise
    except KeyboardInterrupt:
        raise
    except FTError:
        return fallback
    except Exception:
        return fallback


def _or(a: Any, b: Any) -> Any:
    """Or(a,b): a when a is not null, else b (null-based, not truthy)."""
    return b if a is None else a


# ---- Result API (Ok/Err records + Unwrap/IsErr) ----------------------------
def _ok(x: Any = None) -> Any:
    from .vm import Record
    return Record(type_name="Ok", fields={"v": x})


def _err(e: Any = None) -> Any:
    from .vm import Record
    return Record(type_name="Err", fields={"e": e})


def _is_err(r: Any) -> bool:
    from .vm import Record
    return isinstance(r, Record) and r.type_name == "Err"


def _unwrap(r: Any) -> Any:
    from .errors import FTError
    from .vm import Record
    if isinstance(r, Record) and r.type_name == "Ok":
        return r.fields.get("v")
    if isinstance(r, Record) and r.type_name == "Err":
        raise FTError("Unwrap: Err " + _to_str(r.fields.get("e")))
    raise FTError("Unwrap: not a Result")


# ---- Concurrency (Go / Wait / Sleep / Chan) --------------------------------
# VM: real OS threads via Python threading. JS backend runs Go sequentially
# (same as calling fn). C backend does not implement these (see C_LIMITS.md).
# Limits: shared lists/maps/records are not locked; O() may interleave.

class Task:
    """Handle returned by Go(fn, ...). Join with Wait(task) or Wait([tasks])."""

    __slots__ = ("result", "error", "_ev", "_th")

    def __init__(self) -> None:
        self.result: Any = None
        self.error: Any = None
        self._ev: Any = None
        self._th: Any = None


class Chan:
    """Unbounded MPMC queue. Chan() / Put(ch, v) / Take(ch)."""

    __slots__ = ("q",)

    def __init__(self) -> None:
        import queue
        self.q: Any = queue.Queue()


_TASKS: List[Task] = []


def join_pending_tasks(timeout: Optional[float] = None) -> None:
    """Join every outstanding Go task (called at end of run_main)."""
    for t in list(_TASKS):
        th = t._th
        if th is not None and th.is_alive():
            th.join(timeout)


def _is_ft_fn(fn: Any) -> bool:
    from .vm import Function
    return isinstance(fn, Function) or callable(fn)


def _go(fn: Any, *args: Any) -> Task:
    """Go(fn, ...): run fn in a new thread, return a Task. Fire-and-forget if
    never Wait()ed — pending tasks are joined at process end."""
    from .errors import FTError
    from . import vm as vmmod

    if not _is_ft_fn(fn):
        raise FTError("Go: first argument must be a function")
    t = Task()
    vm = vmmod._CUR_VM
    arg_list = list(args)

    def run() -> None:
        prev = vmmod._CUR_VM
        if vm is not None:
            vmmod._CUR_VM = vm
        try:
            t.result = vmmod.vm_call(fn, arg_list)
        except SystemExit:
            raise
        except KeyboardInterrupt:
            raise
        except BaseException as e:  # noqa: BLE001 — surface on Wait
            t.error = e
        finally:
            vmmod._CUR_VM = prev
            t._ev.set()

    import threading
    t._ev = threading.Event()
    th = threading.Thread(target=run, daemon=True, name="ft-go")
    t._th = th
    _TASKS.append(t)
    th.start()
    return t


def _wait_one(t: Any) -> Any:
    from .errors import FTError
    if not isinstance(t, Task):
        raise FTError("Wait: expected a Task from Go(...)")
    t._ev.wait()
    if t.error is not None:
        raise t.error
    return t.result


def _wait(x: Any) -> Any:
    """Wait(task) -> value; Wait([t1, t2, ...]) -> [v1, v2, ...]."""
    from .errors import FTError
    if isinstance(x, list):
        return [_wait_one(t) for t in x]
    return _wait_one(x)


def _sleep(ms: Any) -> None:
    """Sleep(ms): block current thread for milliseconds."""
    import time
    time.sleep(max(0.0, float(ms) / 1000.0))
    return None


def _chan() -> Chan:
    return Chan()


def _put(ch: Any, v: Any) -> Any:
    from .errors import FTError
    if not isinstance(ch, Chan):
        raise FTError("Put: first argument must be a Chan")
    ch.q.put(v)
    return v


def _take(ch: Any) -> Any:
    from .errors import FTError
    if not isinstance(ch, Chan):
        raise FTError("Take: first argument must be a Chan")
    return ch.q.get()


def _par(xs: Any, fn: Any) -> list:
    """Par(xs, fn): map fn over xs in parallel (one Go per item), Wait all."""
    from .errors import FTError
    if not _is_ft_fn(fn):
        raise FTError("Par: second argument must be a function")
    tasks = [_go(fn, x) for x in _seq(xs, "Par")]
    return [_wait_one(t) for t in tasks]


# Host FFI registry for ccall. The C backend lowers ccall to a host table;
# the Python VM uses this dict so embedders can inject native functions.
CCALL_HOST: Dict[str, Callable[..., Any]] = {}


def register_ccall(name: str, fn: Callable[..., Any]) -> None:
    """Register a host function callable from FT as ccall(name, ...)."""
    CCALL_HOST[name] = fn


def _ccall(name: Any, *args: Any) -> Any:
    """ccall(name, ...): call a host-registered native function.

    On the C backend this is a direct host-table lookup (see ft_embed.h).
    In the Python VM it dispatches through CCALL_HOST (ft.builtins.register_ccall).
    """
    if not isinstance(name, str):
        raise TypeError("ccall: first argument must be a function name string")
    fn = CCALL_HOST.get(name)
    if fn is None:
        raise LookupError(
            "ccall: host function %r is not registered "
            "(C backend: ft_host_register; VM: ft.builtins.register_ccall)" % name
        )
    return fn(*args)


# Abstract short names (primary AI surface)
BUILTINS: Dict[str, Callable[..., Any]] = {
    # output / debug
    "O": _out,
    "Z": _len,
    "P": _push,
    "G": _get,
    "S": _set,
    "C": _cat,
    "Rg": _range,
    "Sp": _split,
    "J": _join,
    "K": _keys,
    "Vls": _vals,
    "H": _has,
    "D": _del,
    "Y": _type,
    "Iv": _int,
    "Fv": _float,
    "Sv": _str,
    "Bv": _bool,
    "Sm": _sum,
    "Mn": _min,
    "Mx": _max,
    "Ab": _abs,
    "Rv": _rev,
    "Cn": _contains,
    "Fd": _find,
    "Sl": _slice,
    "Od": _ord,
    "Ch": _chr,
    "Argv": _argv,
    # sequence / string / system (stdlib v2)
    "Srt": _srt,
    "SrtK": _srtk,
    "Flt": _flt,
    "Mp": _mp,
    "Enum": _enum,
    "Zip": _zip,
    "Chunk": _chunk,
    "Uniq": _uniq,
    "Flatten": _flatten,
    "Starts": _starts,
    "Ends": _ends,
    "Trim": _trim,
    "Upr": _upr,
    "Lwr": _lwr,
    "Rep": _rep,
    "Env": _env,
    "Exit": _exit,
    "Log": _log,
    "Assert": _assert,
    "Floor": _floor,
    "Ceil": _ceil,
    "Round": _round,
    "Pow": _pow,
    "Sqrt": _sqrt,
    "Clamp": _clamp,
    "Fmt": _fmt,
    "Guard": _guard,
    "Or": _or,
    # Result API (error typing)
    "Ok": _ok,
    "Err": _err,
    "Unwrap": _unwrap,
    "IsErr": _is_err,
    "ccall": _ccall,
    # file / json / time / glob / text (stdlib v3)
    "Read": _read,
    "Write": _write,
    "Exist": _exist,
    "App": _app,
    "Conf": _conf,
    "JsonP": _jsonp,
    "JsonS": _jsons,
    "Now": _now,
    "FmtTime": _fmttime,
    "Since": _since,
    "FtVer": _ftver,
    "Match": _match,
    "Lines": _lines,
    "Pad": _pad,
    "Wc": _wc,
    "Head": _head,
    # concurrency (VM threads; JS sequential — see ft_docs/CONCURRENCY.md)
    "Go": _go,
    "Wait": _wait,
    "Sleep": _sleep,
    "Chan": _chan,
    "Put": _put,
    "Take": _take,
    "Par": _par,
    "go": _go,
    "wait": _wait,
    "sleep": _sleep,
    # familiar aliases (same 1-token cost, help models)
    "print": _out,
    "len": _len,
    "push": _push,
    "get": _get,
    "set": _set,
    "concat": _cat,
    "range": _range,
    "split": _split,
    "join": _join,
    "keys": _keys,
    "values": _vals,
    "has": _has,
    "del": _del,
    "contains": _contains,
    "find": _find,
    "slice": _slice,
    "ord": _ord,
    "chr": _chr,
    "type": _type,
    "int": _int,
    "str": _str,
    "float": _float,
    "bool": _bool,
    "sum": _sum,
    "min": _min,
    "max": _max,
    "abs": _abs,
    "rev": _rev,
    "Rev": _rev,
    "sort": _srt,
    "sortBy": _srtk,
    "filter": _flt,
    "map": _mp,
    "enumerate": _enum,
    "zip": _zip,
    "chunk": _chunk,
    "uniq": _uniq,
    "flatten": _flatten,
    "starts": _starts,
    "ends": _ends,
    "trim": _trim,
    "upper": _upr,
    "lower": _lwr,
    "replace": _rep,
    "env": _env,
    "argv": _argv,
    "exit": _exit,
    "assert": _assert,
    "floor": _floor,
    "ceil": _ceil,
    "round": _round,
    "pow": _pow,
    "sqrt": _sqrt,
    "clamp": _clamp,
}

# name -> (min_args, max_args)  (max None = unbounded)
BUILTIN_ARITY: Dict[str, Tuple[int, Optional[int]]] = {
    "O": (0, 1), "print": (0, 1),
    "Z": (1, 1), "len": (1, 1),
    "P": (2, 2), "push": (2, 2),
    "G": (2, 3), "get": (2, 3),
    "S": (3, 3), "set": (3, 3),
    "C": (2, 2), "concat": (2, 2),
    "Rg": (1, 2), "range": (1, 2),
    "Sp": (1, 2), "split": (1, 2),
    "J": (1, 2), "join": (1, 2),
    "K": (1, 1), "keys": (1, 1),
    "Vls": (1, 1), "values": (1, 1),
    "H": (2, 2), "has": (2, 2),
    "D": (2, 2), "del": (2, 2),
    "Y": (1, 1), "type": (1, 1),
    "Iv": (1, 1), "int": (1, 1),
    "Fv": (1, 1), "float": (1, 1),
    "Sv": (1, 1), "str": (1, 1),
    "Bv": (1, 1), "bool": (1, 1),
    "Sm": (1, 1), "sum": (1, 1),
    "Mn": (1, None), "min": (1, None),
    "Mx": (1, None), "max": (1, None),
    "Ab": (1, 1), "abs": (1, 1),
    "Rv": (1, 1), "rev": (1, 1), "Rev": (1, 1),
    "Cn": (2, 2), "contains": (2, 2),
    "Fd": (2, 2), "find": (2, 2),
    "Sl": (2, 3), "slice": (2, 3),
    "Od": (1, 1), "ord": (1, 1),
    "Ch": (1, 1), "chr": (1, 1),
    "Argv": (0, 0), "argv": (0, 0),
    "Srt": (1, 1), "sort": (1, 1),
    "SrtK": (2, 2), "sortBy": (2, 2),
    "Flt": (2, 2), "filter": (2, 2),
    "Mp": (2, 2), "map": (2, 2),
    "Enum": (1, 1), "enumerate": (1, 1),
    "Zip": (2, 2), "zip": (2, 2),
    "Chunk": (2, 2), "chunk": (2, 2),
    "Uniq": (1, 1), "uniq": (1, 1),
    "Flatten": (1, 1), "flatten": (1, 1),
    "Starts": (2, 2), "starts": (2, 2),
    "Ends": (2, 2), "ends": (2, 2),
    "Trim": (1, 1), "trim": (1, 1),
    "Upr": (1, 1), "upper": (1, 1),
    "Lwr": (1, 1), "lower": (1, 1),
    "Rep": (3, 3), "replace": (3, 3),
    "Env": (1, 1), "env": (1, 1),
    "Exit": (1, 1), "exit": (1, 1),
    "Log": (2, 2),
    "Assert": (1, 2), "assert": (1, 2),
    "Floor": (1, 1), "floor": (1, 1),
    "Ceil": (1, 1), "ceil": (1, 1),
    "Round": (1, 1), "round": (1, 1),
    "Pow": (2, 2), "pow": (2, 2),
    "Sqrt": (1, 1), "sqrt": (1, 1),
    "Clamp": (3, 3), "clamp": (3, 3),
    "Fmt": (1, None),
    "Guard": (2, 2),
    "Or": (2, 2),
    "Ok": (1, 1),
    "Err": (1, 1),
    "Unwrap": (1, 1),
    "IsErr": (1, 1),
    "ccall": (1, None),
    "Read": (1, 1),
    "Write": (2, 2),
    "Exist": (1, 1),
    "Conf": (1, 1),
    "App": (2, 2),
    "JsonP": (1, 1),
    "JsonS": (1, 1),
    "Now": (0, 0),
    "FmtTime": (1, 1),
    "Since": (1, 1),
    "FtVer": (0, 0),
    "Match": (2, 2),
    "Lines": (1, 1),
    "Pad": (2, 2),
    "Wc": (1, 1),
    "Head": (2, 2),
    "Go": (1, None), "go": (1, None),
    "Wait": (1, 1), "wait": (1, 1),
    "Sleep": (1, 1), "sleep": (1, 1),
    "Chan": (0, 0),
    "Put": (2, 2),
    "Take": (1, 1),
    "Par": (2, 2),
}

# Static return types of builtin calls (checker-only; reference VM semantics,
# success path only). Missing key / entry = unknown → never flagged. Arg-dependent
# builtins (C/P/S/Sl/Or/Ab/min/max/clamp/del) are handled in checker.type_of.
BUILTIN_RET: Dict[str, str] = {
    "O": "null", "print": "null",
    "Z": "int", "len": "int",
    "Rg": "list", "range": "list",
    "Sp": "list", "split": "list",
    "J": "str", "join": "str",
    "K": "list", "keys": "list",
    "Vls": "list", "values": "list",
    "H": "bool", "has": "bool",
    "Y": "str", "type": "str",
    "Iv": "int", "int": "int",
    "Fv": "float", "float": "float",
    "Sv": "str", "str": "str",
    "Bv": "bool", "bool": "bool",
    "Sm": "num", "sum": "num",
    "Od": "int", "ord": "int",
    "Ch": "str", "chr": "str",
    "Argv": "list", "argv": "list",
    "Fd": "int", "find": "int",
    "Cn": "bool", "contains": "bool",
    "Starts": "bool", "starts": "bool",
    "Ends": "bool", "ends": "bool",
    "Trim": "str", "trim": "str",
    "Upr": "str", "upper": "str",
    "Lwr": "str", "lower": "str",
    "Rep": "str", "replace": "str",
    "Fmt": "str",
    "JsonS": "str",
    "FmtTime": "str",
    "Pad": "str",
    "Match": "bool",
    "Exist": "bool",
    "Write": "bool",
    "App": "bool",
    "IsErr": "bool",
    "Now": "int",
    "Since": "float",
    "FtVer": "str",
    "Lines": "list",
    "Wc": "int",
    "Head": "str",
    "Floor": "int", "floor": "int",
    "Ceil": "int", "ceil": "int",
    "Round": "int", "round": "int",
    "Sqrt": "float", "sqrt": "float",
    "Pow": "num", "pow": "num",
    "Assert": "null", "assert": "null",
    "Log": "null",
    "Sleep": "null", "sleep": "null",
    # sequence transforms always build a list on success
    "Rv": "list", "rev": "list", "Rev": "list",
    "Srt": "list", "sort": "list",
    "SrtK": "list", "sortBy": "list",
    "Flt": "list", "filter": "list",
    "Mp": "list", "map": "list",
    "Enum": "list", "enumerate": "list",
    "Zip": "list",
    "Chunk": "list", "chunk": "list",
    "Uniq": "list", "uniq": "list",
    "Flatten": "list", "flatten": "list",
    "Par": "list",
}
