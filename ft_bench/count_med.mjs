import { createRequire } from "module";
import { readFileSync, writeFileSync, existsSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";
const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode } = require("gpt-tokenizer");
const raw = JSON.parse(readFileSync(join(__dirname, "med_payload.json"), "utf8"));

const REPAIR = 1.25;
const fpPath = existsSync(join(__dirname, "med_results_firstpass.json"))
  ? join(__dirname, "med_results_firstpass.json")
  : join(__dirname, "med_results.json");
const results = JSON.parse(readFileSync(fpPath, "utf8"));
const okMap = {};
for (const r of results.rows) okMap[r.id + "/" + r.lang] = r.ok;

const rows = raw.map((r) => {
  const ok = okMap[r.id + "/" + r.lang] !== false;
  const o200k = encode(r.text).length;
  const total_cost = ok ? o200k : Math.round(o200k * REPAIR);
  return { id: r.id, lang: r.lang, chars: r.text.length, lines: r.text.split("\n").length, ok, o200k, total_cost };
});
const tot = {};
for (const r of rows) {
  tot[r.lang] = tot[r.lang] || { o200k: 0, chars: 0, lines: 0, total_cost: 0, n: 0 };
  tot[r.lang].o200k += r.o200k;
  tot[r.lang].chars += r.chars;
  tot[r.lang].lines += r.lines;
  tot[r.lang].total_cost += r.total_cost;
  tot[r.lang].n += 1;
}
console.log("MED TOKEN TOTALS  (total_cost = first-pass tok; x1.25 repair if first pass failed)");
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
  const lc = (x) => (x ? x.lines : 0);
  console.log(
    `${id.padEnd(12)} ft=${cell(d.ft)} py=${cell(d.python)}   cost=${d.ft.total_cost}/${d.python.total_cost}  lines=${lc(d.ft)}/${lc(d.python)}`
  );
}
writeFileSync(join(__dirname, "med_tokens.json"), JSON.stringify({ repair_factor: REPAIR, tot, rows }, null, 2));
