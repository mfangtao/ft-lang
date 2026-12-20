# gentask_sales — per-item revenue and top item

Write an FT program (`F main()`) that reports revenue from a fixed sales log.

## Contract

- Input (literal inside `main`):
  `rows = ["pen,2,30", "book,1,120", "pen,1,30", "mug,3,40"]`
  Each row is `name,qty,unit_price` (all integers).
- Revenue of one row = `qty * unit_price`.
- Aggregate revenue **by item name**.
- Print, **in this exact order**, one line each via `O`:

  1. For each item in **sorted (A–Z) name order**:
     `rev_<name>:<total revenue of that name>`
  2. `lines:<number of rows>`
  3. `units:<sum of qty across all rows>`
  4. `total:<sum of revenue across all rows>`
  5. `top:<name with the greatest total revenue; ties break to A–Z first>`

## Notes / pitfalls you must handle

- Parse each row with `Sp(r,",")`; parse qty/price with `Iv` (or
  `Guard(Iv(x),0)`).
- Integer `*` and `+` are enough — no floats required.
- Sort names with `Srt(K(map))` for deterministic output.
- Tie-break `top` to A–Z when two names share the max revenue.

## Expected stdout (exact)

```
rev_book:120
rev_mug:120
rev_pen:90
lines:4
units:7
total:330
top:book
```
