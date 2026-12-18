# FT Spec Card Protocol

One page. Turn a feature request into a **spec an FT program must satisfy**, then
implement one-shot from the card. Copy the template, fill every field. Two filled
examples follow.

## Template (copy me)

```markdown
# Spec Card: <name>
## 1. Request (verbatim)
<one or two sentences, the user's words>

## 2. Restated contract
- Input: <what data, its shape, its source (literal / file / Argv)>
- Output: <exact stdout lines; give 1 concrete example line verbatim>
- Errors: <what must NOT happen; what Guard covers>

## 3. Scope cuts (explicit)
- Will do: <bullet list>
- Will NOT do: <bullet list — I/O formats, edge cases deliberately excluded>

## 4. FT shape
- Functions: <F name(params) → what it returns>
- Main flow: <numbered steps in plain language>
- Pitfalls in play: <numbers from ft_docs/PITFALLS.md, e.g. 3, 8, 14>

## 5. Acceptance checks
- [ ] python -m ft check <file.ft> → ok
- [ ] python -m ft run <file.ft> → prints exactly: <line(s)>
- [ ] <task-specific check, e.g. "matches Python ref output byte-for-byte">

## 6. Result (fill after run)
First-try: PASS / FAIL — <cause if FAIL>
Final: PASS / FAIL
```

Rules: write §2–§4 **before** any code. Acceptance checks in §5 must be
mechanical (substring or exact stdout), never "looks right". Record §6 honestly;
a FAIL on first-try stays a FAIL.

---

## Filled example 1 — CSV score totals

# Spec Card: csv-agg
## 1. Request (verbatim)
"Given rows name,score like alice,10 … sum scores per name and print totals sorted."

## 2. Restated contract
- Input: literal list of `name,score` strings inside `main`.
- Output: one `name:total` line per name, A–Z order, then `total:grand`.
  Example line verbatim: `alice:13`
- Errors: none expected; scores are valid ints (no Guard needed).

## 3. Scope cuts (explicit)
- Will do: comma-split, sum by name, selection sort of keys, grand total.
- Will NOT do: file I/O, quoted CSV fields, float scores, tie ordering beyond name.

## 4. FT shape
- Functions: `skeys(d)` → sorted key list; `main` does the rest.
- Main flow: 1) accumulate `tot[name]+=score` 2) iterate `skeys(tot)` printing 3) print grand total.
- Pitfalls in play: 13 (dict keys via `K`), 8 (last-expr return), 18 (no index for).

## 5. Acceptance checks
- [ ] `python -m ft check ft_bench/med/m1_csv_agg.ft` → ok
- [ ] `python -m ft run` prints `alice:13`, `bob:7`, `carol:7`, `dave:4`, `total:31`
- [ ] Python reference prints identical stdout.

## 6. Result (fill after run)
First-try: PASS (med set m1)
Final: PASS

---

## Filled example 2 — Caesar cipher round-trip

# Spec Card: caesar
## 1. Request (verbatim)
"Caesar cipher: encode 'attack at dawn' shift 3, decode it back, brute-force the
encode-shift of 'khoor' that yields 'hello'."

## 2. Restated contract
- Input: literal strings; shifts are ints 0..25.
- Output: 4 lines — `encode:dwwdfn dw gdzq`, `decode:attack at dawn`,
  `roundtrip:ok`, `found:23`.
- Errors: non-letters pass through unchanged; never raise.

## 3. Scope cuts (explicit)
- Will do: case-preserving letter shift, `%26` wrap, brute force 0..25.
- Will NOT do: locale, multi-shift key word, punctuation tables.

## 4. FT shape
- Functions: `shc(c,sh)` → shifted char; `enc(s,sh)` → shifted string; `main` drives.
- Main flow: 1) `enc(pt,3)` 2) `enc(ct,23)` round-trip compare 3) loop `k=0..25`
  comparing `enc(ct,k)==target`.
- Pitfalls in play: 2 (T-statement not a return — use trailing local!), 14 (no
  leading `(`), 21 (`%` Python sign), 39 (`s[i]` is a 1-char string).

## 5. Acceptance checks
- [ ] `python -m ft check ft_bench/med2/m9_caesar.ft` → ok
- [ ] stdout contains `encode:dwwdfn dw gdzq`, `decode:attack at dawn`,
  `roundtrip:ok`, `found:23`
- [ ] FT stdout byte-identical to `ft_bench/med2/m9_caesar.py` stdout.

## 6. Result (fill after run)
First-try: FAIL — `F shc` returned via `T` branches → `encode:nullnullnull…`
  (pitfall 2); repair 2 hit pitfall 14 (leading-paren glue).
Final: PASS
