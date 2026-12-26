# Contributing to FT

This checklist is for anyone changing the language surface (new syntax, new
statement/expression node, new builtin shape). The pipeline is shared:

```
source → lexer → parser (AST) → {checker, compiler, fmt, codegen_js, codegen_c} → run
```

A new AST node that is only handled in one of these stages will silently
break another. Walk every row before you merge.

## Six dispatch points (plus lexer/parser)

When you add or change an AST node (`ft/ast.py`), update **all** of these:

| # | Stage | File | Dispatch entry | What it must learn |
|---|---|---|---|---|
| 1 | Checker | `ft/checker.py` | `Checker.stmt` (and `Checker.expr` if it is an expression node) | scopes, undefined names, arity, field checks, warnings |
| 2 | Compiler (bytecode VM) | `ft/compiler.py` | `Compiler.is_expr`, `Compiler._emit_stmt` (and `compile_expr`) | is-it-a-statement vs expression; emit opcodes |
| 3 | Pretty-printer | `ft/fmt.py` | `_stmt_lines` (and the matching `_expr` helper) | canonical source shape; keep `fmt(fmt(x))==fmt(x)` |
| 4 | JS backend | `ft/codegen_js.py` | `JSCompiler.collect_locals`, `JSCompiler.stmt` (and `expr`) | local bindings + JS emission |
| 5 | C backend | `ft/codegen_c.py` | `CCompiler.is_expr`, `CCompiler.gen_stmt` (and `gen_expr`) | C99 emission; last-stmt return discipline |
| 6 | Lexer + parser | `ft/lexer.py`, `ft/parser.py` | token table / `Parser` productions | keywords, operators, productions |

Also check:

- `ft/builtins.py` — if the node is really a builtin call, register both
  `BUILTINS` and `BUILTIN_ARITY` (they must stay aligned; see
  `test_tables_aligned`).
- `ft/sigla.py` / docs — only if the surface changes what an LLM should emit.
- `ft_tests/` — every new node needs at least one VM test; add a JS/C parity
  case in `ft_tests/test_diff_backend.py` (or a focused parity test) when the
  backends claim to support it.

## Checklist (copy into the PR)

```markdown
- [ ] `ft/ast.py` node added / updated
- [ ] `ft/lexer.py` tokens (if new keyword/operator)
- [ ] `ft/parser.py` productions
- [ ] `ft/checker.py` `stmt` / `expr` dispatch + any new diag codes
- [ ] `ft/compiler.py` `is_expr` + `_emit_stmt` / `compile_expr`
- [ ] `ft/fmt.py` `_stmt_lines` / `_expr` + idempotence test
- [ ] `ft/codegen_js.py` `collect_locals` + `stmt` / `expr`
- [ ] `ft/codegen_c.py` `is_expr` + `gen_stmt` / `gen_expr`
- [ ] `ft/builtins.py` tables (if applicable)
- [ ] tests: VM, fmt round-trip, JS parity, C parity (or explicit skip)
- [ ] `python ft_bench/acceptance2.py` green
- [ ] SPEC.md / AGENT_CARD.md updated if the surface changed
- [ ] CHANGELOG entry under Unreleased
- [ ] breaking change? follow [BREAKING.md](BREAKING.md) (deprecation → next MAJOR)
- [ ] cutting a release? follow [RELEASE_RUNBOOK.md](RELEASE_RUNBOOK.md)
```

## Local commands

```bash
python -m ft_tests.test_ft          # single suite
python ft_bench/acceptance2.py      # full release gate
python ft_bench/run_cookbook.py     # 44 cookbook examples
python ft_bench/run_diff.py         # 50 differential programs on the VM
python ft_bench/build_dist.py       # rebuild ft/dist/ft.pyz
python ft_bench/build_portable.py   # rebuild dist/ft-portable.zip
```

## Style rules for generated FT

Follow `ft_docs/SPEC.md` §8: one-liners `F name(args)=expr`, `?:` over nested
`T`, short builtin codes (`O G P C Sp Rg`), no comments, no blank lines. The
formatter (`ft fmt`) is the canonical shape — do not hand-fight it.

## Numeric / boxing policy

VM is the reference semantics. JS boxes non-integer numerics (`FT_fl`, so
`Y(2.0)=="f"` on every backend) and map keys are type-strict (`1` ≠ `"1"` ≠
`true`); the VM-only literal-insert collapse of `1`/`true` keys is a documented
quirk (LIMITS L1). Before touching equality, division, or map code, read
`ft_docs/NUMPOLICY.md` and run `python -m pytest ft_tests/test_semdec_j1.py
ft_tests/test_floatbox.py -q` — those suites pin the cross-backend behavior.

## Error messages

Runtime and checker diagnostics carry `line:col` and a stable code
(`E001`–`E005`, `W101`–`W104`; see `ft_docs/DIAG_CODES.md`). New checks get a
new code — never invent a free-form string without a code.

## Breaking changes

Removals or meaning changes to published surface (syntax, builtins, CLI
flags, diagnostic codes, output formats) must follow
[BREAKING.md](BREAKING.md): deprecate in a MINOR with a migration line,
remove only in the next MAJOR with a CHANGELOG before/after.

## Cutting a release

Maintainers: the end-to-end ship checklist (version bump, gates, tag,
`release.yml` → bump-taps, asset/tap verification, failure modes) lives in
[RELEASE_RUNBOOK.md](RELEASE_RUNBOOK.md).
