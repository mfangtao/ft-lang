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
