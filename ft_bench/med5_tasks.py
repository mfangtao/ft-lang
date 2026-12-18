"""Medium generation benchmark v5 task set (float boxing + type-strict maps + files).

Protocol: one-shot FT then Python reference, both complete before first run.
Features exercised: float boxing (Y/Fv/true-div), type-strict map keys (1≠"1"),
Read/Write/App/Exist/JsonP/JsonS file round-trips.

Each task: id, prompt, checks (whitespace-insensitive substring match against stdout).
Solutions live in ft_bench/med5/<id>.{ft,py}.
"""
from __future__ import annotations

TASKS = [
    {
        "id": "m24_sensorstats",
        "prompt": (
            "Sensor batch stats with float boxing + type-strict maps + files. "
            'Write rows ["a 1.0","a 3.0","b 2.0","b 4.0","c 6.0"] to a text file '
            "(J + Ch(10)), read back with Lines. Build cnt/sum maps keyed by the "
            "sensor NAME (string keys). Per sensor print avg_<name>:<float mean>. "
            "overall mean = total_sum/total_n (true division). Print mean:<float>, "
            "ym:<Y(mean)>, yn:<Y(total_n)>, round/floor/ceil of mean. "
            "Type-strict demo map ids: {1:'one', '1':'str1'} — print idn:G(ids,1), "
            "ids:G(ids,'1'), idz:Z(ids). Write JSON snap {mean,n} with JsonS, read "
            "back with JsonP, print rt:<json> and ok:yes|no on field equality. "
            "Use Read/Write/Lines/Fv/Y/G/H/S/K/Srt/Round/Floor/Ceil/JsonS/JsonP."
        ),
        "checks": [
            "avg_a:2",
            "avg_b:3",
            "avg_c:6",
            "mean:3.2",
            "ym:f",
            "yn:n",
            "round:3",
            "floor:3",
            "ceil:4",
            "idn:one",
            "ids:str1",
            "idz:2",
            'rt:{"mean":3.2,"n":5}',
            "ok:yes",
        ],
    },
    {
        "id": "m25_cartmix",
        "prompt": (
            "Cart with type-strict price maps + float totals + file round-trip. "
            'price_id (int keys): {10:2.5, 20:0.75, 30:1.25}; price_nm (string '
            'keys): {"pen":2.5,"pad":0.75,"clip":1.25}. Cart lines are '
            '"0 <id> <qty>" (int-key lookup) or "1 <name> <qty>" (string-key), '
            "written to a file then read back. For each line total=price*qty "
            "(float*int → float). Print each as line<i>:<total> with i 0-based in "
            "cart order. grand=sum of line totals, disc=grand/4.0, pay=grand-disc. "
            "Print grand/disc/pay as floats. Type-strict misses: "
            'G(price_id,"10",-1) must be -1, G(price_id,10,-1)=2.5, '
            'H(price_nm,"pen")=true, H(price_nm,10)=false — print '
            "mix:<those four as yes/no or values> style lines: "
            "st1:-1 st2:2.5 st3:yes st4:no. Write pay to JSON file and re-read; "
            "print rt:ok when the parsed pay equals the computed pay. "
            "Use Read/Write/Sp/Fv/Iv/Y/G/H/Srt/K/JsonS/JsonP/Guard."
        ),
        "checks": [
            "line0:5",
            "line1:3",
            "line2:2.25",
            "line3:2.5",
            "line4:1.25",
            "grand:14",
            "disc:3.5",
            "pay:10.5",
            "st1:-1",
            "st2:2.5",
            "st3:yes",
            "st4:no",
            "rt:ok",
        ],
    },
    {
        "id": "m26_pricelog",
        "prompt": (
            "Price-tick log with float deltas + per-ticker maps + file snapshot. "
            'Write ticks ["AAPL 1.5","AAPL 2.5","MSFT 4.0","MSFT 6.0","GOOG 10.0"] '
            "to a file (J+Ch(10)), read with Lines. "
            "For each ticker keep first/last/n/sum. Print for each ticker (sorted "
            "name order) one line "
            "<name>:first=<Fv> last=<Fv> n=<int> mean=<float> "
            "delta:<float last-first>. Then all:<mean of every tick>, "
            "ym:<Y of that mean>, ymax:<Y of max last>, nmax:<Z of last-map>. "
            "Type-strict: numeric key map nm={1:'AAPL'}; print "
            "kn:<G(nm,1)> ks:<G(nm,'1',\"miss\")>. Append a trailer line to the "
            "file with App, re-read with Lines, print rows:<Z>. Write JSON "
            "snapshot {ticker:last} via JsonS (keys sorted), read back, print "
            "snap:<json>. Use Read/Write/App/Lines/Fv/Y/G/H/K/Srt/JsonS/JsonP."
        ),
        "checks": [
            "AAPL:first=1.5 last=2.5 n=2 mean=2 delta=1",
            "GOOG:first=10 last=10 n=1 mean=10 delta=0",
            "MSFT:first=4 last=6 n=2 mean=5 delta=2",
            "all:4.8",
            "ym:f",
            "ymax:f",
            "nmax:3",
            "kn:AAPL",
            "ks:miss",
            "rows:6",
            'snap:{"AAPL":2.5,"GOOG":10,"MSFT":6}',
        ],
    },
]
