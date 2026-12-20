# t30_rank_stats — competition ranking + summary stats

Write an FT program (`F main()`) that ranks scores and prints summary stats.

## Contract

- Input (literal inside `main`):
  `rows = ["alice,90","bob,80","carol,90","dave,70","erin,80","frank,70"]`
  Each row is `name,score` with an integer score.
- **Competition ranking (1224)** on score **descending**: the first distinct
  score gets rank 1; when k people share a score they all get that rank and
  the next rank skips by k. **Within the same score keep input order.**
- Print the ranking lines first (one per person, best first):
  `<rank>:<name>:<score>`
- Then print, in this exact order:

  1. `top:<highest score>`
  2. `median:<median of the scores; for even n the average of the two middle
      values of the ascending sorted list — print via Sv so a whole number
      prints without a decimal tail>`
  3. `mean:<arithmetic mean, `Sm(scores)/Fv(n)`, printed via Sv>`
  4. `ge90:<count of scores >= 90>`
  5. `80_89:<count of scores in [80,90)>`
  6. `lt80:<count of scores < 80>`

## Notes / pitfalls

- To get distinct scores in descending order: sort a copy ascending with
  `Srt(scores)`, walk it backwards, and push a value only when it differs
  from the last pushed one.
- Rank advances by the size of each tied group: `rank = rank + count`.
- Keep `names` and `scores` as parallel lists in **input order**; do not rely
  on map iteration order for the printed lines.
- `Fv(n)` forces true division for the mean.

## Expected stdout (exact)

```
1:alice:90
1:carol:90
3:bob:80
3:erin:80
5:dave:70
5:frank:70
top:90
median:80
mean:80
ge90:2
80_89:2
lt80:2
```
