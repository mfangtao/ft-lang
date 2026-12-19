# t05_runlen — run-length encode / decode

Write an FT program (`F main()`) with two functions:

- `rle(s)` → run-length encoding: each maximal run of the same character
  becomes `<char><count>`. Counts are decimal and may be more than one digit.
  Empty string encodes to empty string.
- `rld(s)` → the inverse: parse `<char><count>` pairs (count = one or more
  digit chars) and rebuild the original string.

## Contract

Inside `main`:

- `s = "aaabccddddeee"`  (runs: a×3, b×1, c×2, d×4, e×3)
- Build `s2` as **twelve** `"j"` followed by one `"k"` (use a loop; do not
  hand-count a long literal).
- Print, **in this exact order**:

  1. `encode:<rle(s)>`
  2. `decode:<rld(rle(s))>`
  3. `roundtrip:ok` if `rld(rle(s))==s`, else `roundtrip:bad`
  4. `encode2:<rle(s2)>`
  5. `roundtrip2:ok` if `rld(rle(s2))==s2`, else `roundtrip2:bad`
  6. `len2:<Z(s2)>`
  7. `empty:ok` if `rle("")=="" && rld("")==""`, else `empty:bad`
  8. `single:ok` if `rld(rle("z"))=="z"`, else `single:bad`

## Notes / pitfalls you must handle

- Multi-digit counts: `s2`'s encoding is `j12k1` — the decoder must read all
  consecutive digits after the character, not just one.
- Build strings with `+` / `C`.
- `Z(s)` is the Unicode char count.

## Expected stdout (exact)

```
encode:a3b1c2d4e3
decode:aaabccddddeee
roundtrip:ok
encode2:j12k1
roundtrip2:ok
len2:13
empty:ok
single:ok
```
