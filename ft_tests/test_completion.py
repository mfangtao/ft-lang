"""`ft completion` tests: generator sync, CLI wiring, live shell checks.

The checked-in scripts under ``completions/`` must stay byte-fresh against
the generator (single source of truth: ``ft.cli.build_parser``). Functional
checks run the real bash / PowerShell TabExpansion2 when available and skip
cleanly otherwise (CI matrix covers ubuntu/macos/windows).
"""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ft.cli import build_parser, main
from ft.completion import command_table, emit, emit_bash, emit_powershell

BASH_FILE = ROOT / "completions" / "ft.bash"
PS_FILE = ROOT / "completions" / "ft.ps1"


def _find_bash():
    """First bash that can read piped stdin (WSL bash on Windows cannot)."""
    cands = [
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files\Git\usr\bin\bash.exe",
        shutil.which("bash"),
    ]
    seen = set()
    for b in cands:
        if not b or b in seen or not os.path.exists(b):
            continue
        seen.add(b)
        try:
            p = subprocess.run(
                [b, "-c", "read x; [ \"$x\" = hello ]"],
                input=b"hello\n", capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if p.returncode == 0:
            return b
    return None


def _find_powershell():
    """Return (exe, major_version) for the first working PowerShell."""
    cands = [
        shutil.which("pwsh"),
        r"C:\Program Files\PowerShell\7\pwsh.exe",
        shutil.which("powershell"),
        r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
    ]
    seen = set()
    for ps in cands:
        if not ps or ps in seen or not os.path.exists(ps):
            continue
        seen.add(ps)
        try:
            p = subprocess.run(
                [ps, "-NoProfile", "-Command",
                 "$PSVersionTable.PSVersion.Major"],
                capture_output=True, timeout=60)
            major = int(p.stdout.decode("ascii", "replace").strip() or 0)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            continue
        if major >= 5:
            return ps, major
    return None, 0


class TestCommandTable(unittest.TestCase):
    def test_table_covers_every_subcommand(self):
        ap = build_parser()
        table = command_table(ap)
        spa = next(a for a in ap._actions
                   if type(a).__name__ == "_SubParsersAction")
        self.assertEqual(set(table), set(spa.choices))
        self.assertIn("completion", table)
        self.assertIn("run", table)
        self.assertIn("changelog", table)

    def test_every_command_has_flags(self):
        table = command_table(build_parser())
        for name, entry in table.items():
            self.assertIn("-h", entry["flags"], name)
            self.assertIn("--help", entry["flags"], name)

    def test_pkg_nested_verbs(self):
        table = command_table(build_parser())
        self.assertEqual(set(table["pkg"]["subs"]),
                         {"init", "publish", "install", "list"})
        self.assertIn("--registry", table["pkg"]["subs"]["install"])

    def test_spot_flags_present(self):
        table = command_table(build_parser())
        self.assertIn("--no-cache", table["run"]["flags"])
        self.assertIn("--anchor", table["rename"]["flags"])
        self.assertIn("--from-git", table["changelog"]["flags"])
        self.assertIn("--registry", table["pkg"]["subs"]["install"])

    def test_version_flag_on_root(self):
        ap = build_parser()
        opts = [o for a in ap._actions
                for o in getattr(a, "option_strings", [])]
        self.assertIn("-V", opts)
        self.assertIn("--version", opts)


class TestEmittedScripts(unittest.TestCase):
    def test_bash_lists_all_subcommands(self):
        text = emit_bash(build_parser())
        table = command_table(build_parser())
        for name in table:
            self.assertIn("%s)" % name, text, name)
        self.assertIn("complete -o default -F _ft_complete ft", text)

    def test_bash_lists_spot_flags(self):
        text = emit_bash(build_parser())
        for flag in ("--no-cache", "--anchor", "--from-git",
                     "--registry", "--interval"):
            self.assertIn(flag, text, flag)

    def test_powershell_lists_all_subcommands(self):
        text = emit_powershell(build_parser())
        table = command_table(build_parser())
        for name in table:
            self.assertIn("'%s'" % name, text, name)
        self.assertIn("Register-ArgumentCompleter -Native", text)

    def test_powershell_handles_ft_alias_conflict(self):
        # Default alias ft -> Format-Table shadows the toolchain.
        text = emit_powershell(build_parser())
        self.assertIn("Format-Table", text)
        self.assertIn("Remove-Item -Literal Alias:ft", text)

    def test_scripts_are_pure_ascii(self):
        emit_bash(build_parser()).encode("ascii")
        emit_powershell(build_parser()).encode("ascii")


class TestCheckedInFreshness(unittest.TestCase):
    def test_bash_file_matches_generator(self):
        self.assertTrue(BASH_FILE.is_file(), "run: python -m ft completion "
                                             "bash > completions/ft.bash")
        expect = emit_bash(build_parser()).encode("ascii")
        got = BASH_FILE.read_bytes()
        self.assertEqual(got, expect,
                         "stale completions/ft.bash - regenerate with: "
                         "python -m ft completion bash > completions/ft.bash")

    def test_powershell_file_matches_generator(self):
        self.assertTrue(PS_FILE.is_file(),
                        "run: python -m ft completion powershell "
                        "> completions/ft.ps1")
        expect = emit_powershell(build_parser()).encode("ascii")
        got = PS_FILE.read_bytes()
        self.assertEqual(got, expect,
                         "stale completions/ft.ps1 - regenerate with: "
                         "python -m ft completion powershell "
                         "> completions/ft.ps1")

    def test_files_use_lf_newlines(self):
        for f in (BASH_FILE, PS_FILE):
            data = f.read_bytes()
            self.assertNotIn(b"\r", data, f.name)


class TestCli(unittest.TestCase):
    def test_cli_emits_bash_script(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["completion", "bash"])
        self.assertEqual(rc, 0)
        self.assertEqual(buf.getvalue(), emit_bash(build_parser()))

    def test_cli_emits_powershell_script(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["completion", "powershell"])
        self.assertEqual(rc, 0)
        self.assertEqual(buf.getvalue(), emit_powershell(build_parser()))

    def test_cli_rejects_unknown_shell(self):
        with self.assertRaises(SystemExit) as cm:
            main(["completion", "zsh"])
        self.assertEqual(cm.exception.code, 2)

    def test_cli_requires_shell_argument(self):
        with self.assertRaises(SystemExit) as cm:
            main(["completion"])
        self.assertEqual(cm.exception.code, 2)

    def test_help_lists_completion(self):
        buf = io.StringIO()
        with redirect_stdout(buf), self.assertRaises(SystemExit) as cm:
            main(["completion", "--help"])
        self.assertEqual(cm.exception.code, 0)
        self.assertIn("bash", buf.getvalue())


class TestBashLive(unittest.TestCase):
    def setUp(self):
        self.bash = _find_bash()
        if not self.bash:
            self.skipTest("no bash with working stdin on this host")

    def _complete(self, words):
        script = BASH_FILE.read_bytes()
        arr = " ".join('"%s"' % w for w in words)
        n = len(words) - 1
        cmd = ('eval "$(cat)"\n'
               "COMP_WORDS=(%s)\n"
               "COMP_CWORD=%d\n"
               "_ft_complete\n"
               'printf "%%s\\n" "${COMPREPLY[@]}"' % (arr, n)).encode("ascii")
        p = subprocess.run([self.bash, "-c", cmd], input=script,
                           capture_output=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return set(x for x in p.stdout.decode("utf-8", "replace").splitlines()
                   if x)

    def test_syntax_check(self):
        p = subprocess.run([self.bash, "-c", "bash -n"],
                           input=BASH_FILE.read_bytes(),
                           capture_output=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_subcommand_prefix(self):
        self.assertEqual(self._complete(["ft", "ru"]), {"run"})
        self.assertEqual(self._complete(["ft", "ren"]), {"rename"})

    def test_first_position_lists_subcommands(self):
        got = self._complete(["ft", ""])
        self.assertIn("changelog", got)
        self.assertIn("completion", got)
        self.assertIn("--version", got)

    def test_flags_after_subcommand(self):
        got = self._complete(["ft", "run", "-"])
        self.assertIn("--no-cache", got)
        got = self._complete(["ft", "watch", "-"])
        self.assertIn("--interval", got)

    def test_non_option_position_falls_back_to_files(self):
        # -o default: empty COMPREPLY hands over to filename completion.
        self.assertEqual(self._complete(["ft", "run", ""]), set())

    def test_pkg_nested_verbs_and_flags(self):
        self.assertEqual(self._complete(["ft", "pkg", ""]),
                         {"init", "publish", "install", "list"})
        got = self._complete(["ft", "pkg", "init", "-"])
        self.assertIn("--name", got)
        self.assertIn("--entry", got)


class TestPowerShellLive(unittest.TestCase):
    def setUp(self):
        self.ps, self.major = _find_powershell()
        if not self.ps:
            self.skipTest("no PowerShell on this host")

    def _parse_ok(self, script_bytes):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "ft.ps1"
            path.write_bytes(script_bytes)
            cmd = ("$t=$null;$e=$null;"
                   "[void][System.Management.Automation.Language.Parser]::"
                   "ParseFile('%s',[ref]$t,[ref]$e);"
                   "if ($e.Count -gt 0) { $e | ForEach-Object "
                   "{ $_.Message }; exit 1 }"
                   % path.as_posix())
            p = subprocess.run([self.ps, "-NoProfile", "-Command", cmd],
                               capture_output=True, timeout=60)
            return p.returncode, p.stdout + p.stderr

    def test_syntax_parse(self):
        rc, out = self._parse_ok(PS_FILE.read_bytes())
        self.assertEqual(rc, 0, out.decode("utf-8", "replace"))

    def _tab(self, input_text, timeout=60):
        """Run TabExpansion2; returns set of ListItemText (needs a dummy ft
        executable on PATH so command resolution succeeds)."""
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "ft.cmd").write_text("@echo off\r\n", encoding="ascii")
            cmd = ("$env:PATH = '%s;' + $env:PATH\n"
                   "Invoke-Expression ([Console]::In.ReadToEnd())\n"
                   "try {\n"
                   "  $r = TabExpansion2 -inputScript '%s' -cursorColumn %d\n"
                   "  ($r.CompletionMatches | ForEach-Object "
                   "{ $_.ListItemText }) -join '|'\n"
                   "} catch { 'ERR:' + $_.Exception.Message }"
                   % (td.replace("\\", "/"), input_text, len(input_text)))
            p = subprocess.run([self.ps, "-NoProfile", "-Command", cmd],
                               input=PS_FILE.read_bytes(),
                               capture_output=True, timeout=timeout)
            out = p.stdout.decode("utf-8", "replace").strip()
            self.assertNotIn("ERR:", out, out)
            return set(x for x in out.split("|") if x)

    def test_subcommand_completion(self):
        got = self._tab("ft ru")
        self.assertIn("run", got)
        got = self._tab("ft ren")
        self.assertIn("rename", got)

    def test_first_position_lists_subcommands(self):
        got = self._tab("ft ")
        self.assertIn("changelog", got)
        self.assertIn("completion", got)

    def test_pkg_nested_verbs(self):
        got = self._tab("ft pkg ")
        self.assertTrue({"init", "publish", "install", "list"} <= got, got)

    @unittest.skipUnless(os.name == "nt" or shutil.which("pwsh"),
                         "flag completion needs PowerShell 7+")
    def test_flags_after_subcommand_pwsh7(self):
        # Windows PowerShell 5.1 does not route -words to native
        # completers; pwsh 7+ does (script header documents this).
        ps, major = _find_powershell()
        if not ps or major < 7:
            self.skipTest("PowerShell 7+ not available")
        self.ps, self.major = ps, major
        got = self._tab("ft run -")
        self.assertIn("--no-cache", got, got)
        got = self._tab("ft -")
        self.assertIn("--version", got, got)


if __name__ == "__main__":
    unittest.main()
