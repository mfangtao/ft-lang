import { createRequire } from "module";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode, decode } = require("gpt-tokenizer");

const candidates = {
  // function defs
  "js-untyped": "function add(a,b){return a+b}",
  "js-space": "function add(a, b) { return a + b }",
  "mint-f-brace": "f add(a,b){a+b}",
  "mint-f-colonbrace": "f add(a,b):{a+b}",
  "mint-fun-colonbrace": "fun add(a,b):{a+b}",
  "mint-fun-ret": "fun add(a,b)int:{a+b}",
  "mint-fun-ret-sp": "fun add(a, b) int:{a+b}",
  "mint-typed1": "f add(a:int,b:int)int{a+b}",
  "mint-typed2": "f add(a:int,b:int)int:{a+b}",
  "mint-typed3": "f add(a: int, b: int) int:{a + b}",
  "mint-typed4": "fun add(a:int,b:int)int:{a+b}",
  "py-untyped": "def add(a,b):return a+b",
  "py-typed": "def add(a:int,b:int)->int:return a+b",
  "py-last": "def add(a:int,b:int)->int:a+b",
  "sexpr": "(def add ((a int) (b int)) int (+ a b))",
  // fib
  "js-fib": "function fib(n){return n<2?n:fib(n-1)+fib(n-2)}",
  "mint-fib1": "f fib(n:i)i{if n<2 {n} else {fib(n-1)+fib(n-2)}}",
  "mint-fib2": "fun fib(n:int)int:{if n<2:{n}else:{fib(n-1)+fib(n-2)}}",
  "mint-fib3": "fun fib(n:int)int:{n<2?n:fib(n-1)+fib(n-2)}",
  "mint-fib4": "fun fib(n)int:{n<2?n:fib(n-1)+fib(n-2)}",
  "mint-fib5": "fun fib(n:int)int:{case n:{0=>n,1=>n,_=>fib(n-1)+fib(n-2)}}",
  "py-fib": "def fib(n:int)->int:return n if n<2 else fib(n-1)+fib(n-2)",
  // types
  "t1": "x:int",
  "t2": "x: int",
  "t3": "x:int,y:int",
  "t4": "x: int, y: int",
  "t5": "xs:list",
  "t6": "xs:list<int>",
  "t7": "d:map",
  "t8": "d:map<str,int>",
  // blocks
  "b1": ":{x}",
  "b2": "}:",
  "b3": "if x:{y}else:{z}",
  "b4": "if x:{y}else:{z}",
  "b5": "while x:{y}",
  "b6": "for x in xs:{y}",
  // calls / print
  "c1": "print(fib(20))",
  "c2": "print(fib 20)",
  "c3": "print fib(20)",
  "c4": "main:{print(fib(20))}",
  "c5": "fun main():{print(fib(20))}",
  "c6": "fun main()int:{print(fib(20))}",
  // records
  "r1": "p Pt{x:int,y:int}",
  "r2": "rec Pt{x:int,y:int}",
  "r3": "type Pt={x:int,y:int}",
  "r4": "Pt:{x:int,y:int}",
  "r5": "p Pt:{x:int,y:int}",
  // map/word
  "w1": "for w in split(s,\" \"):{if w!=\"\":{set(d,w,get(d,w,0)+1)}}",
  "w2": "for w in split s \" \":{if w!=\"\":{d[w]=d.get(w,0)+1}}",
  "w3": "each w in split(s,\" \"):{if w!=\"\":{d[w]=d.get(w,0)+1}}",
  // lambda
  "l1": "fn(a,b)int:{a+b}",
  "l2": "(a,b)=>a+b",
  "l3": "fn(a:int,b:int)int:{a+b}",
  // let
  "let1": "let x=1",
  "let2": "let x:=1",
  "let3": "x=1",
  "let4": "let x=1,y=2",
};

function show(name, s) {
  const ids = encode(s);
  const parts = ids.map((id) => JSON.stringify(decode([id])));
  console.log(String(ids.length).padStart(3), name.padEnd(18), s, "=>", parts.join(" "));
}

for (const [k, v] of Object.entries(candidates)) show(k, v);
