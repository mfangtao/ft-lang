# t29_glob — wildcard matcher (`*` and `?`)

Write an FT program (`F main()`) that matches words against wildcard patterns.

## Contract

- Input (literals inside `main`):
  - `words = ["apple","app","banana","apply","berry"]`
  - `pats = ["app*","b*na","a??le","*y"]`
- Pattern semantics (match the **whole** word):
  - `?` matches exactly one character
  - `*` matches any sequence of characters **including empty**
  - every other character matches only itself
- For each pattern (in the given order) print:
  1. `<pattern>:<count of matching words>`
  2. one line per matching word, in the original `words` order: `<word>`

## Notes / pitfalls

- A classic two-pointer greedy match with star backtracking works:
  remember the last `*` position and the text position it matched up to;
  on mismatch, advance the text by one from that mark and retry.
- String index `s[i]` is a one-character string.
- `?` and `*` are ordinary characters in the pattern string — no escaping.
- After the text is consumed, skip any trailing `*` in the pattern before
  declaring success.

## Expected stdout (exact)

```
app*:3
apple
app
apply
b*na:1
banana
a??le:1
apple
*y:2
apply
berry
```
