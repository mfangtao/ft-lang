import { createRequire } from "module";
import { readFileSync, writeFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode } = require("gpt-tokenizer");

const raw = JSON.parse(readFileSync(join(__dirname, "payload.json"), "utf8"));
const rows = [];
for (const { case: c, lang, text } of raw) {
  const t200 = encode(text).length;
  rows.push({ case: c, lang, chars: text.length, bytes: Buffer.byteLength(text), o200k: t200 });
}
writeFileSync(join(__dirname, "tokens.json"), JSON.stringify(rows, null, 2));

const tot = {};
const by = {};
for (const r of rows) {
  tot[r.lang] = tot[r.lang] || { o200k: 0, chars: 0 };
  tot[r.lang].o200k += r.o200k;
  tot[r.lang].chars += r.chars;
  by[r.case] = by[r.case] || {};
  by[r.case][r.lang] = r.o200k;
}
const mint = tot["ft"].o200k;
console.log("TOTALS o200k");
for (const [lang, t] of Object.entries(tot).sort((a, b) => a[1].o200k - b[1].o200k)) {
  console.log(`${lang.padEnd(12)} ${String(t.o200k).padStart(4)} tok  ${String(t.chars).padStart(5)} chars  vs_ft=${(t.o200k / mint).toFixed(3)}`);
}
console.log("\nPER CASE");
for (const [c, d] of Object.entries(by)) {
  const best = Object.entries(d).sort((a, b) => a[1] - b[1])[0][0];
  console.log(
    `${c.padEnd(12)} ft=${d.ft} py=${d.python} js=${d.javascript} lua=${d.lua} sx=${d.sexpr} best=${best}`
  );
}
