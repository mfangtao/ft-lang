# t09_gradebook — averages, letter grades, honor roll

Write an FT program (`F main()`) that grades a fixed class list.

## Contract

- Input (literal inside `main`):
  `students = [["alice",88,89],["bob",70,74],["cara",90,90],["dan",64,65],["eve",84,86]]`
  Each entry is `[name, score1, score2]`.
- `avg = (score1+score2)/2` — **TRUE division** (FT `/` on two ints is floor
  div; you must get `88.5`, not `88`).
- Letter grade from `avg`, first match wins:
  `avg>=90`→`A`, `>=80`→`B`, `>=70`→`C`, `>=60`→`D`, else `F`.
- Print, **in this exact order**:

  1. For each student **in input order**: `<name>:<avg>:<letter>`
  2. For each student with `avg>=85`, **in A–Z name order**: `honor:<name>`
  3. `count_A:<n>`, `count_B:...`, `count_C:...`, `count_D:...`, `count_F:...`
  4. `class_avg:<mean of all averages, TRUE division>`
  5. `top:<name with the greatest avg; ties break to A–Z first>`

## Notes / pitfalls you must handle

- `/2` on ints floors — use `/2.0` or `Fv(...)`.
- Floats print short: `Sv(88.5)` is `88.5`, `Sv(72.0)` is `72`.
- A T-tail chain (`T ...{A}:{T ...{B}:{...}}`) is a clean way to pick the letter.
- Honor roll must be sorted by name; collect then `Srt`.

## Expected stdout (exact)

```
alice:88.5:B
bob:72:C
cara:90:A
dan:64.5:D
eve:85:B
honor:alice
honor:cara
honor:eve
count_A:1
count_B:2
count_C:1
count_D:1
count_F:0
class_avg:80
top:cara
```
