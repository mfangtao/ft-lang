# t12_todo — todo list status report + toggle

Write an FT program (`F main()`) that reports a todo list, flips one item,
and reports again.

## Contract

- Input (literal inside `main`):
  `items = [{"id":1,"text":"write docs","done":false},{"id":2,"text":"fix bug","done":true},{"id":3,"text":"add tests","done":false},{"id":4,"text":"refactor","done":true}]`
- Print, **in this exact order**:

  1. `n:<number of items>`
  2. `done:<count of done items>` , `pending:<count of not-done items>`
  3. For each **pending** item **in list order**: `todo:<text>`
  4. Toggle `items[0]["done"]` to `true` (nested index assignment).
  5. `done_after:<new done count>` , `pending_after:<new pending count>`
  6. `first_pending:<text of the first pending item after the toggle>`
  7. `last_done:<text of the last done item after the toggle>`

## Notes / pitfalls you must handle

- `done` is a **bool**: `1==true` is `false` in FT. Test with
  `it["done"]==false` / `it["done"]`, not `==0`/`==1`.
- Nested write is `items[0]["done"]=true` (no temp alias needed).
- Iterate with `V it items{...}` (NO `in` keyword after the loop var).
- `O` takes one argument: `O("todo:"+it["text"])`.

## Expected stdout (exact)

```
n:4
done:2
pending:2
todo:write docs
todo:add tests
done_after:3
pending_after:1
first_pending:add tests
last_done:refactor
```
