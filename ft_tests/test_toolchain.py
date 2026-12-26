"""Toolchain tests: check --json, fmt --check, test runner, lint --fix."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
from pathlib import Path

from ft.checker import check_source
from ft.lint import lint_source

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def ft_cli(*args, cwd=None):
    return subprocess.run(
        [PY, "-m", "ft", *args],
        capture_output=True, text=True, cwd=str(cwd or ROOT), encoding="utf-8",
    )


def test_ft_stats():
    r = ft_cli("stats")
    assert r.returncode == 0, r.stderr
    out = r.stdout
    assert "suite" in out
    assert "ft pass" in out or "ft o200k" in out
    assert "ALL" in out
    # ROADMAP30_I #252: golden + med4 must both appear as discovered suites.
    assert "med4" in out, f"ft stats missing med4 suite:\n{out}"
    assert "golden" in out, f"ft stats missing golden suite:\n{out}"
    # ROADMAP30_J #290: translate results file makes stats surface the suite.
    assert "translate" in out, f"ft stats missing translate suite:\n{out}"


# ---- check --json ----------------------------------------------------------

def test_check_json_ok():
    r = ft_cli("check", "--json", "ft_examples/fib.ft")
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert isinstance(data, list)
    # fib.ft is clean of errors; warnings allowed but none expected for errors
    assert all(d["severity"] != "error" for d in data)
    for d in data:
        assert set(d) >= {"severity", "line", "col", "code", "message"}


def test_check_json_codes():
    src = "F add(a,b)=a+b\nF main(){O(add(1)) O(nope)}\n"
    diags = check_source(src)
    codes = {d.code for d in diags}
    assert "E001" in codes  # nope
    assert "E002" in codes  # add arity
    assert any(d.code == "E001" and "nope" in d.message for d in diags)
    assert any(d.code == "E002" for d in diags)


def test_check_json_parse_lex():
    assert any(d.code == "E004" for d in check_source("F main(){"))
    assert any(d.code == "E005" for d in check_source('F main(){O("abc)}'))


def test_check_json_record_and_warns():
    src = "R Pt{x,y}\nF f(n: int)=1\nF main(){p=Pt{z:1} O(p.x)}\n"
    diags = check_source(src)
    codes = {d.code for d in diags}
    assert "E003" in codes          # RecLit field z not on Pt
    diags_r = check_source("F main(){p=Foo{a:1} O(p.a)}\n")
    assert any(d.code == "E003" for d in diags_r)  # unknown record Foo
    assert "W103" in codes          # unknown type int
    assert "W101" in codes          # unused param n
    # shadow
    diags2 = check_source("F O(x)=x\nF main(){O(1)}")
    assert any(d.code == "W102" for d in diags2)


def test_check_json_cli_payload():
    r = ft_cli("check", "--json", "ft_examples/fib.ft")
    assert r.returncode == 0
    data = json.loads(r.stdout)
    assert isinstance(data, list)
    for d in data:
        assert d["code"][0] in "EW"


def test_check_json_error_exit():
    # write a temp bad file
    bad = ROOT / "ft_tests" / "_tmp_bad.ft"
    bad.write_text("F main(){O(nope)}\n", encoding="utf-8")
    try:
        r = ft_cli("check", "--json", str(bad.relative_to(ROOT)))
        assert r.returncode == 1
        data = json.loads(r.stdout)
        assert any(d["code"] == "E001" for d in data)
    finally:
        bad.unlink(missing_ok=True)


def test_check_multi_file_attribution(tmp_path):
    """Errors in imported files carry file + original line, not expanded coords."""
    lib = tmp_path / "lib.ft"
    # 10 lines; error only on line 10
    lines = [f"F f{i}() n = {i}" for i in range(1, 10)]
    lines.append('F bad() n = 1+"x"')
    lib.write_text("\n".join(lines) + "\n", encoding="utf-8")
    main = tmp_path / "main.ft"
    main.write_text('I "lib.ft"\nF main(){O(f1())}\n', encoding="utf-8")

    r = ft_cli("check", "--json", str(main))
    assert r.returncode == 1, r.stdout + r.stderr
    data = json.loads(r.stdout)
    e201 = [d for d in data if d["code"] == "E201"]
    assert e201, data
    for d in e201:
        assert d.get("file") == "lib.ft", d
        assert d["line"] == 10, d  # original lib.ft line, not expanded-only

    # human format prefixes non-entry file
    r2 = ft_cli("check", str(main))
    assert r2.returncode == 1
    assert "lib.ft:10:" in r2.stdout, r2.stdout


def test_check_single_file_json_has_file(tmp_path):
    f = tmp_path / "s.ft"
    f.write_text("F main(){O(nope)}\n", encoding="utf-8")
    r = ft_cli("check", "--json", str(f))
    assert r.returncode == 1
    data = json.loads(r.stdout)
    assert data
    for d in data:
        assert d.get("file") == "s.ft", d
        # single-file human output keeps classic line:col (no file prefix)
    r2 = ft_cli("check", str(f))
    assert "error:1:" in r2.stdout, r2.stdout
    assert "s.ft:1:" not in r2.stdout, r2.stdout


# ---- fmt --check -----------------------------------------------------------

def test_fmt_check_clean(tmp_path):
    from ft.fmt import fmt_source
    src = "F main() = O(1)\n"
    assert fmt_source(src) == src
    f = tmp_path / "clean.ft"
    f.write_text(src, encoding="utf-8")
    r = ft_cli("fmt", "--check", str(f))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "would reformat" not in r.stderr


def test_fmt_check_dirty(tmp_path):
    src = "F main(){O(1)}\n"  # not canonical (block vs one-liner spacing)
    f = tmp_path / "dirty.ft"
    f.write_text(src, encoding="utf-8")
    r = ft_cli("fmt", "--check", str(f))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "would reformat" in r.stderr
    assert "-" in r.stderr and "+" in r.stderr  # diff-ish


# ---- ft test ---------------------------------------------------------------

def test_ft_test_ok(tmp_path):
    (tmp_path / "pass_test.ft").write_text(
        "F main(){Assert(1==1,\"eq\") O(\"done\")}\n", encoding="utf-8")
    r = ft_cli("test", str(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "ok" in r.stdout
    assert "1 passed" in r.stdout


def test_ft_test_fail(tmp_path):
    (tmp_path / "boom_test.ft").write_text(
        "F main(){Assert(1==2,\"should fail\")}\n", encoding="utf-8")
    r = ft_cli("test", str(tmp_path))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "fail" in r.stdout
    assert "0 passed" in r.stdout or "failed" in r.stdout


def test_ft_test_mixed(tmp_path):
    (tmp_path / "a_test.ft").write_text("F main(){Assert(true)}\n", encoding="utf-8")
    (tmp_path / "b_test.ft").write_text("F main(){Assert(false,\"x\")}\n", encoding="utf-8")
    r = ft_cli("test", str(tmp_path))
    assert r.returncode == 1
    assert "1 passed" in r.stdout
    assert "1 failed" in r.stdout


def test_ft_test_marker(tmp_path):
    # // test: marker selects a file even without Assert in the name
    (tmp_path / "marked.ft").write_text(
        "// test: smoke\nF main(){Assert(1==1)}\n", encoding="utf-8")
    (tmp_path / "plain.ft").write_text("F main(){O(0)}\n", encoding="utf-8")
    r = ft_cli("test", str(tmp_path))
    assert r.returncode == 0
    assert "marked.ft" in r.stdout
    assert "plain.ft" not in r.stdout


# ---- lint --fix ------------------------------------------------------------

def test_lint_hash_comment():
    src = "F main(){O(1)}\n# hello\n"
    out, fixes = lint_source(src)
    assert "// hello" in out
    assert "# hello" not in out
    assert any(f.rule == "L001" for f in fixes)
    # idempotent
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_hash_keeps_anchor():
    src = "F add#a1(a,b)=a+b\nF main(){O(add(1,2))}\n"
    out, fixes = lint_source(src)
    assert "add#a1" in out
    assert not any(f.rule == "L001" for f in fixes)


def test_lint_hash_in_string_untouched():
    src = 'F main(){O("a#b")}\n'
    out, _ = lint_source(src)
    assert '"a#b"' in out


def test_lint_q_to_T():
    src = "F main(){\n  ? x>0 {\n    O(1)\n  }\n}\n"
    # even if x is undefined, the rewrite is textual
    out, fixes = lint_source(src)
    assert "T x>0 {" in out
    assert any(f.rule == "L002" for f in fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_q_ternary_untouched():
    src = "F main(){x=1 O(x>0?\"y\":\"n\")}\n"
    out, fixes = lint_source(src)
    assert out == src
    assert fixes == []


def test_lint_let_drop():
    src = "F main(){\n  let x = 1\n  O(x)\n}\n"
    out, fixes = lint_source(src)
    assert "let " not in out
    assert "x = 1" in out
    assert any(f.rule == "L003" for f in fixes)
    out2, fixes2 = lint_source(out)
    assert out2 == out
    assert fixes2 == []


def test_lint_cli_fix_write(tmp_path):
    f = tmp_path / "m.ft"
    f.write_text("F main(){\n  let x = 1\n  O(x)\n}\n", encoding="utf-8")
    r = ft_cli("lint", "--fix", str(f), "-w")
    assert r.returncode == 0, r.stdout + r.stderr
    text = f.read_text(encoding="utf-8")
    assert "let " not in text
    assert "x = 1" in text


def test_lint_cli_report_only(tmp_path):
    f = tmp_path / "m.ft"
    f.write_text("# hi\nF main(){O(1)}\n", encoding="utf-8")
    r = ft_cli("lint", str(f))
    assert r.returncode == 0
    assert "L001" in r.stdout
    # file unchanged
    assert f.read_text(encoding="utf-8").startswith("# hi")


def test_lint_all_three():
    src = "F main(){\n  let x = 1\n  ? x>0 {\n    O(1)\n  }\n}\n# end\n"
    out, fixes = lint_source(src)
    rules = {f.rule for f in fixes}
    assert rules == {"L001", "L002", "L003"}
    assert "let " not in out
    assert "T x>0 {" in out
    assert "// end" in out


# ---- gen pipeline ----------------------------------------------------------

def test_gen_ok(tmp_path):
    f = tmp_path / "ok.ft"
    f.write_text('F main() = O("hi")\n', encoding="utf-8")
    r = ft_cli("gen", str(f))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[gen] check" in r.stdout
    assert "[gen] fmt --check" in r.stdout
    assert "[gen] run" in r.stdout
    assert "[gen] ok" in r.stdout
    assert "hi" in r.stdout


def test_gen_check_fail(tmp_path):
    f = tmp_path / "bad.ft"
    f.write_text("F main(){O(nope)}\n", encoding="utf-8")
    r = ft_cli("gen", str(f))
    assert r.returncode == 1
    assert "[gen] FAIL check" in r.stderr


def test_gen_fmt_fail(tmp_path):
    f = tmp_path / "dirty.ft"
    f.write_text("F main(){O(1)}\n", encoding="utf-8")  # not canonical
    r = ft_cli("gen", str(f))
    assert r.returncode == 1
    assert "[gen] FAIL fmt --check" in r.stderr


def test_gen_run_fail(tmp_path):
    f = tmp_path / "throw.ft"
    # passes check + fmt (canonical), dies at runtime
    src = 'F main() = Assert(false, "boom")\n'
    f.write_text(src, encoding="utf-8")
    r = ft_cli("gen", str(f))
    assert r.returncode == 1
    assert "[gen] FAIL run" in r.stderr


def test_gen_missing_file(tmp_path):
    r = ft_cli("gen", str(tmp_path / "nope.ft"))
    assert r.returncode == 1
    assert "no such file" in r.stderr


# ---- gen --fix (fmt -w then pipeline) --------------------------------------

def test_gen_fix_formats_then_passes(tmp_path):
    f = tmp_path / "dirty.ft"
    f.write_text("F main(){O(1)}\n", encoding="utf-8")  # not canonical
    r0 = ft_cli("gen", str(f))
    assert r0.returncode == 1  # baseline: fmt --check fails
    assert "[gen] FAIL fmt --check" in r0.stderr

    r = ft_cli("gen", "--fix", str(f))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[gen] fmt -w" in r.stdout
    assert "[gen] fmt --check" in r.stdout
    assert "[gen] ok" in r.stdout
    # file was rewritten to canonical form and is now fmt --check clean
    r2 = ft_cli("fmt", "--check", str(f))
    assert r2.returncode == 0, r2.stdout + r2.stderr
    r3 = ft_cli("gen", str(f))
    assert r3.returncode == 0, r3.stdout + r3.stderr


def test_gen_fix_idempotent(tmp_path):
    f = tmp_path / "ok.ft"
    f.write_text('F main() = O("hi")\n', encoding="utf-8")
    r = ft_cli("gen", "--fix", str(f))
    assert r.returncode == 0, r.stdout + r.stderr
    text_after = f.read_text(encoding="utf-8")
    r2 = ft_cli("gen", "--fix", str(f))
    assert r2.returncode == 0
    assert f.read_text(encoding="utf-8") == text_after  # fmt idempotent


def test_gen_fix_still_reports_check_fail(tmp_path):
    f = tmp_path / "bad.ft"
    f.write_text("F main(){O(nope)}\n", encoding="utf-8")
    r = ft_cli("gen", "--fix", str(f))
    assert r.returncode == 1
    assert "[gen] FAIL check" in r.stderr


# ---- gen --stats (ROADMAP30_K #311) ----------------------------------------

def test_gen_stats_ok(tmp_path):
    f = tmp_path / "ok.ft"
    f.write_text('F main() = O("hi")\n', encoding="utf-8")
    r = ft_cli("gen", "--stats", str(f))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[gen] stats" in r.stdout, r.stdout
    # per-step timings + total + rc are all present
    for needle in ("check=", "fmt=", "run=", "total=", "rc=0"):
        assert needle in r.stdout, (needle, r.stdout)
    assert "hi" in r.stdout


def test_gen_stats_fail_still_reports(tmp_path):
    f = tmp_path / "bad.ft"
    f.write_text("F main(){O(nope)}\n", encoding="utf-8")
    r = ft_cli("gen", "--stats", str(f))
    assert r.returncode == 1
    assert "[gen] FAIL check" in r.stderr
    # stats line still printed (partial steps + rc=1)
    assert "[gen] stats" in r.stdout, r.stdout
    assert "rc=1" in r.stdout, r.stdout


def test_gen_stats_flag_in_help():
    r = ft_cli("gen", "--help")
    assert r.returncode == 0
    assert "--stats" in r.stdout


# ---- dist artifacts freshness (ROADMAP30_K #316/#317) ----------------------

def test_dist_artifacts_fresh():
    """Committed ft/dist/ft.pyz and dist/ft-portable.zip must ship a cli.py
    containing the recent command set — rebuild with
    `python ft_bench/build_dist.py` / `python ft_bench/build_portable.py`
    after adding CLI commands (guards against the 12-command staleness found
    2026-12-25)."""
    import zipfile
    for path in (ROOT / "ft" / "dist" / "ft.pyz",
                 ROOT / "dist" / "ft-portable.zip"):
        assert path.is_file(), f"missing dist artifact {path}"
        with zipfile.ZipFile(path) as z:
            cli = z.read("ft/cli.py").decode("utf-8", "replace")
        for cmd in ("changelog", "completion", "watch", "cover"):
            assert cmd in cli, f"{path.name} stale: missing {cmd!r}"


# ---- release O2 path -------------------------------------------------------

def test_release_o2_flags():
    """Release path contract (ft_docs/TOOLCHAIN.md「发布构建」):
    ft native / ft buildx compile commands are fixed at O2; buildc's manual
    reference commands are documented O2. Fake compilers: the command string
    is built before the subprocess runs — a missing binary just returns
    ok=False with cmd intact (temp dir keeps obj-cleanup harmless)."""
    import tempfile
    from ft.codegen_c import compile_c_to_exe
    from ft.codegen_native import compile_multi_to_exe

    fake_gcc = {"kind": "gcc", "cc": "ft-no-such-cc", "vcvars": None}
    fake_cl = {"kind": "cl", "cc": "cl", "vcvars": None}
    with tempfile.TemporaryDirectory() as d:
        c = str(Path(d) / "no_such.c")
        exe = str(Path(d) / "no_such.exe")
        _, cmd, _ = compile_c_to_exe(c, exe, fake_gcc)
        assert "-O2" in cmd and "-std=c99" in cmd, cmd
        _, cmd, _ = compile_c_to_exe(c, exe, fake_cl)
        assert "/O2" in cmd and "/std:c11" in cmd, cmd
        _, cmd, _ = compile_multi_to_exe([c], exe, fake_gcc)
        assert "-O2" in cmd and "-std=gnu99" in cmd, cmd
        _, cmd, _ = compile_multi_to_exe([c], exe, fake_cl)
        assert "/O2" in cmd and "/std:c11" in cmd, cmd


# ---- breaking-change policy (#410) ------------------------------------------

def test_breaking_policy_doc():
    """ft_docs/BREAKING.md (#410): policy must state version semantics,
    what counts as breaking, the deprecation flow, and the 1.x stability
    promise; CONTRIBUTING must point at it."""
    text = (ROOT / "ft_docs" / "BREAKING.md").read_text(encoding="utf-8")
    for needle in (
        "MAJOR", "MINOR", "PATCH",
        "什么算破坏性变更", "什么不算破坏性",
        "弃用流程", "1.x 稳定性承诺",
        "acceptance2", "AGENT_CARD",
    ):
        assert needle in text, f"BREAKING.md missing {needle!r}"
    contrib = (ROOT / "ft_docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "BREAKING.md" in contrib, "CONTRIBUTING must link BREAKING.md"


# ---- GitHub issue templates (#436) ------------------------------------------

def test_issue_templates():
    """`.github/ISSUE_TEMPLATE/` (#436): bug/feature/question issue forms +
    config with blank issues disabled and a docs contact link.

    Plain-text checks only — CI runners have no PyYAML dependency."""
    tpl_dir = ROOT / ".github" / "ISSUE_TEMPLATE"

    def load(name):
        path = tpl_dir / name
        assert path.is_file(), f"missing issue template {name}"
        return path.read_text(encoding="utf-8")

    for name in ("bug_report.yml", "feature_request.yml", "question.yml"):
        text = load(name)
        assert "\nname:" in text or text.startswith("name:"), f"{name} missing name"
        assert "\ndescription:" in text, f"{name} missing description"
        assert "\nbody:" in text, f"{name} missing body"

    bug = load("bug_report.yml")
    for field_id in ("repro", "expected", "actual", "version", "stage"):
        assert f"\n    id: {field_id}" in bug or f"\n      id: {field_id}" in bug, (
            f"bug_report missing field {field_id}"
        )
    feat = load("feature_request.yml")
    for field_id in ("problem", "proposal", "area"):
        assert f"\n    id: {field_id}" in feat or f"\n      id: {field_id}" in feat, (
            f"feature_request missing field {field_id}"
        )
    q = load("question.yml")
    assert "\n    id: question" in q or "\n      id: question" in q, "question form missing id"

    cfg = load("config.yml")
    assert "blank_issues_enabled: false" in cfg, "blank issues must be off"
    assert "ft-lang" in cfg, "config.yml needs a docs contact link"


# ---- release runbook (#437) ------------------------------------------------

def test_release_runbook():
    """ft_docs/RELEASE_RUNBOOK.md (#437): release process must document
    pre-flight gates, tag → release.yml → bump-taps, asset verification,
    TAP_TOKEN fallback, and failure modes; CONTRIBUTING must link it."""
    text = (ROOT / "ft_docs" / "RELEASE_RUNBOOK.md").read_text(encoding="utf-8")
    for needle in (
        "ft/version.py",
        "acceptance2",
        "release.yml",
        "bump-taps",
        "TAP_TOKEN",
        "ft.pyz",
        "ft-portable.zip",
        "ftvm-fib-demo.exe",
        "BREAKING.md",
        "CHANGELOG",
        "Pre-flight",
        "Post-flight",
        "失败模式",
    ):
        assert needle in text, f"RELEASE_RUNBOOK.md missing {needle!r}"
    # workflows referenced by the runbook must exist
    assert (ROOT / ".github" / "workflows" / "release.yml").is_file()
    assert (ROOT / ".github" / "workflows" / "bump-taps.yml").is_file()
    assert (ROOT / "scripts" / "bump_taps.py").is_file()
    contrib = (ROOT / "ft_docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")
    assert "RELEASE_RUNBOOK" in contrib, "CONTRIBUTING must link RELEASE_RUNBOOK"


# ---- live-doc stale-gap claims (public status honesty) ----------------------

def test_no_stale_backend_gap_claims():
    """Live docs must not restate FIXED backend gaps as open.

    2026-12-25 probes confirmed VM≡JS on float boxing / map-key strictness /
    FT_idx miss-throw, and C covers 142/142 builtins — but AGENT_CARD /
    PITFALLS / NUMPOLICY / ACCEPTANCE_ECOSYSTEM still claimed them open.
    Historical release notes (RELEASE_*, CHANGELOG) keep their original text.
    """
    banned = {
        "AGENT_CARD.md": [
            "float boxing in the JS backend is an open gap",
        ],
        "PITFALLS.md": [
            "JS float boxing is still an open gap",
            "are VM-only",
        ],
        "NUMPOLICY.md": [
            "JS Map 端到端未完",
            "codegen 路由到 `FT_idx` 未完成",
        ],
        "ACCEPTANCE_ECOSYSTEM.md": [
            "12 个 VM-only builtin",
        ],
    }
    for name, needles in banned.items():
        text = (ROOT / "ft_docs" / name).read_text(encoding="utf-8")
        for needle in needles:
            assert needle not in text, f"{name} still claims stale gap {needle!r}"
    # NUMPOLICY §5 must record the four items as fixed
    num = (ROOT / "ft_docs" / "NUMPOLICY.md").read_text(encoding="utf-8")
    for needle in ("211 JS", "214 codegen", "216 差分", "FIXED"):
        assert needle in num, f"NUMPOLICY §5 missing {needle!r}"
    # LIMITS remains the source of truth for L2/L3/L6
    lim = (ROOT / "ft_docs" / "LIMITS.md").read_text(encoding="utf-8")
    for needle in ("L2", "L3", "L6", "FIXED"):
        assert needle in lim, f"LIMITS.md missing {needle!r}"


# ---- C builtin whitelist sync (ROADMAP30_I #257) ---------------------------

def test_c_builtin_whitelist_sync():
    """C_BUILTIN_NAMES must stay in lockstep with VM BUILTINS (142/142).

    A new VM builtin without a C registration would otherwise ship silently
    and only fail later inside find_unsupported_builtins on user code.
    """
    from ft.builtins import BUILTINS
    from ft.codegen_c import C_BUILTIN_NAMES
    vm, c = set(BUILTINS), set(C_BUILTIN_NAMES)
    assert vm == c, (
        f"builtin whitelist drift — VM-only: {sorted(vm - c)}; "
        f"C-only: {sorted(c - vm)}"
    )
    assert len(vm) == 142, f"expected 142 builtins, got {len(vm)}"


# ---- ROADMAP30 status column (batch verify) --------------------------------

def test_roadmap30_status_column_fully_checked():
    """ft_docs/ROADMAP30.md: every numbered item row must carry a non-empty
    status cell (batch-verified 2026-12-24; blank cells were stale)."""
    text = (ROOT / "ft_docs" / "ROADMAP30.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        first = cells[0]
        if first.isdigit():
            rows.append((first, cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    blank = [n for n, st in rows if not st]
    assert not blank, f"ROADMAP30 rows missing status: {blank}"
    unchecked = [n for n, st in rows if not st.startswith("✅")]
    assert not unchecked, f"ROADMAP30 rows not marked done: {unchecked}"


def test_roadmap30_b_status_column_fully_labeled():
    """ft_docs/ROADMAP30_B.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-24; blanks were stale)."""
    text = (ROOT / "ft_docs" / "ROADMAP30_B.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_B rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"31", "37", "52", "58", "60"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_B anchor rows must stay ✅: {not_done}"


def test_roadmap30_c_status_column_fully_labeled():
    """ft_docs/ROADMAP30_C.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; blanks were stale).
    All 30 rows are done as of the Wc/Head round — the pending allowlist
    must stay empty; re-opening a row requires updating it here too."""
    text = (ROOT / "ft_docs" / "ROADMAP30_C.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_C rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"61", "65", "71", "72", "77", "81", "85"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_C anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_C pending rows must be empty (all 30 done), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_d_status_column_fully_labeled():
    """ft_docs/ROADMAP30_D.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; E3/E5 blanks
    and 待 cells were stale — the 1.2 release batch and engineering tools
    landed long ago). All 30 rows are done as of this round — the pending
    allowlist must stay empty; re-opening a row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_D.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_D rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"91", "95", "103", "104", "108", "113", "120"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_D anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_D pending rows must be empty (all 30 done), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_e_status_column_fully_labeled():
    """ft_docs/ROADMAP30_E.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; F2/F3/F4 blanks
    were stale — language polish / engineering / gen-standard batches all
    landed long ago). All 30 rows are done as of this round — the pending
    allowlist must stay empty; re-opening a row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_E.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_E rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"127", "128", "131", "133", "139", "141", "144"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_E anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_E pending rows must be empty (all 30 done), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_f_status_column_fully_labeled():
    """ft_docs/ROADMAP30_F.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; G1–G5 blanks
    were stale — generation/semantics/sweeteners/QA/release batches all
    landed long ago; #159 `/` num provenance param path fixed this round).
    All 30 rows are done as of this round — the pending allowlist must stay
    empty; re-opening a row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_F.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_F rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"153", "156", "158", "159", "169", "176", "180"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_F anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_F pending rows must be empty (all 30 done), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_g_status_column_fully_labeled():
    """ft_docs/ROADMAP30_G.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; H1–H5 blanks
    were stale — semantic closeout/generation/lib-C/engineering/release-1.3
    batches all landed long ago; #206 SPEC 15-semantics spot-check solidified
    as test_spec_15_semantics_spotcheck this round).
    All 30 rows are done as of this round — the pending allowlist must stay
    empty; re-opening a row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_G.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_G rows missing status: {unlabeled}"
    # anchor rows verified done against live tests/docs this round
    anchors = {"181", "183", "186", "189", "190", "198", "204", "206", "210"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_G anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_G pending rows must be empty (all 30 done), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_h_status_column_fully_labeled():
    """ft_docs/ROADMAP30_H.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; J1–J5 blanks
    were stale — semantic decisions / generation / C-lib / sweeteners /
    release-1.3 batches all landed long ago; #220 ft stats, #221 gen --fix
    and #225 JsonP nested re-verified against live CLI/tests this round).
    All 30 rows are done as of this round — the pending allowlist must stay
    empty; re-opening a row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_H.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_H rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"211", "217", "220", "221", "225", "234", "240"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_H anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_H pending rows must be empty (all 30 done), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_i_status_column_fully_labeled():
    """ft_docs/ROADMAP30_I.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; K1–K5 blanks
    were stale — JS alignment / generation / engineering / sweeteners /
    release-1.3 batches all landed long ago; #252 ft stats golden and #257
    C whitelist sync solidified as tests this round).
    All 30 rows are done as of this round — the pending allowlist must stay
    empty; re-opening a row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_I.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_I rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"241", "246", "249", "252", "257", "263", "270"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_I anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_I pending rows must be empty (all 30 done), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_j_status_column_fully_labeled():
    """ft_docs/ROADMAP30_J.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; L1–L5 blanks
    were stale — float boxing / sweeteners / QC / engineering / release-1.3
    batches all landed long ago; #290 ft stats translate and #297
    PROMPT-card semantics sync solidified as tests this round).
    All 30 rows are done as of this round — the pending allowlist must stay
    empty; re-opening a row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_J.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_J rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"271", "276", "281", "286", "290", "296", "297"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_J anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_J pending rows must be empty (all 30 done), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_k_status_column_fully_labeled():
    """ft_docs/ROADMAP30_K.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; M1–M5 blanks
    were stale — archive/packaging/generation/language/QC batches all landed
    long ago; #305 literal-collapse test, #309 pitfall cards 78–80, #311
    gen --stats, #315 COVERAGE float row, #316/#317 pyz+zip rebuild and
    #328 CONTRIBUTING boxing section solidified as docs/tests; #327
    cross-backend property tests landed as test_props_backends 10 items).
    All 30 rows are ✅ — re-opening any row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_K.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_K rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"301", "305", "309", "311", "315", "316", "327", "328"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_K anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_K pending rows must be empty (batch fully closed), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_l_status_column_fully_labeled():
    """ft_docs/ROADMAP30_L.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; N1–N5 blanks
    were stale — L8 parse/map tests, L7/JsonP pins, diff 50, props backends,
    med6/med7, doctor gates, dist artifacts, language sugar, and the 1.3.1
    release archive all landed long ago; #336 fuzz n bumped to 200 and
    #341 pitfall cards 81–85 solidified this round).
    All 30 rows are ✅ — re-opening any row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_L.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_L rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"331", "333", "336", "337", "341", "346", "354", "360"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_L anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_L pending rows must be empty (batch fully closed), "
        f"got {sorted(pending)}"
    )


def test_roadmap30_m_status_column_fully_labeled():
    """ft_docs/ROADMAP30_M.md: every numbered row must be explicitly labeled
    ✅ (with live evidence) or 待 (batch-verified 2026-12-25; P1–P5 blanks
    were stale — 1.3.1 release archive, language sugar, backend parity,
    collaboration gates, and med/golden suites all landed long ago across
    prior batch tables _D–_L; this is the last batch table).
    All 30 rows are ✅ — re-opening any row requires updating it here."""
    text = (ROOT / "ft_docs" / "ROADMAP30_M.md").read_text(encoding="utf-8")
    rows = []
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        if cells[0].isdigit():
            rows.append((cells[0], cells[3]))
    assert len(rows) == 30, f"expected 30 numbered rows, got {len(rows)}"
    unlabeled = [n for n, st in rows
                 if not (st.startswith("✅") or st.startswith("待"))]
    assert not unlabeled, f"ROADMAP30_M rows missing status: {unlabeled}"
    # anchor rows verified done against live CLI/tests this round
    anchors = {"361", "365", "367", "373", "379", "385", "388", "390"}
    not_done = [n for n, st in rows if n in anchors and not st.startswith("✅")]
    assert not not_done, f"ROADMAP30_M anchor rows must stay ✅: {not_done}"
    pending = {n for n, st in rows if st.startswith("待")}
    assert pending == set(), (
        f"ROADMAP30_M pending rows must be empty (batch fully closed), "
        f"got {sorted(pending)}"
    )


def test_prompt_cards_semantics_sync():
    """ROADMAP30_J #297: prompt_card.txt / PROMPT.md must teach the same
    semantics as the live language (they are the in-context cards for the
    generation pipeline). Banned: reversed claims that were true pre-1.2
    (1==true, no return/break/continue, no +=, no sort builtins, string-only
    dict keys, state-list-instead-of-closures)."""
    card = (ROOT / "ft_bench" / "prompt_card.txt").read_text(encoding="utf-8")
    prompt = (ROOT / "ft_docs" / "PROMPT.md").read_text(encoding="utf-8")
    banned = [
        "1==true is true",
        "NO return",
        "No `return`",
        "No `break`",
        "not x+=1",
        "No compound assign",
        "NO sort/filter/map",
        "No `sort`",
        "Dict keys must be strings",
        "bool is numeric",
        "instead of closures",
    ]
    for text, label in ((card, "prompt_card.txt"), (prompt, "PROMPT.md")):
        hits = [b for b in banned if b in text]
        assert not hits, f"{label} teaches stale/reversed semantics: {hits}"
    # required corrected claims present
    assert "1==true is FALSE" in card, "card must state 1==true is FALSE"
    assert "1==true` is false" in prompt, "PROMPT.md must state 1==true is false"
    assert "return e | return" in card and "return e | return" in prompt
    assert "Srt" in card and "Srt" in prompt
    assert "x+=expr" in card and "x+=expr" in prompt
    # gold examples must still be runnable and match expected output
    import contextlib
    import io as _io
    from ft.api import run as _run

    def _out(src):
        buf = _io.StringIO()
        with contextlib.redirect_stdout(buf):
            _run(src)
        return buf.getvalue()

    assert _out("F add(a,b)=a+b\nF main(){O(add(2,3))}") == "5\n"
    gold2 = ('F main(){d={} V w Sp("a b a c"," "){d[w]=G(d,w,0)+1} '
             'V k Srt(K(d)){O(k+"="+Sv(d[k]))}}')
    assert _out(gold2) == "a=2\nb=1\nc=1\n", "GOLD 2 (Srt) output drifted"


# ---- SPEC 15-semantics spot-check (ROADMAP30_G #206) -----------------------

def test_spec_15_semantics_spotcheck():
    """ROADMAP30_G #206: 15 SPEC semantics spot-checked against live VM.

    Covers: floor-div negatives, % sign, type-strict ==, C(1,"x"),
    hex/scientific literals, Rg, return-inside-loop, trailing-T value,
    multi-value destructure, Guard div0/undefined, Ok/Err records,
    Srt, Match glob, Lines, string escapes.
    """
    from ft import api

    def run(src):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ret = api.run(src)
        return buf.getvalue(), ret

    # 1 floor division keeps Python semantics on negatives
    assert run("F main() = (0-7)/2")[1] == -4
    # 2 % sign follows the divisor (Python)
    out, _ = run("F main(){O((0-7)%3) O(7%(0-3))}")
    assert out == "2\n-2\n", out
    # 3 == is type-strict: int never equals bool
    out, _ = run("F main(){O(1==true) O(1==1) O(true==true)}")
    assert out == "false\ntrue\ntrue\n", out
    # 4 C stringifies one side: C(1,"x") -> "1x"
    out, _ = run('F main(){O(C(1,"x"))}')
    assert out == "1x\n", out
    # 5 hex + scientific literals
    out, _ = run("F main(){O(0x1f) O(1e-3) O(2.5E2)}")
    assert out == "31\n0.001\n250\n", out
    # 6 Rg(n) / Rg(a,b) half-open ranges
    out, _ = run("F main(){O(Rg(3)) O(Rg(2,5))}")
    assert out == "[0,1,2]\n[2,3,4]\n", out
    # 7 return inside V loop exits the whole function (not just the loop)
    out, _ = run("F f(){V x [1,2,3]{return x} 99} F main(){O(f())}")
    assert out == "1\n", out
    # 8 trailing T statement yields the selected branch value
    out, _ = run("F f(c){T c{1}:{2}} F main(){O(f(true)) O(f(false))}")
    assert out == "1\n2\n", out
    # 9 multi-value return via list + destructure
    out, _ = run("F f() = [1,2] F main(){a,b=f() O(a+b)}")
    assert out == "3\n", out
    # 10 Guard catches div-by-zero
    out, _ = run("F main(){O(Guard(1/0,-1))}")
    assert out == "-1\n", out
    # 11 Guard catches undefined name
    out, _ = run("F main(){O(Guard(Z(no_such),-2))}")
    assert out == "-2\n", out
    # 12 Ok/Err records: Y tag, .v field, IsErr
    out, _ = run('F main(){r=Ok(5) O(Y(r)) O(r.v) e=Err("x") O(Y(e))'
                 ' O(IsErr(e)) O(IsErr(r))}')
    assert out == "Ok\n5\nErr\ntrue\nfalse\n", out
    # 13 Srt stable ascending (numbers and strings)
    out, _ = run('F main(){O(Srt([3,1,2])) O(Srt(["b","a"]))}')
    assert out == "[1,2,3]\n[a,b]\n", out
    # 14 Match glob: * any run, ? one char, whole-string match
    out, _ = run('F main(){O(Match("abc","a*")) O(Match("abc","?bc"))'
                 ' O(Match("abc","*"))}')
    assert out == "true\ntrue\ntrue\n", out
    # 15 Lines: trailing newline yields no empty row; empty string -> []
    out, _ = run('F main(){O(Lines("a\\nb\\n")) O(Lines(""))}')
    assert out == "[a,b]\n[]\n", out
    # bonus: string escapes \t survive to output
    out, _ = run('F main(){O("a\\tb")}')
    assert out == "a\tb\n", out


# ---- ft build --release (ROADMAP30_B #40) ----------------------------------

def test_build_release_three_backends(tmp_path):
    """`ft build --release`: one-shot .js + .c + .exe (C compiled O2)."""
    from ft.codegen_c import find_c_compiler

    prog = tmp_path / "hello.ft"
    prog.write_text('F main(){O("hi") O(1+2)}\n', encoding="utf-8")
    r = ft_cli("build", "--release", str(prog))
    js = tmp_path / "hello.js"
    c = tmp_path / "hello.c"
    exe = tmp_path / "hello.exe"
    assert js.is_file(), r.stdout + r.stderr
    assert c.is_file(), r.stdout + r.stderr
    if not find_c_compiler():
        # js+c must land even when exe step reports missing compiler
        assert r.returncode != 0
        assert "no C compiler" in r.stderr
        return
    assert r.returncode == 0, r.stdout + r.stderr
    assert exe.is_file(), r.stdout + r.stderr
    assert "[release]" in r.stdout
    assert "wrote" in r.stdout and ".js" in r.stdout
    # exe output matches VM
    import subprocess
    rv = subprocess.run([PY, "-m", "ft", "run", str(prog)],
                        capture_output=True, text=True, encoding="utf-8",
                        cwd=str(ROOT))
    re_ = subprocess.run([str(exe)], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    assert re_.returncode == 0, re_.stderr
    assert re_.stdout.splitlines() == rv.stdout.splitlines() == ["hi", "3"]


def test_build_release_out_stem(tmp_path):
    """`-o` with --release is a stem; extensions are applied per backend."""
    from ft.codegen_c import find_c_compiler

    prog = tmp_path / "src.ft"
    prog.write_text("F main() = O(7)\n", encoding="utf-8")
    stem = tmp_path / "out" / "app"
    stem.parent.mkdir()
    r = ft_cli("build", "--release", str(prog), "-o", str(stem))
    assert (tmp_path / "out" / "app.js").is_file(), r.stdout + r.stderr
    assert (tmp_path / "out" / "app.c").is_file(), r.stdout + r.stderr
    if not find_c_compiler():
        assert r.returncode != 0
        return
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "out" / "app.exe").is_file()
    # suffix on -o is stripped to a stem
    r2 = ft_cli("build", "--release", str(prog), "-o", str(stem) + ".js")
    assert r2.returncode == 0 or not find_c_compiler(), r2.stdout + r2.stderr
    assert (tmp_path / "out" / "app.js").is_file()


def test_build_release_missing_file(tmp_path):
    r = ft_cli("build", "--release", str(tmp_path / "nope.ft"))
    assert r.returncode == 1
    assert "no such file" in r.stderr


def test_build_release_flag_in_help():
    r = ft_cli("build", "--help")
    assert r.returncode == 0
    assert "--release" in r.stdout
    assert "three-backend" in r.stdout or "三后端" in r.stdout or "js + .c + .exe" in r.stdout


# ---- multi-file / directory fmt · check · lint ------------------------------

def test_fmt_multi_check_names_dirty_only(tmp_path):
    (tmp_path / "dirty.ft").write_text("F main(){O(1)}\n", encoding="utf-8")
    (tmp_path / "clean.ft").write_text("F main() = O(1)\n", encoding="utf-8")
    r = ft_cli("fmt", "--check", str(tmp_path / "dirty.ft"),
               str(tmp_path / "clean.ft"))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "would reformat" in r.stderr
    assert "dirty.ft" in r.stderr
    assert "clean.ft" not in r.stderr


def test_fmt_directory_write(tmp_path):
    (tmp_path / "a.ft").write_text("F main(){O(1)}\n", encoding="utf-8")
    (tmp_path / "b.ft").write_text("F main(){O(2)}\n", encoding="utf-8")
    r = ft_cli("fmt", "-w", str(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "a.ft" in r.stdout and "b.ft" in r.stdout
    assert (tmp_path / "a.ft").read_text(encoding="utf-8") == "F main() = O(1)\n"
    assert (tmp_path / "b.ft").read_text(encoding="utf-8") == "F main() = O(2)\n"
    # now clean → --check over the directory exits 0
    r2 = ft_cli("fmt", "--check", str(tmp_path))
    assert r2.returncode == 0, r2.stdout + r2.stderr


def test_fmt_multi_requires_mode_flag(tmp_path):
    (tmp_path / "a.ft").write_text("F main() = O(1)\n", encoding="utf-8")
    (tmp_path / "b.ft").write_text("F main() = O(2)\n", encoding="utf-8")
    r = ft_cli("fmt", str(tmp_path / "a.ft"), str(tmp_path / "b.ft"))
    assert r.returncode == 2, r.stdout + r.stderr
    assert "-w/--check/--diff" in r.stderr


def test_fmt_missing_path_errors(tmp_path):
    r = ft_cli("fmt", "--check", str(tmp_path / "ghost.ft"))
    assert r.returncode == 2, r.stdout + r.stderr
    assert "no such file" in r.stderr


def test_check_multi_human_prefix(tmp_path):
    (tmp_path / "bad.ft").write_text(
        "F add(a,b)=a+b\nF main(){O(add(1))}\n", encoding="utf-8")
    (tmp_path / "ok.ft").write_text("F main() = O(1)\n", encoding="utf-8")
    r = ft_cli("check", str(tmp_path / "bad.ft"), str(tmp_path / "ok.ft"))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "bad.ft:" in r.stdout  # multi-entry diags carry a file prefix
    assert "ok.ft" not in r.stdout


def test_check_multi_json_relative_files(tmp_path):
    (tmp_path / "bad.ft").write_text(
        "F add(a,b)=a+b\nF main(){O(add(1))}\n", encoding="utf-8")
    (tmp_path / "ok.ft").write_text("F main() = O(1)\n", encoding="utf-8")
    r = ft_cli("check", "--json", str(tmp_path))
    assert r.returncode == 1, r.stdout + r.stderr
    data = json.loads(r.stdout)
    assert data, "expected diagnostics"
    assert all(d.get("file") == "bad.ft" for d in data), data


def test_check_multi_shared_lib_deduped(tmp_path):
    (tmp_path / "lib.ft").write_text("F f() = nope\n", encoding="utf-8")
    (tmp_path / "main.ft").write_text('I "lib.ft"\nF main() = f()\n',
                                      encoding="utf-8")
    r = ft_cli("check", "--json", str(tmp_path / "main.ft"),
               str(tmp_path / "lib.ft"))
    assert r.returncode == 1, r.stdout + r.stderr
    data = json.loads(r.stdout)
    e001 = [d for d in data if d["code"] == "E001"]
    assert len(e001) == 1, f"lib error reported {len(e001)} times: {data}"


def test_lint_multi_report(tmp_path):
    (tmp_path / "c.ft").write_text("F main() = O(1)\n", encoding="utf-8")
    (tmp_path / "h.ft").write_text("F main() = O(1)\n# hi\n", encoding="utf-8")
    r = ft_cli("lint", str(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "h.ft" in r.stdout and "L001" in r.stdout
    assert "c.ft" not in r.stdout
    # all-clean directory → single "ok"
    r2 = ft_cli("lint", str(tmp_path / "c.ft"))
    assert r2.returncode == 0
    assert r2.stdout.strip() == "ok"


def test_lint_multi_fix_write(tmp_path):
    (tmp_path / "a.ft").write_text("F main() = O(1)\n# one\n", encoding="utf-8")
    (tmp_path / "b.ft").write_text("F main() = O(2)\n# two\n", encoding="utf-8")
    r = ft_cli("lint", "--fix", "-w", str(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr
    a = (tmp_path / "a.ft").read_text(encoding="utf-8")
    b = (tmp_path / "b.ft").read_text(encoding="utf-8")
    assert "// one" in a and "# one" not in a, a
    assert "// two" in b and "# two" not in b, b


def test_lint_multi_fix_requires_write(tmp_path):
    (tmp_path / "a.ft").write_text("F main() = O(1)\n", encoding="utf-8")
    (tmp_path / "b.ft").write_text("F main() = O(2)\n", encoding="utf-8")
    r = ft_cli("lint", "--fix", str(tmp_path / "a.ft"), str(tmp_path / "b.ft"))
    assert r.returncode == 2, r.stdout + r.stderr
    assert "single file" in r.stderr


if __name__ == "__main__":
    import sys as _sys
    _sys.path.insert(0, str(ROOT))
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            # provide a tiny tmp_path stand-in for standalone runs
            import tempfile
            if fn.__code__.co_argcount:
                with tempfile.TemporaryDirectory() as td:
                    fn(Path(td))
            else:
                fn()
            print("OK", name)
    print("all passed")
