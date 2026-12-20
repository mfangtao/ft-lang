# t23_morse — Morse code encode / decode

Write an FT program (`F main()`) that encodes text to Morse code and decodes it back.

## Contract

- Morse table (lowercase letters only):
  `a:.-  b:-...  c:-.-.  d:-..  e:.  f:..-.  g:--.  h:....  i:..  j:.---`
  `k:-.-  l:.-..  m:--  n:-.  o:---  p:.--.  q:--.-  r:.-.  s:...  t:-`
  `u:..-  v:...-  w:.--  x:-..-  y:-.--  z:--..`
- **Encode** (`menc(s)`): split input on spaces into words. Each word is
  encoded letter-by-letter (lookup in the table). Letters within a word are
  joined with `" "`. Words are joined with `" / "`.
- **Decode** (`mdec(s)`): split on `" / "` into words, then each word on `" "`
  into Morse symbols; reverse-lookup each symbol to a letter.
- Input: `plain = "sos help"`.
- Print, **in this exact order**:

  1. `enc:<morse encoding>`
  2. `dec:<decoded text>`
  3. `roundtrip:ok` if `dec == plain`, else `roundtrip:bad`
  4. `single:ok` if `mdec(menc("a")) == "a"`, else `single:bad`

## Notes / pitfalls

- `Sp(s, delim)` splits on every occurrence. `J(list, delim)` joins.
- `G(map, key, default)` reads a map with fallback.
- Build two maps: forward (letter→morse) and reverse (morse→letter).
- The reverse map keys contain `.` and `-` characters — use string literals.

## Expected stdout (exact)

```
enc:... --- ... / .... . .-.. .--.
dec:sos help
roundtrip:ok
single:ok
```
