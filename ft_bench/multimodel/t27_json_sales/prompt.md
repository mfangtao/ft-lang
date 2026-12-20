# t27_json_sales — aggregate a JSON sales array (JsonP)

Write an FT program (`F main()`) that aggregates a JSON array of sales rows.

## Contract

- Input (literal inside `main`):
  `j = "[{\"sku\":\"A1\",\"cat\":\"fruit\",\"qty\":5,\"price\":2},{\"sku\":\"B2\",\"cat\":\"veg\",\"qty\":3,\"price\":4},{\"sku\":\"A1\",\"cat\":\"fruit\",\"qty\":2,\"price\":2},{\"sku\":\"C3\",\"cat\":\"fruit\",\"qty\":1,\"price\":10}]"`
  Parse it with `JsonP(j)` to get a list of maps. Each row has `sku`, `cat`,
  `qty`, `price` (ints).
- Revenue of a row is `qty * price`.
- Aggregate two ways:

  1. by `cat`: total qty and total revenue
  2. by `sku`: total qty

- Print, in this exact order:

  1. one line per category **sorted by category name**:
     `cat:<name> qty=<total_qty> rev=<total_rev>`
  2. `top_cat:<category with the largest revenue; on tie the alphabetically first>`
  3. one line per sku **sorted by sku**:
     `sku:<id> qty=<total_qty>`
  4. `lines:<number of input rows>`

## Notes / pitfalls

- `JsonP` returns real maps/lists — use `r["sku"]` etc. Map keys are strings.
- `K(m)` lists map keys; `Srt(...)` sorts a copy (strings).
- Keep all totals integer: `qty * price` is int math.

## Expected stdout (exact)

```
cat:fruit qty=8 rev=24
cat:veg qty=3 rev=12
top_cat:fruit
sku:A1 qty=7
sku:B2 qty=3
sku:C3 qty=1
lines:4
```
