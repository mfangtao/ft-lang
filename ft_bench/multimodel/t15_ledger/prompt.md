# t15_ledger — running balance + min/max tracking

Write an FT program (`F main()`) that replays a tiny account ledger.

## Contract

- Input (literal inside `main`):
  `rows = ["open 100","pay -30","refund 10","pay -45","fee -5","income 80"]`
- Each row is `<label> <signed amount>`. Apply every amount to a running
  balance in order.
- Print, **in this exact order**:

  1. For each row, 1-based index: `row_<i>:<balance after this row>`
  2. `final:<final balance>`
  3. `min:<lowest running balance seen>` , `min_at:<1-based row where it first occurs>`
  4. `max:<highest running balance seen>` , `max_at:<1-based row where it first occurs>`
  5. `n_negative:<number of rows whose balance after the row is < 0>`

## Notes / pitfalls you must handle

- Amounts parse with `Fv(Sp(r," ")[1])` (`-30` is one token with the split
  above). Keep the balance float (`0.0 + …`) so prints are uniform.
- `/` floor-division does not matter here, but float printing does: `Sv(100.0)`
  prints `100`.
- Track min/max with a first-row init branch (`T i==1{...}:{...}`) so ties
  keep the **first** occurrence.
- A block `T cond{...}:{...}` may hold several statements; juxtapose them.

## Expected stdout (exact)

```
row_1:100
row_2:70
row_3:80
row_4:35
row_5:30
row_6:110
final:110
min:30
min_at:5
max:110
max_at:6
n_negative:0
```
