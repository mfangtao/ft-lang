"""Same algorithms across languages — compact Mint v2 forms."""
# Mint v2: BPE-optimized surface (no let, ternary, optional types, ){ }else)

SNIPPETS = {
    "fib": {
        "mint": """f fib(n){n<2?n:fib(n-1)+fib(n-2)}
f main(){print(fib(20))}
""",
        "python": """def fib(n:int)->int:
    return n if n<2 else fib(n-1)+fib(n-2)
print(fib(20))
""",
        "javascript": """function fib(n){return n<2?n:fib(n-1)+fib(n-2)}
console.log(fib(20))
""",
        "lua": """local function fib(n) if n<2 then return n end return fib(n-1)+fib(n-2) end
print(fib(20))
""",
        "sexpr": """(def fib ((n i)) i (if (< n 2) n (+ (fib (- n 1)) (fib (- n 2)))))
(print (fib 20))
""",
    },
    "sum_list": {
        "mint": """f sum(xs){t=0 for x in xs{t=t+x} t}
f main(){print(sum([1,2,3,4,5,6,7,8,9,10]))}
""",
        "python": """def sum_list(xs:list[int])->int:
    t=0
    for x in xs:
        t=t+x
    return t
print(sum_list([1,2,3,4,5,6,7,8,9,10]))
""",
        "javascript": """function sum(xs){let t=0;for(const x of xs)t+=x;return t}
console.log(sum([1,2,3,4,5,6,7,8,9,10]))
""",
        "lua": """local function sum(xs) local t=0 for _,x in ipairs(xs) do t=t+x end return t end
print(sum({1,2,3,4,5,6,7,8,9,10}))
""",
        "sexpr": """(def sum ((xs (v i))) i (let t 0 (for x xs (set t (+ t x))) t))
(print (sum [1 2 3 4 5 6 7 8 9 10]))
""",
    },
    "word_count": {
        "mint": """f word_count(s){d={} for w in split(s," "){if w!=""{d[w]=get(d,w,0)+1}} d}
f main(){print(word_count("a b a c a b a"))}
""",
        "python": """def word_count(s:str)->dict[str,int]:
    d={}
    for w in s.split(" "):
        if w!="":
            c=d.get(w,0)
            d[w]=c+1
    return d
print(word_count("a b a c a b a"))
""",
        "javascript": """function wordCount(s){const d={};for(const w of s.split(" ")){if(w!==""){d[w]=(d[w]||0)+1}}return d}
console.log(wordCount("a b a c a b a"))
""",
        "lua": """local function word_count(s)
  local d={}
  for w in string.gmatch(s,"[^%s]+") do d[w]=(d[w] or 0)+1 end
  return d
end
print(word_count("a b a c a b a"))
""",
        "sexpr": """(def word-count ((s s)) (d s i)
  (let d {}
    (for w (split s " ")
      (if (!= w "") (set d w (+ (get d w 0) 1))))
    d))
(print (word-count "a b a c a b a"))
""",
    },
    "pipeline": {
        "mint": """f process(xs){out=[] for x in xs{if x>0{push(out,x*x)}} out}
f main(){print(process([-2,-1,0,1,2,3,4]))}
""",
        "python": """def process(xs:list[int])->list[int]:
    out=[]
    for x in xs:
        if x>0:
            out.append(x*x)
    return out
print(process([-2,-1,0,1,2,3,4]))
""",
        "javascript": """function process(xs){const out=[];for(const x of xs)if(x>0)out.push(x*x);return out}
console.log(process([-2,-1,0,1,2,3,4]))
""",
        "lua": """local function process(xs) local out={} for _,x in ipairs(xs) do if x>0 then out[#out+1]=x*x end end return out end
print(process({-2,-1,0,1,2,3,4}))
""",
        "sexpr": """(def process ((xs (v i))) (v i)
  (let out []
    (for x xs (if (> x 0) (push out (* x x))))
    out))
(print (process [-2 -1 0 1 2 3 4]))
""",
    },
    "struct_fn": {
        "mint": """p Pt{x,y}
p User{name:str,age:int}
f dist2(a,b){dx=a.x-b.x dy=a.y-b.y dx*dx+dy*dy}
f greet(u){"hello "+u.name}
f main(){print(dist2(Pt{x:0,y:0},Pt{x:3,y:4})) print(greet(User{name:"ada",age:36}))}
""",
        "python": """from dataclasses import dataclass

@dataclass
class Pt:
    x:int
    y:int

@dataclass
class User:
    name:str
    age:int

def dist2(a:Pt,b:Pt)->int:
    dx=a.x-b.x
    dy=a.y-b.y
    return dx*dx+dy*dy

def greet(u:User)->str:
    return "hello "+u.name

print(dist2(Pt(0,0),Pt(3,4)))
print(greet(User("ada",36)))
""",
        "javascript": """function dist2(a,b){const dx=a.x-b.x;const dy=a.y-b.y;return dx*dx+dy*dy}
function greet(u){return "hello "+u.name}
console.log(dist2({x:0,y:0},{x:3,y:4}))
console.log(greet({name:"ada",age:36}))
""",
        "lua": """local function dist2(a,b) local dx=a.x-b.x local dy=a.y-b.y return dx*dx+dy*dy end
local function greet(u) return "hello "..u.name end
print(dist2({x=0,y=0},{x=3,y=4}))
print(greet({name="ada",age=36}))
""",
        "sexpr": """(p Pt ((x i) (y i)))
(p User ((name s) (age i)))
(def dist2 ((a Pt) (b Pt)) i (let dx (- (get a x) (get b x)) (let dy (- (get a y) (get b y)) (+ (* dx dx) (* dy dy)))))
(def greet ((u User)) s (+ "hello " (get u name)))
(print (dist2 (Pt 0 0) (Pt 3 4)))
(print (greet (User "ada" 36)))
""",
    },
    "control": {
        "mint": """f grade(n){case n:{0=>"f",1=>"f",2=>"f",3=>"d",4=>"c",5=>"b",_=>"a"}}
f fizz(n){n%15==0?"fizzbuzz":n%3==0?"fizz":n%5==0?"buzz":str(n)}
f main(){for i in range(20){print(fizz(i+1))} print(grade(4))}
""",
        "python": """def grade(n:int)->str:
    return {0:"f",1:"f",2:"f",3:"d",4:"c",5:"b"}.get(n,"a")

def fizz(n:int)->str:
    if n%15==0:
        return "fizzbuzz"
    if n%3==0:
        return "fizz"
    if n%5==0:
        return "buzz"
    return str(n)

for i in range(20):
    print(fizz(i+1))
print(grade(4))
""",
        "javascript": """function grade(n){const m={0:"f",1:"f",2:"f",3:"d",4:"c",5:"b"};return n in m?m[n]:"a"}
function fizz(n){if(n%15==0)return "fizzbuzz";if(n%3==0)return "fizz";if(n%5==0)return "buzz";return String(n)}
for(let i=0;i<20;i++)console.log(fizz(i+1))
console.log(grade(4))
""",
        "lua": """local function grade(n) local t={[0]="f",[1]="f",[2]="f",[3]="d",[4]="c",[5]="b"} return t[n] or "a" end
local function fizz(n)
  if n%15==0 then return "fizzbuzz" end
  if n%3==0 then return "fizz" end
  if n%5==0 then return "buzz" end
  return tostring(n)
end
for i=1,20 do print(fizz(i)) end
print(grade(4))
""",
        "sexpr": """(def grade ((n i)) s (case n 0 "f" 1 "f" 2 "f" 3 "d" 4 "c" 5 "b" _ "a"))
(def fizz ((n i)) s
  (if (== (% n 15) 0) "fizzbuzz"
    (if (== (% n 3) 0) "fizz"
      (if (== (% n 5) 0) "buzz" (str n)))))
(for i (range 20) (print (fizz (+ i 1))))
(print (grade 4))
""",
    },
}
