# t17_grid_reach — BFS flood fill over a char grid

Write an FT program (`F main()`) that explores a 6x6 maze with BFS.

## Contract

- Input (literal inside `main`):
  `grid = ["S..#..",".#.#..",".#....","..##..",".....#","#....."]`
  Rows are strings; `#` is a wall, `.` is open, `S` at (0,0) is the open
  start cell. Move 4-directionally (no diagonals).
- BFS from row 0, col 0. A cell's distance is the number of moves from start
  (start = 0).
- Print, **in this exact order**:

  1. `reach:<number of cells reachable from start>` (start counts)
  2. `max_dist:<largest distance among reachable cells>`
  3. `open:<number of non-wall cells in the whole grid>`
  4. `walls:<number of # cells>`
  5. `unreach:<open cells not reachable>`

## Notes / pitfalls you must handle

- Grid char: `grid[r][c]` is a 1-char string. `rows=Z(grid)`, `cols=Z(grid[0])`.
- Queue-of-pairs works: `q=[[0,0]]`, pop front with `q=Sl(q,1)`, push with
  `P(q,[nr,nc])`.
- Visit map keyed by `"r,c"` strings: `H(vis,k)` presence, `S(vis,k,true)`.
- In-bounds test uses `&&`: `T nr>=0&&nr<rows&&nc>=0&&nc<cols{...}`.
- A bare list literal statement (`[y,m,d]`) does not parse — but list
  **expressions** in assignments, calls and `V` position are fine
  (`q=[[0,0]]`, `V mv [[-1,0],[1,0]]{...}`).

## Expected stdout (exact)

```
reach:28
max_dist:10
open:28
walls:8
unreach:0
```
