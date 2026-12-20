# t16_rpn — RPN evaluator with a stack + Guard error path

Write an FT program (`F main()`) that evaluates Reverse-Polish expressions.

## Contract

- `F evalrpn(tokens)` evaluates a token list with a stack:
  a number token pushes `Iv(t)`; `+`, `-`, `*` pop `b` then `a` and push
  `a+b` / `a-b` / `a*b` (integer ops). It returns the final top of stack.
  Underflow (bad expression) is a runtime error — that is intended.
- In `main`, print **in this exact order**:

  1. `rpn1:<evalrpn(Sp("3 4 + 2 * 7 -"," "))>`  → `(3+4)*2-7`
  2. `rpn2:<evalrpn(Sp("5 1 2 + 4 * + 3 -"," "))>`  → `5+((1+2)*4)-3`
  3. `err:<result of Guard(evalrpn(Sp("2 +"," ")),"bad")>`

## Notes / pitfalls you must handle

- Stack pop: `b=st[Z(st)-1]` then `st=Sl(st,0,Z(st)-1)` — `Sl(xs,a,b)` is
  end-exclusive.
- `Guard(expr, fallback)` is a **special form**: the expr is thunked and any
  runtime error returns the fallback. `2 +` underflows the stack and must
  yield `bad`.
- `Iv("+")` is an error — branch on the operator string first.
- Ternary `c?a:b` is right-associative — `t=="+"?a+b:(t=="-"?a-b:a*b)` is fine.
- Print with `O("err:"+Sv(e))` (`Sv` on a string is the string itself).

## Expected stdout (exact)

```
rpn1:7
rpn2:14
err:bad
```
