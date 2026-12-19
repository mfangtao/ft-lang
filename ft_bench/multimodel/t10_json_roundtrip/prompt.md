# t10_json_roundtrip — JsonS/JsonP + file round-trip

Write an FT program (`F main()`) that round-trips structured data through JSON.

## Contract

- Input (literal inside `main`):
  `data = {"name":"widget","qty":12,"price":2.5,"tags":["red","blue"],"active":true}`
- Serialise with `JsonS(data)`, `Write` it to `"_mm10.json"`, `Read` it back,
  parse with `JsonP`. All five fields must survive; if every check passes print
  `rt:ok`, else `rt:bad`.
  The five checks: `name=="widget"`, `qty==12`, `price==2.5`,
  `Z(tags)==2`, `active==true`.
- Then a second structure:
  `orders = [{"id":1,"total":10.5},{"id":2,"total":3.25}]`
  also JSON round-tripped through a file (`"_mm10_orders.json"`).
- Print, **in this exact order**:

  1. `name:<name>`
  2. `qty:<qty>`
  3. `price:<price>`
  4. `tags:<Z(tags)>`
  5. `tag0:<tags[0]>`
  6. `tag1:<tags[1]>`
  7. `active:<active>`
  8. `rt:<ok|bad>`
  9. `n_orders:<count>`
  10. `order0:<orders[0] id>`
  11. `order1:<orders[1] id>`
  12. `total:<sum of the two totals>`

## Notes / pitfalls you must handle

- `==` is **type-strict** in FT: `1==true` is `false`. JsonP of `true` yields a
  bool; compare with `true`. JsonP of `2.5` yields a float.
- Floats print short: `Sv(2.5)` is `2.5`, `Sv(13.75)` is `13.75`.
- Indexing a missing map key **throws** — you know the fields exist here.
- `Write`/`Read` preserve newlines exactly; `JsonS` output is a single line.

## Expected stdout (exact)

```
name:widget
qty:12
price:2.5
tags:2
tag0:red
tag1:blue
active:true
rt:ok
n_orders:2
order0:1
order1:2
total:13.75
```
