'use strict';
// FT LSP client protocol layer — zero dependencies, no `vscode` import.
// Framing + JSON-RPC connection + server-command resolution, so node can
// unit-test the wire protocol against the real `python -m ft lsp` server
// without loading the VS Code API (see lsp-tests/loopback.js).

const fs = require('fs');
const path = require('path');

// ---- LSP framing (Content-Length over UTF-8 bytes) ------------------------

function encodeMessage(msg) {
  const json = Buffer.from(JSON.stringify(msg), 'utf8');
  const header = Buffer.from('Content-Length: ' + json.length + '\r\n\r\n', 'ascii');
  return Buffer.concat([header, json]);
}

class FrameParser {
  constructor() {
    this.buf = Buffer.alloc(0);
    this.need = -1; // -1 = reading headers
  }

  // Returns an array of parsed JSON messages from the accumulated stream.
  push(chunk) {
    this.buf = Buffer.concat([this.buf, chunk]);
    const out = [];
    for (;;) {
      if (this.need < 0) {
        const idx = this.buf.indexOf('\r\n\r\n');
        if (idx < 0) break;
        const headers = this.buf.slice(0, idx).toString('ascii');
        this.buf = this.buf.slice(idx + 4);
        const m = /content-length:\s*(\d+)/i.exec(headers);
        if (!m) continue; // ignore malformed header block
        this.need = parseInt(m[1], 10);
      }
      if (this.buf.length < this.need) break;
      const body = this.buf.slice(0, this.need);
      this.buf = this.buf.slice(this.need);
      this.need = -1;
      out.push(JSON.parse(body.toString('utf8')));
    }
    return out;
  }
}

// ---- JSON-RPC connection over a child process -----------------------------

class RpcConnection {
  constructor(proc) {
    this.proc = proc;
    this.parser = new FrameParser();
    this.nextId = 1;
    this.pending = new Map();
    this.closed = false;
    this.handlers = new Map(); // method -> fn(params)

    proc.stdout.on('data', (chunk) => {
      let msgs;
      try {
        msgs = this.parser.push(chunk);
      } catch (e) {
        this.emitError(e);
        return;
      }
      for (const m of msgs) this._dispatch(m);
    });
    proc.on('error', (e) => this.emitError(e));
    proc.on('exit', (code, signal) => {
      this.closed = true;
      for (const [, p] of this.pending) {
        p.reject(new Error('ft lsp exited before replying (code ' + code + ')'));
      }
      this.pending.clear();
      this.exitCode = code;
      this.exitSignal = signal;
    });
  }

  emitError(e) {
    if (this._onError) this._onError(e);
  }

  onError(fn) {
    this._onError = fn;
  }

  onNotification(method, fn) {
    this.handlers.set(method, fn);
  }

  _dispatch(msg) {
    if (msg.id !== undefined && (msg.result !== undefined || msg.error !== undefined)) {
      const p = this.pending.get(msg.id);
      if (!p) return;
      this.pending.delete(msg.id);
      if (msg.error) {
        const err = new Error(msg.error.message || 'LSP error');
        err.code = msg.error.code;
        err.data = msg.error.data;
        p.reject(err);
      } else {
        p.resolve(msg.result);
      }
      return;
    }
    if (msg.method && msg.id !== undefined) {
      // server→client request (our server does not send any; answer null)
      this._write({ jsonrpc: '2.0', id: msg.id, result: null });
      return;
    }
    if (msg.method) {
      const fn = this.handlers.get(msg.method);
      if (fn) {
        try {
          fn(msg.params);
        } catch (e) {
          this.emitError(e);
        }
      }
    }
  }

  _write(payload) {
    if (this.closed || !this.proc.stdin.writable) return false;
    try {
      this.proc.stdin.write(encodeMessage(payload));
      return true;
    } catch (e) {
      this.emitError(e);
      return false;
    }
  }

  sendRequest(method, params) {
    if (this.closed) {
      return Promise.reject(new Error('ft lsp connection closed'));
    }
    const id = this.nextId++;
    const payload = { jsonrpc: '2.0', id: id, method: method };
    if (params !== undefined) payload.params = params;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve: resolve, reject: reject });
      if (!this._write(payload)) {
        this.pending.delete(id);
        reject(new Error('ft lsp stdin write failed'));
      }
    });
  }

  notify(method, params) {
    const payload = { jsonrpc: '2.0', method: method };
    if (params !== undefined) payload.params = params;
    this._write(payload);
  }

  dispose() {
    this.closed = true;
    for (const [, p] of this.pending) p.reject(new Error('connection disposed'));
    this.pending.clear();
    try {
      this.proc.stdin.end();
    } catch (e) { /* already closed */ }
  }
}

// ---- server command resolution (pure; testable without vscode) -----------

// config: { serverCommand?: string[], pythonPath?: string }
// roots: workspace root paths (string[])
// exists: fn(path) -> bool (injectable for tests)
// Returns { cmd, args, cwd, fallback? } where fallback is an alternate
// { cmd, args, cwd } tried once if spawn fails with ENOENT.
function resolveServerCommand(config, roots, exists) {
  const custom = config && config.serverCommand;
  if (Array.isArray(custom) && custom.length > 0) {
    return { cmd: custom[0], args: custom.slice(1), cwd: undefined, fallback: null };
  }
  const python = (config && config.pythonPath) || 'python';
  const list = Array.isArray(roots) ? roots : [];
  for (const root of list) {
    if (exists(path.join(root, 'ft', '__init__.py'))) {
      // repo checkout: run the in-tree package regardless of PATH installs
      return { cmd: python, args: ['-m', 'ft', 'lsp', '--stdio'], cwd: root, fallback: null };
    }
  }
  // installed `ft` (scoop/brew/zipapp shim) on PATH; if missing, retry with
  // `python -m ft` so an activated environment still works.
  return {
    cmd: 'ft',
    args: ['lsp', '--stdio'],
    cwd: undefined,
    fallback: { cmd: python, args: ['-m', 'ft', 'lsp', '--stdio'], cwd: undefined },
  };
}

module.exports = {
  encodeMessage,
  FrameParser,
  RpcConnection,
  resolveServerCommand,
};
