# t03_caesar — Caesar cipher encode/decode + brute force

Write an FT program (`F main()`) that does Caesar cipher work.

## Contract

Define `enc(s, sh)` which shifts **letters only** by `sh` (0..25), preserving
case; non-letters pass through unchanged. Wrap-around uses `%26` on
`Od(c)-Od(base)`.

- `plain = "Meet Me At Noon"`, `sh = 5`
- Print, **in this exact order**:

  1. `encode:<enc(plain,5)>`
  2. `decode:<enc(encode_result,21)>`  (shifting forward by 21 undoes 5)
  3. `roundtrip:ok` if `enc(enc(plain,5),21)==plain`, else `roundtrip:bad`
  4. `punct:ok` if `enc("a.b-c",1)=="b.c-d"`, else `punct:bad`
  5. `found:<k in 0..25 such that enc(enc(plain,5),k)==plain>`

## Notes / pitfalls you must handle

- `Od(c)` / `Ch(n)` for code-point math; `s[i]` is a 1-char **string**.
- `%` follows Python (sign of the right operand) — fine for positive wrap.
- Use a real letter test (`c>="a"&&c<="z"` style or `Od` ranges) — do NOT
  shift spaces or punctuation.
- The brute-force `found` value is `21` (the inverse shift of 5).

## Expected stdout (exact)

```
encode:Rjjy Rj Fy Stts
decode:Meet Me At Noon
roundtrip:ok
punct:ok
found:21
```
