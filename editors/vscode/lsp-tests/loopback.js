'use strict';
// Loopback test for the FT VS Code LSP client protocol layer (lspc.js).
// Runs WITHOUT the VS Code API: unit-tests framing + command resolution,
// then drives a real `python -m ft lsp --stdio` server over stdio.
//
// Invoked by ft_tests/test_vscode_lsp_client.py:
//   FT_LSP_PYTHON=<interpreter> FT_REPO_ROOT=<repo> node loopback.js
// Exits 0 on success; prints `ok <name>` per assertion, `FAIL ...` on error.

const assert = require('assert');
const { spawn } = require('child_process');
const path = require('path');
const {
  encodeMessage,
  FrameParser,
  RpcConnection,
  resolveServerCommand,
} = require('../lspc');

let passed = 0;
function ok(name) {
  passed += 1;
  console.log('ok ' + name);
}

async function main() {
  // ---- 1. framing round-trip (incl. multi-byte UTF-8 byte length) --------
  {
    const msg = { jsonrpc: '2.0', id: 1, method: 'x', params: { s: '中文απ' } };
    const buf = encodeMessage(msg);
    const header = buf.slice(0, buf.indexOf('\r\n\r\n')).toString('ascii');
    const declared = parseInt(/Content-Length: (\d+)/.exec(header)[1], 10);
    const jsonBytes = Buffer.byteLength(JSON.stringify(msg), 'utf8');
    assert.strictEqual(declared, jsonBytes, 'Content-Length must be byte length');
    const parser = new FrameParser();
    // feed in tiny chunks to exercise partial-header/partial-body paths
    const out = [];
    for (let i = 0; i < buf.length; i += 7) {
      out.push(...parser.push(buf.slice(i, i + 7)));
    }
    assert.strictEqual(out.length, 1);
    assert.deepStrictEqual(out[0], msg);
    // two messages back-to-back in one chunk
    const both = Buffer.concat([buf, encodeMessage({ id: 2, result: null })]);
    const p2 = new FrameParser();
    assert.strictEqual(p2.push(both).length, 2);
    ok('framing round-trip + partial chunks + byte-length header');
  }

  // ---- 2. resolveServerCommand ------------------------------------------
  {
    const no = () => false;
    const custom = resolveServerCommand(
      { serverCommand: ['py', '-m', 'ft', 'lsp'], pythonPath: 'python' },
      ['/anywhere'],
      no,
    );
    assert.strictEqual(custom.cmd, 'py');
    assert.deepStrictEqual(custom.args, ['-m', 'ft', 'lsp']);
    assert.strictEqual(custom.fallback, null);

    const repo = resolveServerCommand(
      { pythonPath: 'python3' },
      ['/ws'],
      (p) => p === path.join('/ws', 'ft', '__init__.py'),
    );
    assert.strictEqual(repo.cmd, 'python3');
    assert.deepStrictEqual(repo.args, ['-m', 'ft', 'lsp', '--stdio']);
    assert.strictEqual(repo.cwd, '/ws');

    const installed = resolveServerCommand({ pythonPath: 'python' }, ['/ws'], no);
    assert.strictEqual(installed.cmd, 'ft');
    assert.deepStrictEqual(installed.args, ['lsp', '--stdio']);
    assert.strictEqual(installed.fallback.cmd, 'python');
    assert.deepStrictEqual(installed.fallback.args, ['-m', 'ft', 'lsp', '--stdio']);
    ok('resolveServerCommand custom / repo-checkout / PATH+fallback');
  }

  // ---- 3. live server round-trip ----------------------------------------
  const python = process.env.FT_LSP_PYTHON;
  const root = process.env.FT_REPO_ROOT;
  if (!python || !root) {
    throw new Error('FT_LSP_PYTHON and FT_REPO_ROOT are required');
  }
  const child = spawn(python, ['-m', 'ft', 'lsp', '--stdio'], {
    cwd: root,
    windowsHide: true,
    stdio: ['pipe', 'pipe', 'pipe'],
  });
  let stderr = '';
  child.stderr.on('data', (b) => {
    stderr += String(b);
  });
  const conn = new RpcConnection(child);
  conn.onError((e) => {
    stderr += String(e && e.message ? e.message : e);
  });

  try {
    const init = await conn.sendRequest('initialize', {
      processId: process.pid,
      rootUri: null,
      capabilities: {},
    });
    const caps = init.capabilities || {};
    for (const c of [
      'completionProvider',
      'definitionProvider',
      'referencesProvider',
      'renameProvider',
      'hoverProvider',
      'signatureHelpProvider',
      'documentFormattingProvider',
      'documentSymbolProvider',
      'workspaceSymbolProvider',
      'codeActionProvider',
    ]) {
      assert.ok(caps[c], `missing capability ${c}`);
    }
    assert.strictEqual(caps.textDocumentSync, 1, 'full sync');
    ok('initialize capabilities (10 providers + full sync)');
    conn.notify('initialized', {});

    // bad source → publishDiagnostics with a parse error
    const badUri = 'file:///loopback_bad.ft';
    const diagP = new Promise((resolve, reject) => {
      const timer = setTimeout(
        () => reject(new Error(`no publishDiagnostics; stderr=${stderr}`)),
        15000,
      );
      conn.onNotification('textDocument/publishDiagnostics', (p) => {
        if (p.uri === badUri) {
          clearTimeout(timer);
          resolve(p);
        }
      });
    });
    conn.notify('textDocument/didOpen', {
      textDocument: { uri: badUri, languageId: 'ft', version: 1, text: 'F main(){O(}' },
    });
    const diagMsg = await diagP;
    assert.ok(Array.isArray(diagMsg.diagnostics) && diagMsg.diagnostics.length > 0,
      'expected diagnostics for bad source');
    const codes = diagMsg.diagnostics.map((d) => String(d.code || ''));
    assert.ok(
      codes.some((c) => c.startsWith('E004') || c.startsWith('E005')),
      `expected E004/E005, got ${JSON.stringify(codes)}`,
    );
    ok('didOpen bad source → E004/E005 diagnostics');

    // good source → completion contains keywords + builtins
    const goodUri = 'file:///loopback_good.ft';
    conn.notify('textDocument/didOpen', {
      textDocument: {
        uri: goodUri,
        languageId: 'ft',
        version: 1,
        text: 'F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(5))}\n',
      },
    });
    const comp = await conn.sendRequest('textDocument/completion', {
      textDocument: { uri: goodUri },
      // cursor right after `{` (empty prefix → unfiltered list)
      position: { line: 1, character: 8 },
    });
    const labels = (comp.items || []).map((i) => i.label);
    assert.ok(labels.includes('fib'), 'completion should include user fn fib');
    assert.ok(labels.includes('push'), 'completion should include builtin push');
    assert.ok(labels.includes('return'), 'completion should include keyword return');
    ok('completion → user fn + builtin + keyword');

    // definition on fib call site → line 0
    const def = await conn.sendRequest('textDocument/definition', {
      textDocument: { uri: goodUri },
      position: { line: 1, character: 12 },
    });
    assert.ok(def && def.uri === goodUri, 'definition uri');
    assert.strictEqual(def.range.start.line, 0, 'fib defined on line 0');
    ok('definition → fib declaration line 0');

    // hover on builtin O (line 1, char 9 = the `O` token)
    const hover = await conn.sendRequest('textDocument/hover', {
      textDocument: { uri: goodUri },
      position: { line: 1, character: 9 },
    });
    assert.ok(hover && hover.contents && hover.contents.value, 'hover contents');
    assert.strictEqual(hover.contents.kind, 'markdown');
    ok('hover → markdown contents');

    // formatting idempotent-ish: request returns TextEdit[] shape
    const fmt = await conn.sendRequest('textDocument/formatting', {
      textDocument: { uri: goodUri },
      options: { tabSize: 2, insertSpaces: true },
    });
    assert.ok(Array.isArray(fmt), 'formatting returns array');
    ok('formatting → TextEdit[]');

    // documentSymbol outline contains fib
    const syms = await conn.sendRequest('textDocument/documentSymbol', {
      textDocument: { uri: goodUri },
    });
    const names = (syms || []).map((s) => s.name);
    assert.ok(names.includes('fib') && names.includes('main'), `outline ${names}`);
    ok('documentSymbol → fib + main');

    // clean shutdown
    await conn.sendRequest('shutdown', null);
    conn.notify('exit', null);
    const code = await new Promise((resolve) => {
      if (child.exitCode !== null) return resolve(child.exitCode);
      child.on('exit', (c) => resolve(c));
      setTimeout(() => resolve(-1), 5000);
    });
    assert.strictEqual(code, 0, `server exit code ${code}, stderr=${stderr}`);
    ok('shutdown → exit 0');
  } finally {
    try {
      if (child.exitCode === null) child.kill();
    } catch (e) { /* already dead */ }
  }

  console.log(`PASS ${passed} assertions`);
}

main().catch((e) => {
  console.error('FAIL ' + (e && e.stack ? e.stack : e));
  process.exit(1);
});
