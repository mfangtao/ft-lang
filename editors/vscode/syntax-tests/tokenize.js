// Headless TextMate tokenization for the FT grammar (test_syntax_hl.py).
// Usage: node tokenize.js <sample.ft>
// Prints JSON: [{ line, tokens: [{ start, end, scopes }] }, ...]
"use strict";
const fs = require("fs");
const path = require("path");
const vsctm = require("vscode-textmate");
const oniguruma = require("vscode-oniguruma");

async function main() {
  const samplePath = process.argv[2];
  if (!samplePath) {
    process.stderr.write("usage: node tokenize.js <file>\n");
    process.exit(2);
  }
  const grammarPath = path.join(__dirname, "..", "syntaxes", "ft.tmLanguage.json");
  const wasmPath = path.join(
    __dirname, "node_modules", "vscode-oniguruma", "release", "onig.wasm"
  );
  const wasmBin = fs.readFileSync(wasmPath).buffer;
  await oniguruma.loadWASM(wasmBin);
  const registry = new vsctm.Registry({
    onigLib: Promise.resolve({
      createOnigScanner(patterns) { return new oniguruma.OnigScanner(patterns); },
      createOnigString(s) { return new oniguruma.OnigString(s); },
    }),
    loadGrammar: async (scopeName) => {
      if (scopeName === "source.ft") {
        return vsctm.parseRawGrammar(
          fs.readFileSync(grammarPath).toString("utf8"),
          grammarPath
        );
      }
      return null;
    },
  });
  const grammar = await registry.loadGrammar("source.ft");
  if (!grammar) {
    process.stderr.write("failed to load grammar source.ft\n");
    process.exit(1);
  }
  const lines = fs.readFileSync(samplePath, "utf8").split(/\r?\n/);
  let ruleStack = vsctm.INITIAL;
  const out = [];
  for (const line of lines) {
    const r = grammar.tokenizeLine(line, ruleStack);
    out.push({
      line,
      tokens: r.tokens.map((t) => ({
        start: t.startIndex,
        end: t.endIndex,
        scopes: t.scopes,
      })),
    });
    ruleStack = r.ruleStack;
  }
  process.stdout.write(JSON.stringify(out));
}

main().catch((e) => {
  process.stderr.write(String(e && e.stack ? e.stack : e) + "\n");
  process.exit(1);
});
