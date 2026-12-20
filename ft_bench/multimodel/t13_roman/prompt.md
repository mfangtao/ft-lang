# t13_roman — Roman numeral encode + decode

Write an FT program (`F main()`) with two helpers that convert between
integers and Roman numerals.

## Contract

- `F roman(n)` returns the Roman numeral string for `n` (standard subtractive
  form: `IV`=4, `IX`=9, `XL`=40, `XC`=90, `CD`=400, `CM`=900).
- `F decode(s)` returns the integer value of a Roman numeral string, scanning
  **right to left**: add each symbol, but subtract it when its value is
  smaller than the previously seen value (`IV` → 1 then 5-1=4).
- In `main`, print **in this exact order**:

  1. `roman_4:IV` … i.e. `roman(<n>)` for n = 4, 9, 40, 44, 90, 99, 444,
     999, 1987 → lines `roman_<n>:<numeral>`
  2. `decode_MCMLXXXVII:<value>` (must be 1987)
  3. `decode_XLIV:<value>` (must be 44)

## Notes / pitfalls you must handle

- Greedy encode: walk value/symbol pairs `(1000,"M"),(900,"CM"),…,(1,"I")`
  and subtract while `n >= value`.
- String build with `+` (`out=out+sym`). Char read: `s[i]` is the 1-char
  string at index `i`.
- Loop backwards with an index (`i=Z(s)-1` … `~ i>=0{...}`), or reverse first.
- Symbol lookup map: `G(vals,c,0)`.
- A **bare list literal statement** like `[y,m,d]` does not parse at
  statement position — assign it (`r=[y,m,d]`) or `return [y,m,d]`.

## Expected stdout (exact)

```
roman_4:IV
roman_9:IX
roman_40:XL
roman_44:XLIV
roman_90:XC
roman_99:XCIX
roman_444:CDXLIV
roman_999:CMXCIX
roman_1987:MCMLXXXVII
decode_MCMLXXXVII:1987
decode_XLIV:44
```
