# FT fuzz_small report (100 tiny random programs)

- **seed:** `20261218`  ·  **n:** `100`
- **clean (ran to completion):** 56
- **clean_err (FTError, acceptable):** 44
- **crash (non-FTError leak, must be 0):** 0

**Verdict:** PASS — 0 crashes

Generator: typed grammar over expressions, bounded `~` loops, `V` foreach,
lists and maps (`ft_bench/fuzz_small.py`). Deliberate error paths (division &
modulo by zero, out-of-range index, missing map key, cross-type comparison)
are exercised on purpose and must surface as `FTError` — never a raw Python
exception. `ft.errors.FTError` and its subclasses count as clean errors.

## Clean errors by kind

| kind | count |
|---|---|
| comparison (type mismatch) | 25 |
| index (range/shape) | 9 |
| other | 6 |
| arithmetic (div0/mod0) | 4 |

## Clean errors (sample)

- [6] `1:68: div0`
  - `F main(){V x0 Sp("x y",","){O("") v1={"a":1}} O(G({"a":1},Upr(""),(-3/0))) V x1 [(1<2?20:6.3),0]{O(G({"a":1},"hi",x1)) xs=[] P(xs,0)} m={} m[(Sv(14)+"a")]=((0>1?8:9)*(8-3.3))}`
- [9] `1:43: cannot compare int and str`
  - `F main(){O((([1,2,3][2])+1)) xs=[] P(xs,((-3<"a")?20:13)) w0=0 ~w0<3{xs=[1,2,3] xs[0]=(0.7) w0=w0+1} O("") O(((8.3%7)-6))}`
- [10] `1:15: cannot compare float and str`
  - `F main(){v1=((8.5-0.7)>"x y") T 1<2{O((0/2))} m={} m[(Trim("")+Upr("bb"))]=([1,2,3][1]) w0=0 ~w0<0{m={} m["hi"]=(1<2?6:0) w0=w0+1}}`
- [14] `1:136: mod0`
  - `F main(){w0=0 ~w0<3{ w0=w0+1} xs=[] P(xs,0.8) w1=0 ~w1<2{T (7.8<=7){xs=[] P(xs,-5)} m={} m[C("bb","hi")]=Z("hi") w1=w1+1} xs=[] P(xs,((0%0)/4))}`
- [16] `1:14: cannot compare int and str`
  - `F main(){T (([1,2,3][1])<"a"){xs=[1,2,3] xs[2]=(6.1)}:{T (0==0.6){V x0 [1,2,3]{m={} m["a"]=x0 V x1 [1,2,3]{v1=0 xs=[1,2,3] xs[0]=x0}}}:{xs=[1,2,3] xs[1]=0}} m={} m["hi"]=0 V x2 Rg(4){} T (("bb">"bb")&&(2>"x y")){w3=0 ~w3<2{w4=0 ~w4<4{ w4=w4+1} T 1==1{v2=0>1} w3=w3+1}} w5=0 ~w5<0{xs=[] P(xs,(1==1?0:0.7)) w5=w5+1}}`
- [17] `1:154: index get: out of range`
  - `F main(){w0=0 ~w0<1{ w0=w0+1} O(Sp(("hi"+"x y"),",")) xs=[1,2,3] xs[2]=0 w1=0 ~w1<4{ w1=w1+1} V x2 Srt(Rg(2)){} T ((0)==(0+3)){w3=0 ~w3<0{ w3=w3+1}}:{O(("a"[2]))}}`
- [19] `1:18: index get: out of range`
  - `F main(){m={} m[(Trim("bb")[2])]=(9*(0>1?17:18)) O(Rg((1==1?4.2:6.6))) xs=[1,2,3] xs[0]=(8.3/2) xs=[] P(xs,(9+9)) T ((8.3%0)==([1,2,3][1])){T 1==1{O(2.9)}:{v1="x y"}}:{O(Sv(4.2))} xs=[] P(xs,(Floor(4.1)))}`
- [22] `1:51: index get: not indexable`
  - `F main(){xs=[1,2,3] xs[0]=(0>1?(0/2):7.5) m={} m[(Trim("a")[2.5])]=(1.2) w0=0 ~w0<2{V x1 [4]{w2=0 ~w2<1{ w2=w2+1}} w0=w0+1} v1=[0,1,2]}`
- [28] `1:44: index get: out of range`
  - `F main(){m={} m[J(Sp("",","),",")]=0 T (8>(""[2])){V x0 Srt([4]){T 1<2{T 1<2{T 0>1{T 0>1{T 1==1{m={} m["bb"]=9.6}:{xs=[1,2,3] xs[x0]=x0}}}:{w1=0 ~w1<2{m={} m["a"]=x0 w1=w1+1}}}}:{O(20)} O(3)}}:{m={} m[Sv(2)]=Ab(8.3)} xs=[1,2,3] xs[1]=(Mn(7,6.7)+(7.5)) v1=0 w2=0 ~w2<0{ w2=w2+1}}`
- [29] `1:81: cannot compare float and str`
  - `F main(){T ((0)==0){O((-2/9))}:{v1=(""+"x y")} xs=[1,2,3] xs[0]=([1,2,3][1]) T (2.5<("bb"[0])){w0=0 ~w0<4{O("hi") v2="a" w0=w0+1}}}`
- [30] `1:14: cannot compare int and str`
  - `F main(){v1=(Ab(10)<Sv(1)) xs=[] P(xs,((2.8)*-1)) V x0 []{} V x1 [1,2,3]{w2=0 ~w2<2{ w2=w2+1} v2=x1}}`
- [32] `1:185: index set: not assignable`
  - `F main(){v1=(("a"+"a")<="a") v2={"a":1} T 1<2{T 1<2{v2["x y"]=-5}:{v2["bb"]=9}}:{xs=[] P(xs,(5/2))} T ((v1?0:4.5)<([1,2,3][1])){T (1.1==0){O("")}:{O(0)}} xs=[1,2,3] xs[0]=0 xs=[1,2,3] xs[(4*(7.3))]=0}`
- [33] `1:20: unexpected token '{'`
  - `F main(){V x0 [0,G({"a":1},"",4.6)]{} xs=[] P(xs,12) V x1 (([1,2,3]+[])+[]){}}`
- [35] `1:102: index get: out of range`
  - `F main(){w0=0 ~w0<1{v1=(1<2&&1==1) w0=w0+1} T (19==(0)){xs=[] P(xs,(1<2?20:0))} v2=[7,7,7] m={} m[C(("hi"[2]),Upr(""))]=((17+1)/1) T ((6-2.5)<9){P(v2,(3.8%9))}:{T ("a"<"x y"){V x1 [0,1,2]{}}}}`
- [37] `1:19: unexpected token '{'`
  - `F main(){T ((3)<G({"a":1},"bb",-3)){V x0 [0,1,2]{xs=[1,2,3] xs[0]=x0 xs=[1,2,3] xs[2]=x0}} v1=(10) xs=[] P(xs,v1) w1=0 ~w1<1{ w1=w1+1}}`
