# Changelog

## 1.4.7 — 2026-12-19 (install quality)

- Portable zip ships **`bin/ft.cmd` / `bin/ft.sh`** launchers (do not exec `.pyz` as a native binary)
- Scoop `pre_install` wrapper so `ft` shims always invoke Python (verified `scoop install` on Windows)
- `docs/INSTALL_VERIFY.md` install-path smoke (Release zipapp)
- `ft --version` (zipapp/CLI)

## 1.4.6 — 2026-12-19 (C backend full builtin parity)

- **codegen_c**: `Read` `Write` `Exist` `App` `Lines` `Pad` + earlier Json/Time/Match
- C backend builtin coverage **137/137** vs VM (file/text/JSON/time/glob complete)
- wasm freestanding cookbook **9** programs (sieve / two_sum / kadane / …)
- `run_all_evals` 97/97; PITFALLS #76–77
- acceptance2 **46/46** including `multimodel_10`

## 1.4.5 — 2026-12-18 (adoption + eval)

- Examples: `csvq`, `mdstats` (wordtool / logtool already present)
- `docs/SHOWCASE.md` showcase
- **Multimodel eval pack** (`ft_bench/multimodel/`): 10 gold tasks + vendor protocol + self-eval 10/10
- acceptance2 includes `multimodel_10`; longer step timeout for native_vm
- VM micro-perf (cached Function proto)

## 1.4.4 — 2026-12-18 (buildc concurrency)

- **`ft buildc` C99 concurrency**: `Go/Wait/Sleep` + `Chan/Put/Take` + `Par` run
  on real OS threads (Win32 / pthreads), matching ftvm. Task/Chan are first-class
  values (`Y(task)="t"` / `Y(chan)="c"`); unbounded MPMC `Chan`; join-all on exit;
  `Wait` re-raises task errors. wasm / `FT_NO_THREADS` falls back to sequential
  `Go` (JS-backend style).
- Fixed `Guard(()=>…, fb)` on the C backend (and made the compiler’s thunk
  wrapping explicit): a zero-arg lambda is used as the thunk instead of being
  double-wrapped and returned unevaluated.
- Differential tests: `ft_tests/test_c_codegen.py` Go/Wait/Chan/Par vs VM when
  a C compiler is present. Docs: `CONCURRENCY.md`, `C_LIMITS.md`,
  `ACCEPTANCE_ECOSYSTEM.md`.

## 1.4.3 — 2026-12-18 (native concurrency)

- **Native ftvm concurrency**: `Go/Wait/Sleep` + `Chan/Put/Take` + `Par` run on
  real OS threads (Win32 / pthreads). Interpreter stack is thread-local;
  `Chan` is an unbounded MPMC queue; join-all on exit. `Wait` re-raises task
  errors at the original `line:col` (parity with the Python VM).
- `Y(task)="t"` / `Y(chan)="c"` match the VM. `ccall` remains compile-time
  refused on native (no host FFI table).
- Differential tests: `go_*` / `chan_*` / `par_*` / `task_type` / `sleep_seq`
  parity + `wait_err` error format. Docs: `NATIVE_VM.md`, `CONCURRENCY.md`.

## 1.4.2 — 2026-12-18 (native C VM)

- **Native bytecode VM** (`ft_native/ftvm.c`): `ft buildx` / `ft nativevm` — fib(22) **~10 ms** vs ~380 ms Python VM
- Release ships `ftvm-fib-demo.exe`; portable zip includes `ft_native/`
- Native builtins: SrtK, Read/Write/Exist/App, JsonP/JsonS, Now/FmtTime/Since, Match
- Native seq parity: Srt/Uniq on maps yield `[k,v]` pairs; Zip/Flt/Mp/Chunk accept str/map
- JsonP accepts `NaN`/`Infinity`/`-Infinity` (matches `json.loads`); float print `nan`/`inf`
- Concurrency/ccall refused at compile time on native (clear error)
- VM integer opcodes + faster call/load (~25% fib speedup)

## 1.4.1 — 2026-12-18 (release automation + adoption)

- Release workflow auto-bumps Scoop (`ft-scoop`) and Homebrew (`homebrew-ft`) via `TAP_TOKEN`
- `scripts/bump_taps.py` offline/idempotent tap bump
- English README + Scoop/Homebrew install (bucket/tap)
- 8-lesson tutorial + `examples/wordtool` CLI
- GitHub Pages + CI badges; MIT LICENSE

## 1.4.0 — 2026-12-18 (ecosystem release)

Ecosystem-grade gates (E1–E10) closed: package manager, LSP/REPL, real `.wasm`
(freestanding via VS LLVM clang), FFI/ccall/embed, concurrency (Go/Wait/Chan/Par),
type-checker v2 (E201/W201/E202 visibility), Result API, docs site (tutorial/API/migrate),
CI matrix doc + CoC, 1000+ tests, golden 30, fuzz in gates. acceptance2 **43/43**.

Ecosystem-grade surface (ROADMAP_ECOSYSTEM X1–X5). Version file stays `1.3.1`
until release closeout; this section tracks the 1.4.0-dev change set.

### Added
- **Concurrency: `Go/Wait/Sleep` + `Chan/Put/Take` + `Par`** — real threads on
  the Python VM (`threading`); `Go(fn,…)` returns a Task (`Y(task)="t"`),
  `Wait(t)` / `Wait([t1,t2])` join and surface errors, `Chan()` is an unbounded
  MPMC queue, `Par(xs,fn)` is parallel map. JS backend runs sequentially
  (cached eager calls); `ft buildc` refuses these builtins at compile time.
  Docs: `ft_docs/CONCURRENCY.md`. Tests: `ft_tests/test_concurrency.py` (14),
  cookbook 31–34. Aliases: `go` `wait` `sleep`.
- **Checker v2 (E201/W201)** — `ft check` flags literal-type-incompatible
  binops (`1+"a"` → **E201** error) and literal-vs-annotation param/return
  mismatches (**W201** warn). Variables/calls stay unknown and never flagged.
  Runtime coercion is unchanged (`1+"a"` → `"1a"`): `ft check` is deliberately
  stricter than `ft run`. Docs: `ft_docs/DIAG_CODES.md`.
- **LSP (`python -m ft lsp [--stdio]`)** — JSON-RPC language server:
  diagnostics (same codes as `ft check`, 0-based lines), completion, go-to
  definition/references, hover arity. Tests: `ft_tests/test_lsp.py`.
  Docs: `ft_docs/LSP.md`, `site/docs.html` §5.
- **Packages (`ft pkg` / `ft.lock`)** — `ft pkg init/publish/install/list`,
  `ft build --pkg`, `ft.pkg` JSON manifest, semver subset (`*` `1.2.3`
  `^1.2.3` `~1.2.3`), path deps into `ft_packages/`, lockfile with
  name→version/source/sha256. Five example packages under
  `ft_packages_examples/`. Tests: `ft_tests/test_pkg.py`. Docs: `ft_docs/PKG.md`.
- **Result API** — `Ok(x)`/`Err(e)` build records (`Y(r)=="Ok"/"Err"`,
  payload `.v`/`.e`); `Unwrap(r)` (errors `Unwrap: Err <e>`, Guard-catchable),
  `IsErr(r)`. Tests: `ft_tests/test_result.py`.
- **Docs site finish (E8)** — `site/api.html` (authoritative builtins table:
  short name / alias / arity + Result + concurrency + pkg commands, generated
  from `ft/builtins.py` `BUILTIN_ARITY`) and `site/migrate.html`
  (Python→FT and JS→FT cheat sheets with the high-frequency PITFALLS traps),
  both linked from `site/index.html` and the `site/docs.html` nav.
- **`ft_docs/ACCEPTANCE_ECOSYSTEM.md`** — E1–E10 scorecard (6 green /
  4 partial: CI-matrix doc, wasm toolchain dependency, 637<1000 tests, CoC)
  with reproducible gate links (acceptance2 30/30, cookbook 40/40, pkg/lsp/
  repl/concurrency/result suites).

## 1.3.1 — 2026-12-18

Release closeout + small language sugar (batch P1/P2, items 361–369).

### Added
- **`for i in 0..n` statement sugar** — desugars at parse time to `V i Rg(n)`
  (general `for i in a..b` → `V i Rg(a,b)`; `for x in xs` → `V x xs`).
  New `..` range token (number lexer never folds `..` into a float).
  `fmt` prints the canonical `V` form. Tests: `ft_tests/test_sugar_131.py`.
- **`Or(a,b)` builtin** — null-based default: returns `a` when `a` is not `null`,
  else `b`. **Not** truthy-based: `Or(0,5)`→`0`, `Or(false,5)`→`false`,
  `Or("",5)`→`""`, `Or(null,5)`→`5`. VM / JS / C all implement it.
  Docs: `AGENT_CARD.md`, `SPEC.md`. Tests: `ft_tests/test_sugar_131.py`.
- **`ft fmt --diff`** — print a unified diff of source vs formatted source;
  exit **1 if dirty**, **0 if clean**. Does not modify the file (unlike `-w`).
  Tests: `ft_tests/test_sugar_131.py`.

### Fixed
- **L8 closed (F3 already in tree, now release-pinned)** — map literal before a
  `{` block parses correctly; `{` in expression-start position is always a map
  literal. `LIMITS.md` L8 marked FIXED.

### Changed
- **`LIMITS.md` L7 policy pinned** — missing-key `d[k]` is a VM hard error and is
  **not** the defaulting read; required style is `G(d,k,default)` (presence via
  `H`). JS miss-path divergence stays documented and is out of scope for 1.3.x.
- `ft_docs/ACCEPTANCE_V5.md` archived (26/26 acceptance2 + 22 sugar tests).
- `ft_docs/AGENT_CARD.md` + `site/index.html` synced with 1.3.1 surface
  (`for` range, `Or`, `fmt --diff`).
- `ft_docs/RELEASE_1_3_1.md` one-pager.

## 1.3.0 — 2026-12-18

Generation ergonomics, C-backend honesty, and language sweets (batch H/K + L2/L3/L5).

### Added
- **`Rg(a,b)` two-arg range** — `Rg(n)`→`[0..n)`, `Rg(a,b)`→`[a..b)` (Python `range(a,b)`, no step). VM / JS / C backends all updated; `ft translate` emits `Rg(a,b)` directly. Tests: `ft_tests/test_l2_lang.py`, `ft_tests/test_l2_parity.py`.
- **Scientific-notation floats** — `1e-3` `2.5E2` `1e+2` lex as one numeric token and parse as float (`Y`=`f`). Incomplete `1e` / `1e-` are not exponents.
- **Readable recursion limit** — runaway recursion raises `recursion limit: 256` (FTError with line:col) instead of a raw Python `RecursionError`. Mutual recursion included. `ft/vm.py` `MAX_CALL_DEPTH`.
- **`ft translate file.py [-o out.ft]`** *(draft)* — heuristic Python → FT
  translation (def/return/if/elif/for/while/print, multi-assign, f-strings,
  basic comprehensions and method desugars). Unsupported constructs become
  `// py-drop:` comments. 3 samples in `ft_bench/translate/` all pass
  `ft parse` (3/3) and 2/3 match Python stdout exactly. Tests in
  `ft_tests/test_translate.py`, implementation `ft/translate.py`.
- **`ft stats`** *(draft line)* — summarizes `ft_bench/*results*.json`
  first-pass rates and o200k token sums per suite (gen/med/med2/…).
- **`ft gen --fix`** *(draft)* — runs `fmt -w` before the
  `check → fmt --check → run` pipeline so non-canonical source is normalized
  instead of failing the fmt gate. Tests in `ft_tests/test_toolchain.py`.
- **`return` / T-tail (release notes)** — `return e` / bare `return` exit the
  current function from anywhere (`~`/`V`/`T` included); `T c{a}:{b}` as the
  **function last statement** returns the taken branch value. Both were already
  in the tree and pinned by `ft_tests/test_return.py`; this release documents
  them as supported generation surface (see `ft_docs/SPEC.md` §5).
- **`ft gen file.ft`** — one-command generation pipeline: `check` →
  `fmt --check` → `run`. Exits non-zero on the first failing step and prints
  `[gen] check|fmt --check|run` / `[gen] FAIL …` markers. Tests in
  `ft_tests/test_toolchain.py`.
- **`ft buildc` / `ft native` reject unknown builtins** — the 12 VM builtins the
  C runtime does not implement (`Read Write App Exist JsonP JsonS Now FmtTime
  Since Match Lines Pad`) now fail at **compile time** with
  `C backend does not implement builtin(s): …` instead of silently emitting
  `env_get` and dying at runtime. User shadowing of those names is respected.
  API: `ft.codegen_c.CBackendError`, `find_unsupported_builtins`.
  Tests in `ft_tests/test_c_codegen.py`. Docs: `ft_docs/C_LIMITS.md`.
- **`ft_bench/med3/`** — 8 NEW medium one-shot tasks (30–70 lines) using
  return / T-tail / Fmt / Guard. First-pass frozen in
  `med3_results_firstpass.json`; report `ft_bench/med3_report.md`.
  Measured: FT 7/8 vs checks (**8/8 vs solutions**), Python 7/8 (same check
  bug), FT o200k **0.95×** Python, chars **0.69×**.
- **SPEC 附录 A** — one-page stdlib API table (`ft_docs/SPEC.md`).

### Changed
- **`Read`/`Write`/`App` preserve newlines exactly** (`newline=""`): CRLF stays
  CRLF on every platform. `Lines` strips one trailing `\r` per line.
  Tests: `ft_tests/test_crlf_paths.py` (CRLF + paths with spaces).
- **`fmt` keeps top-level scripts bare** — no forced `F main` wrap. Idempotent.
  Tests: `ft_tests/test_fmt.py`.
- **`ft translate` `range(a,b)` → `Rg(a,b)`** (was `Sl(Rg(b),a)`).
- `ft_docs/TOOLCHAIN.md` documents `ft gen` and the buildc unknown-builtin error.
- `ft_docs/PERF.md` refreshed (fib(20): VM 131.0 ms / Node 70.0 ms / native C 4.0 ms).
- `ft_docs/PITFALLS.md` items **61–70** (Rg, sci notation, recursion, int64,
  map-key collapse quirk `{1:true}`, newline-preserving IO, `Lines`/`CRLF`,
  paths with spaces, fmt script shape, JS float gap).
- `ft_docs/AGENT_CARD.md` synced: return/T-tail, float/`Y` codes, map keys,
  `Rg(a,b)`, scientific notation.

### Notes
- med3 first-pass is the first set where **no FT failure was a language gap**;
  the single miss was a hand-computed DP check string (harness bug). See
  `ft_bench/med3_report.md` Part 1 for the honest split.
- VM map literal insertion can collapse `1`/`true` and `1`/`1.0` keys
  (Python `dict` storage); runtime lookup stays `ft_eq`-strict. Documented in
  NUMPOLICY + PITFALLS #65 — not fixed this release.
- JS float boxing (item 242) remains open; VM/C are the numeric reference.

## 1.2.1 — 2026-12-17

Semantics notes, diagnostics and tooling (batch G2/G4/G5 subset).

### Added
- **`ft doctor`** — environment self-check: ft version, Python version, node,
  C compiler, `ft_tests/` test count.
- **`ft_docs/C_LIMITS.md`** — C backend builtin coverage vs VM (12 missing:
  `Read/Write/Exist/App/JsonP/JsonS/Now/FmtTime/Since/Match/Lines/Pad`,
  silently compiled as variable refs), plus map-key type-strictness (157) and
  `G` default vs index-miss semantics (161) with the VM-vs-JS divergence table.
- **`ft_tests/test_g2_notes.py`** — pins: type-strict map keys on VM
  (`{1:0}` ≠ `{"1":0}`), `G(d,k,def)` default vs `d[k]` throw, CLI errors never
  print raw tracebacks, `ft doctor` smoke.

### Notes
- Map keys: VM is type-strict end-to-end (`ft_eq`); JS backend still folds
  literal keys through plain-object coercion — item 157 stays **open** for the
  JS/C backends.
- CLI: top-level exceptions were already mapped to `ft error: <msg>` in
  `ft.cli.main`; now covered by regression tests (item 172).

## 1.2.0 — 2026-12-17

Release / engineering hardening: project scaffolding, packaging, docs and a
comprehensive acceptance gate.

### Added
- **`ft new <dir>`** — project scaffold: `main.ft`, `ft.json`
  (`name` / `entry` / `version`), `README.md` snippet, `main_test.ft`.
  The scaffold runs with `ft run main.ft` and is green under `ft test .`.
- **`ft pack <dir> [-o app.ftpack]`** — bundle every `.ft` file (plus `ft.json`)
  into a zip-based `.ftpack`. `ft run app.ftpack` extracts to a temp dir and
  runs the entry (`ft.json` entry → `main.ft` → the sole `.ft` file).
  Documented in `ft_docs/TOOLCHAIN.md`.
- **`ft_bench/acceptance2.py`** — comprehensive PASS/FAIL table covering the
  11 unit suites, the 30 cookbook examples, `hello` / `feat_demo`,
  `check --json`, `fmt --check`, `gen_pipeline` smoke and `run_diff.py`.
- **`ft_docs/CONTRIBUTING.md`** — the six AST dispatch points (checker stmt,
  compiler `is_expr`/`_emit_stmt`, fmt `_stmt_lines`, codegen_js
  `collect_locals`/`stmt`, codegen_c `is_expr`/`gen_stmt`, lexer/parser) as a
  PR checklist.
- **`ft_docs/INVARIANTS.md`** — 20 semantic invariants, each mapped to the
  tests that pin it.
- **`ft_bench/perf_quick.py`** + **`ft_docs/PERF.md`** — fib(20) timing:
  FT VM vs Node JS vs native C (when a compiler is found).
- **`ft_tests/test_project.py`** — coverage for `ft new` / `ft pack` /
  `ft run .ftpack`.
- `site/index.html` — 1.2 feature blurb (break/continue, Fmt, Guard,
  file/JSON/time, `check --json`).

### Release pack
- `ft/version.py` bumped to **1.2.0**.
- `ft_bench/build_dist.py` rebuilds `ft/dist/ft.pyz`.
- `ft_bench/build_portable.py` rebuilds `dist/ft-portable.zip`.

## 1.1.0 — 2026-12-17

Engineering / developer experience release.

### Added
- **`ft fmt`** — pretty-printer for FT source (`python -m ft fmt file.ft [-w]`).
  Canonical style: one function per section with blank lines between items,
  `F name(a,b)=expr` kept on one line when it fits 60 columns (otherwise a
  `{ ... }` block), consistent spaces around `=` and ternary `?` / `:`, short
  lists/maps on one line (long ones break one entry per line), 2-space indent.
  Idempotent: `fmt(fmt(x)) == fmt(x)`, and `parse(fmt(x))` always works.
  Note: `//` comments and stable anchors (`name#a3f2`) are not preserved
  (they never reach the AST). Implemented in `ft/fmt.py`, tests in
  `ft_tests/test_fmt.py`.
- **`Argv()` builtin** — command-line arguments after the script file, as a
  list of strings (`python -m ft run app.ft cmd arg ...`). Wired through the
  VM (`ft/builtins.py`), the CLI (`ft fmt`/`ft run`/`ft native` pass args on),
  and consistent with the existing JS (`process.argv`) and C (`main(argc,argv)`)
  backends, so the same program takes arguments under `run`, `native` and `node`.
- **`ft_apps/`** — three real medium programs (40–120 lines each), each verified
  under VM, native C and JS:
  - `wordstats.ft` — word-frequency top10, longest word, word/unique counts
    (text from `Argv()` or an embedded sample).
  - `csvsum.ft` — parses embedded CSV, sums each numeric column, prints a
    padded table with a TOTAL row.
  - `todo.ft` — in-memory todo CLI driven by an `Argv()` command sequence:
    `add <text> | list | done <n> | rm <n> | help`.
- `ft/version.py` — single source of truth for `__version__`.

### Fixed
- JS codegen: early `return null` was emitted after the *first* statement of an
  `if`/`else` branch when the `if` was the tail statement, silently cutting the
  branch short (fixed in `ft/codegen_js.py`).
- JS codegen: `Od` / `Ch` (ord/chr) were missing from the JS runtime.

### Release pack
- `ft_bench/build_dist.py` refreshes the standalone zipapp `ft/dist/ft.pyz`.
- `ft_bench/acceptance.py` now also runs the fmt tests and smoke-tests the
  three `ft_apps/` programs (VM + native + JS).

## 1.0.0

Initial language: lexer/parser/AST, bytecode compiler + stack VM, JS and C99
backends, checker, imports, records, zipapp distribution.

