# t11_csv_sales — CSV sales aggregation by region

Write an FT program (`F main()`) that aggregates a tiny sales CSV.

## Contract

- Input (literal inside `main`):
  `rows = ["north,widget,3,2.5","south,gadget,1,10","north,gadget,2,10","east,widget,5,2.5","south,widget,1,2.5"]`
- Each row is `region,product,qty,price`. Revenue of a row is `qty*price`
  (keep it **float** money).
- Print, **in this exact order**:

  1. For each region in **sorted (A–Z) key order**: `region_<name>:<revenue>`
     (e.g. `region_north:27.5`).
  2. `n_rows:<number of rows>`
  3. `grand:<sum of all row revenues>`
  4. `top:<region with the greatest revenue; ties break to A–Z first>`
  5. `avg:<grand / n_rows, TRUE division>`

## Notes / pitfalls you must handle

- `Iv` parses the qty, `Fv` the price. Start the accumulator at `0.0` so sums
  stay float (`1*10` is int 10; `1*10.0` is float).
- `/` on two ints is **floor** division in FT. `avg` must be real division —
  divide by `Fv(Z(rows))` (expected `10.5`).
- Floats print short: `Sv(27.5)` is `27.5`, `Sv(10.0)` is `10`.
- `Sp(row,",")` splits the CSV line. Map defaulting read: `G(rev,k,0.0)`.
- Sort region names with `Srt(K(rev))` for deterministic output.

## Expected stdout (exact)

```
region_east:12.5
region_north:27.5
region_south:12.5
n_rows:5
grand:52.5
top:north
avg:10.5
```
