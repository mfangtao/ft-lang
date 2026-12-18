import { createRequire } from "module";
import { fileURLToPath } from "url";
import { dirname, join } from "path";
const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode, decode } = require("gpt-tokenizer");

const samples = [
  // single chars / short ops
  "F", "R", "P", "N", "T", "Q", "V", "G", "L", "M", "H", "K", "X", "Y", "Z",
  "!", "?", ":", ";", "|", "~", "^", "&", "*", "/", "+", "-", "=", "<", ">",
  "->", "=>", "=>", ":+", ":*", ":-", ":/", ":=", "++", "--", "===",
  ":{", "}:", "){", "}?", "?{", "|>", "<|", "|-", "-|",
  // words
  "fun", "fn", "def", "let", "if", "for", "map", "get", "add", "sum", "true",
  "false", "null", "int", "str", "bool", "list", "map", "print", "call",
  // candidate encodings
  "F add(a,b){a+b}",
  "@add(a,b){a+b}",
  "F(add,a,b,+ab)",
  "Fadd(a,b)=+ab",
  "F add(a b)=+a b",
  "@(a b)+ab",
  "λ(a,b)a+b",
  "N(a,b)+ab",
  "FN add a b = + a b",
  "F add a b : + a b",
  // control
  "?c{a}{b}",
  "c?a:b",
  "?{c,a,b}",
  "T a b",
  "V x in xs{y}",
  "Vxs{y}",
  "*x:xs{y}",
  "W c{y}",
  "~c{y}",
  // data
  "R Pt{x,y}",
  "R{Pt x y}",
  "#Pt(x,y)",
  "P:x,y",
  // denser
  "F fib(n){n<2?n:Fn(n-1)+Fn(n-2)}",
  "F fib(n)=n<2?n:F(n-1)+F(n-2)",
  "Ffib n = ?(< n 2) n (+ (Ffib (- n 1)) (Ffib (- n 2)))",
  "Ffib(n){?<n 2,n,Ffib(n-1)+Ffib(n-2)}",
  "Ffib(n)?:<n 2,n,Ffib(-n 1)+Ffib(-n 2)",
];

function show(s) {
  const ids = encode(s);
  const parts = ids.map((id) => JSON.stringify(decode([id])));
  console.log(String(ids.length).padStart(3), JSON.stringify(s), "=>", parts.join(" "));
}
for (const s of samples) show(s);
