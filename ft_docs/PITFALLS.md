# FT Pitfalls → Fix (85)

Cheat sheet of traps when writing `.ft`. Each item: the trap, then the fix.
Sources: `ft_docs/AGENT_CARD.md`, `ft_bench/med_report.md`, `ft_bench/med_report_v2.md`,
`ft_docs/NUMPOLICY.md`, `ft_docs/C_LIMITS.md`.

1. **`T` vs `?`** — `T cond{…}:{…}` is the if STATEMENT; `c?a:b` is the ternary EXPRESSION. Never write `T cond?a:b`; else branch always needs `:`.
2. **`T` tail is a value; mid-body `T` discards** — `F f(){T c{a}:{b}}` returns the taken branch's last expression (`a` or `b`; no else + false cond → `null`). A `T` that is NOT the function's last statement still discards branch values — assign to a local and end with it, or use ternary / `return`.
3. **Floor division** — `/` on two ints is Python `//`: `1/2`→`0`, `(0-7)/2`→`-4` (not C truncation). Use `x/2.0` for real division.
4. **`1==true` is `false`** — `==`/`!=` are type-strict; numbers never equal bools. Use `Y(v)` to dispatch on type; truthiness (`T x{…}`) is separate.
5. **`"1"==1` is `false`** — no string/number coercion in `==`. Convert first: `Iv(s)==1` or `s==Sv(1)`.
6. **`C` is 2-arg and iterable-only** — `C("a","b")`, `C([1],[2])` fine; `C(1,2)` errors ("not iterable"). Numbers: use `+` or `C(Sv(a),Sv(b))`. Nest for 3+: `C(C(a,b),c)`.
7. **Lambda is `(x)=>e`** — body is ONE expression. No `fn`/`def`, and no nested arrow chains `(n)=>()=>e` (parse trap) — use `F` instead.
8. **Last-expr return + `return`** — `F f(){1 2 3}` returns `3`. Early exit: `return e` (value must be on the same line as `return`) or bare `return` → `null`. `return` inside `~`/`V`/`T` exits the whole function, not just the loop.
9. **`break`/`continue` only in loops** — valid inside `~`/`V` only (innermost). Outside a loop they error. For early function exit use `return`.
10. **Map keys are expressions** — `{"a":1}` is a literal key; `{a:1}` looks up variable `a` (runtime error if undefined). Record shorthand `Pt{x,y}` is the exception.
11. **No semicolons** — statements separate by space/newline. `O(1);O(2)` errors. Put at most one statement-starting token per position (see #14).
12. **Strings inside lists print unquoted** — `O(["a","b"])` → `[a,b]`. Use `J(xs,",")` or print elements individually when quotes matter.
13. **Dict iteration yields tuples** — `V x d` binds `[k,v]`-style pairs printed `('a', 1)`, not keys. Prefer `V k K(d){… d[k] …}`; pair indexing is `x[0]`, `x[1]`.
14. **Leading `(` after a statement: `)(` chains, whitespace does not** — `f(x)(y)` (no gap) calls the result of `f(x)`; `f(x) (y)` / `f(x)\n(y)` with whitespace starts a NEW statement (revised: #46). When you mean a chained call, write `)(`; when you mean two statements, keep a space.
15. **Else is optional but `:` is not** — `T c{…}` alone is fine; once you write else it must be `:{…}` or `:expr`. `T c{…}{…}` errors.
16. **No `elif`** — chain with nested `T`: `T a{…}:{T b{…}:{…}}`.
17. **No `let`/`var`** — plain `x=expr` declares; assignment is a STATEMENT (cannot nest inside expressions).
18. **`while` is `~`** — `~cond{stmts}`. `for`-each is `V x xs{stmts}`. There is no index `for`; use `i=0 ~i<n{… i=i+1}`.
19. **Undefined names are runtime errors** — the checker helps but misspellings inside rarely-run branches only blow up at execution. Initialize with `r=0`/`r=""`/`r=[]` before `T` branches that assign.
20. **`Guard(expr, fallback)` is the only error handling** — catches div0, assert, index, undefined name. `Exit` is NOT caught. Wrap risky parses: `Guard(Iv(s),0)`.
21. **`%` follows Python** — sign follows the right operand: `(0-1)%26`→`25`. Safe for Caesar-style positive wrapping; do not assume C semantics.
22. **`Z` counts Unicode chars** — `Z("中")` is 1, not 3 (not UTF-8 bytes). `Z` also returns list length.
23. **`Sl(xs,a[,b])` is end-exclusive** — `Sl("hello",1,3)`→`"el"`. Missing `b` slices to the end.
24. **Floats print short** — `O(2.0)`→`2`; do not assert on `".0"` suffixes in output checks.
25. **`Iv` is lenient** — accepts `"0x1f"`→31, `"3.9"`→3, surrounding whitespace. `Fv` for floats. Garbage input raises — wrap in `Guard`.
26. **`Srt`/`SrtK` need homogeneous lists** — mixed numbers/strings raise. They copy + stable sort; for pair keys roll your own (see med2 m12).
27. **`Mn`/`Mx` take varargs OR one list** — `Mn(1,2)`, `Mn([1,2])`; `Mn([])` errors. `Sm/sum` on empty list is 0.
28. **`Fmt` placeholders** — `{}` takes the next arg, `{n}` is **1-based**, `{{`/`}}` are literal braces.
29. **`Argv` is the builtin** — no `sys.argv`/`process`; `Argv` returns the argument list; `Env` reads environment.
30. **Multiple returns** — return a list/record, destructure with `a,b=f()`. There is no tuple-unpack assignment from index.
31. **One line, several statements** — `dx=a.x-b.x dy=a.y-b.y` is legal; readability trap for diffs, but fine for the parser as long as no leading `(` (see #14).
32. **No trailing commas** — `[1,2,]` and `{"a":1,}` error.
33. **`true`/`false`/`null` lowercase** — `True`/`False`/`None` are undefined names.
34. **Truthiness** — `0`, `""`, `[]`, `null` are falsy; non-empty collections and non-zero numbers truthy. `T 1{…}` runs even though `1==true` is false.
35. **Comments** — `// …` or `# …` to end of line only. No `/* */`.
36. **`#anchor` on `F` defs is ignored** — `F name#id(…)` lexes as `F name(…)`; safe for trace ids, not a label/goto.
37. **Types `n s b l m u` are optional** — `a:n,b:s` annotations are hints in params; not enforced at runtime, do not rely on them for coercion.
38. **`O` renders aggregates structurally** — lists `[1,2]`, maps `{a:1}`, records `Pt{x:3}`, tuples `('a', 1)`. Nested lists of strings lose quotes (see #12).
39. **String indexing yields 1-char strings** — `s[i]` is `"a"`, not a code point. Use `Od`/`Ch` for code-point math.
40. **Entry point is `F main()`** — top-level `F` defs only; execution starts at `main`. `python -m ft run prog.ft`, output via `O(x)`/`print(x)`.
41. **`return`'s value must share its line** — `return e` is one statement; `return` on its own line then `e` next line is bare `return` (→ `null`) followed by a discarded expression. Same line: `return e`.
42. **No `return` inside a lambda** — `(x)=>e` is ONE expression; `return` is a statement and cannot appear there. Need early exit or several statements → use `F name(x){…}`.
43. **T-tail is only the T that IS the function tail** — `F f(){T c{a}:{b} 0}` returns `0`; the `T` branch values are discarded because the T is not the last statement. Last statement only: `F f(){T c{a}:{b}}`.
44. **T-tail with no else returns `null` on false cond** — `F f(){T c{1}}` returns `null` (not `0`) when `c` is falsy. If you need a default, write the else: `T c{1}:{0}`.
45. **Nested T-tail propagates from the innermost taken branch** — `F f(){T a{x}:{T b{y}:{z}}}` returns `x`/`y`/`z` per the path. Each `:{T …}` is itself the tail of its own branch — keep the chain ending in an expression, not a statement.
46. **Paren glue: no-gap `)(` chains, whitespace starts a new statement** — `Od(c)(n>3)` is a call on the result of `Od(c)`; `Od(c) (n>3)` or a newline between them is two statements (parser rule item 181). Meaning a call? write `)(`. Meaning two statements? keep the gap.
47. **A statement can still START with `(` — but `fmt` and humans may rejoin lines** — when emitting programmatically (e.g. `ft translate`), give every statement its own line; two statements ending up as `f(x)(y)` silently become a chained call.
48. **Empty truthiness: `0` `""` `[]` `{}` `null` are falsy — `"0"` is not** — `T "0"{…}` runs (non-empty string); `T 0{…}` does not. Never use a string's truthiness as a number check; use `Iv`/`Y` first.
49. **`T xs{…}` on collections tests EMPTINESS, not presence** — `T d{…}` runs iff the map is non-empty; it cannot tell you whether a key exists. Key presence is `H(d,k)`; `T d[k]` both throws on a missing key (see #59) and treats falsy values (`0`, `""`) as absent.
50. **Floor div signs round toward −∞** — `(0-7)/2`→`-4` (not `-3`), `(0-1)/2`→`-1`. Read `a/b` on ints as Python `//`. Need real division: `x/2.0` or `Fv(x)/Fv(y)` — even in a function whose params happen to be ints (`f(7,2.0)=3.5` goes through the float path).
51. **`%` matches the floor division** — `(0-a)/b*b+(0-a)%b` reconstructs `(0-a)` exactly (sign follows `b`). Safe for positive wrapping `(0-1)%26→25`; do not mix with C truncation intuitions.
52. **`Guard(expr, fallback)` is a SPECIAL FORM — `expr` must be inline** — the compiler wraps the first argument in a thunk (`ft/compiler.py`). `e=f(x) Guard(e,0)` does NOT catch errors from `f` (it already ran). Write `Guard(f(x),0)`. Shadowing the name `Guard` (param/local) disables the special form.
53. **`Guard`'s fallback is evaluated EAGERLY and outside the catch** — `Guard(1/0, 1/0)` throws div0 from the fallback itself. Keep the fallback a safe value (literal or already-valid local): `Guard(Iv(s),0)`, `Guard(xs[9],null)`.
54. **Map keys are type-strict: `{1:0}` ≠ `{"1":0}`** — `1` and `"1"` are two different keys (same `ft_eq` as `==`). Convert consistently (`Iv`/`Sv`) when building keys at runtime; a lookup with the wrong type is a miss that throws (see #59).
55. **Record field access vs map key lookup** — `Pt{x:1}` then `p.x` is a field read; `{"x":1}` then `d["x"]` is a map key read. Field access on a missing field is also an error — know which shape you have (`Y(v)`).
56. **C backend covers every current builtin (142/142)** — no whitelist needed for today's builtins (`Read Write JsonP Now Match Lines Wc Head Conf …` all emit `bi_*`); the compile-time gate only fires when a *future* VM builtin is missing from C (`ft buildc` / `ft native` refuse with `C backend does not implement builtin(s): …`, see `ft_docs/C_LIMITS.md`). User shadowing (`F Read(){…}`) never trips the gate.
57. **`ft gen` checks formatting too** — the pipeline is `check → fmt --check → run`: a program that runs fine under `ft run` can still fail `ft gen` on non-canonical source. Fix with `ft gen --fix` (runs `fmt -w` first) or `ft fmt -w`.
58. **`Y` is a one-char type code and floats are `f`** — `Y(2)=="n"`, `Y(2.0)=="f"`; not `"float"`/`"int"`. Floats print short (`O(2.0)`→`2`) — assert on `Y` and values, not on printed floats. Float boxing itself is aligned on VM/C/JS (#70); the only residual is text-form (`JsonP("2.0")` prints `2`, #75).
59. **Index/key miss throws — there is no silent `null`** — `xs[99]` → `index get: out of range`; `d["nope"]` → `index get: key not found`. Bound-check with `Z(xs)`, use `H(d,k)` / `G(d,k,def)`, or wrap the read: `Guard(xs[99],null)`.
60. **`G(d,k,def)` is the defaulting read; `D(d,k)` deletes** — `G` returns the default (or `null`) on a missing key and never throws; plain `d[k]` always throws on a miss. `D(d,k)` removing a missing key is fine — don't wrap it in `Guard`.
61. **`Rg(a,b)` is end-exclusive (Python `range`)** — `Rg(2,5)`→`[2,3,4]`, `Rg(3)`→`[0,1,2]`, `Rg(5,2)`→`[]`. No step argument; `Rg(a,b,c)` is a checker error. Two ints only.
62. **Scientific notation is a float** — `1e-3` `2.5E2` `1e+2` lex as one number and have `Y`=`f` (even when the value is integral: `Y(2.5E2)=="f"`). Incomplete forms (`1e`, `1e-`) are NOT exponents — they lex as `1` then identifier `e`.
63. **Recursion is capped at 256** — runaway self-calls raise `recursion limit: 256` (an FTError with line:col), not a raw Python `RecursionError`. Deep-but-bounded recursion (e.g. fib(20)) is fine; write loops or raise the cap only if you control the host.
64. **int arithmetic is unbounded Python int in the VM; C is int64** — VM ints grow past 2^63; the C backend wraps/truncates at 64-bit. Portable code must not rely on values beyond `9223372036854775807` (`2^63-1`). JS uses doubles (exact only to 2^53).
65. **VM map literal keys can collapse under Python `dict`** — `{1:true, true:9}` becomes a **single** entry (`{1:9}`) because `hash(1)==hash(True)` and `1==True` in Python storage, even though `ft_eq` says `1 != true`. Same for `1` vs `1.0`. Do not mix numeric and boolean (or int and float) keys in one map; convert with `Iv`/`Sv`/`Bv` first. Runtime lookup is `ft_eq`-strict — the quirk is only at literal-insertion.
66. **`Read`/`Write`/`App` preserve newlines exactly** — `newline=""`: CRLF stays CRLF on every platform (no `\r\n`→`\n` folding on read, no `\n`→`os.linesep` on write). Write the exact bytes you want; do not assume the host text mode.
67. **`Lines` splits on `\\n` and strips one trailing `\\r`** — `Lines("a\\r\\nb\\r\\n")`→`["a","b"]`; a lone `\\r` inside a line is kept. Empty string → `[]`; a trailing `\\n` does not create a final empty line.
68. **Paths with spaces are ordinary strings** — `Write("my dir/my file.txt", …)` works; no quoting. Windows backslashes need escaping in FT strings (`"C:\\\\tmp\\\\a.txt"`) or use forward slashes.
69. **`fmt` does not wrap top-level scripts** — bare statements (`O(1)` with no `F main`) stay bare after `ft fmt`; only an explicit `F main(){…}` keeps its wrapper. Mixed file: functions first, then the script body (parser order).
70. **JS float boxing (item 242) is implemented** — `Y(2.0)=="f"` and `7/2.0=3.5` hold on VM/C/JS via `FT_fl`. Residual is text-form only (see #75 / NUMPOLICY JsonP("2.0")). Prefer asserting `Y` and numeric values over printed floats (#58).
71. **Float box: non-int literals and `Fv()` are `Y`=`f` even when integral** — `Y(2.0)=="f"`, `Y(2.5E2)=="f"`, `Y(Fv(3))=="f"`; `Y(2)=="n"`. Mixed ops re-box (`2.0+1` is `f`). Do not infer type from the printed value (`O(2.0)`→`2`).
72. **`Y(2.0)=="f"` is a one-char code, and `Round` is half-away-from-zero** — not `"float"`; `Round(2.5)==3` (C `round`), unlike Python `round(2.5)==2`. Floor/ceil/trunc: `Iv(2.7)==2`. Scientific notation is always float (#62).
73. **Map keys stay type-strict (`1` ≠ `"1"` ≠ `1.0`)** — `G(d,"10",…)` misses an int key `10`. Normalize with `Iv`/`Sv`/`Bv` at every insert and lookup. VM literal-insert can still collapse `1`/`true`/`1.0` (#65) — do not mix those key types in one literal.
74. **Index/key miss still throws — there is no silent `null`** — `xs[99]` / `d["nope"]` raise; use `Z`, `H`, `G(d,k,def)`, or `Guard(xs[99],null)`. Wrong-type key is a miss, not a match (#73).
75. **`JsonP("2.0")` keeps the float tag but drops the `.0` text** — `Y(JsonP("2.0"))=="f"` yet `JsonS`/`Sv`/`O` render `2`; round-trip `JsonS(JsonP("{\"a\":2.0}"))` is `{"a":2}`. Value `==2` is still `true`. Compare types/values, or normalize integral floats before text compare (NUMPOLICY §1).
76. **`Flt(xs,f)` / `Mp(xs,f)` / `SrtK(xs,f)` take the sequence FIRST** — `Flt(f,xs)` errors `Flt: not a sequence` (same for `Mp`/`SrtK`). `Fd(xs,x)` is **index-of** (first match, else `-1`): `Fd([1,2,3],2)`→`1`, `Fd([1,2,3],9)`→`-1` — it is NOT predicate-find; `Fd(xs,(x)=>…)` just looks the lambda object up and returns `-1`.
77. **map-then-else: a bare `{…}` is a MAP LITERAL — never an else or a block** — `T c{…}` followed by `{…}` (newline **or** space) is `FTParseError: expected :, got '}'`, because `{` at statement start builds a map (`{v=…}` reads `v` as a key). Else must be introduced by `:` — `T c{…}:{…}` / `:expr` (`:` may wrap lines; see #15/#43). Map literals self-delimit, so a map in a header is fine: `T G({"a":1},"a",0)>0{…}:{…}`.
78. **`Or(a,b)` falls back only on `null`** — `Or(0,5)`→`0`, `Or(false,"x")`→`false`, `Or("","b")`→`""`; only `Or(null,7)`→`7`. It is NOT a falsy-default (`??`-style): for `0`/`false`/`""` the first value wins. Use `T x==null{y=…}:{y=x}` when you need a falsy fallback.
79. **`Conf(path)` values are strings** — the kv file yields `map<str,str>`: convert with `Iv`/`Fv`/`Bv` before arithmetic. Missing file → `null` (like `Read`); a line without `=` throws `Conf: line N: expected key=value` (Guard-cappable). `#` whole-line comments; first `=` splits (`b=2=3` keeps `"2=3"`).
80. **`Log(level,msg)` writes to stderr, threshold `FT_LOG_LEVEL`** — format `[level] msg` on stderr (stdout stays clean for pipes); default `info` hides `debug`; `off` silences everything; unknown level (`verbose`) throws `Log: unknown level …`.
81. **Map/list assignment shares storage** — `b=a` (map or list) aliases `a`: `S(b,k,v)` / `P(b,x)` / `b[i]=v` through `b` also mutates `a`. Copy first if you need independence: maps `c={}` + `V k K(a){S(c,k,a[k])}`; lists `c=Sl(a,0,Z(a))` (or `V x a{P(c,x)}`). Snapshot counts (`Z(K(a))`) BEFORE mutating through an alias.
82. **`F f(x)=cond?"y":{…}` is a parse error** — the `{` after `?` is a MAP literal, not a block: `expected :, got '}'`. Branching bodies need a block form `F f(x){T cond{"y"}:{…}}` (or `?:` with expression arms only — never `{` there).
83. **No nested `F`** — `F` is top-level only; `F main(){F g(){1}…}` is `unexpected keyword F`. Use a lambda `(x)=>e` inside a function, or hoist `g` to top level.
84. **`for i in 0..n` sugar is `for`, not `V`** — `for i in 0..3{…}` works; `V i in 0..3{…}` / `V i in Rg(3){…}` is `expected {, got …`. Foreach is `V i Rg(3){…}` (no `in`); range sugar only after `for`.
85. **`Guard(expr, fb)` evaluates `fb` eagerly** — even when `expr` succeeds, `fb` still runs: `Guard(42, badname)` throws `undefined name 'badname'`. Keep the fallback pure (literal / already-safe expr); put risky work only inside `expr`.
