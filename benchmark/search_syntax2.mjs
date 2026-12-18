import { createRequire } from "module";
import { fileURLToPath } from "url";
import { dirname, join } from "path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode, decode } = require("gpt-tokenizer");

const samples = [
  "fib",
  "fib(20)",
  "(fib",
  "add",
  "add(2,3)",
  "main",
  "sum",
  "count",
  "map",
  "list",
  "get",
  "data",
  "text",
  "word",
  "user",
  "name",
  "point",
  "dist",
  "process",
  "result",
  "value",
  "item",
  "len",
  "str",
  "int",
  "bool",
  "true",
  "false",
  "null",
  "f add(a,b){a+b}",
  "f add(a,b)int{a+b}",
  "f add(a,b)int:{a+b}",
  "f add(a,b)int:{return a+b}",
  "f add(a:int,b:int)int{return a+b}",
  "fun add(a,b)int:{a+b}",
  "if x<2{n}else{z}",
  "if x<2:{n}else:{z}",
  "if(x<2,n,z)",
  "x<2?n:z",
  "case x:{0=>a,_=>b}",
  "case x of {0=>a,_=>b}",
  "p Pt{x:int,y:int}",
  "p Pt{x,y}",
  "p Pt{x:i,y:i}",
  "f main(){print(fib(20))}",
  "f main(){print(add(2,3))}",
  "f main()int:{print(add(2,3))}",
  "for x in xs:{y}",
  "for x in xs{y}",
  "while x>0:{y}",
  "while x>0{y}",
  "x=1",
  "x=1,y=2",
  "(a,b)=>a+b",
  "fn(a,b)=>a+b",
  "fn(a,b)int{a+b}",
  "get(d,w,0)",
  "d.get(w,0)",
  "d[w]=get(d,w,0)+1",
  "split(s,\" \")",
  "split s,\" \"",
];

function show(s) {
  const ids = encode(s);
  const parts = ids.map((id) => JSON.stringify(decode([id])));
  console.log(String(ids.length).padStart(3), s, "=>", parts.join(" "));
}
for (const s of samples) show(s);
