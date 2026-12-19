# t08_brackets — bracket matcher

Write an FT program (`F main()`) that checks bracket strings.

## Contract

- Input (literal inside `main`):
  `cases = ["()", "([])", "([)]", "((()", "(){[]}", "(}", ""]`
  Brackets are `()[]{}` only. An empty string is valid.
- Validity: every opener is closed by its matching closer, in the correct
  nesting order (classic stack check).
- For each case **in input order**, print two lines:
  1. `case:<the input string verbatim>` (the empty case prints `case:`)
  2. `verdict:ok` or `verdict:bad`
- Then print:
  1. `total:<number of cases>`
  2. `ok:<number valid>`
  3. `bad:<number invalid>`

## Notes / pitfalls you must handle

- Use a list as a stack: `P(st,x)` pushes, `Z(st)` is the depth, pop with
  `st=Sl(st,0,Z(st)-1)` and `st[Z(st)-1]` to peek. There is no `pop` builtin.
- Closer→opener lookup: a map `{")":"(", "]":"[", "}":"{"}`.
- Iterate a string's chars with `V c Sp(s,"")`.
- Valid cases: `()`, `([])`, `(){[]}`, `` (empty) → 4. Invalid: `([)]`,
  `((()`, `(}` → 3.

## Expected stdout (exact)

```
case:()
verdict:ok
case:([])
verdict:ok
case:([)]
verdict:bad
case:((()
verdict:bad
case:(){[]}
verdict:ok
case:(}
verdict:bad
case:
verdict:ok
total:7
ok:4
bad:3
```
