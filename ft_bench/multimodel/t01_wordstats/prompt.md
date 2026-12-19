# t01_wordstats — word frequency, longest/shortest, avg length

Write an FT program (`F main()`) that analyses a fixed sentence.

## Contract

- Input (literal inside `main`): `text = "red green blue red yellow"`
- `words = Sp(text," ")`
- Build a frequency map `freq` over the words (count of each word).
- Print, **in this exact order**, one line each via `O`:

  1. For each key in **sorted (A–Z) key order**, `freq_<word>:<count>`
     (e.g. `freq_red:2`).
  2. `n_words:<total word count>`
  3. `n_uniq:<number of distinct words>`
  4. `longest:<word with the greatest Z(w); ties break to A–Z first>`
  5. `shortest:<word with the least Z(w); ties break to A–Z first>`
  6. `top:<word with the greatest freq; ties break to A–Z first>`
  7. `avg_len:<total characters across all words / n_words, TRUE division>`

## Notes / pitfalls you must handle

- `/` on two ints is **floor** division in FT. `avg_len` must be real
  division (e.g. `total/Fv(n)` or `total/2.0` style). The expected value
  is `4.2` (21 chars / 5 words).
- Floats print short: `Sv(4.2)` is `4.2`, `Sv(4.0)` is `4`.
- Map key presence: use `G(d,k,def)` when accumulating.
- Sort keys with `Srt(K(freq))` for deterministic output.

## Expected stdout (exact)

```
freq_blue:1
freq_green:1
freq_red:2
freq_yellow:1
n_words:5
n_uniq:4
longest:yellow
shortest:red
top:red
avg_len:4.2
```
