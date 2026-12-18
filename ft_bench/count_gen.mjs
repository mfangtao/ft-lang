import { createRequire } from "module";
import { readFileSync, writeFileSync, existsSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";
const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode } = require("gpt-tokenizer");
const raw = JSON.parse(readFileSync(join(__dirname, "gen_payload.json"), "utf8"));

// Repair-cost model: a first-pass failure is charged +25% tokens as one fix retry.
const REPAIR = 1.25;
// Prefer the first-pass snapshot; fall back to latest results.
const fpPath = existsSync(join(__dirname, "gen_results_firstpass.json"))
  ? join(__dirname, "gen_results_firstpass.json")
  : join(__dirname, "gen_results.json");
const results = JSON.parse(readFileSync(fpPath, "utf8"));
const okMap = {};
for (const r of results.rows) okMap[r.id + "/" + r.lang] = r.ok;

const rows = raw.map((r) => {
  const ok = okMap[r.id + "/" + r.lang] !== false;
  const o200k = encode(r.text).length;
  const total_cost = ok ? o200k : Math.round(o200k * REPAIR);
  return { id: r.id, lang: r.lang, chars: r.text.length, ok, o200k, total_cost };
});
const tot = {};
for (const r of rows) {
  tot[r.lang] = tot[r.lang] || { o200k: 0, chars: 0, total_cost: 0, n: 0 };
  tot[r.lang].o200k += r.o200k;
  tot[r.lang].chars += r.chars;
  tot[r.lang].total_cost += r.total_cost;
  tot[r.lang].n += 1;
}
console.log("GEN TOKEN TOTALS  (total_cost = first-pass tok; x1.25 repair if first pass failed)");
for (const [lang, t] of Object.entries(tot).sort((a, b) => a[1].total_cost - b[1].total_cost)) {
  console.log(`${lang.padEnd(12)} ${String(t.o200k).padStart(4)} tok  ${String(t.total_cost).padStart(4)} cost  ${String(t.chars).padStart(5)} chars  n=${t.n}`);
}
console.log("\nPER TASK  (* = first-pass fail, figures = tokens)");
const by = {};
for (const r of rows) {
  by[r.id] = by[r.id] || {};
  by[r.id][r.lang] = r;
}
for (const [id, d] of Object.entries(by)) {
  const cell = (x) => (x ? x.o200k + (x.ok ? "" : "*") : "-");
  console.log(`${id.padEnd(12)} ft=${cell(d.ft)} py=${cell(d.python)} js=${cell(d.javascript)}   cost=${d.ft.total_cost}/${d.python.total_cost}/${d.javascript.total_cost}`);
}
writeFileSync(join(__dirname, "gen_tokens.json"), JSON.stringify({ repair_factor: REPAIR, tot, rows }, null, 2));
