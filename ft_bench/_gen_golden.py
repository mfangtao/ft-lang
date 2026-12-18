"""One-shot generator for ft_examples/golden/ (30 tiny programs + expected out).

Expected outputs are hand-authored from confirmed FT semantics (probed), not copied
from a run — run_golden.py is the check that the .ft files actually produce them.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "ft_examples" / "golden"
GOLD.mkdir(parents=True, exist_ok=True)

CASES = [
    ("g01_hello",
     'F main(){\n  O("hello")\n  O("golden")\n}\n',
     "hello\ngolden\n"),
    ("g02_arith",
     'F main(){\n  O(1+2*3)\n  O((1+2)*3)\n  O(7/2)\n  O((0-7)/2)\n  O(7%3)\n  O((0-1)%26)\n}\n',
     "7\n9\n3\n-4\n1\n25\n"),
    ("g03_concat",
     'F main(){\n  a="foo"\n  b="bar"\n  O(a+b)\n  O(C(a,b))\n  O(C(C(a,b),"!"))\n  O(C(Sv(1),"x"))\n}\n',
     "foobar\nfoobar\nfoobar!\n1x\n"),
    ("g04_list",
     'F main(){\n  xs=[1,2,3]\n  O(Z(xs))\n  O(xs[0])\n  O(xs[2])\n  P(xs,4)\n  O(J(xs,","))\n}\n',
     "3\n1\n3\n1,2,3,4\n"),
    ("g05_map",
     'F main(){\n  m={"a":1,"b":2}\n  O(m["a"])\n  O(H(m,"b"))\n  O(H(m,"z"))\n  S(m,"c",3)\n  O(Z(m))\n  O(J(K(m),","))\n}\n',
     "1\ntrue\nfalse\n3\na,b,c\n"),
    ("g06_if",
     'F main(){\n  x=5\n  T x>3{O("big")}:{O("small")}\n  T x==5{O("five")}\n}\n',
     "big\nfive\n"),
    ("g07_ternary",
     'F main(){\n  x=2\n  O(x>3?"big":"small")\n  O(x==2?"yes":"no")\n}\n',
     "small\nyes\n"),
    ("g08_while",
     'F main(){\n  i=0\n  s=""\n  ~i<4{\n    s=s+Sv(i)\n    i=i+1\n  }\n  O(s)\n  O(i)\n}\n',
     "0123\n4\n"),
    ("g09_foreach",
     'F main(){\n  acc=0\n  V x [1,2,3,4]{\n    acc=acc+x\n  }\n  O(acc)\n  s=""\n  V i Rg(3){s=s+Sv(i)}\n  O(s)\n}\n',
     "10\n012\n"),
    ("g10_break",
     'F main(){\n  i=0\n  ~i<10{\n    T i==3{break}\n    i=i+1\n  }\n  O(i)\n  s=""\n  V x [1,2,3,4,5]{\n    T x==3{continue}\n    s=s+Sv(x)\n  }\n  O(s)\n}\n',
     "3\n1245\n"),
    ("g11_func",
     'F add(a,b)=a+b\nF max2(a,b){\n  T a>b{return a}\n  b\n}\nF main(){\n  O(add(2,3))\n  O(max2(4,7))\n  O(max2(9,2))\n}\n',
     "5\n7\n9\n"),
    ("g12_ttail",
     'F sign(n){T n>0{"pos"}:{"nonpos"}}\nF main(){\n  O(sign(5))\n  neg=0-2\n  O(sign(neg))\n  O(sign(0))\n}\n',
     "pos\nnonpos\nnonpos\n"),
    ("g13_lambda",
     'F main(){\n  sq=(x)=>x*x\n  O(sq(4))\n  xs=[1,2,3]\n  ys=Mp(xs,(x)=>x*2)\n  O(J(ys,","))\n  ev=Flt(xs,(x)=>x%2==1)\n  O(J(ev,","))\n}\n',
     "16\n2,4,6\n1,3\n"),
    ("g14_sort",
     'F main(){\n  xs=[3,1,2,1]\n  O(J(Srt(xs),","))\n  O(J(Uniq(xs),","))\n  O(J(Srt(Uniq(xs)),","))\n}\n',
     "1,1,2,3\n3,1,2\n1,2,3\n"),
    ("g15_fmt",
     'F main(){\n  O(Fmt("{}-{}",1,"x"))\n  O(Fmt("{2}/{1}","a","b"))\n  O(Pad("7",3))\n  O(Fmt("{{lit}}"))\n}\n',
     "1-x\nb/a\n  7\n{lit}\n"),
    ("g16_guard",
     'F main(){\n  O(Guard(1/0,99))\n  O(Guard(Iv("42"),0))\n  O(Guard(Iv("zz"),0-1))\n  O(Iv("0x1f"))\n}\n',
     "99\n42\n-1\n31\n"),
    ("g17_recur",
     'F fact(n){\n  T n<2{return 1}\n  n*fact(n-1)\n}\nF fib(n){\n  T n<2{return n}\n  fib(n-1)+fib(n-2)\n}\nF main(){\n  O(fact(5))\n  O(fib(10))\n}\n',
     "120\n55\n"),
    ("g18_string",
     'F main(){\n  O(Upr("ab"))\n  O(Lwr("AB"))\n  O(Trim("  hi  "))\n  O(Rep("a-b-c","-","+"))\n  O(Starts("hello","he"))\n  O(Ends("hello","lo"))\n}\n',
     "AB\nab\nhi\na+b+c\ntrue\ntrue\n"),
    ("g19_json",
     'F main(){\n  d={"b":1,"a":2}\n  s=JsonS(d)\n  O(s)\n  back=JsonP(s)\n  O(back["a"])\n  O(JsonS([1,"x",true,null]))\n}\n',
     '{"a":2,"b":1}\n2\n[1,"x",true,null]\n'),
    ("g20_multi",
     'R Pt{x,y}\nF pair(){[10,20]}\nF mk(){Pt{x:1,y:2}}\nF main(){\n  a,b=pair()\n  O(a+b)\n  p=mk()\n  O(p.x)\n  O(p.y)\n  O(p.x+p.y)\n}\n',
     "30\n1\n2\n3\n"),
    # g21-g30: concurrency / Result / map-float / L8 maps / pkg-style import.
    # Expected outputs hand-authored from test-confirmed semantics
    # (test_concurrency, test_result, test_floatbox, test_parse_maps).
    ("g21_go_wait",
     'F add(a,b){ return a+b }\nF main(){\n  t=Go(add,1,2)\n  O(Wait(t))\n  ts=[Go(add,1,1),Go(add,2,2)]\n  O(Wait(ts))\n}\n',
     "3\n[2,4]\n"),
    ("g22_chan_par",
     'F produce(ch){ Put(ch,10) Put(ch,20) return 0 }\nF sq(x){ return x*x }\nF main(){\n  ch=Chan()\n  t=Go(produce,ch)\n  O(Take(ch))\n  O(Take(ch))\n  Wait(t)\n  O(Par([1,2,3,4],sq))\n}\n',
     "10\n20\n[1,4,9,16]\n"),
    ("g23_result_flow",
     'F div(a,b){T b==0{Err("div0")}:{Ok(a/b)}}\nF main(){\n  r=div(10,2)\n  T IsErr(r){O(r.e)}:{O(Unwrap(r))}\n  r2=div(1,0)\n  T IsErr(r2){O(r2.e)}:{O(Unwrap(r2))}\n}\n',
     "5\ndiv0\n"),
    ("g24_result_fields",
     'F main(){\n  r=Ok(7)\n  O(Y(r))\n  O(r.v)\n  e=Err("x")\n  O(Y(e))\n  O(e.e)\n  O(Ok(1))\n  O(Guard(Unwrap(Err("boom")),"caught"))\n}\n',
     "Ok\n7\nErr\nx\nOk{v:1}\ncaught\n"),
    ("g25_map_float",
     'F main(){\n  d={}\n  d[1.5]=2.0\n  O(d)\n  O(Y(d[1.5]))\n  O(G(d,1.5,0))\n  O(Y(G(d,1.5,0)))\n}\n',
     "{1.5:2}\nf\n2\nf\n"),
    ("g26_float_ops",
     'F main(){\n  xs=[2.0,1.5]\n  O(xs)\n  O(Y(xs[0]))\n  O(xs[0]+1)\n  O(xs[0]/xs[1])\n  ys=Mp(xs,(x)=>x*2)\n  O(ys)\n  O(7/2.0)\n}\n',
     "[2,1.5]\nf\n3\n1.3333333333333333\n[4,3]\n3.5\n"),
    ("g27_l8_cond",
     'F main(){\n  T G({"a":1},"a",0)>0{O("y")}:{O("n")}\n  T {"a":1}["a"]==1{O("m")}:{O("n")}\n  T {}{O("e")}:{O("f")}\n}\n',
     "y\nm\nf\n"),
    ("g28_l8_shapes",
     'F main(){\n  V x [{"a":1}]{O(x)}\n  O(G({"a":1},"a",0))\n  T 1{O(1)}\n}\n',
     "{a:1}\n1\n1\n"),
    ("g29_import",
     'I "inc/g29_lib.ft"\nF main(){\n  O(add(2,3))\n  O(mul(2,3))\n}\n',
     "5\n6\n"),
    ("g30_import_rec",
     'I "inc/g30_lib.ft"\nF main(){\n  p=mk()\n  O(p.x)\n  O(tot(p))\n}\n',
     "1\n3\n"),
]

# Helper libs for the pkg-style import goldens (I "…" text expansion).
# Kept under inc/ so the golden runner's *.ft glob never treats them as cases.
LIBS = [
    ("inc/g29_lib.ft", "F add(a,b)=a+b\nF mul(a,b)=a*b\n"),
    ("inc/g30_lib.ft", "R Pt{x,y}\nF mk(){Pt{x:1,y:2}}\nF tot(p)=p.x+p.y\n"),
]


def main():
    assert len(CASES) == 30, len(CASES)
    for name, src, expected in CASES:
        (GOLD / f"{name}.ft").write_text(src, encoding="utf-8")
        (GOLD / f"{name}.expected").write_text(expected, encoding="utf-8")
    for rel, src in LIBS:
        p = GOLD / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(src, encoding="utf-8")
    print(f"wrote {len(CASES)} programs + expected + {len(LIBS)} libs to {GOLD}")


if __name__ == "__main__":
    main()
