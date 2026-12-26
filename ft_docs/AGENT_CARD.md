# FT Agent Card

Cheat sheet for LLMs writing **FT** (`.ft`) — a minimal, AI-oriented language.
Ext: `.ft`. Comments: `// ...` or `# ...` to end of line. No install; run with
`python -m ft run prog.ft`. Output via `O(x)` (println).
Tight prompt budget? `ft docs --card` prints a one-page condensed card
(<= 8000 chars) generated from the live builtin / diagnostic tables.

## Grammar cheat sheet

```text
prog     := (I "file.ft" | R Name{f1,f2:type} | F def)*
F def    := F name(params)=expr          # single-expression function (preferred)
          | F name(params){stmts expr}   # block; LAST EXPRESSION is the return value
          | F name#anchor(params) ...    # #anchor is ignored by the lexer
params   := a,b  or  a:n,b:s             # types n s b l m u are optional
stmt     := x=expr | a,b=expr | x[i]=expr | x[i][j]=expr
          | ~cond{stmts}                 # while
          | V x xs{stmts}                # for-each
          | for i in 0..n{stmts}         # sugar → V i Rg(n); for i in a..b → V i Rg(a,b); for x in xs → V x xs
          | T cond{stmts}:{else}         # if / else; else is {...} or expr
          | break | continue | return | return expr | expr
stmts    := stmt*                        # juxtaposed (spaces/newlines); NO semicolons
expr     := 1 | 1.5 | 1e-3 | 2.5E2 | "s" | true | false | null | [1,2] | {k:v} | Pt{x:1,y:2}
          | f(a,b) | x.y | x[i] | c?a:b | a&&b | a||b | (a,b)=>expr | (expr)
```

- One line may hold several statements: `dx=a.x-b.x dy=a.y-b.y`
- `a&&b` / `a||b` short-circuit and return the **deciding operand**
  (`0&&5`→`0`, `2&&5`→`5`, `2||5`→`2`, `""&&x`→`""`) — never coerced to bool;
  same behavior on VM/JS/C/native.
- Whitespace before `(` or `[` starts a **new statement** — write `f(x)` / `x[i]` tightly.
  `xs=[1,2,3]` then `[4,5,6]` is two statements (bare list literal is a valid stmt).
- Multiple returns: return a list `[a,b]` or record `R`, then `a,b=f()` destructures
- Ternary `c?a:b` is right-associative; 3 tokens — prefer it over `T` for value choice

## Builtins (short name / alias)

```text
O/print  Z/len  P/push  G/get(d,k,def)  S/set  C/concat  Rg/range(n) or Rg(a,b)
Or(a,b)  # null-based default: a if a is not null else b (NOT truthy; Or(0,5)=0)
Sp/split J/join K/keys  Vls/values  H/has  D/del  Y/type
Iv/int   Fv/float Sv/str Bv/bool      # Iv accepts "0x1f", "3.9", whitespace
Sm/sum Mn/min Mx/max Ab/abs  Rv/rev   # Mn/Mx: (a,b,...) or single list
Cn/contains Fd/find Sl/slice(xs,a[,b]) Od/ord Ch/chr  Argv/argv  Env
Srt/sort SrtK/sortBy(f) Flt/filter(f) Mp/map(f) Enum/zip/Chunk/Uniq/Flatten
Starts Ends Trim Upr Lwr Rep/s.replace(s,from,to) Fmt(tpl,...) Guard(expr,fallback)
Floor Ceil Round Pow Sqrt Clamp(x,lo,hi) Exit Assert Env
Log(level,msg)  # stderr "[level] msg"; level=debug|info|warn|error;
                 # threshold FT_LOG_LEVEL (default info, off silences all)
Conf(path)  # simple key=value config file → map<str,str>; null if missing
            # `#` full-line comments; first `=` splits; dup key last wins
Wc(s)  Head(s,n)  # word count (ASCII whitespace) / first n lines joined by \n
Ok(x) Err(e) Unwrap(r) IsErr(r)   # Result: Ok{v:x} / Err{e:e} records
```

`Srt/SrtK` copy + stable sort (numbers or strings homogeneous; mixed → error).
`Fmt`: `{}` takes next arg, `{n}` is 1-based, `{{`/`}}` are literal braces.
`Guard(expr, fallback)`: runs `expr`; on ANY runtime error returns `fallback`
(div0, assert, undefined name, index). `Exit` is not caught.
`Ok(x)`/`Err(e)` build Result records (`Y(r)` = `"Ok"`/`"Err"`, payload `.v`/`.e`);
`Unwrap(r)` returns `Ok`'s `v` or errors `Unwrap: Err <e>` (Guard-catchable);
`IsErr(r)` tests for `Err`. Pattern: `T IsErr(r){O(r.e)}:{O(Unwrap(r))}`.

## Pitfalls (read twice)

1. **`T` vs `?`** — `T cond{...}:{...}` is the if STATEMENT. `c?a:b` is the
   ternary EXPRESSION. Never write `T cond?a:b`. Else always needs `:`.
2. **Floor division** — `/` on two ints is FLOOR div (Python `//`): `1/2` → `0`,
   `(0-1)/2` → `-1`, `(0-7)/2` → `-4` (NOT truncation toward zero as in C).
   Use a float for real division: `x/2.0`. `%` matches Python.
3. **`1==true` is `false`** — `==`/`!=` are type-strict; a number never equals a
   bool. `if 1` is still truthy. Null: `x=null`, `x==null` is true.
4. **`C`/`concat` needs strings or lists** — `C("a","b")`→`"ab"`,
   `C([1],[2])`→`[1,2]`; if either side is a string the other is stringified
   (`C(1,"x")`→`"1x"`). `C(1,2)` ERRORS ("not iterable"). For numbers use `+`
   (`1+2`) or stringify: `C(Sv(1),Sv(2))`→`"12"`. `+` also joins lists/strings.
   `C` takes exactly 2 args — nest for more: `C(C(a,b),c)`.
5. **Lambda is `()=>e`** — body is ONE expression: `(x)=>x*2`. No `fn`/`def`,
   no nested arrow chains like `(n)=>()=>e` (parse trap) — use `F` instead.
   A 0-arg lambda is `()=>7`; call it `f()`.
6. **Last-expr return + `return`** — a function returns its last expression;
   `return e` (value on the same line) / bare `return` (→ null) exits early,
   even from inside `~`/`V`/`T` loops (exits the FUNCTION, not the loop).
   `F f(){1 2 3}` returns `3`.
   As the function tail, `T c{a}:{b}` returns the taken branch's value
   (no else + false cond → `null`). A mid-body `T` still discards its value.
7. **`Guard(expr, fallback)`** is the only error handling. Wrap risky calls:
   `Guard(Iv(s),0)`, `Guard(xs[9],null)`. Undefined names are runtime errors.
8. **`break`/`continue`** work only inside `~`/`V` loops (innermost); using them
   outside a loop is an error.
9. **Map literal keys are expressions** — `{"a":1}` is right; `{a:1}` looks up
   variable `a`. Record `Pt{x,y}` shorthand is the exception. No trailing commas.
10. **No semicolons** — separate statements with space/newline. `O(1);O(2)` errors.
11. **Printing** — `O` renders lists `[1,2]`, maps `{a:1}`, records `Pt{x:3}`;
    floats print short (`2.0`→`2`), `Z(s)` counts Unicode CHARS not UTF-8 bytes.
12. **Output only** — `O` is one argument (`O(x)`). Do NOT write `O(a,b)` or `Print(...)`.
    To show two parts: `O(C(Sv(a),C(":",Sv(b))))` or `O(C("encode:",e))`.
13. **No `while` / `if` / `else` / `return` keywords** (except `return` as a statement).
    Loop is `~ cond { body }`; if-stmt is `T cond {…}:{…}`; ternary `c?a:b`.
    Never write `RETURN`, `while`, `If`, `Len`, `Print`, `Push` — use `O` `Z` `P` `V` `T` `~`.
14. **Bare `{` never starts else** — else is always `}:{…}` or `:expr`.
    `T c{…}` + `{…}` is a MAP literal → parse error.
15. **No imports unless required** — do not invent `I "io.ft"`. Stdlib is global.
16. **`F` is top-level** — do not nest `F` inside a function body; use a lambda `(x)=>e`.
17. **Maps/strings as-is** — JSON via `JsonP`/`JsonS`; no extra escaping layers.
    `Fd(xs,x)` is index-of (`-1` if missing), not a predicate find.
18. **Output format is exact** — match expected lines literally (including `label:value`).
    Prefer `O(C("key:",Sv(v)))` over `O("key:" + v)` only if you keep both as strings.
19. **Foreach is `V x xs{body}`** — NO `in` keyword after the loop var.
    Wrong: `V i in Rg(3)`. Right: `V i Rg(3){...}`.
20. **Ranges are `Rg(n)` / `Rg(a,b)`** — not `0..n` inside `V`. Optional sugar is
    only `for i in 0..n { }` / `for i in a..b { }` if you use `for`, not `V`.
21. **Function body form** — use `F f(x){ ... }` (block) or `F f(x)=expr` (single
    expression). NEVER `F f(x)=cond?"":{...}` — that `{` is parsed as a MAP.
    For branches inside a function, use a block body and `T`/`?:` inside.
22. **Map/list assignment shares storage** — `b=a` (map or list) makes `b` an
    alias of `a`: `S(b,k,v)` / `P(b,x)` / `b[i]=v` through `b` also changes
    `a`. Need independence? copy first: maps `c={}` + `V k K(a){S(c,k,a[k])}`;
    lists `c=Sl(a,0,Z(a))` (or `V x a{P(c,x)}`). Snapshot counts
    (`Z(K(a))`) BEFORE mutating through an alias.

## Numeric & map policy (see `ft_docs/NUMPOLICY.md`)

- **Floor div**: int `/` is Python `//` (`(0-7)/2`→`-4`); float side anywhere → true division (`7/2.0=3.5`, `f(7,2.0)=3.5`).
- **Floats**: `2.0`, `1e-3`, `2.5E2` are `Y`=`f`; int literals are `n`. Scientific notation is always float. C is int64 (portable max `2^63-1`); VM ints are unbounded.
- **Map keys are type-strict**: `{1:0}` ≠ `{"1":0}` (`ft_eq`); `true` ≠ `1`. Convert keys with `Iv`/`Sv` consistently. VM literal insert can collapse `1`/`true` and `1`/`1.0` (PITFALLS #65) — do not mix those key types.
- **`Y` type codes**: `Y(2)=="n"`, `Y(2.0)=="f"`; float boxing is aligned across VM/C/JS (`FT_fl`, `test_floatbox`) — residual is text-form only (`JsonP("2.0")` keeps `Y`=`f` but prints `2`; assert on `Y`/values, not printed floats).
- **`Guard(expr, fallback)` is a special form**: `expr` must be inline (it is thunked); the fallback is evaluated eagerly and outside the catch.
- **Index/key miss throws**: `xs[99]`→out of range, `d["nope"]`→key not found; defaulting read is `G(d,k,def)`, presence is `H(d,k)`.
- **`Rg`**: `Rg(n)`→`[0..n)`, `Rg(a,b)`→`[a..b)` (Python `range`, end-exclusive, no step).
- **Recursion** capped at 256: `recursion limit: 256` (readable FTError).

## Checker tip (static strictness — E201/E203/E204/E205/E206/W201)

- `ft check` flags clearly-incompatible binops (`1+"a"`, `true+1`, `[1]+1`→**E201** error),
  calls of known non-functions (`x=5; x(1)` / `5(1)` / `f()()` when f returns num→**E203**),
  indexing of known non-indexables (`x=5; x[0]` / `f()[0]` when f returns num→**E204**),
  bad index keys on list/str (`xs["a"]` / `xs[1.5]` / `s[null]` — runtime TypeError,
  but `xs[true]` is legal (True==1)→**E205** error),
  field access on known non-records (`x=5; x.y` / `s.foo` / `xs.foo` / `Z([1]).foo`
  — runtime `field on <t>`; map `d.foo` returns null and stays legal→**E206** error),
  and type-vs-annotation mismatches (**W201** warn). Types come from literals,
  a function-level env (`x=expr` bindings, param annotations `n/s/b/l/m/f/u` and
  record names, `V x [同型列表]` / `V x "串"` loop vars), **record field types**
  (`R Pt{x:n}` / inferred uniform RecLit literals → `p.x` typed along annotated
  params, RecLit binds and `F mk() Pt` returns — `p.x+"a"` is **E201**, a missing
  field on a tracked record is **E003**, `a,b=1,2` / `a,b="hi"` destructure to
  known element types), **cross-function return inference**
  (annotation `F f() n = …` wins; else the common known type of the tail expr and all
  `return` values — so `f()+"x"` with f returning num is **E201**), and **builtin
  return types** (`Z`/`Floor`→int, `Lwr`/`Fmt`→str, `H`/`Exist`→bool, `Rg`/`Srt`→list,
  `Sm`/`Pow`→num — so `Z([1])+"x"` is **E201**; arg-dependent ones like `Or`/`C`/`P`
  follow their known args). Unannotated chains resolve via a small fixpoint;
  local shadowing and index results stay unknown and are never flagged.
  `int/int` divides to int (VM floor-div) — `xs[n/2]` with n:int is fine.
  Runtime still coerces `+` with a str (`1+"a"`→`"1a"`), so `ft run` works —
  `ft check` is intentionally stricter to catch likely bugs.

## Gold examples

Fibonacci (single-expression function + ternary):

```text
F fib(n)=n<2?n:fib(n-1)+fib(n-2)
F main(){O(fib(20))}
```

Accumulate + map/dict + last-expr return:

```text
F sum(xs){t=0 V x xs{t=t+x} t}
F main(){d={} V w Sp("a b a"," "){d[w]=G(d,w,0)+1} O(d) O(sum([1,2,3]))}
```

Guard + lambda + safe indexing:

```text
F main(){
  xs=[10,20,30]
  O(Mp(xs,(x)=>x*2))
  O(Guard(xs[9],"out of range"))
  O(Guard(Iv("42")+1,0))
}
```

CLI tool pattern — `Argv()` dispatch, `Guard(JsonP)` recovery, `Exit(n)`
status (full apps: [`ft_examples/cli/todo.ft`](../ft_examples/cli/todo.ft)
list-of-records; [`ft_examples/cli/inv.ft`](../ft_examples/cli/inv.ft)
map-keyed + numeric fields + aggregation;
[`ft_examples/cli/notes.ft`](../ft_examples/cli/notes.ft)
nested tag lists + membership filter + tag counts;
plain-text form without JSON: [`ft_examples/cli/logs.ft`](../ft_examples/cli/logs.ft)
log rotation via `Read`/`App`/`Lines`/`Exist`;
derived frequency map over an append-only corpus:
[`ft_examples/cli/wc.ft`](../ft_examples/cli/wc.ft)
tokenize + fold + `SrtK` top-N ranking):

```text
F main(){
  a=Argv()
  T Z(a)==0{O("usage: prog <cmd> [args]") return}
  T a[0]=="hi"{O("hi") return}
  O("error: unknown "+a[0])
  Exit(2)
}
```

JSON store pattern — `Read`/`Write` + `Guard(JsonP)` + shape checks
(recipe: [`ft_docs/cookbook/43_json_store.ft`](../ft_docs/cookbook/43_json_store.ft)):

```text
F load(p){
  T Exist(p)==false{return {"v":1,"notes":[],"next":1}}
  d=Guard(JsonP(Read(p)),null)
  T d==null{return {"v":1,"notes":[],"next":1}}
  T Y(d)!="m"{return {"v":1,"notes":[],"next":1}}
  T H(d,"notes")==false{return {"v":1,"notes":[],"next":1}}
  T Y(d["notes"])!="l"{return {"v":1,"notes":[],"next":1}}
  d
}
F save(p,d){Write(p,JsonS(d))}
```

Never trust disk: missing file, bad JSON, wrong type, missing key → blank store.

## Score this card on a model

To measure how well a model generates FT from this card's surface, use the
one-shot multi-vendor protocol:

- Copy-paste runbook: [`ft_bench/multimodel/RUNBOOK.md`](../ft_bench/multimodel/RUNBOOK.md)
  (prompt → `solutions/` → `run_multimodel.py --solutions` → `count_multimodel.mjs` o200k)
- Protocol + honesty rules: [`ft_bench/multimodel/README.md`](../ft_bench/multimodel/README.md)
- Fill-in results sheet: [`ft_bench/multimodel/results_template.csv`](../ft_bench/multimodel/results_template.csv)

The model under test sees **only** each `t*/prompt.md` (no gold, no docs
beyond the prompt, no repair loop). Kit baseline is 10/10 self-eval — an
upper bound, not a vendor score.

## Official generation protocol (generate → lint → grade → repair)

For **shipping** FT from a prompt (not just scoring a first draft), the
official path is **generate → lint → grade → repair**:

1. **generate** — this card + `prompt.md` only; freeze `solutions/<id>.ft`
2. **lint** — `ft lint --fix` canonicalizes the draft (fences, `V x in`,
   `while`, `Print`/`Len`, `RETURN`, …). Oracle-free; raw stays frozen.
3. **grade** — exact stdout vs `expected.txt` → first-pass score (raw, frozen)
   and the lint gate (feeds repair).
4. **repair** — lint-gate failures get one feedback turn (source + error +
   expected); re-grade. Repeat up to N times. Repair does **not** restore
   first-pass credit.

Always report **all** numbers: `first 9/10 → lint 10/10 → after repair 10/10`.

- Spec: [`docs/GEN_PIPELINE.md`](../docs/GEN_PIPELINE.md)
- Wrapper (any `.ft` task dir): [`scripts/gen_pipeline.py`](../scripts/gen_pipeline.py)

```powershell
python scripts/gen_pipeline.py --vendor my_model --model MODEL
```

Task dir layout: `prompt.md` + `expected.txt` (+ optional `gold.ft`).
