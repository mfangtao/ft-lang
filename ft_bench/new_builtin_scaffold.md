# Add-a-builtin scaffold (FT)

Checklist of every site a new builtin touches. Follow top-to-bottom.
`Foo` = canonical short name (e.g. `Last`), `foo` = long alias (e.g. `last`).
Most sites are mechanical; `checker.py` / `lsp.py` / the C gate auto-derive
from `builtins.BUILTINS` / `BUILTIN_ARITY` / `BI_TABLE`, so they need **no**
manual edit if you fill the tables below.

Generate paste-ready stubs for a name:

```bash
python scripts/add_builtin_stub.py Foo --arity 1:1 --alias last --doc "last element of a list"
```

## Site 1 — `ft/builtins.py` (3 edits, one file)

1. Implement the Python reference (this is the **spec** every backend mirrors):
   ```python
   def _foo(xs: Any) -> Any:
       """Last(xs): last element of a non-empty list."""
       xs = _seq(xs, "Foo")
       if not xs:
           raise FTError("Foo: empty list")
       return xs[-1]
   ```
2. Register the dispatch entry **and** its long alias in the `BUILTINS` dict
   (near the `… "Rv": _rev, "Srt": _srt …` block):
   ```python
   "Foo": _foo, "foo": _foo,
   ```
3. Register the arity `(min, max)` in `BUILTIN_ARITY` (`max=None` = variadic):
   ```python
   "Foo": (1, 1), "foo": (1, 1),
   ```

> `checker.py` and `lsp.py` do `from .builtins import BUILTINS, BUILTIN_ARITY`
> and pick the new entries up automatically — no edit needed there.

## Site 2 — `ft/codegen_c.py` (2 edits)

1. Implement the C runtime builtin (in the `_RT_BUILTINS` blob), matching the
   Python semantics exactly (this is what `ft buildc` emits):
   ```c
   static Value bi_Foo(Value* a, int n) {
       Value x = need(a, n, 0, "Foo");
       List* l = seq_list(x, "Foo");
       if (l->n == 0) arg_err("Foo: empty list");
       return l->v[l->n - 1];
   }
   ```
2. Register it in the `BI_TABLE` dispatch (near `{"Srt", bi_Srt}, …`) under both
   names:
   ```c
   {"Foo", bi_Foo}, {"foo", bi_Foo},
   ```

> The `find_unsupported_builtins` gate (armed by the acceptance2
> **buildc unknown builtin** row) reads `BI_TABLE` via `_c_builtin_names()`.
> Add the entry or `ft buildc` refuses to compile any program using `Foo`.

## Site 3 — `ft/codegen_js.py` (2 edits)

1. Implement the JS builtin:
   ```js
   function FT_foo(xs){ xs=FT_seq(xs,"Foo"); if(!xs.length) throw new Error("Foo: empty list"); return xs[xs.length-1]; }
   ```
2. Add the alias line(s) in the `const …` alias block (both short and long):
   ```js
   const Foo=FT_foo;
   const foo=Foo;
   ```

## Site 4 — `ft/codegen_native.py` (1 check)

The native backend has its own **unsupported-builtin gate** (raises `FTError`
for builtins it cannot lower). Either add `Foo` to its supported set + lowering,
or leave it out — but then `ft gen`/native runs of `Foo` will be rejected there.
Keep VM / C / JS parity; native is best-effort.

## Site 5 — `ft/wasm_min.py` (optional, freestanding subset)

Only if `Foo` belongs in the no-libc int/bool/null/list(/str) subset: add a case
in `WasmMinGen.call()` (and a runtime helper in `_C_RT` if it needs one). If it
needs floats/strings/maps/closures, **skip** and let the existing
`WasmMinError("… not in freestanding subset")` stand — documented in
`ft_docs/WASM.md`.

## Site 6 — tests + docs

- Behavioral coverage: `ft_tests/test_stdlib.py` / `test_stdlib_more.py`
  (VM), plus a row in `ft_tests/test_backends_more.py` (C+JS parity) and/or
  `test_native_vm.py` if native lowers it.
- Docs: add `Foo` to the builtin reference in `ft_docs/` and a `CHANGELOG.md`
  entry.

## Parity rule

The Python `_foo` in Site 1 is the **single source of truth**. The C, JS and
native versions must reproduce its edge cases (empty input, coercion via
`_seq`/`_to_str`, arity). The differential runner (`ft_bench/run_diff.py`) and
the backend parity tests are what catch drift — run them before you ship.

## Quick apply order

1. `scripts/add_builtin_stub.py Foo …` → review the stubs.
2. Site 1 (Python + tables) → run `python -m ft_tests.test_stdlib`.
3. Site 2 (C) → run `python -m ft_tests.test_c_codegen` + acceptance2 **buildc** row.
4. Site 3 (JS) → run `python -m ft_tests.test_backends_more`.
5. Sites 4–6 as applicable.
6. Full gate: `python ft_bench/acceptance2.py`.
