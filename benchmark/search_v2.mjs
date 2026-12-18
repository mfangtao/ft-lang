import { createRequire } from "module";
import { fileURLToPath } from "url";
import { dirname, join } from "path";
const __dirname = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(__dirname, "package.json"));
const { encode } = require("gpt-tokenizer");

const ss = [
  "print add(2,3)",
  "print(add(2,3))",
  "print add 2,3",
  "f main(){print add(2,3)}",
  "f main(){print(add(2,3))}",
  "f sum(xs){t=0 for x in xs{t=t+x} t}",
  "f sum(xs){t=0 for x in xs{t=t+x} t}",
  'f word_count(s){d={} for w in split(s," "){if w!=""{d[w]=get(d,w,0)+1}} d}',
  'f word_count(s){d={} for w in split s," "{if w!=""{d[w]=get(d,w,0)+1}} d}',
  "f process(xs){out=[] for x in xs{if x>0{push(out,x*x)}} out}",
  "f process(xs){out=[] for x in xs{if x>0{out.push(x*x)}} out}",
  "p Pt{x,y}",
  "p User{name:str,age:int}",
  "f dist2(a,b){dx=a.x-b.x dy=a.y-b.y dx*dx+dy*dy}",
  'f greet(u){"hello "+u.name}',
  'f grade(n){case n:{0=>"f",1=>"f",2=>"f",3=>"d",4=>"c",5=>"b",_=>"a"}}',
  'f fizz(n){n%15==0?"fizzbuzz":n%3==0?"fizz":n%5==0?"buzz":str(n)}',
  "f fib(n)int{n<2?n:fib(n-1)+fib(n-2)}",
  "f fib(n){n<2?n:fib(n-1)+fib(n-2)}",
  "f fib(n){if n<2{n}else{fib(n-1)+fib(n-2)}}",
  "f fact(n){n<=1?1:n*fact(n-1)}",
  "f map(xs,f){out=[] for x in xs{push(out,f(x))} out}",
  "f main(){print add(2,3) print fib(10)}",
];
for (const s of ss) {
  console.log(String(encode(s).length).padStart(3), s);
}
