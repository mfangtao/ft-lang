'use strict';
// FT Language extension for VS Code — syntax highlighting (TextMate grammar)
// plus a built-in, zero-dependency LSP client that starts `ft lsp` over
// stdio: diagnostics, completion, hover, go-to-definition, references,
// rename, signature help, outline, lint quick-fixes, formatting and
// workspace symbol search work out of the box.
//
// Protocol layer lives in ./lspc.js (no `vscode` import) so node can
// round-trip it against the real server without the VS Code API.

const vscode = require('vscode');
const { spawn } = require('child_process');
const fs = require('fs');
const { RpcConnection, resolveServerCommand } = require('./lspc');

const CHANGE_DEBOUNCE_MS = 200;
const READY_TIMEOUT_MS = 15000;

let conn = null;
let proc = null;
let output = null;
let diags = null;
let changeTimers = new Map();

// start gate: requests/notifications wait until initialize completes
let readyState = 'starting'; // starting | ready | failed
let readyWaiters = [];
let notifQueue = [];
let readyTimer = null;

function log(msg) {
  if (output) output.appendLine(msg);
}

function markReady() {
  readyState = 'ready';
  if (readyTimer) {
    clearTimeout(readyTimer);
    readyTimer = null;
  }
  const q = notifQueue;
  notifQueue = [];
  for (const [m, p] of q) {
    if (conn && !conn.closed) conn.notify(m, p);
  }
  flushWaiters();
}

function markFailed(msg) {
  if (readyState === 'failed') return;
  readyState = 'failed';
  if (readyTimer) {
    clearTimeout(readyTimer);
    readyTimer = null;
  }
  notifQueue = [];
  if (msg) log(msg);
  flushWaiters();
}

function flushWaiters() {
  const ws = readyWaiters;
  readyWaiters = [];
  for (const w of ws) w();
}

function send(method, params) {
  if (readyState === 'failed' || (conn && conn.closed)) {
    return Promise.resolve(null);
  }
  if (readyState === 'ready') {
    return conn.sendRequest(method, params).catch(() => null);
  }
  return new Promise((resolve) => {
    readyWaiters.push(() => {
      if (readyState === 'ready' && conn && !conn.closed) {
        conn.sendRequest(method, params).then(resolve, () => resolve(null));
      } else {
        resolve(null);
      }
    });
  });
}

function notify(method, params) {
  if (readyState === 'ready' && conn && !conn.closed) {
    conn.notify(method, params);
  } else if (readyState === 'starting') {
    notifQueue.push([method, params]);
  }
}

// ---- conversions (LSP wire shapes → VS Code API objects) -----------------

function toRange(r) {
  if (!r) return undefined;
  return new vscode.Range(r.start.line, r.start.character, r.end.line, r.end.character);
}

function toLocation(l) {
  if (!l || !l.uri) return null;
  return new vscode.Location(vscode.Uri.parse(l.uri), toRange(l.range));
}

function toLocations(result) {
  if (!result) return null;
  return Array.isArray(result) ? result.map(toLocation).filter(Boolean) : [toLocation(result)];
}

function toMarkdown(s) {
  if (s === null || s === undefined) return new vscode.MarkdownString('');
  if (typeof s === 'string') return new vscode.MarkdownString(s);
  if (Array.isArray(s)) return s.map(toMarkdown);
  return new vscode.MarkdownString(String(s.value || ''));
}

function toTextEdit(te) {
  return { range: toRange(te.range), newText: te.newText };
}

function toWorkspaceEdit(we) {
  const out = new vscode.WorkspaceEdit();
  const changes = (we && we.changes) || {};
  for (const uri of Object.keys(changes)) {
    out.set(vscode.Uri.parse(uri), (changes[uri] || []).map(toTextEdit));
  }
  return out;
}

function toDiagnostic(d) {
  const diag = new vscode.Diagnostic(toRange(d.range), d.message || '', d.severity || 1);
  if (d.code !== undefined && d.code !== null) diag.code = String(d.code);
  if (d.source) diag.source = d.source;
  return diag;
}

function toDocumentSymbol(s) {
  const sym = new vscode.DocumentSymbol(
    s.name || '',
    s.detail || '',
    s.kind || 0,
    toRange(s.range),
    toRange(s.selectionRange || s.range),
  );
  if (Array.isArray(s.children)) sym.children = s.children.map(toDocumentSymbol);
  return sym;
}

function toCodeAction(a) {
  if (!a || !a.edit) return null; // plain Command not produced by ft lsp
  const ca = new vscode.CodeAction(a.title || 'Fix', a.kind);
  ca.edit = toWorkspaceEdit(a.edit);
  if (a.isPreferred) ca.isPreferred = true;
  return ca;
}

// ---- server lifecycle ----------------------------------------------------

function startServer() {
  const cfg = vscode.workspace.getConfiguration('ft');
  const roots = (vscode.workspace.workspaceFolders || []).map((f) => f.uri.fsPath);
  const spec = resolveServerCommand(
    { serverCommand: cfg.get('serverCommand'), pythonPath: cfg.get('pythonPath') },
    roots,
    (p) => fs.existsSync(p),
  );
  readyTimer = setTimeout(() => {
    markFailed('ft lsp initialize timed out');
  }, READY_TIMEOUT_MS);
  spawnServer(spec, true);
}

function spawnServer(spec, allowFallback) {
  const child = spawn(spec.cmd, spec.args, {
    cwd: spec.cwd,
    windowsHide: true,
    stdio: ['pipe', 'pipe', 'pipe'],
  });
  proc = child;
  child.stderr.on('data', (b) => log(String(b)));
  child.on('error', (err) => {
    if (allowFallback && spec.fallback && (err.code === 'ENOENT' || err.code === 'EACCES')) {
      log(`${spec.cmd} not runnable (${err.code}); falling back to ${spec.fallback.cmd}`);
      spawnServer(spec.fallback, false);
    } else {
      markFailed(`ft lsp failed to start: ${err.message}`);
      vscode.window.showErrorMessage(
        `FT language server failed to start: ${err.message}. ` +
        'Set ft.serverCommand in settings (see ft_docs/LSP.md).',
      );
    }
  });
  child.on('spawn', () => {
    if (proc !== child) return; // superseded by fallback
    attachConnection(child);
  });
}

function attachConnection(child) {
  conn = new RpcConnection(child);
  conn.onError((e) => log(`lsp error: ${e.message || e}`));
  conn.onNotification('textDocument/publishDiagnostics', (params) => {
    if (!params || !params.uri) return;
    diags.set(vscode.Uri.parse(params.uri), (params.diagnostics || []).map(toDiagnostic));
  });
  initializeServer();
}

async function initializeServer() {
  const folders = (vscode.workspace.workspaceFolders || []).map((f) => ({
    uri: f.uri.toString(),
    name: f.name,
  }));
  try {
    const res = await conn.sendRequest('initialize', {
      processId: process.pid,
      clientInfo: { name: 'ft-lang vscode', version: '0.1.0' },
      rootUri: folders.length ? folders[0].uri : null,
      rootPath: folders.length ? vscode.Uri.parse(folders[0].uri).fsPath : null,
      workspaceFolders: folders.length ? folders : null,
      capabilities: {
        textDocument: {
          publishDiagnostics: {},
          synchronization: { didSave: true },
        },
        workspace: { workspaceFolders: true },
      },
    });
    const info = (res && res.serverInfo) || {};
    log(`ft lsp initialized (${info.name || 'ft-lsp'} ${info.version || ''})`);
    conn.notify('initialized', {});
    markReady();
  } catch (e) {
    markFailed(`ft lsp initialize failed: ${e.message || e}`);
  }
}

// ---- document sync -------------------------------------------------------

function openDoc(doc) {
  notify('textDocument/didOpen', {
    textDocument: {
      uri: doc.uri.toString(),
      languageId: doc.languageId,
      version: doc.version,
      text: doc.getText(),
    },
  });
}

function changeDoc(doc) {
  const key = doc.uri.toString();
  const prev = changeTimers.get(key);
  if (prev) clearTimeout(prev);
  changeTimers.set(
    key,
    setTimeout(() => {
      changeTimers.delete(key);
      notify('textDocument/didChange', {
        textDocument: { uri: key, version: doc.version },
        contentChanges: [{ text: doc.getText() }],
      });
    }, CHANGE_DEBOUNCE_MS),
  );
}

function closeDoc(doc) {
  const key = doc.uri.toString();
  const prev = changeTimers.get(key);
  if (prev) {
    clearTimeout(prev);
    changeTimers.delete(key);
  }
  notify('textDocument/didClose', { textDocument: { uri: key } });
  if (diags) diags.delete(vscode.Uri.parse(key));
}

function isFt(doc) {
  return doc.languageId === 'ft' || doc.fileName.endsWith('.ft');
}

// ---- providers -----------------------------------------------------------

function registerProviders(context) {
  const sel = [{ language: 'ft' }];
  const posParams = (doc, pos) => ({
    textDocument: { uri: doc.uri.toString() },
    position: { line: pos.line, character: pos.character },
  });

  context.subscriptions.push(
    vscode.languages.registerCompletionItemProvider(sel, {
      provideCompletionItems(doc, pos) {
        return send('textDocument/completion', posParams(doc, pos)).then(
          (res) => (res && res.items) || [],
        );
      },
    }, '(', ','),

    vscode.languages.registerHoverProvider(sel, {
      provideHover(doc, pos) {
        return send('textDocument/hover', posParams(doc, pos)).then((h) => {
          if (!h || h.contents === undefined || h.contents === null) return null;
          const md = toMarkdown(h.contents);
          const contents = Array.isArray(md) ? md : [md];
          return new vscode.Hover(contents, h.range ? toRange(h.range) : undefined);
        });
      },
    }),

    vscode.languages.registerDefinitionProvider(sel, {
      provideDefinition(doc, pos) {
        return send('textDocument/definition', posParams(doc, pos)).then(toLocations);
      },
    }),

    vscode.languages.registerReferenceProvider(sel, {
      provideReferences(doc, pos, ctx) {
        return send('textDocument/references', {
          textDocument: { uri: doc.uri.toString() },
          position: { line: pos.line, character: pos.character },
          context: { includeDeclaration: ctx && ctx.includeDeclaration !== false },
        }).then(toLocations);
      },
    }),

    vscode.languages.registerRenameProvider(sel, {
      provideRenameEdits(doc, pos, newName) {
        return send('textDocument/rename', {
          textDocument: { uri: doc.uri.toString() },
          position: { line: pos.line, character: pos.character },
          newName: newName,
        }).then((we) => (we ? toWorkspaceEdit(we) : null));
      },
      prepareRename(doc, pos) {
        return send('textDocument/prepareRename', posParams(doc, pos)).then((r) => {
          if (!r || !r.range) return null;
          return { range: toRange(r.range), placeholder: r.placeholder || '' };
        });
      },
    }),

    vscode.languages.registerSignatureHelpProvider(sel, {
      provideSignatureHelp(doc, pos) {
        return send('textDocument/signatureHelp', posParams(doc, pos));
      },
    }, '(', ','),

    vscode.languages.registerDocumentSymbolProvider(sel, {
      provideDocumentSymbols(doc) {
        return send('textDocument/documentSymbol', {
          textDocument: { uri: doc.uri.toString() },
        }).then((res) => (res || []).map(toDocumentSymbol));
      },
    }),

    vscode.languages.registerCodeActionsProvider(sel, {
      provideCodeActions(doc, range, ctx) {
        return send('textDocument/codeAction', {
          textDocument: { uri: doc.uri.toString() },
          range: {
            start: { line: range.start.line, character: range.start.character },
            end: { line: range.end.line, character: range.end.character },
          },
          context: { diagnostics: (ctx && ctx.diagnostics) || [], only: ctx && ctx.only },
        }).then((res) => (res || []).map(toCodeAction).filter(Boolean));
      },
    }, {
      providedCodeActionKinds: [
        vscode.CodeActionKind.QuickFix,
        vscode.CodeActionKind.SourceFixAll,
      ],
    }),

    vscode.languages.registerDocumentFormattingEditProvider(sel, {
      provideDocumentFormattingEdits(doc) {
        return send('textDocument/formatting', {
          textDocument: { uri: doc.uri.toString() },
          options: { tabSize: 2, insertSpaces: true },
        }).then((res) => (res || []).map(toTextEdit));
      },
    }),

    vscode.languages.registerWorkspaceSymbolProvider({
      provideWorkspaceSymbols(query) {
        return send('workspace/symbol', { query: query }).then((res) =>
          (res || [])
            .map((s) => ({
              name: s.name,
              kind: s.kind,
              containerName: s.containerName,
              location: toLocation(s.location),
            }))
            .filter((s) => s.location),
        );
      },
    }),
  );
}

// ---- activate / deactivate -----------------------------------------------

function activate(context) {
  output = vscode.window.createOutputChannel('FT');
  diags = vscode.languages.createDiagnosticCollection('ft');

  startServer();

  context.subscriptions.push(
    output,
    diags,
    vscode.workspace.onDidOpenTextDocument((doc) => {
      if (isFt(doc)) openDoc(doc);
    }),
    vscode.workspace.onDidChangeTextDocument((ev) => {
      if (isFt(ev.document)) changeDoc(ev.document);
    }),
    vscode.workspace.onDidCloseTextDocument((doc) => {
      if (isFt(doc)) closeDoc(doc);
    }),
    vscode.workspace.onDidSaveTextDocument((doc) => {
      if (isFt(doc)) {
        notify('textDocument/didSave', { textDocument: { uri: doc.uri.toString() } });
      }
    }),
  );

  registerProviders(context);

  for (const doc of vscode.workspace.textDocuments) {
    if (isFt(doc)) openDoc(doc);
  }
}

async function deactivate() {
  for (const t of changeTimers.values()) clearTimeout(t);
  changeTimers.clear();
  if (conn && !conn.closed && readyState === 'ready') {
    try {
      await Promise.race([
        conn.sendRequest('shutdown', null),
        new Promise((r) => setTimeout(r, 1000)),
      ]);
      conn.notify('exit', null);
    } catch (e) { /* server already gone */ }
  }
  if (proc) {
    const child = proc;
    const timer = setTimeout(() => {
      try {
        if (child.exitCode === null) child.kill();
      } catch (e) { /* already dead */ }
    }, 500);
    if (timer.unref) timer.unref();
  }
  if (conn) conn.dispose();
}

module.exports = { activate, deactivate };
