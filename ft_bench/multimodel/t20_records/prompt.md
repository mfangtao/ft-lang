# t20_records — record validation report

Write an FT program (`F main()`) that validates records and prints an error
report.

## Contract

- Input (literal inside `main`):
  `recs = [{"name":"ann","email":"ann@x.com","qty":3},{"name":"","email":"bob@y.com","qty":1},{"name":"cat","email":"cat.invalid","qty":2},{"name":"dan","email":"dan@z.com","qty":0},{"name":"eve","email":"","qty":-2}]`
- Validation rules, checked in this order (collect **all** failing fields
  per record, in this order):
  1. `name` must be non-empty → else error `name`
  2. `email` must contain `@` **and** `.` → else error `email` (once)
  3. `qty` must be `> 0` → else error `qty`
- Print, **in this exact order**:

  1. For each record, 0-based: `rec<i>:ok` when clean, else
     `rec<i>:<failing fields joined with ,>` (e.g. `rec4:email,qty`)
  2. `n_ok:<clean count>` , `n_bad:<failing count>`
  3. `ok_rate:<n_ok / number of records, TRUE division>`

## Notes / pitfalls you must handle

- `Cn(s,sub)` tests substring contains. The email rule is: if no `@` → error;
  else if no `.` → error (emit `email` **at most once** per record).
- `J(errs,",")` joins the error list. `P(errs,"name")` pushes.
- `r["qty"]<=0` covers 0 and negatives (`-2` literal is fine).
- `/` on two ints is floor division — divide by `Fv(Z(recs))` for the rate
  (expected `0.2`).
- `O` takes exactly one argument: `O("rec"+Sv(i)+":"+J(errs,","))`.

## Expected stdout (exact)

```
rec0:ok
rec1:name
rec2:email
rec3:qty
rec4:email,qty
n_ok:1
n_bad:4
ok_rate:0.2
```
