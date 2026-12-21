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
