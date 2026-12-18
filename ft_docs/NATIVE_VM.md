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

## v1 builtins

`O Z P G S C Rg Sp J K Vls H D Y Iv Fv Sv Bv Sm Mn Mx Ab Rv Cn Fd Sl Od Ch`
`Srt Uniq Flatten Enum Zip Starts Ends Trim Upr Lwr Rep Fmt Guard Or Exit
Assert Floor Ceil Round Pow Sqrt Lines Pad Argv Env Ok Err IsErr Unwrap
Flt Mp Chunk Clamp` (+ English aliases).

Not in v1: `Go/Wait/Sleep/Chan/Par`, file/json/time (`Read/Write/JsonP/Now/...`),
`SrtK`, `ccall`.

## Performance (MSVC /O2, warm)

| program | Python VM | native ftvm |
|---------|-----------|-------------|
| `fib(22)` | ~380 ms | **~10 ms** (target < 20 ms) |

## Layout

- `ft_native/ftvm.h` / `ftvm.c` — value repr, stack machine, builtins
- `ft/codegen_native.py` — Module → C data, `buildx`, `nativevm`
- `ft_tests/test_native_vm.py` — differential (skip if no `cl`/gcc)
