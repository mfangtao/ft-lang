"""`ft changelog` tests: CHANGELOG parsing, --check gate, git notes draft."""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.changelog import build_draft, check_changelog, collect_commits, \
    find_release, group_commits, next_version, parse_changelog, \
    parse_commit, releases_to_json, render_list, render_notes
from ft.cli import main
from ft.errors import FTError
from ft.version import __version__

SAMPLE = """# Changelog

Preamble text is ignored.

## 2.1.0 — 2025-03-04 (big release)

- First bullet with `code`
- Second bullet that wraps
  onto a continuation line

### Fixes

- Nested heading bullet
* Star bullet
- Third **bold** bullet

## 2.0.0 - 2025-01-02

- Only bullet

## 1.0.0

Initial prose-only entry that spans
two lines.

## Links

[1.0.0]: https://example.com
"""


def _git_available() -> bool:
    return shutil.which("git") is not None


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True,
                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _init_repo(repo: Path, commits) -> None:
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "tester")
    _git(repo, "config", "user.email", "tester@example.invalid")
    _git(repo, "config", "commit.gpgsign", "false")
    for i, item in enumerate(commits):
        msg = item[0] if isinstance(item, tuple) else item
        p = repo / f"f{i}.txt"
        p.write_text(str(i), encoding="utf-8")
        _git(repo, "add", p.name)
        _git(repo, "commit", "-q", "-m", msg)


class TestFtChangelogParse(unittest.TestCase):
    def test_releases_parsed_in_file_order(self):
        rels = parse_changelog(SAMPLE)
        self.assertEqual([r["version"] for r in rels],
                         ["2.1.0", "2.0.0", "1.0.0"])
        top = rels[0]
        self.assertEqual(top["date"], "2025-03-04")
        self.assertEqual(top["title"], "big release")
        self.assertEqual(top["bullets"], [
            "First bullet with `code`",
            "Second bullet that wraps onto a continuation line",
            "Nested heading bullet",
            "Star bullet",
            "Third **bold** bullet",
        ])
        self.assertTrue(top["notes"].startswith(
            "## 2.1.0 — 2025-03-04 (big release)"))
        self.assertIn("### Fixes", top["notes"])
        self.assertTrue(top["notes"].endswith("- Third **bold** bullet"))

    def test_heading_variants_and_preamble_ignored(self):
        rels = parse_changelog(SAMPLE)
        mid = rels[1]
        self.assertEqual((mid["version"], mid["date"], mid["title"]),
                         ("2.0.0", "2025-01-02", ""))
        self.assertEqual(mid["bullets"], ["Only bullet"])

    def test_unreleased_and_bracket_v_prefix(self):
        text = ("## [Unreleased]\n\n- pending item\n\n"
                "## [v3.0.0] - 2026-01-05\n\n- shipped\n")
        rels = parse_changelog(text)
        self.assertEqual([r["version"] for r in rels], ["Unreleased", "3.0.0"])
        self.assertEqual(rels[0]["date"], "")
        self.assertEqual(rels[1]["date"], "2026-01-05")
        self.assertEqual(rels[1]["bullets"], ["shipped"])

    def test_prose_only_legacy_entry_is_one_bullet(self):
        rel = find_release(parse_changelog(SAMPLE), "1.0.0")
        self.assertEqual(rel["date"], "")
        self.assertEqual(rel["bullets"],
                         ["Initial prose-only entry that spans two lines."])

    def test_later_h2_without_version_ends_release(self):
        rels = parse_changelog(SAMPLE)
        self.assertEqual(len(rels), 3)
        self.assertNotIn("[1.0.0]:", rels[-1]["notes"])

    def test_no_releases_on_plain_text(self):
        self.assertEqual(parse_changelog("# Changelog\n\n- x\n"), [])

    def test_find_release(self):
        rels = parse_changelog(SAMPLE)
        self.assertEqual(find_release(rels, "2.0.0")["version"], "2.0.0")
        self.assertEqual(find_release(rels, "v2.0.0")["version"], "2.0.0")
        self.assertIsNone(find_release(rels, "9.9.9"))


class TestFtChangelogCheck(unittest.TestCase):
    def test_clean_when_top_matches_current(self):
        rels = parse_changelog(SAMPLE)
        self.assertEqual(check_changelog(rels, current="2.1.0"), [])

    def test_legacy_undated_older_entry_tolerated(self):
        # 1.0.0 has no date but is not the top entry -> no issue
        issues = check_changelog(parse_changelog(SAMPLE), current="2.1.0")
        self.assertFalse(any("1.0.0" in i for i in issues))

    def test_top_version_mismatch(self):
        issues = check_changelog(parse_changelog(SAMPLE), current="9.9.9")
        self.assertEqual(len(issues), 1)
        self.assertIn("2.1.0", issues[0])
        self.assertIn("9.9.9", issues[0])

    def test_top_missing_date_and_bullets(self):
        text = "## 1.2.3\n\nplain words only here\n"
        rels = parse_changelog(text)
        self.assertEqual(rels[0]["bullets"], ["plain words only here"])
        self.assertEqual(check_changelog(rels, current="1.2.3"),
                         ["1.2.3: top entry missing date (YYYY-MM-DD)"])
        bad = "## 1.2.3\n\n## 1.2.2 — 2025-01-01\n\n- ok\n"
        issues = check_changelog(parse_changelog(bad), current="1.2.3")
        self.assertTrue(any("1.2.3: top entry missing date" in i
                            for i in issues))
        self.assertTrue(any("1.2.3: no bullet entries" in i for i in issues))

    def test_duplicate_versions(self):
        text = ("## 1.1.0 — 2025-01-02\n\n- a\n\n"
                "## 1.1.0 — 2025-01-01\n\n- b\n")
        issues = check_changelog(parse_changelog(text), current="1.1.0")
        self.assertEqual(issues, ["duplicate release heading: 1.1.0"])

    def test_empty_file(self):
        self.assertEqual(len(check_changelog([], current="1.0.0")), 1)

    def test_repo_changelog_passes_check(self):
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        rels = parse_changelog(text)
        self.assertGreaterEqual(len(rels), 10)
        self.assertEqual(check_changelog(rels), [],
                         "repo CHANGELOG.md must stay consistent with "
                         "ft/version.py")


class TestFtChangelogVersions(unittest.TestCase):
    def test_next_version_bumps(self):
        self.assertEqual(next_version("1.4.7"), "1.4.8")
        self.assertEqual(next_version("1.4.7", "minor"), "1.5.0")
        self.assertEqual(next_version("1.4.7", "major"), "2.0.0")
        self.assertEqual(next_version("1.4.7+local", "patch"), "1.4.8")

    def test_next_version_rejects_garbage(self):
        with self.assertRaises(FTError):
            next_version("not-a-version")
        with self.assertRaises(FTError):
            next_version("1.2.3", "huge")


class TestFtChangelogCommits(unittest.TestCase):
    def test_parse_commit_conventional(self):
        self.assertEqual(parse_commit("feat(lsp): hover types"),
                         ("feat", "lsp", "hover types"))
        self.assertEqual(parse_commit("fix: crash on empty list"),
                         ("fix", "", "crash on empty list"))
        self.assertEqual(parse_commit("docs(readme)!: drop old api"),
                         ("docs", "readme", "drop old api"))
        self.assertEqual(parse_commit("  Fix(ci):   spaces  "),
                         ("fix", "ci", "spaces"))

    def test_parse_commit_non_conventional_kept_whole(self):
        self.assertEqual(parse_commit("release: 1.4.7 install quality"),
                         ("", "", "release: 1.4.7 install quality"))
        self.assertEqual(parse_commit("plain subject"),
                         ("", "", "plain subject"))
        self.assertEqual(parse_commit("auto: round | dir:ok"),
                         ("auto", "", "round | dir:ok"))

    def test_group_commits_fixed_order_and_other(self):
        cs = [
            {"hash": "a", "type": "docs", "scope": "", "desc": "d"},
            {"hash": "b", "type": "", "scope": "", "desc": "plain"},
            {"hash": "c", "type": "feat", "scope": "x", "desc": "f"},
            {"hash": "d", "type": "fix", "scope": "", "desc": "fx"},
            {"hash": "e", "type": "auto", "scope": "", "desc": "m"},
        ]
        groups = group_commits(cs)
        self.assertEqual(list(groups), ["Features", "Fixes", "Docs",
                                        "Maintenance", "Other"])
        self.assertEqual([c["hash"] for c in groups["Fixes"]], ["d"])
        self.assertEqual([c["hash"] for c in groups["Other"]], ["b"])

    def test_render_notes_markdown(self):
        cs = [
            {"hash": "abc1234", "type": "feat", "scope": "index",
             "desc": "add search"},
            {"hash": "def5678", "type": "fix", "scope": "", "desc": "fix me"},
            {"hash": "9999999", "type": "", "scope": "", "desc": "misc"},
        ]
        md = render_notes("2.0.0", "2026-02-03", cs, title="sprint")
        self.assertEqual(md, (
            "## 2.0.0 — 2026-02-03 (sprint)\n"
            "\n### Features\n\n- **index**: add search (abc1234)\n"
            "\n### Fixes\n\n- fix me (def5678)\n"
            "\n### Other\n\n- misc (9999999)\n"))
        # no title -> no trailing parentheses
        md2 = render_notes("2.0.0", "2026-02-03", cs)
        self.assertTrue(md2.startswith("## 2.0.0 — 2026-02-03\n"))
        self.assertEqual(md2.count("\n"), md.count("\n"))

    def test_render_notes_empty_range(self):
        md = render_notes("2.0.1", "2026-02-04", [])
        self.assertEqual(md, "## 2.0.1 — 2026-02-04\n\n"
                             "- (no commits in range)\n")

    def test_releases_to_json_is_deterministic(self):
        rels = parse_changelog(SAMPLE)
        a = releases_to_json(rels)
        b = releases_to_json(parse_changelog(SAMPLE))
        self.assertEqual(a, b)
        data = json.loads(a)
        self.assertEqual(data["version"], 1)
        self.assertEqual([r["version"] for r in data["releases"]],
                         ["2.1.0", "2.0.0", "1.0.0"])
        self.assertNotIn("generated", a.lower())

    def test_render_list_limit(self):
        rels = parse_changelog(SAMPLE)
        s = render_list(rels, limit=2)
        self.assertIn("3 release(s)", s)
        self.assertIn("2.1.0", s)
        self.assertIn("big release", s)
        self.assertIn("... and 1 more releases", s)
        self.assertEqual(render_list([], limit=2), "no releases found")


@unittest.skipUnless(_git_available(), "git not on PATH")
class TestFtChangelogGit(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.repo = Path(self._td.name)
        _init_repo(self.repo, [
            ("chore: initial import", ""),
            ("feat(cli): add changelog command", ""),
            ("fix: handle empty range", ""),
            ("plain subject without type", ""),
        ])
        _git(self.repo, "tag", "v0.1.0")
        for i, msg in enumerate(["feat: after tag one",
                                 "fix(lsp): after tag two"]):
            p = self.repo / f"g{i}.txt"
            p.write_text(str(i), encoding="utf-8")
            _git(self.repo, "add", p.name)
            _git(self.repo, "commit", "-q", "-m", msg)

    def tearDown(self):
        self._td.cleanup()

    def test_collect_all_and_default_range_since_last_tag(self):
        allc = collect_commits(str(self.repo), "HEAD")
        self.assertEqual(len(allc), 6)
        self.assertEqual(allc[0]["subject"], "fix(lsp): after tag two")
        newest = collect_commits(str(self.repo))
        self.assertEqual([c["subject"] for c in newest],
                         ["fix(lsp): after tag two", "feat: after tag one"])
        self.assertEqual(newest[0]["type"], "fix")
        self.assertEqual(newest[0]["scope"], "lsp")
        self.assertEqual(len(newest[0]["hash"]), 7)

    def test_explicit_range(self):
        cs = collect_commits(str(self.repo), "v0.1.0..HEAD")
        self.assertEqual(len(cs), 2)
        cs = collect_commits(str(self.repo), "HEAD~1..HEAD")
        self.assertEqual([c["subject"] for c in cs],
                         ["fix(lsp): after tag two"])

    def test_bad_dir_and_bad_range_raise(self):
        with self.assertRaises(FTError):
            collect_commits(str(self.repo / "nope"))
        with self.assertRaises(FTError):
            collect_commits(str(self.repo), "no_such_ref..HEAD")
        with self.assertRaises(FTError):
            collect_commits(self._td.name + "/x", "HEAD")

    def test_build_draft_defaults_and_overrides(self):
        d = build_draft(str(self.repo), "v0.1.0..HEAD",
                        release="0.2.0", date="2026-05-06", title="draft")
        self.assertEqual(d["version"], "0.2.0")
        self.assertEqual(d["date"], "2026-05-06")
        grouped = [c["hash"] for cs in group_commits(d["commits"]).values()
                   for c in cs]
        self.assertEqual(sorted(grouped),
                         sorted(c["hash"] for c in d["commits"]))
        self.assertEqual(list(d["groups"]), ["Features", "Fixes"])
        self.assertIn("### Features", d["markdown"])
        self.assertIn("### Fixes", d["markdown"])
        self.assertIn("- after tag one (", d["markdown"])
        self.assertIn("- **lsp**: after tag two (", d["markdown"])
        self.assertTrue(d["markdown"].startswith(
            "## 0.2.0 — 2026-05-06 (draft)\n"))

    def test_build_draft_default_version_and_date(self):
        d = build_draft(str(self.repo), "HEAD")
        self.assertEqual(d["version"], next_version(__version__, "patch"))
        self.assertRegex(d["date"], r"^\d{4}-\d{2}-\d{2}$")
        d2 = build_draft(str(self.repo), "HEAD", bump="minor")
        self.assertEqual(d2["version"], next_version(__version__, "minor"))

    def test_build_draft_bad_date(self):
        with self.assertRaises(FTError):
            build_draft(str(self.repo), "HEAD", date="2026/05/06")


class TestFtChangelogCli(unittest.TestCase):
    def _run(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = main(argv)
        return rc, out.getvalue(), err.getvalue()

    def _file(self, td: str) -> str:
        p = Path(td) / "CHANGELOG.md"
        p.write_text(SAMPLE, encoding="utf-8")
        return str(p)

    def test_cli_list_text_and_limit(self):
        with tempfile.TemporaryDirectory() as td:
            rc, out, _ = self._run(["changelog", self._file(td), "--limit", "2"])
            self.assertEqual(rc, 0)
            self.assertIn("3 release(s)", out)
            self.assertIn("2.1.0", out)
            self.assertIn("big release", out)
            self.assertIn("... and 1 more releases", out)

    def test_cli_json(self):
        with tempfile.TemporaryDirectory() as td:
            rc, out, _ = self._run(["changelog", self._file(td), "--json"])
            self.assertEqual(rc, 0)
            data = json.loads(out)
            self.assertEqual(len(data["releases"]), 3)
            self.assertEqual(data["releases"][0]["title"], "big release")

    def test_cli_version_section_and_json(self):
        with tempfile.TemporaryDirectory() as td:
            rc, out, _ = self._run(["changelog", self._file(td),
                                    "--version", "2.0.0"])
            self.assertEqual(rc, 0)
            self.assertIn("## 2.0.0 - 2025-01-02", out)
            self.assertIn("- Only bullet", out)
            rc, out, _ = self._run(["changelog", self._file(td),
                                    "--version", "1.0.0", "--json"])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out)["bullets"],
                             ["Initial prose-only entry that spans two lines."])
            rc, out, err = self._run(["changelog", self._file(td),
                                      "--version", "7.7.7"])
            self.assertEqual(rc, 1)
            self.assertIn("release not found: 7.7.7", err)

    def test_cli_check_pass_and_fail(self):
        with tempfile.TemporaryDirectory() as td:
            p = self._file(td)
            rc, out, _ = self._run(["changelog", p, "--check"])
            self.assertEqual(rc, 1)
            self.assertIn("changelog issues:", out)
            self.assertIn("ft/version.py is " + __version__, out)
            rc, out, _ = self._run(["changelog", p, "--check", "--json"])
            self.assertEqual(rc, 1)
            data = json.loads(out)
            self.assertFalse(data["ok"])
            self.assertEqual(data["current"], __version__)
            self.assertEqual(data["top"], "2.1.0")
            good = Path(td) / "good.md"
            good.write_text(
                f"## {__version__} — 2026-01-01 (ok)\n\n- entry\n",
                encoding="utf-8")
            rc, out, _ = self._run(["changelog", str(good), "--check"])
            self.assertEqual(rc, 0)
            self.assertIn("changelog ok:", out)
            rc, out, _ = self._run(["changelog", str(good), "--check",
                                    "--json"])
            self.assertEqual(rc, 0)
            self.assertTrue(json.loads(out)["ok"])

    def test_cli_missing_file(self):
        rc, out, err = self._run(["changelog", "no_such_changelog_xyz.md"])
        self.assertEqual(rc, 1)
        self.assertIn("ft error:", err)
        self.assertIn("no such file", err)

    def test_cli_default_filename_in_cwd(self):
        with tempfile.TemporaryDirectory() as td:
            self._file(td)
            old = os.getcwd()
            os.chdir(td)
            try:
                rc, out, _ = self._run(["changelog"])
            finally:
                os.chdir(old)
            self.assertEqual(rc, 0)
            self.assertIn("3 release(s)", out)

    def test_cli_output_file(self):
        with tempfile.TemporaryDirectory() as td:
            outp = str(Path(td) / "out.json")
            rc, out, _ = self._run(["changelog", self._file(td), "--json",
                                    "-o", outp])
            self.assertEqual(rc, 0)
            self.assertIn("wrote", out)
            data = json.loads(Path(outp).read_text(encoding="utf-8"))
            self.assertEqual(len(data["releases"]), 3)

    @unittest.skipUnless(_git_available(), "git not on PATH")
    def test_cli_from_git_text_and_json(self):
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            _init_repo(repo, ["feat(cli): one", "docs: two", "odd subject"])
            rc, out, _ = self._run(["changelog", "--from-git", "HEAD",
                                    "--release", "0.9.0",
                                    "--date", "2026-06-07",
                                    "--title", "draft", "--dir", str(repo)])
            self.assertEqual(rc, 0)
            self.assertTrue(out.startswith(
                "## 0.9.0 — 2026-06-07 (draft)"))
            self.assertIn("### Features", out)
            self.assertIn("### Docs", out)
            self.assertIn("### Other", out)
            self.assertIn("**cli**: one", out)
            self.assertIn("- odd subject (", out)
            rc, out, _ = self._run(["changelog", "--from-git", "HEAD",
                                    "--release", "0.9.0",
                                    "--date", "2026-06-07", "--json",
                                    "--dir", str(repo)])
            self.assertEqual(rc, 0)
            data = json.loads(out)
            self.assertEqual(data["version"], "0.9.0")
            self.assertEqual(data["date"], "2026-06-07")
            self.assertEqual(len(data["commits"]), 3)
            self.assertEqual(data["commits"][0]["subject"], "odd subject")
            self.assertEqual(data["groups"]["Other"],
                             [data["commits"][0]["hash"]])
            self.assertIn("### Other", data["markdown"])

    @unittest.skipUnless(_git_available(), "git not on PATH")
    def test_cli_from_git_bad_dir_errors(self):
        rc, out, err = self._run(["changelog", "--from-git", "HEAD",
                                  "--dir", "no_such_repo_dir_xyz"])
        self.assertEqual(rc, 1)
        self.assertIn("ft error:", err)
        self.assertIn("changelog:", err)


if __name__ == "__main__":
    unittest.main()
