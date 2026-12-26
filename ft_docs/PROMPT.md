# FT System Prompt Pack

This pack teaches a model to write **FT** (`.ft`), a compact AI-oriented language.
Use `ft_bench/prompt_card.txt` as the in-context instruction card (self-contained, <150 lines).
This file is the canonical longer copy plus rationale and gold examples.

## How to use

1. Put the contents of `ft_bench/prompt_card.txt` at the start of the system (or user) prompt.
2. Append the task spec.
3. Ask for **one complete `.ft` program** (no markdown fences required if the harness strips them).
4. Verify with `python -m ft run file.ft` (stack VM) or `python -m ft check file.ft`.

## Grammar cheat sheet (summary)

```text
I "lib.ft"                 # import (textual expand)
R Name{f1,f2:type}         # record type (optional)
F name(args)=expr          # one-shot function
F name(args){stmts}        # block function; last expr is the return value
F name#a1(args)...         # #a1 stable anchor (ignored by lexer)
F main(){...}              # entry point (required to run)

# statements
x=expr                     # bind / assign; x+=expr x-=expr x*=expr work
x[i]=expr                  # index assign
~cond{body}                # while
V x xs{body}               # for-each (dict → kv pairs, kv[0]=key, kv[1]=value)
for i in 0..n{body}        # sugar → V i Rg(n); for i in a..b → V i Rg(a,b)
T cond{then}:{else}        # if / else (else optional; else is {stmts} or expr)
return e | return          # early exit from the FUNCTION (bare → null)
break | continue           # only inside the innermost ~ / V / for loop
expr                       # expression statement

# expressions
1  1.5  "s"  true  false  null  [1,2]  {"k":1}
f(a,b)  x.y  x[i]
c?a:b                      # ternary (expression only)
(a,b)=>expr                # lambda
Pt{x:1,y:2}                # record literal after R Pt{x,y}
```

## Builtins (prefer short codes)

| Code | Alias | Meaning |
|---|---|---|
| `O` | print | print |
| `Z` | len | length |
| `P` | push | list append (returns list) |
| `G` | get | `G(d,k,default)` dict/list get |
| `S` | set | `S(d,k,v)` dict set |
| `C` | concat | `C(a,b)` concat (2 args) |
| `Sp` | split | `Sp(s,sep)` |
| `J` | join | `J(xs,sep)` |
| `Rg` | range | `Rg(n)` → `[0..n)` |
| `K` | keys | dict keys |
| `Vls` | | dict values |
| `H` | has | `H(d,k)` key present |
| `D` | del | `D(d,k)` delete key |
| `Y` | type | type code `n f s b l m u` |
| `Iv Fv Sv Bv` | int float str bool | convert |
| `Sm Mn Mx Ab Rv` | sum min max abs | numeric |
| `Cn Fd Sl` | contains find slice | `Cn(xs,x)` `Fd(xs,x)` `Sl(xs,a,b)` |
| `Od Ch` | ord chr | first char code / char from code |
| `Srt SrtK` | sort / sortBy | stable sort of numbers or strings |
| `Flt Mp` | filter / map | `Flt(xs,f)` `Mp(xs,f)` |
| `Enum Uniq Flatten` | zip | pairwise / dedupe / flatten |
| `Guard` | | `Guard(expr,fallback)` catch any runtime error |
| `JsonP JsonS Read Write Exist` | | JSON + file IO |

Full builtin list: `AGENT_CARD.md` or `ft docs --card` (live-generated).

## Common pitfalls (read carefully)

1. **Last expression is the default return value.** `return e` exits early with
   a value; bare `return` yields null. Bind with `x=expr`; in `T` branches assign
   a result variable, then end the body with that name.
2. **Floor division.** `3/2` is `1` when both are ints. `%` matches Python.
3. **`T` vs `?`.** Statement `if` is `T cond{...}:{...}`. Expression ternary is `c?a:b`.
   Never write `O(x)?y:z` expecting an if-statement.
4. **`&&` and `||` do NOT short-circuit.** Both sides always evaluate.
   `i<n&&s[i]=="x"` **crashes at EOF**. Write nested `T i<n{ T s[i]=="x"{...} }`.
5. **Dict iteration yields pairs.** `V kv d{...}` → `kv[0]` key, `kv[1]` value.
   Key membership is `H(d,k)` — do not iterate a dict to test keys.
6. **`1==true` is false** (`==` is type-strict; a number never equals a bool).
   Type-dispatch with `Y(v)` (`n`/`b`/`s`/`u`…) instead of `v==true`.
7. **Map keys are type-strict:** `{"a":1}` and `{1:0}` are different keys.
   Bare `{a:1}` looks up variable `a` as the key.
8. **Compound assign works:** `x+=1`, `x-=1`, `x*=1` (also `/=` `%=`).
9. **`break` / `continue` work** inside the innermost `~` / `V` / `for` loop
   (`break` exits the loop, `continue` skips to the next iteration).
10. **String index `s[i]`** is 1 char; `Z(s)` is length; `Sl(s,a,b)` is slice.
    Guard every index before touching it (see pitfall 4).
11. **`C` takes 2 args.** Prefer `a+b` for string/number formatting with `Sv()`.
12. **Entry is `F main(){...}`**. Programs without `main` cannot `ft run`.
13. **No nested `F`.** All functions are top-level; lambdas `(a,b)=>expr` nest
    inside bodies. Closures work (`F mk(n){f=()=>n+1 f}`), or keep mutable
    state in a list `st=[0]`.

## 3 tiny gold examples

### 1) last-expr return + ternary

```text
F add(a,b)=a+b
F abs(x)=x<0?0-x:x
F main(){O(add(2,3)) O(abs(0-7))}
```

### 2) dict aggregate + sorted keys

```text
F main(){d={} V w Sp("a b a c"," "){d[w]=G(d,w,0)+1} V k Srt(K(d)){O(k+"="+Sv(d[k]))}}
```

### 3) safe scan (no `&&`, explicit end guard)

```text
F count(s,ch){n=0 i=0 ~i<Z(s){T s[i]==ch{n=n+1} i=i+1} n}
F main(){O(count("hello","l"))}
```

## Style rules for generation

- No comments, no blank lines if token-tight; one statement chain per line is fine.
- Prefer short builtins `O Z P G C Sp Rg J K Y Iv Sv Sm Mn Mx H D Srt Flt Mp`.
- Prefer `F f(x)=expr` for one-liners; `T`/`?` over nested logic when clear.
- Keep every program runnable: include `F main(){...}` that prints the required checks.

## Verify

```bash
python -m ft run file.ft
python -m ft check file.ft
```
