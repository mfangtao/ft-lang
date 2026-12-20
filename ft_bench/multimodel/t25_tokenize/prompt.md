# t25_tokenize — arithmetic expression tokenizer (state machine)

Write an FT program (`F main()`) that tokenizes an arithmetic expression string.

## Contract

- Input (literal inside `main`): `expr = "3 + 42 * (7 - 1)"`.
- Token types:
  - `num` — one or more digits (accumulated across consecutive digit chars)
  - `op` — one of `+ - * /`
  - `lparen` — `(`
  - `rparen` — `)`
- Spaces separate tokens but produce no token themselves.
- Print, **in this exact order**:

  1. one line per token: `t<index>:<type>:<token_text>` (index from 0)
  2. `count:<number of tokens>`

## Notes / pitfalls

- This is a **state machine**: accumulate digits into `cur`; flush `cur` when
  a non-digit is encountered. Operators and parens are single-char tokens —
  flush any pending number first, then emit the operator/paren token.
- Flush `cur` at end-of-input too (the last token may be a number).
- `Z(s)` is length. `~i<n{…}` is a while loop. `T cond{…}:{…}` is if/else.
- Classification: `(` → lparen, `)` → rparen, `+ - * /` → op, else → num.

## Expected stdout (exact)

```
t0:num:3
t1:op:+
t2:num:42
t3:op:*
t4:lparen:(
t5:num:7
t6:op:-
t7:num:1
t8:rparen:)
count:9
```
