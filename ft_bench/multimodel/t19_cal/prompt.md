# t19_cal — leap years, day-of-week, date arithmetic

Write an FT program (`F main()`) with small calendar helpers (proleptic
Gregorian, no timezones).

## Contract

- `F isleap(y)` — true if `y` is a leap year (`%400==0`, else `%100==0` false,
  else `%4==0`).
- `F dfc(y,m,d)` — days since 1970-01-01 (that date is 0; 1970-01-02 is 1).
  Use the era/civil algorithm with **floor** division (FT `/` on ints is
  Python `//`, which is what the algorithm wants):
  `y2=y-(m<=2?1:0)  era=y2/400  yoe=y2-era*400  mp=m>2?m-3:m+9`
  `doy=(153*mp+2)/5+d-1  doe=yoe*365+yoe/4-yoe/100+doy`
  `dfc=era*146097+doe-719468`
- `F cfd(z)` — inverse: returns `[y,m,d]` for a day number.
  `z=z+719468  era=z/146097  doe=z-era*146097`
  `yoe=(doe-doe/1460+doe/36524-doe/146096)/365  y=yoe+era*400`
  `doy=doe-(365*yoe+yoe/4-yoe/100)  mp=(5*doy+2)/153`
  `d=doy-(153*mp+2)/5+1  m=mp<10?mp+3:mp-9  y=y+(m<=2?1:0)`
- `F downame(z)` — weekday of day number z, `Mon`..`Sun` (1970-01-01 is `Thu`).
- In `main`, print **in this exact order**:

  1. `leap_2024:true` / `leap_1900:false` / `leap_2000:true` (branch on
     `isleap`, print the literal word)
  2. `dow_2026_12_20:<weekday name>`
  3. `days_2026:<dfc(2026,12,20)-dfc(2026,1,1)>`
  4. `plus_100:<date exactly 100 days after 2026-12-20 as YYYY-MM-DD>`
  5. `dow_plus_100:<weekday name of that date>`

## Notes / pitfalls you must handle

- int `/` is **floor** div (`(0-7)/2`→`-4`) — exactly what the algorithm needs;
  do **not** switch to floats.
- Zero-pad month/day manually: `F p2(n)=n<10?"0"+Sv(n):Sv(n)`.
- A bare list literal statement (`[y,m,d]`) does not parse — write
  `return [y,m,d]` or assign it first.
- `T isleap(y){O("leap_x:true")}:{O("leap_x:false")}` prints the literal word
  (`Sv(bool)` also works, but be consistent).

## Expected stdout (exact)

```
leap_2024:true
leap_1900:false
leap_2000:true
dow_2026_12_20:Sun
days_2026:353
plus_100:2027-03-30
dow_plus_100:Tue
```
