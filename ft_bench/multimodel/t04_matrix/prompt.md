# t04_matrix — 2D sums, diagonals, transpose

Write an FT program (`F main()`) that works a fixed 3x3 integer matrix.

## Contract

- Input (literal inside `main`): `grid = [[1,2,3],[4,5,6],[7,8,9]]`
- Print, **in this exact order**:

  1. `row0:<sum of grid[0]>` then `row1:...` `row2:...`
  2. `col0:<sum of column 0>` then `col1:...` `col2:...`
  3. `diag:<grid[0][0]+grid[1][1]+grid[2][2]>`
  4. `anti:<grid[0][2]+grid[1][1]+grid[2][0]>`
  5. `total:<sum of every cell>`
  6. `trow0:<transpose row 0, comma-joined>` then `trow1:...` `trow2:...`
     (transpose row 0 is `1,4,7`)

## Notes / pitfalls you must handle

- Nested lists: `grid[i][j]` indexing; `Z(grid)` is row count, `Z(grid[0])`
  is column count.
- `J(xs,",")` joins a list of numbers into `1,4,7`.
- Build the transpose with `P` into new lists.

## Expected stdout (exact)

```
row0:6
row1:15
row2:24
col0:12
col1:15
col2:18
diag:15
anti:15
total:45
trow0:1,4,7
trow1:2,5,8
trow2:3,6,9
```
