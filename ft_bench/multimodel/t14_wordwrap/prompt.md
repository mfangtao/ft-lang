# t14_wordwrap — greedy word wrap at width 8

Write an FT program (`F main()`) that greedily word-wraps a sentence.

## Contract

- Input (literal inside `main`):
  `words = Sp("the quick brown fox jumps over the lazy dog"," ")`
  and wrap width `w = 8`.
- Greedy rule: append the next word to the current line if
  `Z(cur)+1+Z(word) <= w` (single space counts); otherwise close the line
  and start a new one with the word.
- Print, **in this exact order**:

  1. `n_lines:<number of wrapped lines>`
  2. For each line, 1-based: `L<i>:<line text>`
  3. `max_width:<length of the longest line>`
  4. `widest:<first line whose length equals max_width>`

## Notes / pitfalls you must handle

- Nested `T cond{...}:{...}` (else block may contain another `T`).
- Remember the final open line after the loop.
- `P(xs,x)` pushes. `Z(s)` counts characters.
- Comparing `Z(l)==ml` needs `&&` for the "first only" tie-break:
  `T Z(l)==ml&&wide==""{wide=l}`.

## Expected stdout (exact)

```
n_lines:7
L1:the
L2:quick
L3:brown
L4:fox
L5:jumps
L6:over the
L7:lazy dog
max_width:8
widest:over the
```
