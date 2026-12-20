# t26_shopping — merge a shopping list and price it (manifest)

Write an FT program (`F main()`) that merges raw shopping-list rows and prints
a priced manifest.

## Contract

- Input (literal inside `main`):
  `rows = ["apple,2,3","banana,1,5","apple,3,3","cherry,4,2","banana,2,5","date,1,9"]`
  Each row is `item,qty,unit_price` with integer qty and unit price.
- Merge rows that share the same item: sum the qty, keep the **first-seen**
  unit price, and keep **first-seen order** of items.
- For each item (in first-seen order) print:
  `<item>:<qty>*<unit>=<line_total>` where `line_total = qty * unit`.
- Then print, in this exact order:

  1. `distinct:<number of distinct items>`
  2. `units:<sum of all merged quantities>`
  3. `subtotal:<sum of all line totals>`
  4. `richest:<item with the largest line_total; on tie the first-seen one>`
  5. `richest_total:<that line_total>`
  6. `cheapest_unit:<item with the smallest unit price; on tie the first-seen one>`

## Notes / pitfalls

- `Sp(row,",")` splits into `["item","qty","price"]`; parse with `Iv`.
- Keep a separate list of item names for first-seen order — do **not** rely on
  map iteration order.
- Store merged qty in a map; store unit price once (first row wins).
- Tie-breaks use strict `<` / `>` walks over first-seen order.

## Expected stdout (exact)

```
apple:5*3=15
banana:3*5=15
cherry:4*2=8
date:1*9=9
distinct:4
units:13
subtotal:47
richest:apple
richest_total:15
cheapest_unit:cherry
```
