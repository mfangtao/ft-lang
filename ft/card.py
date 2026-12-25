"""`ft docs --card` — one-page, agent-readable FT card (<= 8000 chars).

The card is generated from live sources so it cannot drift from the
implementation: version (ft.version), builtins + arities (BUILTINS /
BUILTIN_ARITY, aliases grouped by shared implementation) and diagnostic codes
(lexed out of checker.py / lint.py / visibility.py). Every live code must have
a meaning in CODE_MEANINGS — a new code without one raises FTError instead of
silently vanishing from the card.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .builtins import BUILTINS, BUILTIN_ARITY
from .errors import FTError
from .version import __version__

CARD_MAX_CHARS = 8000

_FT_DIR = Path(__file__).resolve().parent

# Short meanings for every diagnostic code the toolchain can emit.
CODE_MEANINGS: Dict[str, str] = {
    "E000": "generic error",
    "E001": "undefined name/fn",
    "E002": "arity mismatch",
    "E003": "unknown record/field",
    "E004": "syntax error",
    "E005": "lex error",
    "E201": "binop type mismatch",
    "E202": "private name across modules",
    "E203": "not callable",
    "E204": "not indexable",
    "E205": "bad index key type",
    "E206": "field access on non-record",
    "W100": "generic warning",
    "W101": "unused param",
    "W102": "shadows builtin",
    "W103": "unknown type name",
    "W104": "no main()",
    "W201": "literal vs annotation",
    "L001": "# comment -> //",
    "L002": "? cond { -> T cond {",
    "L003": "let x = -> x =",
    "L004": "strip markdown fences",
    "L005": "V x in xs -> V x xs",
    "L006": "while -> ~",
    "L007": "Print( -> O(",
    "L008": "Len( -> Z(",
    "L009": "RETURN -> return",
    "L010": "F f(x)=c?x:{..} -> block T",
    "L011": "W cond { -> ~ cond {",
    "L012": "if/else -> T",
    "L013": "W(a,b) -> Write(a,b)",
    "L014": "bare map key -> string key",
    "L015": "delete T in expr position",
    "L016": "drop extra ) rejected by parser",
    "L017": "C(a,b,c) left-nest",
    "L018": "loop increment escapes body",
}

_HEADER = """\
# FT agent card v{v} · {nb} builtins · run: python -m ft run p.ft · ft docs --card
Ext .ft | comments // or # | print with O(x) | full docs: ft_docs/AGENT_CARD.md, SPEC.md, PITFALLS.md
"""

_GRAMMAR = """\
## Grammar (statements juxtaposed, NO semicolons)
prog  := (I "file.ft" | R Name{f1,f2:type} | F def)*
F def := F name(params)=expr | F name(params){stmts expr}  # last expr = return value
params:= a,b | a:n,b:s       # types n s b l m u or a Record name, optional
stmt  := x=expr | a,b=expr | x[i]=expr | x[i][j]=expr | ~cond{stmts}
       | V x xs{stmts} | for i in 0..n{stmts} | for i in a..b{stmts}
       | T cond{stmts}:{else} | break | continue | return | return expr | expr
expr  := 1 | 1.5 | 1e-3 | 2.5E2 | "s" | true | false | null | [1,2] | {k:v}
       | Pt{x:1,y:2} | f(a,b) | x.y | x[i] | c?a:b | (a,b)=>expr | (expr)
"""

_RULES = """\
## Rules that bite
- Space before ( or [ starts a NEW stmt: write f(x) and x[i] tightly. A bare [1,2] line is a valid stmt.
- Several stmts per line are fine: dx=a.x-b.x dy=a.y-b.y
- T cond{..}:{..} is the if-STATEMENT; c?a:b is the ternary EXPRESSION (right-assoc). Else always
  needs ':': }:{..} or :expr. Never T cond?a:b, never bare { after }, never write while/if/else.
- ~ cond {..} while; V x xs{..} foreach (NO 'in'); for i in 0..n{..} / a..b is sugar only with for.
- Lambda (x)=>e is ONE expression; 0-arg ()=>7; no nested arrows. F only at top level.
- / on two ints is FLOOR div (1/2==0, (0-7)/2==-4); any float => true div. % is Python's.
- == != are type-strict: 1==true is false. null: x==null. 2.0 prints as 2; 1e-3 / 2.5E2 are floats.
- C(a,b) needs str or list: C("a","b")->"ab", C([1],[2])->[1,2], C(1,"x")->"1x"; exactly 2 args.
- + joins str/list and adds numbers. No trailing commas in literals. No semicolons anywhere.
- Map keys are EXPRESSIONS: {"a":1} right, {a:1} looks up variable a. Record Pt{x,y} shorthand ok.
- Guard(expr, fallback) is the only error handling; expr must be inline; Exit is NOT caught.
- Undefined names, xs[99], d["nope"], Read(missing) are runtime errors; G(d,k,def) reads with
  default, H(d,k) tests, Exist(p) checks a file before Read.
- Recursion limit 256. O takes ONE arg: O(C(Sv(a),C(":",Sv(b)))). Output must match EXACTLY.
- b=a ALIASES a map/list: S/P/index writes through b change a. Copy first: c=Sl(a,0,Z(a)), or loop.
- Function body: F f(x){..} or F f(x)=expr; never F f(x)=c?a:{..} (that { is a map).
- break/continue only inside ~ / V loops. Strings: Z counts Unicode chars, not bytes.
- Fd(xs,x) is index-of (-1 if absent), not a predicate find. No imports unless needed: stdlib
  is global; I "lib.ft" pulls local modules. A T as the function tail returns the taken branch.
"""

_NOTES = """\
## Builtin notes
Or(a,b)=a if a!=null else b (NOT truthy: Or(0,5)=0). Fmt("{}-{1}",x,y): {} next arg, {n} 1-based.
Guard(expr,fb) catches ANY runtime error (div0/assert/undefined/index/key); fallback eval'd eagerly.
Srt/SrtK copy + stable sort (homogeneous numbers or strings; mixed errors); SrtK(xs,f) sorts by key.
Mp(xs,f) Flt(xs,pred) Enum(xs) Zip(a,b) Chunk(xs,n) Uniq(xs) Flatten(xs) Cn(xs,x) Fd(xs,x)(-1 if none).
Ok(x)/Err(e) -> Ok{v:x}/Err{e:e}; Y(r)=="Ok"|"Err"; Unwrap(r) errors on Err (guardable); IsErr(r).
IO: Read(p) Write(p,s) App(p,s) Exist(p) Lines(s) Argv() Env(k) Conf(p)->map<str,str>|null (k=v lines, # comments).
Json: JsonP(s) JsonS(v); parse may raise -> Guard(JsonP(s),null). Match(s,pat) glob * ? whole string.
Log(level,msg) -> stderr "[level] msg"; FT_LOG_LEVEL off|debug|info|warn|error (default info). Sleep(ms).
Now() unix s; FmtTime(t) -> ISO UTC; Since(t) float seconds; Pad(s,n) right-aligns in width n; FtVer() version.
Threads (VM; JS runs sequentially): Go(f,...)->task, Wait(t|list), Chan(), Put(c,v), Take(c), Par(xs,f).
"""

_EXAMPLES = """\
## Examples — each line is a whole program; `# =>` gives its exact stdout
F fib(n)=n<2?n:fib(n-1)+fib(n-2) F main(){O(fib(10))}  # => 55
F sum(xs){t=0 V x xs{t=t+x} t} F main(){d={} V w Sp("a b a"," "){d[w]=G(d,w,0)+1} O(d) O(sum([1,2,3]))}  # => {a:2,b:1} then 6
F main(){xs=[10,20,30] O(Mp(xs,(x)=>x*2)) O(Guard(xs[9],"oops")) O(Guard(Iv("42")+1,0))}  # => [20,40,60] then oops then 43
F main(){a=Argv() T Z(a)==0{O("usage: prog <cmd>") return} T a[0]=="hi"{O("hi") return} O("unknown") Exit(2)}  # => usage: prog <cmd>
F load(p){T Exist(p)==false{return {"v":1,"notes":[]}} d=Guard(JsonP(Read(p)),null) T Y(d)!="m"{return {"v":1}} d} F main(){O(load("missing.json"))}  # => {v:1,notes:[]}
"""

_TOOLS = """\
## Tooling
ft run p.ft · ft check p.ft [--json] · ft lint --fix p.ft (L001-L018) · ft fmt p.ft · ft gen p.ft (check+fmt+run)
ft debug p.ft [-b LINE] · ft cover p.ft [--min PCT] · ft doc p.ft · ft deps [--lock] · ft index p.ft [--find Q] · ft build --release p.ft
Generation protocol: generate -> lint -> grade -> repair (ft_docs/GEN_PIPELINE.md); report first, lint and
after-repair numbers separately. Backends: VM (reference) / JS / C / native / wasm.
"""


def _arity_tag(lo: int, hi: Optional[int]) -> str:
    if hi is None:
        return f"{lo}+"
    if lo == hi:
        return str(lo)
    return f"{lo}-{hi}"


def builtin_groups() -> List[Tuple[List[str], int, Optional[int]]]:
    """(names, min, max) per unique builtin implementation, in table order."""
    impl_order: List[int] = []
    by_impl: Dict[int, List[str]] = {}
    for name, fn in BUILTINS.items():
        key = id(fn)
        if key not in by_impl:
            by_impl[key] = []
            impl_order.append(key)
        by_impl[key].append(name)
    groups: List[Tuple[List[str], int, Optional[int]]] = []
    for key in impl_order:
        names = by_impl[key]
        ar = None
        for n in names:
            if n in BUILTIN_ARITY:
                ar = BUILTIN_ARITY[n]
                break
        if ar is None:
            continue
        groups.append((names, ar[0], ar[1]))
    return groups


def _wrap_tokens(tokens: List[str], width: int = 92) -> List[str]:
    lines: List[str] = []
    cur = ""
    for t in tokens:
        if cur and len(cur) + 1 + len(t) > width:
            lines.append(cur)
            cur = t
        else:
            cur = t if not cur else cur + " " + t
    if cur:
        lines.append(cur)
    return lines


def builtins_block() -> str:
    tokens: List[str] = []
    groups = builtin_groups()
    for names, lo, hi in groups:
        tokens.append(f"{','.join(names)}:{_arity_tag(lo, hi)}")
    head = (
        f"## Builtins ({len(BUILTINS)} names, {len(groups)} groups; "
        "a,b are aliases; suffix = arg count: 2 fixed, 1-2 optional, 1+ variadic)\n"
    )
    return head + "\n".join(_wrap_tokens(tokens)) + "\n"


def live_codes() -> List[str]:
    """Diagnostic codes actually emitted by the toolchain, sorted."""
    found = set()
    for fn in ("checker.py", "lint.py", "visibility.py"):
        src = (_FT_DIR / fn).read_text(encoding="utf-8")
        found.update(re.findall(r'"(E\d{3}|W\d{3}|L\d{3})"', src))
    return sorted(found)


def codes_block() -> str:
    live = live_codes()
    missing = [c for c in live if c not in CODE_MEANINGS]
    if missing:
        raise FTError(f"docs --card: no meaning for diagnostic code(s) {missing}")
    errs = [c for c in live if c[0] in "EW"]
    lines = ["## Diagnostics (ft check / ft lint; ft lint --fix applies L-rules)"]
    lines.extend(_wrap_tokens([f"{c} {CODE_MEANINGS[c]}" for c in errs], width=96))
    ls = [c for c in live if c[0] == "L"]
    lines.extend(_wrap_tokens([f"{c} {CODE_MEANINGS[c]}" for c in ls], width=96))
    return "\n".join(lines) + "\n"


def build_card(max_chars: int = CARD_MAX_CHARS) -> str:
    """Assemble the single-page card; raises FTError if it exceeds max_chars."""
    parts = [
        _HEADER.format(v=__version__, nb=len(BUILTINS)),
        _GRAMMAR,
        _RULES,
        builtins_block(),
        _NOTES,
        codes_block(),
        _EXAMPLES,
        _TOOLS,
    ]
    text = "\n".join(parts)
    if len(text) > max_chars:
        raise FTError(
            f"docs --card: card is {len(text)} chars, over the {max_chars}-char budget"
        )
    return text
