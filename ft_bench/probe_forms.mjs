import { createRequire } from "module";
import { fileURLToPath } from "url";
import { dirname, join } from "path";
const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode, decode } = require("gpt-tokenizer");

const samples = {
  // function forms
  f1: "F add(a,b){a+b}",
  f2: "F add(a,b)=a+b",
  f3: "F add(a,b)=+a b",
  f4: "Fadd(a,b){a+b}",
  f5: "F add(a b){a+b}",
  // fib
  fib1: "F fib(n){n<2?n:fib(n-1)+fib(n-2)}",
  fib2: "F fib(n)=n<2?n:fib(n-1)+fib(n-2)",
  fib3: "F fib(n){?(n<2,n,fib(n-1)+fib(n-2))}",
  fib4: "F fib(n)=?(<n 2,n,+(fib(-n 1))(fib(-n 2)))",
  fib5: "F fib(n)=?(<n 2,n,+fib(-n 1)fib(-n 2))",
  // if / else statement
  if1: "?c{a}!{b}",
  if2: "?c{a}N{b}",
  if3: "?c{a}:b",
  if4: "?c{a}Z{b}",
  if5: "Tc{a}F{b}",
  // while / for
  w1: "~c{x=y}",
  w2: "Wc{x=y}",
  w3: "V x xs{y}",
  w4: "Vx:xs{y}",
  w5: "*x:xs{y}",
  w6: "Vxs{x}",
  // record
  r1: "R Pt{x,y}",
  r2: "R Pt(x,y)",
  r3: "R{Pt x y}",
  r4: "Pt{x,y}",
  // lambda
  l1: "(a,b)=>a+b",
  l2: "λ(a,b){a+b}",
  l3: "N(a,b){a+b}",
  l4: "#(a,b)a+b",
  // full programs
  p1: "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){print(fib(20))}",
  p2: "Ffib(n)=n<2?n:fib(n-1)+fib(n-2) Fmain()~print(fib(20))",
  p3: "F fib(n)=n<2?n:fib(n-1)+fib(n-2)F main(){print(fib(20))}",
  p4: "F sum(xs){t=0 Vx:xs{t=t+x} t}F main(){print(sum([1,2,3,4,5]))}",
  p5: "F sum(xs){t=0 V x xs{t=t+x} t}F main(){print(sum([1,2,3,4,5]))}",
  p6: "F sum(xs){t=0* x:xs{t=t+x} t}F main(){print(sum([1,2,3,4,5]))}",
  // map get
  m1: "d[w]=get(d,w,0)+1",
  m2: "d[w]=d.get(w,0)+1",
  m3: "d[w]:=g(d,w,0)+1",
  // call
  c1: "print(fib(20))",
  c2: "print fib(20)",
  c3: "~print(fib(20))",
};

function show(k, s) {
  const ids = encode(s);
  const parts = ids.map((id) => JSON.stringify(decode([id])));
  console.log(String(ids.length).padStart(3), k.padEnd(6), s, "=>", parts.join(" "));
}
for (const [k, v] of Object.entries(samples)) show(k, v);
