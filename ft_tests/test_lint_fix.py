"""Tests for `ft lint --fix` vendor-failure rewrites (L004-L018)."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ft.lint import lint_source

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def ft_cli(*args, cwd=None):
    return subprocess.run(
        [PY, "-m", "ft", *args],
        capture_output=True, text=True, cwd=str(cwd or ROOT), encoding="utf-8",
    )


def rules_of(fixes):
    return sorted({f.rule for f in fixes})


# ---- L004 markdown fences --------------------------------------------------

def test_lint_strip_fence_start_and_end():
    src = "```ft\nF main(){O(1)}\n```\n"
    out, fixes = lint_source(src)
    assert out == "F main(){O(1)}\n"
    assert "L004" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_strip_fence_start_only():
    src = "```\nF main(){O(1)}\n"
    out, fixes = lint_source(src)
    assert out == "F main(){O(1)}\n"
    assert rules_of(fixes) == ["L004"]


def test_lint_strip_fence_end_only():
    src = "F main(){O(1)}\n```\n"
    out, fixes = lint_source(src)
    assert out == "F main(){O(1)}\n"
    assert rules_of(fixes) == ["L004"]


def test_lint_fence_middle_untouched():
    src = "F main(){O(1)}\n```\nstill here\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_fence_idempotent():
    src = "```text\nF main(){O(1)}\n```\n"
    out1, _ = lint_source(src)
    out2, fixes2 = lint_source(out1)
    assert out2 == out1
    assert fixes2 == []


# ---- L005 V x in xs --------------------------------------------------------

def test_lint_v_in_drop():
    src = "F main(){\n  V x in xs {\n    O(x)\n  }\n}\n"
    out, fixes = lint_source(src)
    assert "V x xs {" in out
    assert " in " not in out
    assert "L005" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_v_in_range():
    src = "F main(){\n  V i in 0..Z(s){\n    O(i)\n  }\n}\n"
    out, fixes = lint_source(src)
    assert "V i Rg(Z(s)){" in out
    assert "V i in" not in out
    assert ".." not in out
    assert "L005" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_v_in_range_two_arg():
    src = "F main(){\n  V x in a..b {\n    O(x)\n  }\n}\n"
    out, fixes = lint_source(src)
    assert "V x Rg(a,b) {" in out
    assert "V x in" not in out
    assert "L005" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_v_in_range_expr_end():
    src = "F main(){\n  V i in 0..n+1 {\n    O(i)\n  }\n}\n"
    out, _ = lint_source(src)
    assert "V i Rg(n+1) {" in out


def test_lint_v_in_range_comment_kept():
    src = "F main(){\n  V i in 0..n // loop\n  {\n    O(i)\n  }\n}\n"
    out, _ = lint_source(src)
    assert "V i Rg(n) // loop" in out
    assert "//" in out


def test_lint_v_in_string_untouched():
    src = 'F main(){O("V x in xs")}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_v_iterable_called_in_untouched():
    # `in` is the iterable name — do not rewrite
    src = "F main(){\n  V x in {\n    O(x)\n  }\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


# ---- L006 while / While -> ~ ----------------------------------------------

def test_lint_while_to_tilde():
    src = "F main(){\n  while i < n {\n    i = i + 1\n  }\n}\n"
    out, fixes = lint_source(src)
    assert "while" not in out
    assert "~ i < n {" in out
    assert "L006" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_while_paren_and_capital():
    src = "F main(){\n  While (i < Len(s)) {\n    i = i + 1\n  }\n}\n"
    out, fixes = lint_source(src)
    assert "While" not in out
    assert "~ (i < Z(s)) {" in out
    assert rules_of(fixes) == ["L006", "L008"]


def test_lint_while_no_brace_untouched():
    src = "F main(){\n  while i < n\n    i = i + 1\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_while_assign_record_untouched():
    # brace opens a record literal, not a loop body
    src = "F main(){\n  while x = {a:1}\n    O(x)\n}\n"
    out, fixes = lint_source(src)
    assert "while x" in out
    assert not any(f.rule == "L006" for f in fixes)


def test_lint_while_in_comment_untouched():
    src = "F main(){\n  // while i < n {\n    O(1)\n  }\n}\n"
    out, fixes = lint_source(src)
    assert "// while i < n {" in out
    assert not any(f.rule == "L006" for f in fixes)


# ---- L007 Print( / L008 Len( ----------------------------------------------

def test_lint_print_to_O():
    src = 'F main(){\n  Print("hi")\n}\n'
    out, fixes = lint_source(src)
    assert 'O("hi")' in out
    assert "Print(" not in out
    assert "L007" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_len_to_Z():
    src = "F main(){\n  n = Len(xs)\n  O(n)\n}\n"
    out, fixes = lint_source(src)
    assert "Z(xs)" in out
    assert "Len(" not in out
    assert "L008" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_print_in_string_untouched():
    src = 'F main(){O("Print(x) Len(y)")}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_print_in_comment_untouched():
    src = "F main(){\n  // Print(1) and Len(xs)\n  O(1)\n}\n"
    out, fixes = lint_source(src)
    assert "// Print(1) and Len(xs)" in out
    assert not any(f.rule in ("L007", "L008") for f in fixes)


def test_lint_print_prefix_untouched():
    src = "F main(){\n  MyPrint(1)\n  x.Print(2)\n}\n"
    out, fixes = lint_source(src)
    assert "MyPrint(1)" in out
    assert "x.Print(2)" in out
    assert not any(f.rule == "L007" for f in fixes)


# ---- L009 RETURN -> return -------------------------------------------------

def test_lint_return_kw():
    src = "F f(x){\n  RETURN x\n}\n"
    out, fixes = lint_source(src)
    assert "return x" in out
    assert "RETURN" not in out
    assert "L009" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_return_kw_in_string_untouched():
    src = 'F main(){O("RETURN 1")}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_return_kw_word_boundary():
    src = "F f(){\n  MYRETURN = 1\n  RETURNED = 2\n  RETURN\n}\n"
    out, _ = lint_source(src)
    assert "MYRETURN = 1" in out
    assert "RETURNED = 2" in out
    assert "  return" in out
    assert "RETURN\n" not in out


# ---- L010 F f()=c?x:{ ... } ------------------------------------------------

def test_lint_f_ternary_block_else():
    src = 'F f(x)=x>0?"pos":{\n  y = 1\n  y\n}\n'
    out, fixes = lint_source(src)
    assert out == 'F f(x) {T x>0{"pos"}:{\n  y = 1\n  y\n}}\n'
    assert "L010" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_f_ternary_stmt_else():
    src = "F f()=c?1:{O(1) 2}\n"
    out, fixes = lint_source(src)
    assert out == "F f() {T c{1}:{O(1) 2}}\n"
    assert rules_of(fixes) == ["L010"]


def test_lint_f_ternary_map_else_untouched():
    # `{a:2}` is a map literal else-branch — valid FT, never rewritten
    for src in ("F f()=c?1:{a:2}\n", "F f()=c?1:{}\n",
                "F f()=c?1:{G(d,\"k\",0):2}\n"):
        out, fixes = lint_source(src)
        assert out == src
        assert fixes == []


def test_lint_f_ternary_expr_continue_untouched():
    # body continues after the block (`+ 3`) — cutting it would corrupt the file
    src = "F f()=c?1:{x=1 x} + 3\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_f_ternary_ret_type():
    src = "F f() num = c?1:{\n  return 2\n}\n"
    out, fixes = lint_source(src)
    assert "L010" in rules_of(fixes)
    assert out == "F f() num {T c{1}:{\n  return 2\n}}\n"
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_f_ternary_in_string_untouched():
    src = 'F main(){O("F f()=c?1:{x=1 x}")}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


# ---- L011 W -> ~ -----------------------------------------------------------

def test_lint_w_while_to_tilde():
    src = "F main(){\n  W i<n {\n    i = i + 1\n  }\n}\n"
    out, fixes = lint_source(src)
    assert "W" not in out
    assert "~ i<n {" in out
    assert "L011" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_w_while_paren():
    src = "F main(){\n  W(i<n) {\n    i = i + 1\n  }\n}\n"
    out, fixes = lint_source(src)
    assert "~(i<n) {" in out
    assert "L011" in rules_of(fixes)


def test_lint_w_juxtaposition_untouched():
    # `W x {a:1}` is juxtaposition + map literal — parses as-is, never touched
    src = "F main(){\n  W x {a:1}\n  O(x)\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_w_assign_record_untouched():
    src = "F main(){\n  W x = {a:1}\n  O(x)\n}\n"
    out, fixes = lint_source(src)
    assert "W x" in out
    assert not any(f.rule == "L011" for f in fixes)


def test_lint_w_user_defined_untouched():
    src = "F W(a,b)=a+b\nF main(){\n  W(1,2)\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_w_in_string_untouched():
    src = 'F main(){O("W i<n { i = i + 1 }")}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


# ---- L012 If / if -> T -----------------------------------------------------

def test_lint_if_kw_to_T():
    src = "F main(){\n  If x>0 {\n    O(1)\n  }\n}\n"
    out, fixes = lint_source(src)
    assert "If" not in out
    assert "T x>0 {" in out
    assert "L012" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_if_kw_paren():
    src = "F main(){\n  If(x>0) { O(1) }\n}\n"
    out, fixes = lint_source(src)
    assert "T(x>0) { O(1) }" in out
    assert "L012" in rules_of(fixes)


def test_lint_if_kw_else():
    src = "F main(){\n  if d == s { O(1) } else { O(2) }\n}\n"
    out, fixes = lint_source(src)
    assert "if" not in out and "else" not in out
    assert "T d == s { O(1) } : { O(2) }" in out
    assert "L012" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_if_kw_else_if_chain():
    src = "F main(){\n  If(x>0) { O(1) } else if y>0 { O(2) } else { O(3) }\n}\n"
    out, fixes = lint_source(src)
    assert "T(x>0) { O(1) } :T y>0 { O(2) } : { O(3) }" in out
    assert rules_of(fixes) == ["L012"]
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_if_kw_two_arg_untouched():
    # `If(a, b) {` is a 2-arg call shape — `T(a, b)` still fails to parse
    src = "F main(){\n  If(a, b) { x = 1 }\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_if_kw_map_body_untouched():
    # `{a:1}` is a map literal after a name — juxtaposition, not an if
    src = "F main(){\n  If x {a:1}\n  O(x)\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_if_kw_in_string_untouched():
    src = 'F main(){O("If x>0 { O(1) } else { O(2) }")}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


# ---- L013 W(a, b) -> Write(a, b) -------------------------------------------

def test_lint_w_write_two_args():
    src = "F main(){\n  W(path,J(rows,Ch(10)))\n}\n"
    out, fixes = lint_source(src)
    assert "Write(path,J(rows,Ch(10)))" in out
    assert "L013" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_w_write_one_arg_untouched():
    # 1-arg `W(x)` is not `Write` (arity 2)
    src = "F main(){\n  W(xs)\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_w_write_three_args_untouched():
    src = "F main(){\n  W(a,b,c)\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_w_write_user_defined_untouched():
    src = "F W(a,b)=a+b\nF main(){\n  W(1,2)\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


# ---- L014 bare map key -> string key ---------------------------------------

def test_lint_bare_map_key_quoted():
    # JSON-style `{qty:...}` with `m["qty"]` evidence -> string key
    src = 'F main(){\n  m={qty:5}\n  O(Sv(m["qty"]))\n}\n'
    out, fixes = lint_source(src)
    assert out == 'F main(){\n  m={"qty":5}\n  O(Sv(m["qty"]))\n}\n'
    assert "L014" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_bare_map_key_dynamic_untouched():
    # genuine dynamic key: read back via m[k] — never rewritten
    src = 'F main(){\n  k="a"\n  m={k:1}\n  O(Sv(m[k]))\n}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_bare_map_key_record_untouched():
    # Name{...} is a RecLit, not a MapLit — L014 must not touch it
    src = 'F main(){\n  u=Item{name:"x"}\n  O(u.name)\n}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_bare_map_key_no_evidence_untouched():
    # `{a:2}` map-else with no `["a"]` evidence — L014 needs the index signal
    src = "F f()=c?1:{a:2}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


# ---- L015 expression-position T --------------------------------------------

def test_lint_expr_T_dropped():
    # `med=T c?a:b` — T is a statement keyword, never parses in expression
    src = "F main(){\n  med=T 1==1?3:4\n  O(Sv(med))\n}\n"
    out, fixes = lint_source(src)
    assert out == "F main(){\n  med= 1==1?3:4\n  O(Sv(med))\n}\n"
    assert "L015" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_stmt_T_untouched():
    # statement-position T is valid — L015 is error-class gated
    src = "F main(){\n  T 1==1{O(1)}:{O(2)}\n}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


# ---- L016 stray closer ------------------------------------------------------

def test_lint_stray_close_paren():
    # parser: `expected {, got ')'` — the stray ) before the block is removed
    src = 'F main(){\n  T c==")") {\n    O(1)\n  }\n}\n'
    out, fixes = lint_source(src)
    assert out == 'F main(){\n  T c==")" {\n    O(1)\n  }\n}\n'
    assert "L016" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_paren_in_string_untouched():
    # a `)` inside a string is never a stray closer
    src = 'F main(){\n  O(")")\n}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


# ---- L017 C(a,b,c) arity ----------------------------------------------------

def test_lint_C_three_args_nested():
    # C is strictly binary; 3 args always crash — left-nest to C(C(a,b),c)
    src = 'F main(){\n  O(C("a","b","c"))\n}\n'
    out, fixes = lint_source(src)
    assert out == 'F main(){\n  O(C(C("a","b"),"c"))\n}\n'
    assert "L017" in rules_of(fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_C_two_args_untouched():
    src = 'F main(){\n  O(C("a","b"))\n}\n'
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_C_user_defined_untouched():
    # user redefines C — the binary-builtin rewrite must not fire
    src = "F C(a,b,c){O(1)}\nF main(){O(C(1,2,3))}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


# ---- L018 loop increment escape ---------------------------------------------

def test_lint_L018_escaped_increment_removed():
    # extra `}` closes ~i<n before i=i+1: the increment escapes the loop,
    # the next `}` closes F main early and the rest becomes top-level
    # (parser: `unexpected token '}'` / `top-level statements cannot be
    # mixed`). L018 must remove the REAL extra `}` (line 4), not the
    # trailing one L016 would pick.
    src = (
        "F main(){\n"
        "  ~i<n{\n"
        "    O(1)\n"
        "  }\n"          # closes ~i<n too early
        "  i=i+1\n"      # increment escaped
        "}\n"            # closes main early
        "  O(1)\n"       # was meant to be in main, now top-level
        "}\n"            # stray trailing `}`
    )
    out, fixes = lint_source(src)
    assert "L018" in rules_of(fixes)
    assert "L016" not in rules_of(fixes)  # L018 ran first on the real extra
    assert out == (
        "F main(){\n"
        "  ~i<n{\n"
        "    O(1)\n"
        "  \n"           # the removed `}` leaves the indent behind
        "  i=i+1\n"
        "}\n"
        "  O(1)\n"
        "}\n"
    )
    out2, fixes2 = lint_source(out)
    assert out2 == out and fixes2 == []


def test_lint_L018_healthy_loop_untouched():
    # a healthy program whose increment sits inside the loop parses —
    # L018's whole-file parse-oracle must leave it alone
    src = (
        "F main(){\n"
        "  i=0\n"
        "  ~i<n{\n"
        "    O(Sv(i))\n"
        "    i=i+1\n"
        "  }\n"
        "  O(Sv(i))\n"
        "}\n"
    )
    out, fixes = lint_source(src)
    assert out == src
    assert "L018" not in rules_of(fixes)


def test_lint_L018_healthy_post_loop_increment_untouched():
    # increment AFTER the loop is legal (loop body must modify the var
    # some other way); the file parses so the parse-oracle gates it out
    src = (
        "F main(){\n"
        "  i=0\n"
        "  ~i<n{\n"
        "    i=i+2\n"
        "  }\n"
        "  i=i+1\n"
        "  O(Sv(i))\n"
        "}\n"
    )
    out, fixes = lint_source(src)
    assert out == src
    assert "L018" not in rules_of(fixes)


def test_lint_L018_declines_when_removal_still_broken():
    # the loop pattern matches, but removing that `}` does not repair the
    # file (an unclosed call remains) — L018's parse-oracle must decline
    src = (
        "F main(){\n"
        "  ~i<n{\n"
        "    O(1)\n"
        "  }\n"
        "  i=i+1\n"
        "}\n"
        "Q(1\n"
    )
    out, fixes = lint_source(src)
    assert "L018" not in rules_of(fixes)


def test_lint_L018_increment_not_directly_before_brace_declines():
    # a statement between the increment and the next `}` means removing
    # the loop closer would swallow that statement into the loop — decline
    src = (
        "F main(){\n"
        "  ~i<n{\n"
        "    O(1)\n"
        "  }\n"
        "  i=i+1\n"
        "  O(2)\n"
        "}\n"
        "}\n"
    )
    out, fixes = lint_source(src)
    assert "L018" not in rules_of(fixes)


# ---- combined vendor blob --------------------------------------------------

def test_lint_vendor_blob():
    src = (
        "```ft\n"
        "F enc(s, sh) {\n"
        "  r = \"\"\n"
        "  V i in 0..Z(s) {\n"
        "    Print(Len(s))\n"
        "  }\n"
        "  while i < 3 {\n"
        "    RETURN r\n"
        "  }\n"
        "}\n"
        "```\n"
    )
    out, fixes = lint_source(src)
    rules = rules_of(fixes)
    assert rules == ["L004", "L005", "L006", "L007", "L008", "L009"]
    assert not out.startswith("```")
    assert not out.rstrip().endswith("```")
    assert "V i Rg(Z(s)) {" in out
    assert "O(Z(s))" in out
    assert "~ i < 3 {" in out
    assert "return r" in out
    assert "Print(" not in out
    assert "Len(" not in out
    assert "RETURN" not in out
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_pseudo_keyword_blob():
    src = (
        "```ft\n"
        "F enc(s, sh)=s==\"\"?sh:{\n"
        "  n = Z(s)\n"
        "  W n>0 {\n"
        "    n = n - 1\n"
        "  }\n"
        "  If sh == \"x\" {\n"
        "    O(1)\n"
        "  } else {\n"
        "    O(2)\n"
        "  }\n"
        "  W(path,J(rows,Ch(10)))\n"
        "}\n"
        "```\n"
    )
    out, fixes = lint_source(src)
    rules = rules_of(fixes)
    assert rules == ["L004", "L010", "L011", "L012", "L013"]
    assert 'F enc(s, sh) {T s==""{sh}:{\n' in out
    assert "~ n>0 {" in out
    assert 'T sh == "x" {' in out
    assert "} : {" in out
    assert "Write(path,J(rows,Ch(10)))" in out
    assert "W(" not in out and "If " not in out and "else" not in out
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_all_vendor_rules_line_numbers():
    src = "```ft\nF main(){\n  V x in xs {\n    Print(1)\n  }\n}\n```\n"
    out, fixes = lint_source(src)
    # fences stay last in the pipeline, so other rules see original line numbers
    by_rule = {f.rule: f.line for f in fixes}
    assert by_rule["L005"] == 3
    assert by_rule["L007"] == 4
    assert by_rule["L004"] in (1, 7)
    assert out == "F main(){\n  V x xs {\n    O(1)\n  }\n}\n"


# ---- CLI -------------------------------------------------------------------

def test_lint_cli_fix_write_vendor(tmp_path):
    f = tmp_path / "v.ft"
    f.write_text(
        "```ft\nF main(){\n  V x in xs {\n    Print(Len(xs))\n  }\n}\n```\n",
        encoding="utf-8",
    )
    r = ft_cli("lint", "--fix", str(f), "-w")
    assert r.returncode == 0, r.stdout + r.stderr
    text = f.read_text(encoding="utf-8")
    assert text == "F main(){\n  V x xs {\n    O(Z(xs))\n  }\n}\n"


def test_lint_cli_report_only_vendor(tmp_path):
    f = tmp_path / "v.ft"
    f.write_text("F main(){\n  RETURN 1\n}\n", encoding="utf-8")
    r = ft_cli("lint", str(f))
    assert r.returncode == 0
    assert "L009" in r.stdout
    assert f.read_text(encoding="utf-8").startswith("F main")


if __name__ == "__main__":
    import sys as _sys
    _sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            if fn.__code__.co_argcount:
                import tempfile
                with tempfile.TemporaryDirectory() as td:
                    fn(Path(td))
            else:
                fn()
            print("OK", name)
    print("all passed")
