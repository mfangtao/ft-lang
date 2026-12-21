# FT CLI examples

Real, runnable command-line applications written in FT. They exercise the
parts of the language you need for tools: `Argv()`, file I/O, JSON
persistence, maps/lists, and `Exit` status codes.

## `todo.ft` — persistent todo CLI

A complete little tool: it stores state in `./todo.json`, survives corrupt
stores, and reports errors with meaningful exit codes.

```text
python -m ft run ft_examples/cli/todo.ft <command> [args]
```

| Command | Effect |
|---|---|
| `add <text>` | append a pending todo, print `added:<id>` |
| `list` | print `[ ] <id> <text>` / `[x] <id> <text>` |
| `done <id>` | mark a todo done |
| `rm <id>` | remove a todo |
| `stats` | print `total:` / `done:` / `pending:` |
| `clear` | drop every done todo |
| *(no args)* | usage |

Exit codes: `0` success, `1` target not found, `2` bad usage / bad id.

### Store format

`todo.json` is a plain JSON object, so it is easy to inspect or edit:

```json
{"items": [{"id": 1, "text": "write docs", "done": false}], "next": 2}
```

`load()` tolerates a missing file, a null body, malformed JSON, and a
schema that lost its `items`/`next` keys — any of those resets to a blank
store instead of crashing.

### What it demonstrates

- **`Argv()`** for subcommand dispatch, with `Exit(n)` for status codes.
- **`Guard(JsonP(raw), null)`** to keep a corrupt file from killing the run.
- **In-place map mutation** (`it["done"]=true` inside `V`) and rebuilding a
  list by filtering (`drop`), which is the idiomatic "edit a list" pattern.
- **`O` one-argument output** — every line is a single string built with
  `+` or `C`, never `O(a, b)`.

### Try it

```text
python -m ft run ft_examples/cli/todo.ft add "write docs"
python -m ft run ft_examples/cli/todo.ft add "add tests"
python -m ft run ft_examples/cli/todo.ft done 1
python -m ft run ft_examples/cli/todo.ft list
python -m ft run ft_examples/cli/todo.ft stats
python -m ft run ft_examples/cli/todo.ft clear
```

`ft_tests/test_cli_todo.py` drives this same contract as a regression suite.

## `inv.ft` — persistent inventory CLI

The second real-app form: a **map-keyed** store with numeric fields
(`qty` / `price`) and aggregation commands, instead of `todo.ft`'s
list-of-records with text + done. Same persistence recipe
(`Read`/`Write` + `Guard(JsonP)` + shape validation), different data shape.

```text
python -m ft run ft_examples/cli/inv.ft <command> [args]
```

| Command | Effect |
|---|---|
| `add <name> <qty> [price]` | add a new item (price defaults 0); print `added:<name> qty:<n>` |
| `list` | print `<name> qty=<n> price=<n>` sorted by name |
| `in <name> <qty>` | stock in (increase qty) |
| `out <name> <qty>` | stock out (decrease qty; `insufficient` if short) |
| `low [threshold]` | items with `qty < threshold` (default 5) + `low_count:` |
| `value` | total inventory value (`sum qty*price`) |
| `rm <name>` | remove an item |
| `stats` | print `items:` / `units:` / `value:` |
| *(no args)* | usage |

Exit codes: `0` success, `1` target not found / already exists / insufficient,
`2` bad usage / bad number.

### Store format

`inv.json` is keyed by item name — a natural shape for lookups, and a
different one from `todo.json`'s list:

```json
{"v": 1, "items": {"apple": {"qty": 5, "price": 2.5}, "banana": {"qty": 2, "price": 1.5}}}
```

`load()` never trusts disk: missing file, null body, malformed JSON, a
non-map `items`, or **any item that is not a map with numeric `qty` and
`price`** all reset to a blank store. (`JsonS` prints `3.0` as `3`, so the
item check accepts both `"n"` and `"f"` for those fields.)

### What it demonstrates

- **Map-keyed JSON store** — `H`/`D`/`items[name]=…` instead of list push/filter.
- **Numeric fields and aggregation** — `value`/`stats` walk the map and fold
  `qty*price`; `low` is a threshold filter over the same walk.
- **Per-item shape validation** — `okItem` checks each entry, not just the
  top-level keys, so a single corrupt item blanks the store deliberately.
- **`Argv()` + `Exit(n)`** — same dispatch/status-code pattern as `todo.ft`.

### Try it

```text
python -m ft run ft_examples/cli/inv.ft add apple 5 2.5
python -m ft run ft_examples/cli/inv.ft add banana 2 1.5
python -m ft run ft_examples/cli/inv.ft list
python -m ft run ft_examples/cli/inv.ft in apple 3
python -m ft run ft_examples/cli/inv.ft out banana 1
python -m ft run ft_examples/cli/inv.ft low 3
python -m ft run ft_examples/cli/inv.ft value
python -m ft run ft_examples/cli/inv.ft stats
```

`ft_tests/test_cli_inv.py` drives this same contract as a regression suite
(8 cases: roundtrip, stock in/out, low/value/stats, rm, store shape, error
paths, corrupt-store recovery, per-item shape fallback).

## `notes.ft` — notes with tags CLI

The third real-app form: **nested per-note tag lists**, membership filter
(`list <tag>`), and tag-frequency aggregation (`tags` / `stats`). Same
persistence recipe as todo/inv, different data shape (list of records that
each hold a sub-list).

```text
python -m ft run ft_examples/cli/notes.ft <command> [args]
```

| Command | Effect |
|---|---|
| `add <text> [tags]` | append a note; optional comma-separated tags; print `added:<id> tags:<joined>` |
| `list [tag]` | print `<id> [tags] <text>` (filter by tag when given) |
| `tag <id> <tag>` | attach a tag (error if already present) |
| `untag <id> <tag>` | detach a tag (error if absent) |
| `rm <id>` | remove a note |
| `tags` | unique tags with counts, sorted by tag name |
| `stats` | print `total:` / `tagged:` / `tags:` |
| *(no args)* | usage |

Exit codes: `0` success, `1` target not found / already tagged / no such tag,
`2` bad usage / bad id / empty tag.

### Store format

`notes.json` keeps a `next` id counter and a list of notes, each with its own
`tags` sub-list:

```json
{"v": 1, "next": 2, "notes": [{"id": 1, "text": "write docs", "tags": ["work"]}]}
```

`load()` never trusts disk: missing file, null body, malformed JSON, wrong
top-level types, or **any note that fails `okNote`** (map + numeric `id` +
string `text` + list-of-string `tags`) resets to a blank store.

### What it demonstrates

- **Nested list field** — `tags` lives inside each record; `Cn` tests
  membership; rebuild-on-untag uses the same filter pattern as todo's `drop`.
- **Tag frequency fold** — `tags`/`stats` walk every note's tag list and fold
  counts into a map, then `Srt(K(...))` for stable output order.
- **Optional CLI args** — `add`/`list` take trailing optional arguments with
  length checks (`Z(a)>2`) instead of requiring them.
- **Same dispatch recipe** — `Argv()` + `Guard(JsonP)` + `Exit(n)` as the
  other two forms.

### Try it

```text
python -m ft run ft_examples/cli/notes.ft add "write docs" work,urgent
python -m ft run ft_examples/cli/notes.ft add "buy milk" home
python -m ft run ft_examples/cli/notes.ft list work
python -m ft run ft_examples/cli/notes.ft tag 2 errand
python -m ft run ft_examples/cli/notes.ft untag 1 urgent
python -m ft run ft_examples/cli/notes.ft tags
python -m ft run ft_examples/cli/notes.ft stats
```

`ft_tests/test_cli_notes.py` drives this same contract as a regression suite
(9 cases: roundtrip+tags, list filter, tag/untag, rm/empty, tags/stats
aggregation, store shape, error paths, corrupt recovery, bad-note shape).

## `logs.ft` — log rotation CLI

The fourth real-app form: **plain-text file I/O** instead of a JSON store.
Lines live in `app.log`; rotation shifts them through numbered files
`app.log.1` … `app.log.3` (the oldest generation is dropped by overwrite),
using only `Read` / `App` / `Lines` / `Exist` — no `JsonP`/`JsonS` at all.

```text
python -m ft run ft_examples/cli/logs.ft <command> [args]
```

| Command | Effect |
|---|---|
| `log <text>` | append a line to `app.log`; print `logged:<lines>` |
| `show [n]` | print current lines, or rotated file `app.log.n` (n = 1..3) |
| `lines` | print `lines:<n>` for the current log |
| `rotate` | shift `.2→.3` (old `.3` dropped) `.1→.2` `app.log→.1`, truncate; `rotated:1`, or `rotated:0` when empty |
| `auto [max]` | rotate only when lines ≥ max (default 50); `rotated:1`/`rotated:0` |
| `stats` | print `lines:` / `bytes:` / `rotations:` / `stored:` |
| *(no args)* | usage |

Exit codes: `0` success, `1` missing rotation file (`show n`), `2` bad
usage / bad number.

### File layout

```text
app.log       current lines, one per line, always newline-terminated
app.log.1     previous generation
app.log.2     generation before that
app.log.3     oldest kept generation (KEEP = 3)
```

`log` never trusts disk either: a hand-edited `app.log` without a trailing
newline gets one appended before the new line, so lines never glue together.
`rotate` on a zero-line log is a no-op (`rotated:0`) and creates no files.

### What it demonstrates

- **Plain-text I/O** — `App(path, text)` appends, `Lines(content)` splits on
  newlines, `Exist`/`Read` probe files; the text counterpart of the JSON
  store recipe in todo/inv/notes.
- **Numbered-file rotation without a delete primitive** — shift by copying
  `app.log.i → app.log.i+1` from the top down, then truncate the current
  file; the oldest generation disappears because it is overwritten.
- **Threshold policy (`auto`)** — same rotate logic behind a line-count
  guard, the shape of a real logrotate config.
- **Derived stats** — `rotations` is an `Exist` probe over the numbered
  files; `stored` folds line counts across current + rotated files.

### Try it

```text
python -m ft run ft_examples/cli/logs.ft log "boot"
python -m ft run ft_examples/cli/logs.ft log "listening on :8080"
python -m ft run ft_examples/cli/logs.ft show
python -m ft run ft_examples/cli/logs.ft rotate
python -m ft run ft_examples/cli/logs.ft show 1
python -m ft run ft_examples/cli/logs.ft auto 1
python -m ft run ft_examples/cli/logs.ft stats
```

`ft_tests/test_cli_logs.py` drives this same contract as a regression suite
(10 cases: roundtrip, append order, missing-newline append, 4-generation
rotate/drop, empty no-op, auto threshold, show error paths, stats counts,
error paths/exit codes, raw file layout).

## `wc.ft` — word-frequency corpus CLI

The fifth real-app form: a **derived frequency map** over an append-only
plain-text corpus. State is just `corpus.txt` (one line per `add`); every
query re-tokenizes and folds counts on demand — nothing frequency-shaped
is ever persisted. One-shot sibling (flags, no state):
`examples/wordtool/wordtool.ft`.

```text
python -m ft run ft_examples/cli/wc.ft <command> [args]
```

| Command | Effect |
|---|---|
| `add <text>` | append a line to `corpus.txt`; print `added:<lines>` |
| `count <word>` | case-insensitive frequency; print `<word>:<n>`; exit 1 when 0 |
| `top [n]` | top n words by count (desc), ties alphabetical (default 10) |
| `uniq` | distinct word count (`uniq:<n>`) |
| `stats` | print `lines:` / `words:` / `uniq:` |
| *(no args)* | usage |

Exit codes: `0` success, `1` word not found, `2` bad usage / bad number.

### Corpus format

`corpus.txt` is plain text — one appended line per `add`, always
newline-terminated (a hand-edited file without a trailing newline gets
one appended first, same recipe as `logs.ft`):

```text
the cat sat
the dog sat
```

The tokenizer lowercases, blanks out punctuation (`, . ! ? ; : ' " ( )
[ ] - /` and tab), splits on whitespace, and drops empty tokens — so
`Hello, world! hello.` counts `hello:2 world:1`. `count` runs the same
tokenizer over the query, so `count hello.` works too.

### What it demonstrates

- **Derived map, not stored state** — `freqs()` rebuilds the count map
  from `corpus.txt` on every query: tokenize → fold (`G(d,w,0)+1`) →
  rank. The store stays trivially inspectable text.
- **Two-key top-N ranking** — `Srt(K(d))` then stable `SrtK(...,0-count)`
  yields count-descending with alphabetical tie-break, the same recipe as
  cookbook `19_freq_sort.ft`.
- **Case-insensitive queries** — `Lwr` + punctuation blanking applied
  uniformly to corpus lines and the `count` argument.
- **Same dispatch recipe** — `Argv()` + `Exit(n)` + the missing-newline
  append guard as the other four forms.

### Try it

```text
python -m ft run ft_examples/cli/wc.ft add "the cat sat"
python -m ft run ft_examples/cli/wc.ft add "the dog sat"
python -m ft run ft_examples/cli/wc.ft stats
python -m ft run ft_examples/cli/wc.ft count the
python -m ft run ft_examples/cli/wc.ft top 5
python -m ft run ft_examples/cli/wc.ft uniq
```

`ft_tests/test_cli_wc.py` drives this same contract as a regression suite
(11 cases: roundtrip+stats, case-insensitive count, punctuation
tokenization, top ordering/tie-break, top clamp, top bad-n paths, empty
corpus paths, missing-newline append, uniq, error paths/exit codes, raw
file layout).
