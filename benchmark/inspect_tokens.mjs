import { createRequire } from "module";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode, decode } = require("gpt-tokenizer");

const samples = [
  "f add(a:i,b:i)i{a+b}",
  "def add(a:int,b:int)->int:return a+b",
  "function add(a,b){return a+b}",
  "fun add(a:i,b:i):i=a+b",
  "let add(a:i,b:i):i=a+b",
  "def add(a: int, b: int) -> int: return a + b",
  "function add(a, b) { return a + b }",
  "f fib(n:i)i{if n<2 {n} else {fib(n-1)+fib(n-2)}}",
  "def fib(n:int)->int:return n if n<2 else fib(n-1)+fib(n-2)",
  "function fib(n){return n<2?n:fib(n-1)+fib(n-2)}",
  "f main()u{print(add(2,3))}",
  "def main()u:print(add(2,3))",
  "print(1)",
  "print 1",
  "return",
  " return",
  "def ",
  "int",
  " int",
  " str",
  "->",
  "=>",
  ":{",
  "}:",
  "a:i",
  "a: i",
  "xs:v<i>",
  "xs:list",
  "list",
  "dict",
  "map",
];

for (const s of samples) {
  const ids = encode(s);
  const parts = ids.map((id) => JSON.stringify(decode([id])));
  console.log(String(ids.length).padStart(3), s, "=>", parts.join(" "));
}
