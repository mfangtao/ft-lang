# t02_inventory — stock restock report

Write an FT program (`F main()`) that reports on inventory rows.

## Contract

- Input (literal inside `main`): `rows = ["apple,5","banana,2","cherry,12","date,2","elder,7"]`
  and `threshold = 4`. Each row is `name,qty`.
- An item needs **restock** iff `qty < threshold`.
- Print, **in this exact order**:

  1. For each row **in input order**: `<name>:ok` or `<name>:restock`
  2. For each restock item **in A–Z name order**: `low:<name>`
  3. `low_count:<number of restock items>`
  4. `total_units:<sum of all qty>`
  5. `min_qty:<smallest qty>`
  6. `min_item:<name of that item; ties break to A–Z first>`
  7. `max_qty:<largest qty>`
  8. `max_item:<name of that item; ties break to A–Z first>`

## Notes / pitfalls you must handle

- Parse `qty` with `Iv`; wrap in `Guard(Iv(x),0)` if you want safety (values
  here are all valid ints).
- Split each row on `","`.
- Tie-break (A–Z) matters for `min_item`: both `banana` and `date` have qty 2.

## Expected stdout (exact)

```
apple:ok
banana:restock
cherry:ok
date:restock
elder:ok
low:banana
low:date
low_count:2
total_units:28
min_qty:2
min_item:banana
max_qty:12
max_item:cherry
```
