"""VS Code extension built-in LSP client contract tests.

Locks the zero-dependency LSP client wiring (package.json manifest,
extension.js providers, lspc.js protocol layer) and — when node is
available — round-trips the protocol layer against the real
`python -m ft lsp` server via editors/vscode/lsp-tests/loopback.js.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

EXT = ROOT / "editors" / "vscode"
PKG = EXT / "package.json"
EXT_JS = EXT / "extension.js"
LSPC_JS = EXT / "lspc.js"
LOOPBACK = EXT / "lsp-tests" / "loopback.js"


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


class TestVscodeLspManifest(unittest.TestCase):
    def test_files_exist(self):
        for p in (PKG, EXT_JS, LSPC_JS, LOOPBACK):
            self.assertTrue(p.is_file(), f"missing {p}")

    def test_manifest_wires_main_and_activation(self):
        pkg = _load(PKG)
        self.assertEqual(pkg.get("main"), "./extension.js")
        self.assertIn("onLanguage:ft", pkg.get("activationEvents", []))
        # languages + grammar contributions unchanged
        langs = pkg["contributes"]["languages"]
        self.assertEqual(langs[0]["id"], "ft")
        self.assertEqual(pkg["contributes"]["grammars"][0]["scopeName"], "source.ft")

    def test_manifest_declares_server_settings(self):
        props = _load(PKG)["contributes"]["configuration"]["properties"]
        self.assertIn("ft.serverCommand", props)
        self.assertIn("ft.pythonPath", props)
        self.assertEqual(props["ft.pythonPath"]["default"], "python")
        self.assertIsInstance(props["ft.serverCommand"]["default"], list)

    def test_extension_registers_all_providers(self):
        src = EXT_JS.read_text(encoding="utf-8")
        for reg in (
            "registerCompletionItemProvider",
            "registerHoverProvider",
            "registerDefinitionProvider",
            "registerReferenceProvider",
            "registerRenameProvider",
            "registerSignatureHelpProvider",
            "registerDocumentSymbolProvider",
            "registerCodeActionsProvider",
            "registerDocumentFormattingEditProvider",
            "registerWorkspaceSymbolProvider",
        ):
            self.assertIn(reg, src, f"extension.js missing {reg}")
        # document sync + diagnostics collection
        for token in (
            "textDocument/didOpen",
            "textDocument/didChange",
            "textDocument/didClose",
            "textDocument/didSave",
            "publishDiagnostics",
            "createDiagnosticCollection",
        ):
            self.assertIn(token, src, f"extension.js missing {token}")
        # protocol layer is used, not reinvented
        self.assertIn("require('./lspc')", src)
        self.assertIn("resolveServerCommand", src)

    def test_lspc_layer_has_no_vscode_import(self):
        src = LSPC_JS.read_text(encoding="utf-8")
        self.assertNotIn("require('vscode')", src)
        self.assertNotIn('require("vscode")', src)
        for sym in ("encodeMessage", "FrameParser", "RpcConnection", "resolveServerCommand"):
            self.assertIn(sym, src)
        self.assertIn("module.exports", src)

    def test_js_syntax_check(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        for f in (EXT_JS, LSPC_JS, LOOPBACK):
            r = subprocess.run(
                [node, "--check", str(f)],
                capture_output=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            self.assertEqual(r.returncode, 0, f"{f.name}: {r.stderr}")


class TestVscodeLspLoopback(unittest.TestCase):
    """Drive the real `ft lsp` server through lspc.js (no VS Code API)."""

    def test_loopback_against_real_server(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        env = dict(os.environ)
        env["FT_LSP_PYTHON"] = sys.executable
        env["FT_REPO_ROOT"] = str(ROOT)
        r = subprocess.run(
            [node, str(LOOPBACK)],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        self.assertEqual(
            r.returncode,
            0,
            f"loopback failed\nstdout:\n{r.stdout}\nstderr:\n{r.stderr}",
        )
        self.assertIn("PASS", r.stdout)
        # every named assertion reported
        for name in (
            "framing round-trip",
            "resolveServerCommand",
            "initialize capabilities",
            "E004/E005 diagnostics",
            "completion",
            "definition",
            "hover",
            "formatting",
            "documentSymbol",
            "shutdown",
        ):
            self.assertIn(name, r.stdout, f"missing assertion: {name}")


if __name__ == "__main__":
    unittest.main()
