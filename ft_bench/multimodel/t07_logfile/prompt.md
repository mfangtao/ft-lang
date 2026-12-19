# t07_logfile — file round-trip log parse

Write an FT program (`F main()`) that writes a log to a file, reads it back,
and summarises it.

## Contract

- Input (literal inside `main`):
  `rows = ["INFO boot","WARN slow disk","INFO ready","ERROR disk full","WARN retry","ERROR timeout"]`
- `path = "_mm07.log"`. Write the rows joined with `"\n"` (`J(rows, Ch(10))`),
  then read the file back with `Lines(Read(path))`.
- Each row splits on `" "`: first token is the level, the rest joined back
  with `" "` is the message (messages may contain spaces).
- Print, **in this exact order**:

  1. `n_lines:<number of lines read back>`
  2. `count_INFO:<count>`, `count_WARN:<count>`, `count_ERROR:<count>`
  3. For each WARN message **in file order**: `warn:<msg>`
  4. For each ERROR message **in file order**: `error:<msg>`
  5. `first:<first full row>`
  6. `last:<last full row>`

## Notes / pitfalls you must handle

- `Lines` splits on `\n` and strips one trailing `\r`; a trailing `\n` does not
  create a final empty line.
- `Sp(row," ")` then `J(Sl(parts,1)," ")` rebuilds a spaced message.
- `Sl(xs,a)` slices from `a` to the end (end-exclusive range).

## Expected stdout (exact)

```
n_lines:6
count_INFO:2
count_WARN:2
count_ERROR:2
warn:slow disk
warn:retry
error:disk full
error:timeout
first:INFO boot
last:ERROR timeout
```
