# FT Statement-Level Coverage Checklist

Every FT statement form, with the `ft_tests/` files that pin it. A row is
"covered" when at least one named test both parses and executes that form.
Keep this table in sync when adding statement syntax (see `ft_docs/CONTRIBUTING.md`
for the six AST dispatch points each new form must touch).

| # | Statement form | Example | Covered by | Status |
|---|---|---|---|---|
| 1 | Name assignment | `x=expr` | `test_ft`, `test_ctrl`, `test_return`, `test_semclose` | covered |
| 2 | Multi-assign (list destructure) | `a,b=expr` | `test_multi.test_multi_from_list`, `test_multi.test_multi_too_few_errors`, `test_ctrl` | covered |
| 3 | Index assign | `x[i]=expr` | `test_ctrl.test_nested_list_assign`, `test_io_time.test_op_assign_index`, `test_stdlib` | covered |
| 4 | Nested index assign | `x[i][j]=expr` | `test_ctrl.test_triple_nested_assign`, `test_c_codegen` | covered |
| 5 | Compound assign (`+=` family) | `x+=e`, `x[i]*=e`, `s+=t` | `test_io_time.test_op_assign_name/index/str` | covered |
| 6 | While | `~cond{stmts}` | `test_ctrl`, `test_return`, `test_diff_backend` PROGRAMS, `test_semclose` | covered |
| 7 | For-each | `V x xs{stmts}` | `test_ft.test_sum_for`, `test_ctrl`, `test_multi`, `test_return` | covered |
| 8 | If / else | `T c{…}` / `T c{…}:{…}` | `test_ctrl.test_num_bool_eq`, `test_return`, `test_sc`, `test_semclose` | covered |
| 9 | If without else (T-tail → null) | `F f(){T c{1}}` | `test_return` (T-tail suite), `ft_docs/PITFALLS.md` #44 | covered |
| 10 | `break` | in `~`/`V` | `test_ctrl.test_break_not_in_loop_error`, `test_ctrl.test_nested_break_hits_inner_only` | covered |
| 11 | `continue` | in `~`/`V` | `test_ctrl` (loop suite), `test_project` | covered |
| 12 | Bare `return` (→ null) | `return` | `test_return` | covered |
| 13 | `return expr` (same line) | `return e` | `test_return`, `test_g2_notes`, `test_guard` | covered |
| 14 | Expression statement | `f(x)` / `O(x)` | `test_ft`, `test_stdlib`, `test_notes` | covered |
| 15 | Single-expression fn | `F f(x)=expr` | `test_ft`, `test_guard.test_guard_in_expression`, `test_prec` | covered |
| 16 | Block fn (tail expr = return) | `F f(){… expr}` | `test_ft.test_sum_for`, `test_multi.test_multi_last_stmt_returns_null` | covered |
| 17 | T-tail as function tail | `F f(){T c{a}:{b}}` | `test_return` (tail suite), `ft_docs/INVARIANTS.md` #1 | covered |
| 18 | Record decl | `R Pt{x:n,y:n}` | `test_ft`, `test_multi`, `test_fmt`, `test_toolchain` | covered |
| 19 | Import | `I "lib.ft"` | `test_ft_extra.test_module_import`, `test_io_time.test_import_cycle_error` | covered |
| 20 | Top-level script (implicit main) | bare stmts at top level | `test_ctrl.test_script_hello`, `test_ctrl.test_mixed_main_and_script_errors` | covered |
| 21 | Anchors (ignored) | `F f#a1(x)=…` | `test_ft_extra.test_anchor_parses`, `test_notes.test_anchor_still_ignored` | covered |
| 22 | `break`/`continue` outside loop → error | `F f(){break}` | `test_ctrl.test_break_not_in_loop_error` | covered |
| 23 | Lambda expression (not a stmt) | `(x)=>e` | `test_ft`, `test_guard`, `test_prec` | covered |
| 24 | Assert / Exit statements | `Assert(e)`, `Exit(1)` | `test_guard.test_guard_sys_exit_not_caught`, `test_toolchain.test_gen_run_fail` | covered |
| 25 | Guard special form (expression) | `Guard(e,fb)` | `test_guard` (whole file), `INVARIANTS` #12–13 | covered |
| 26 | Float / scientific literal (expression) | `2.0`, `1e-3`, `2.5E2` | `test_floatbox` (boxing/arith/div group), `test_spec_15_semantics_spotcheck` (hex·scientific), `test_diff_backend` `rounding` | covered |

## Cross-cutting (not statement forms, but pinned alongside)

| Concern | Tests |
|---|---|
| fmt idempotence over all statement forms | `test_fmt.check` helper, `test_prec.test_semantics_unchanged`, `INVARIANTS` #18 |
| VM≡JS≡C stdout over 50 programs | `test_diff_backend.test_js_matches_vm`, `test_diff_backend.test_c_matches_vm`, `INVARIANTS` #20 |
| CRLF / paths IO | `test_io_time.test_write_read_exist_app` (LF); CRLF cases see `ft_tests/test_crlf_paths.py` (if present) |
| Python→FT translate surface | `test_translate` (def/return/if/for/print/map/filter + 5 samples parse, run and match Python stdout) |

## How to use

1. Before adding a statement form: add its row **and** the tests in the same change.
2. `python -m pytest ft_tests -q` must stay green; `ft_bench/run_invariants.py`
   re-checks the INVARIANTS.md mappings.
3. A row moves to "covered" only when a test executes the form (not just parses).
