# FT Semantic Invariants

Twenty properties that must stay true across the VM, JS, and C backends.
Each is mapped to the test(s) that pin it. If you break one of these on
purpose, update this file and the listed tests in the same commit.

| # | Invariant | Mapped test(s) |
|---|---|---|
| 1 | A function's last expression is its return value; a block whose last form is a statement returns `null`. | `test_ft.test_sum_for`, `test_multi.test_multi_last_stmt_returns_null` |
| 2 | Two integers `/` is truncating division (`7/2==3`, `(0-7)/2==-3`); float divisor yields a float. | `test_diff_backend` PROGRAMS `floordiv` |
| 3 | `%` follows Python remainder sign (`(0-1)%26==25`). | `test_diff_backend` PROGRAMS `mod` |
| 4 | `==` / `!=` are type-strict: `1==true` is `false`; `true==true` is `true`; truthiness of `if 1` is unchanged. | `test_ctrl.test_num_bool_eq`, `test_ctrl.test_truthy_unchanged` |
| 5 | `&&` and `\|\|` short-circuit; the RHS is not evaluated when the result is decided. | `test_sc.test_and_short_circuit`, `test_sc.test_or_short_circuit` |
| 6 | `+` concatenates strings and lists, and adds numbers; it never coerces across those kinds. | `test_ft.test_string`, `test_diff_backend` PROGRAMS `strcat`/`listcat` |
| 7 | `C`/`concat` accepts exactly 2 args and only strings/lists (stringifying the other side); numbers are a runtime error. | `test_notes.test_concat_numbers_error`, `test_notes.test_concat_num_str_stringifies` |
| 8 | `break` / `continue` apply to the innermost loop; outside any loop they are an error. | `test_ctrl.test_break_not_in_loop_error`, `test_ctrl.test_nested_break_hits_inner_only` |
| 9 | Nested index assign (`xs[i][k]=v`, `d[k][j]=v`) mutates in place at any depth. | `test_ctrl.test_nested_list_assign`, `test_ctrl.test_triple_nested_assign` |
| 10 | Multi-assign `a,b=rhs` destructures a list (or evaluates a comma list); arity mismatch is an error. | `test_multi.test_multi_from_list`, `test_multi.test_multi_too_few_errors` |
| 11 | `Srt` / `SrtK` return a **new** list and are stable (equal keys keep relative order). | `test_stdlib.test_srt_copy`, `test_stdlib.test_srt_stable_strings` |
| 12 | `Guard(e, fallback)` catches runtime errors from `e` (div0, assert, undefined, index) and returns the fallback; `Exit` is never caught. | `test_guard.test_guard_div0`, `test_guard.test_guard_sys_exit_not_caught` |
| 13 | `Guard` is a **special form**: the first argument is compiled as a zero-arg thunk so its errors are catchable. | `test_guard.test_guard_in_expression`, `ft/compiler.py` Guard rewrite |
| 14 | Imports `I "path.ft"` are textual, relative to the importing file, cycle-detected, and each file inlined at most once. | `test_ft_extra.test_module_import`, `test_io_time.test_import_cycle_error` |
| 15 | Anchors `name#a3f2` are ignored by the lexer and do not change semantics. | `test_ft_extra.test_anchor_parses`, `test_notes.test_anchor_still_ignored` |
| 16 | Top-level statements form an implicit `main`; mixing them with an explicit `F main` is a parse error. | `test_ctrl.test_script_hello`, `test_ctrl.test_mixed_main_and_script_errors` |
| 17 | Every runtime error carries `line:col` (and checker diags carry a stable `E`/`W` code). | `test_stdlib.test_error_has_position`, `test_stdlib.test_div0_position` |
| 18 | `ft fmt` is idempotent (`fmt(fmt(x))==fmt(x)`) and always re-parses to the same AST. | `test_fmt.check` helper, `test_fmt.test_one_liner`, `test_prec.test_semantics_unchanged` |
| 19 | File/JSON/time builtins agree across backends: `Read` missing → `null`; `JsonS` key order is sorted; `Now` is Unix seconds. | `test_io_time.test_read_missing_null`, `test_io_time.test_jsons_stable_key_order`, `test_io_time.test_now_fmttime_since` |
| 20 | The three backends (VM, JS, C) print identical stdout for the 30 differential programs. | `test_diff_backend.test_js_matches_vm`, `test_diff_backend.test_c_matches_vm`, `ft_bench/run_diff.py` |

## Quick semantic notes (not numbered)

- Strings inside lists print **without** quotes (`O([1,"a"])` → `[1, a]`).
- `Y(v)` is a one-char type code (`n` `s` `b` `l` `m` `u` …); use it instead of
  trying to compare numbers to booleans.
- Dict iteration yields `(k, v)` pairs.
- Compound assign `x+=e` desugars to `x=x+e` (index targets re-evaluate the
  index expression).
- `Fmt` placeholders: `{}` auto (0-based fill order), `{n}` 1-indexed explicit;
  `{{` / `}}` escape braces.

## How to use this file

1. Before a semantic change, read the row you might break.
2. After a change, run the mapped tests (`python -m ft_tests.<suite>`).
3. If the invariant changes on purpose, rewrite the row and the tests together.
