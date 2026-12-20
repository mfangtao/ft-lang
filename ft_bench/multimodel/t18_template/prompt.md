# t18_template — `{{key}}` template render with missing-key policy

Write an FT program (`F main()`) that fills a `{{key}}` template from a map.

## Contract

- Input (literal inside `main`):
  `tpl = "Hello {{name}}, you have {{n}} new messages. Visit {{url}}!"`
  `data = {"name":"Ada","n":3,"topic":"FT"}`
- For every key in `data` (process keys in A–Z order), replace every literal
  `{{<key>}}` in the template with `Sv(value)`. Keys not present in the
  template are simply unused (`topic` here).
- Print, **in this exact order**:

  1. `render:<the template after the data substitutions>` (unknown `{{url}}`
     still literal at this point)
  2. `subs:<how many data keys actually appear in the template as {{key}}>`
  3. `missing:<how many `{{...}}` placeholders remain unfilled>`
  4. `filled:<the render result with each unfilled placeholder replaced by ??>`
     (the `{{` and `}}` are removed; `{{url}}` → `??`)

## Notes / pitfalls you must handle

- `Rep(s,from,to)` is the replace builtin. Build the needle as
  `"{{"+k+"}}"`.
- `Cn(s,sub)` is substring contains (true/false).
- Multi-char split works: `Sp(out,"{{")` then `Sp(piece,"}}")` gives
  `[key_part, rest]` per placeholder — use `G(q,1,"")` for the rest.
- `Sv(3)` is `3`; string `+` concatenates.
- Map key order is insertion order — wrap with `Srt(K(data))` for A–Z.

## Expected stdout (exact)

```
render:Hello Ada, you have 3 new messages. Visit {{url}}!
subs:2
missing:1
filled:Hello Ada, you have 3 new messages. Visit ??!
```
