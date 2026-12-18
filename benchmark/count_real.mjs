import { createRequire } from "module";
import { readFileSync, writeFileSync } from "fs";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));

// default encoding is o200k_base (GPT-4o / o-series)
const main = require("gpt-tokenizer");
const encO200k = main.encode;

let encCl100k;
try {
  encCl100k = require("gpt-tokenizer/cl100k_base").encode;
} catch {
  encCl100k = null;
}

const raw = JSON.parse(readFileSync(join(__dirname, "payload.json"), "utf8"));
const rows = [];
for (const { case: c, lang, text } of raw) {
  const t200 = encO200k(text).length;
  const t100 = encCl100k ? encCl100k(text).length : null;
  rows.push({ case: c, lang, chars: text.length, bytes: Buffer.byteLength(text), o200k: t200, cl100k: t100 });
}
writeFileSync(join(__dirname, "real_tokens.json"), JSON.stringify(rows, null, 2));
console.log(JSON.stringify(rows, null, 2));
