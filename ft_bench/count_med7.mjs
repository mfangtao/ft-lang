import { createRequire } from "module";
import { readFileSync, writeFileSync, existsSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";
const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode } = require("gpt-tokenizer");
const raw = JSON.parse(readFileSync(join(__dirname, "med7_payload.json"), "utf8"));
const REPAIR = 1.25;
const fpPath = existsSync(join(__dirname, "med7_results_firstpass.json"))
  ? join(__dirname, "med7_results_firstpass.json")
  : join(__dirname, "med7_results.json");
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
  tot[r.lang].o200k += r.o200k; tot[r.lang].chars += r.chars; tot[r.lang].lines += r.lines;
  tot[r.lang].total_cost += r.total_cost; tot[r.lang].n += 1;
}
writeFileSync(join(__dirname, "med7_tokens.json"), JSON.stringify({ rows, tot }, null, 2));
console.log(JSON.stringify({ rows, tot }, null, 2));
