# t22_ini_parse — INI config parser (section-aware)

Write an FT program (`F main()`) that parses a small INI-style config string.

## Contract

- Input (literal inside `main`):
  `ini = "[server]\nhost=localhost\nport=8080\n\n[db]\nname=mydb\nuser=admin"`
- Lines are separated by `\n` (`Ch(10)`). Empty lines are skipped.
- A line starting with `[` opens a section: extract the name between `[` and `]`.
- Any other non-empty line is `key=value`: split on the first `=` only
  (the value may itself contain `=`; here it does not).
- Collect every `key=value` pair as `"<section>.<key>:<value>"` in encounter order.
- Print, **in this exact order**:

  1. `sections:<how many [section] headers>`
  2. one line per pair in encounter order: `<section>.<key>:<value>`
  3. `keys_total:<number of key=value pairs>`

## Notes / pitfalls

- `Sp(s, delim)` splits on every occurrence; for `key=value` with exactly one
  `=`, `p[0]` is the key and `p[1]` the value.
- To extract `[name]`: `Sp(line, "[")` gives `["", "name]"]`, then split the
  remainder on `"]"`.
- `Z(s)` is string length. `T cond{...}:{...}` is if/else.
- Skip empty lines with `T Z(ln)>0{ ... }` wrapping (there is no `continue`).

## Expected stdout (exact)

```
sections:2
server.host:localhost
server.port:8080
db.name:mydb
db.user:admin
keys_total:4
```
