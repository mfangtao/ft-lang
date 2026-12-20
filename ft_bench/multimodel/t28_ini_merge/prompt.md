# t28_ini_merge — merge two INI configs (later file wins)

Write an FT program (`F main()`) that parses two INI-style config strings and
prints the merged result.

## Contract

- Input (literals inside `main`):
  - `base = "[net]\nhost=a\nport=80\n\n[log]\nlevel=info"`
  - `over = "[log]\nlevel=debug\nfile=app.log\n\n[net]\nport=443"`
- Lines separated by `\n` (`Ch(10)`); empty lines are skipped.
- A line starting with `[` opens a section (name between `[` and `]`).
- Any other line is `key=value` (split on the first `=` only).
- Each pair is keyed as `"<section>.<key>"`.
- **Merge rule:** start from `base`, then apply `over` — for every key in `over`
  the overlay value wins (keys only in `base` are kept).

## Output (exact order)

1. every merged pair as `<section>.<key>=<value>`, keys **sorted ascending**
   (string order of the full `section.key`)
2. `base_keys:<count of pairs in base>`
3. `over_keys:<count of pairs in over>`
4. `merged:<count of keys after merge>`
5. `overrides:<count of over keys that either add a new key or change a value>`

## Notes / pitfalls

- Keep a current-section variable while scanning, like a state machine.
- `H(m,k)` tests presence; `G(m,k,def)` reads with default.
- `K(m)` then `Srt(...)` gives sorted keys.

## Expected stdout (exact)

```
log.file=app.log
log.level=debug
net.host=a
net.port=443
base_keys:3
over_keys:3
merged:4
overrides:3
```
