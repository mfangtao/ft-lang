# t06_stats — descriptive statistics + Round half-away

Write an FT program (`F main()`) computing stats over a fixed float list.

## Contract

- Input (literal inside `main`):
  `xs = [2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]`
- Definitions:
  - `mean = sum/n` (TRUE division — `/` on ints is floor div in FT)
  - `median` = mean of the two middle values of the **sorted** list
    (n is even here)
  - `mode` = value with the highest occurrence count (unique here)
  - `var` = population variance = `mean of (x-mean)^2`
  - `std` = `Sqrt(var)`
- Print, **in this exact order**:

  1. `n:<count>`
  2. `sum:<sum of xs>`
  3. `mean:<mean>`
  4. `median:<median>`
  5. `mode:<mode>`
  6. `min:<min>`
  7. `max:<max>`
  8. `var:<variance>`
  9. `std:<std>`
  10. `round_half:<Round(2.5)>`
  11. `round_1_5:<Round(1.5)>`
  12. `round_2_4:<Round(2.4)>`
  13. `round_neg:<Round(-2.5)>`

## Notes / pitfalls you must handle

- FT `Round` is **half-away-from-zero** (NOT Python's banker's rounding):
  `Round(2.5)==3`, `Round(1.5)==2`, `Round(-2.5)==-3`.
- Floats print short: `Sv(4.0)` is `4`, `Sv(4.5)` is `4.5`.
- `Srt` copies + sorts; list is homogeneous floats so it is fine.
- `Mn`/`Mx` take a single list or varargs.

## Expected stdout (exact)

```
n:8
sum:40
mean:5
median:4.5
mode:4
min:2
max:9
var:4
std:2
round_half:3
round_1_5:2
round_2_4:2
round_neg:-3
```
