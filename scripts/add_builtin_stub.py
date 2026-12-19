#!/usr/bin/env python3
"""Generate paste-ready stubs for a new FT builtin across all registration sites.

Read-only by default: prints a stub for every site in the add-builtin scaffold
(ft_bench/new_builtin_scaffold.md). Does NOT modify source unless you pass
--out FILE (writes the stub report there).

Usage:
    python scripts/add_builtin_stub.py Foo --arity 1:1 --alias last \
        --doc "last element of a list"
    python scripts/add_builtin_stub.py Cnt --arity 1:1 --alias count \
        --doc "number of elements" --out _stubs_cnt.md
"""
from __future__ import annotations

import argparse
import re
import sys


def parse_arity(s: str) -> tuple[int, int | None]:
    """'1:1' -> (1,1); '1:N' or '1:' -> (1,None)."""
    m = re.fullmatch(r"(\d+)\s*:\s*(\d+|N)?", s.strip())
    if not m:
        raise argparse.ArgumentTypeError(f"bad arity {s!r}; use MIN:MAX or MIN:N")
    lo = int(m.group(1))
    hi = m.group(2)
    return lo, (None if hi in (None, "N") else int(hi))


def esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def render(name: str, alias: str | None, lo: int, hi: int | None, doc: str) -> str:
    names = f'"{name}"'
    if alias:
        names += f', "{alias}"'
    name_list = f'"{name}"' + (f', "{alias}"' if alias else "")
    arity_hi = "None" if hi is None else str(hi)
    arity_entry = f'"{name}": ({lo}, {arity_hi})'
    if alias:
        arity_entry += f', "{alias}": ({lo}, {arity_hi})'
    nparam = lo if hi is None or hi == lo else max(lo, 1)
    py_params = ", ".join(f"a{i}" for i in range(nparam)) or "x"
    need_c = (
        f'    Value x = need(a, n, 0, "{name}");\n'
        f'    (void)x; /* TODO: implement {name} */\n'
        f'    return v_null();'
    )

    return f"""# New builtin `{name}` — generated stubs

Reg sites: ft_bench/new_builtin_scaffold.md
Name: `{name}`  Alias: `{alias or '(none)'}`  Arity: {lo}:{arity_hi}
Doc: {doc}

## Site 1 - ft/builtins.py

### 1a. Python reference (SOURCE OF TRUTH)
```python
def _{alias or name.lower()}({py_params}: Any) -> Any:
    \"\"\"{name}: {doc}.\"\"\"
    # TODO: implement semantics here (this defines the spec).
    raise FTError("{name}: not implemented")
```

### 1b. BUILTINS dict entry
```python
    {name_list}: _{alias or name.lower()},
```

### 1c. BUILTIN_ARITY entry
```python
    {arity_entry},
```

## Site 2 - ft/codegen_c.py

### 2a. C runtime builtin
```c
static Value bi_{name}(Value* a, int n) {{
{need_c}
}}
```

### 2b. BI_TABLE dispatch entry
```c
    {{"{name}", bi_{name}}}{(',' + chr(10) + '    {{"' + alias + '", bi_' + name + '}}') if alias else ''},
```

## Site 3 - ft/codegen_js.py

### 3a. JS builtin
```js
function FT_{alias or name.lower()}(...args){{ /* TODO: implement {name} */ throw new Error("{name}: not implemented"); }}
```

### 3b. alias block
```js
const {name}=FT_{alias or name.lower()};
{"const " + alias + "=" + name + ";" if alias else ""}
```

## Site 4 - ft/codegen_native.py
Add `{name}` to the native supported set + lowering, or leave it out (native
gate will reject it). Keep VM/C/JS parity.

## Site 5 - ft/wasm_min.py (optional freestanding subset)
Only if it fits int/bool/null/list(/str). Else skip (documented WasmMinError).

## Site 6 - tests + docs
- ft_tests/test_stdlib.py or test_stdlib_more.py (VM behavior)
- ft_tests/test_backends_more.py (C+JS parity row)
- ft_docs builtin reference + CHANGELOG.md

## Verify
```
python -m ft_tests.test_stdlib
python -m ft_tests.test_c_codegen
python -m ft_tests.test_backends_more
python ft_bench/acceptance2.py
```
"""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("name", help="canonical short builtin name, e.g. Last")
    p.add_argument("--alias", help="long alias, e.g. last")
    p.add_argument("--arity", type=parse_arity, default=(1, 1),
                   help="MIN:MAX (MAX may be N for variadic), default 1:1")
    p.add_argument("--doc", default="", help="one-line description")
    p.add_argument("--out", help="write the stub report to this file (else stdout)")
    a = p.parse_args(argv)

    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", a.name):
        p.error("name must be an identifier")
    lo, hi = a.arity
    txt = render(a.name, a.alias, lo, hi, a.doc or a.name)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(txt)
        print(f"wrote {a.out}")
    else:
        sys.stdout.write(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
