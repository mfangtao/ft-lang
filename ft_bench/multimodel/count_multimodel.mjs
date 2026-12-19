import { createRequire } from "module";
import { readFileSync, writeFileSync, existsSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode } = require("gpt-tokenizer");

const REPAIR = 1.25;
const payloadPath = process.argv[2] || join(__dirname, "multimodel_payload.json");
const outPath = process.argv[3] || join(__dirname, "multimodel_tokens.json");
// Optional 4th arg: a vendor's results json (from run_multimodel.py --out).
// Without it, fall back to the kit's own firstpass/final record (gold self-eval).
const argResults = process.argv[4];
const fpPath = argResults
  ? argResults
  : existsSync(join(__dirname, "multimodel_results_firstpass.json"))
    ? join(__dirname, "multimodel_results_firstpass.json")
    : join(__dirname, "multimodel_results.json");

const raw = JSON.parse(readFileSync(payloadPath, "utf8"));
const results = JSON.parse(readFileSync(fpPath, "utf8"));
const okMap = {};
for (const r of results.rows) okMap[r.id] = r.ok;

const rows = raw.map((r) => {
  const ok = okMap[r.id] !== false;
  const o200k = encode(r.text).length;
  const total_cost = ok ? o200k : Math.round(o200k * REPAIR);
  return {
    id: r.id,
    lang: r.lang || "ft",
    chars: r.text.length,
    lines: r.text.split("\n").length,
    ok,
    o200k,
    total_cost,
  };
});

const tot = { o200k: 0, chars: 0, lines: 0, total_cost: 0, n: 0 };
for (const r of rows) {
  tot.o200k += r.o200k;
  tot.chars += r.chars;
  tot.lines += r.lines;
  tot.total_cost += r.total_cost;
  tot.n += 1;
}
tot.avg_o200k = tot.n ? Math.round(tot.o200k / tot.n) : 0;

writeFileSync(outPath, JSON.stringify({ rows, tot }, null, 2));
console.log(JSON.stringify({ rows, tot }, null, 2));
