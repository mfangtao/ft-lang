"""Tests for `ft lint --fix` vendor-failure rewrites (L004-L009)."""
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
    out, _ = lint_source(src)
    assert "V i 0..Z(s){" in out
    assert "V i in" not in out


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
    assert "V i 0..Z(s) {" in out
    assert "O(Z(s))" in out
    assert "~ i < 3 {" in out
    assert "return r" in out
    assert "Print(" not in out
    assert "Len(" not in out
    assert "RETURN" not in out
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
