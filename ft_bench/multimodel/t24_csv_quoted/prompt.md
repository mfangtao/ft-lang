# t24_csv_quoted — CSV parser with quoted fields (state machine)

Write an FT program (`F main()`) that parses one CSV line with quoted fields.

## Contract

- Input (literal inside `main`):
  `line = "\"Smith, John\",42,\"New York\",\"He said \"\"hi\"\" today\""`
  (actual characters: `"Smith, John",42,"New York","He said ""hi"" today"`)
- CSV rules:
  - Fields are separated by commas **outside** quotes.
  - A field may be wrapped in `"…"`; inside quotes, commas are literal.
  - `""` inside a quoted field is an escaped quote → one `"`.
- Parse the line into a list of field strings.
- Print, **in this exact order**:

  1. `nfields:<count>`
  2. one `f:<value>` line per field, in order
  3. `comma:ok` if `fields[0] == "Smith, John"`, else `comma:bad`
  4. `plain:ok` if `fields[1] == "42"`, else `plain:bad`
  5. `escaped:ok` if `fields[3]` is `He said "hi" today`, else `escaped:bad`

## Notes / pitfalls

- This is a **state machine**: track `inside_quotes` (0/1) as you scan each char.
- On `"`: if not inside → enter quotes; if inside → check next char:
  another `"` means literal quote (emit `"` and skip both); else leave quotes.
- On `,` while **not** inside quotes → field boundary.
- On any other char (or `,` inside quotes) → append to current field.
- `Od`/`Ch` are not needed; single-char string comparison works.
- `Z(s)` is length. `~i<n{…}` is a while loop.

## Expected stdout (exact)

```
nfields:4
f:Smith, John
f:42
f:New York
f:He said "hi" today
comma:ok
plain:ok
escaped:ok
```
