# NATIVE_VM — FT bytecode → C interpreter

Drop Python from the hot path: `ft.compiler` bytecode is embedded as C data and
executed by `ft_native/ftvm.c`, linked to a native exe via MSVC/gcc.

## Pipeline

```
.ft  --parse/compile-->  Module  --codegen_native-->  prog.bc.c
                                                          +
                                                     ft_native/ftvm.c
                                                          |
                                                     cl/gcc → prog.exe
```

## CLI

```bash
python -m ft buildx ft_examples/fib.ft -o prog     # write prog.exe (+ prog.bc.c)
python -m ft nativevm ft_examples/fib.ft          # build to temp and run
python -m ft_tests.test_native_vm                 # VM vs native differential
```

## Semantics (must match `ft/vm.py`)

| Rule | Behavior |
|------|----------|
| floor div | `int / int` → `a // b` (floor, not C trunc) |
| `%` | sign of divisor (Python) |
| `==` | type-strict: `1 != true` |
| truthiness | Python (`0`, `""`, `[]`, `{}`, `null`, `false` falsy) |
| maps | ordered; `K`/`to_str` follow insertion order |
| `to_str` | `null/true/false`, int, integral float as int, `Rec{k:v}`, `[..]`, `{k:v}` |
| float print | `nan` / `inf` / `-inf` (matches Python `str`) |
| seq ops | `Srt/SrtK/Uniq/Flt/Mp/Enum/Zip/Chunk` accept list, str→chars, map→`[k,v]` pairs |
| `JsonP` | matches `json.loads`, including `NaN` / `Infinity` / `-Infinity` (and `1e999`→inf); `JsonS` rejects non-finite |
| call depth | 256 (`recursion limit`) |
| `Guard(e,f)` | compiler wraps `e` in thunk; C uses `setjmp` |

v1 int-first; floats are tagged (`VT_FLT`) and supported for arith/print.
String `Z`/indexing count UTF-8 code points.

## Uncaught error format

A runtime error that is not caught by `Guard` prints one line to stderr and
exits non-zero:

```
ft error: line:col: msg
```

This matches the Python VM CLI boundary (`ft error: ` + `FTError.format()`
= `line:col: message`). Source positions come from per-instruction `lines`/`cols`
embedded by `codegen_native`, synced exactly like `ft/vm.py` (pure stack loads
`LOAD_CONST/LOAD_NAME/POP/DUP` do not advance the reported position). Covered
by `test_native_vm.test_uncaught_error_format` (div0, index OOB, undefined name,
assert, recursion limit).

## int overflow: WRAP (not arbitrary-precision)

**Authoritative policy: `ft_docs/NUMPOLICY.md` §6** (VM unbounded / native int64 wrap /
JS double). This section is the native-side detail.

Native `VT_INT` is 64-bit and **wraps on overflow** (two's complement). This is
a deliberate divergence from the Python VM (arbitrary-precision ints):

| expr | Python VM | native ftvm | JS (double) |
|------|-----------|-------------|-------------|
| `9223372036854775807 + 1` | `9223372036854775808` | `-9223372036854775808` | `9223372036854775808` |
| `9223372036854775807 * 2` | `18446744073709551614` | `-2` | `18446744073709551616` |
| doubling loop to 2^70 | `1180591620717411303424` | `0` | `1180591620717411303424` |

In-range arithmetic is exact and matches the VM. **Overflow is not an error** —
it wraps (not `FTError`). Policy pinned by `test_native_vm.test_int64_overflow_wrap`
and `test_native_vm.test_native_large_int_wrap_print`. (Do not rely on overflow for
cross-backend parity; keep values within ±2^63. VM large-int print is pinned by
`test_native_vm.test_vm_large_int_print`; the VM↔native divergence itself is
pinned by `test_native_vm.test_cross_backend_overflow_differs` — parity suites
must **skip** overflow/large-int cases.)

## Float representation

`to_str`/print matches Python `str()`:

- `nan` / `inf` / `-inf`
- integral float prints as an int (`2.0`→`2`, `1e20`→`100000000000000000000`)
- other floats use the **shortest round-trip** form (Python `repr`): `0.1`→`0.1`,
  `0.1+0.2`→`0.30000000000000004`

Locked by the `float_repr` parity case. Remaining known residual: the error
message text for `Z`/`len` on a non-sequence still differs (`object of type
'float' has no len()` in the VM vs `len: not a sequence` in native) — format and
`line:col` match; only the wording differs.

## JsonP("2.0") residual

`JsonP("2.0")` → float (`Y`=`f`) but the integral-float print rule drops the
trailing `.0` (`JsonS`/print → `2`). Type is preserved (`f`); `== 2` is true.
Native ftvm agrees with the VM here. Full table in `ft_docs/NUMPOLICY.md` §1
("JsonP(\"2.0\") residual").

## v1 builtins

`O Z P G S C Rg Sp J K Vls H D Y Iv Fv Sv Bv Sm Mn Mx Ab Rv Cn Fd Sl Od Ch`
`Srt Uniq Flatten Enum Zip Starts Ends Trim Upr Lwr Rep Fmt Guard Or Exit
Assert Floor Ceil Round Pow Sqrt Lines Pad Argv Env Ok Err IsErr Unwrap
Flt Mp Chunk Clamp` (+ English aliases).

File/json/time + SrtK: `Read Write Exist App JsonP JsonS Now FmtTime Since
Match Lines Pad SrtK`.

**Concurrency (real OS threads):** `Go/Wait/Sleep` + `Chan/Put/Take` + `Par`
(+ aliases `go`/`wait`/`sleep`). Win32 threads on MSVC, pthreads elsewhere.
`Y(task)="t"`, `Y(chan)="c"`. Join-all on exit. See `ft_docs/CONCURRENCY.md`.

Not in v1: `ccall` (compile-time refuse; no host FFI table in ftvm).

## Concurrency in ftvm

| Rule | Behavior |
|------|----------|
| `Go(fn,…)` | real OS thread; returns Task immediately |
| `Wait(t)` / `Wait([t…])` | join; re-raises the task error at its original `line:col` |
| `Sleep(ms)` | blocks the current thread |
| `Chan`/`Put`/`Take` | unbounded MPMC queue (mutex + condvar) |
| `Par(xs,fn)` | one `Go` per item, `Wait` all |
| exit | join every pending task (fire-and-forget) |
| shared containers | **not locked** — same contract as the Python VM |

Interpreter state (stack, iterators, error slots, Guard) is **thread-local**.
Heap values (list/map/record/string) are shared without locks; use `Chan` or
per-task structures for hand-off. Covered by the `go_*` / `chan_*` / `par_*`
parity cases and `wait_err` error-format case in `ft_tests/test_native_vm.py`.

## Performance (MSVC /O2, warm)

| program | Python VM | native ftvm |
|---------|-----------|-------------|
| `fib(22)` | ~45 ms | **~7 ms** (target < 20 ms) |

`call_value` reuses frames/binds from a thread-local free list (pooled
closure-captured frames are pinned and never reused); fib(22) subprocess
best went ~10 → ~7 ms (2026-12-22). Guard `longjmp` unwinds abandon
active frames (never pooled — same leak-the-frame behavior as before).

## Layout

- `ft_native/ftvm.h` / `ftvm.c` — value repr, stack machine, builtins
- `ft/codegen_native.py` — Module → C data, `buildx`, `nativevm`
- `ft_tests/test_native_vm.py` — differential (skip if no `cl`/gcc)
