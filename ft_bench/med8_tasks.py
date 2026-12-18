"""Medium generation benchmark v8 task set (comprehensive: parse-safe maps + float + files + return/T).

Protocol: one-shot FT then Python reference, both complete before first run.
Features exercised: map-literal-in-T-header (L8-safe), bind-before-block maps,
float mean/Round-half-away, Write/Read/Lines file round-trip, JsonS/JsonP,
T-tail chains, early `return`, Guard fallbacks, G/H/S map ops.

Each task: id, prompt, checks (whitespace-insensitive substring match against stdout).
Solutions live in ft_bench/med8/<id>.{ft,py}.
"""
from __future__ import annotations

TASKS = [
    {
        "id": "m33_mapclass",
        "prompt": (
            "Word frequency + T-tail classification over a fixed sentence (parse-safe "
            "maps + return/T). text = \"the cat and the hat and the dog\". "
            "words = Sp(text,\" \"); freq map built with S(freq,w,G(freq,w,0)+1) "
            "inside V w words (bind freq={} before the block, L8-safe). "
            "F cls(n) is a T-tail chain: n<=1 -> \"once\", n==2 -> \"twice\", else \"many\". "
            "F find_w(d,w) uses early return: T H(d,w){return d[w]} then return 0. "
            "Include both parse-safe map shapes: "
            "T G({\"x\":1},\"x\",0)>0{O(\"lit:ok\")}:{O(\"lit:no\")} and "
            "V x [{\"a\":1}]{O(\"pair:\"+Sv(G(x,\"a\",0)))}. "
            "Print: freq_the:3 freq_and:2 freq_cat:1 freq_hat:1 freq_dog:1 "
            "(label:value per line via O); cls_big:cls(3); cls_two:cls(2); "
            "cls_one:cls(1); find_hat:find_w(freq,\"hat\"); find_zz:find_w(freq,\"zz\"); "
            "the lit/pair lines above; n_words:count; n_uniq:uniq keys; "
            "top:<name> where name is the alphabetically-first key among max-count "
            "words (use Srt(K(freq)) walk, T freq[k]>bc update)."
        ),
        "checks": [
            "freq_the:3",
            "freq_and:2",
            "freq_cat:1",
            "freq_hat:1",
            "freq_dog:1",
            "cls_big:many",
            "cls_two:twice",
            "cls_one:once",
            "find_hat:1",
            "find_zz:0",
            "lit:ok",
            "pair:1",
            "n_words:8",
            "n_uniq:5",
            "top:the",
        ],
    },
    {
        "id": "m34_floatlog",
        "prompt": (
            "Sensor log through a file with float stats + Round half-away (float + "
            "files + return/T). rows = [\"s1 2.0\",\"s1 4.0\",\"s2 1.0\",\"s2 3.0\"]; "
            "Write(path, J(rows, Ch(10))) to _m34_log.txt with path=\"_m34_log.txt\"; "
            "got=Lines(Read(path)); each row splits on \" \": k=f[0], v=Fv(f[1]). "
            "Per-key sums/counts in maps via S(...,G(...,0.0)+v) (bind maps before "
            "the V block). mean_s1=(2.0+4.0)/2=3.0 prints as 3; mean_s2=2.0 prints as 2; "
            "grand=(sum of all 4 values)/4=2.5 prints as 2.5 (Sv short float form). "
            "Print round_half:Sv(Round(2.5)) (=3, half-away-from-zero), "
            "round_1_5:Sv(Round(1.5)) (=2), round_2_4:Sv(Round(2.4)) (=2), "
            "floor:Sv(Floor(2.7)) (=2), ceil:Sv(Ceil(2.1)) (=3). "
            "ymean:Y(grand) (=f) and yn:Y(count) (=n). "
            "snap={\"grand\":grand,\"n\":4}; Write(\"_m34_snap.json\",JsonS(snap)); "
            "b=JsonP(Read(\"_m34_snap.json\")); print rt:ok if "
            "b[\"n\"]==4&&b[\"grand\"]==grand else rt:no. n_rows:Z(got). "
            "Labels exactly: s1: s2: grand: round_half: round_1_5: round_2_4: "
            "floor: ceil: ymean: yn: rt: n_rows: (label:value per O line)."
        ),
        "checks": [
            "s1:3",
            "s2:2",
            "grand:2.5",
            "round_half:3",
            "round_1_5:2",
            "round_2_4:2",
            "floor:2",
            "ceil:3",
            "ymean:f",
            "yn:n",
            "rt:ok",
            "n_rows:4",
        ],
    },
    {
        "id": "m35_orders",
        "prompt": (
            "Order book through a file with Guard parsing + early-return bands "
            "(maps + files + return/T). rows = [\"1,10,book\",\"2,5,food\",\"3,20,book\","
            "\"4,7,food\",\"5,3,misc\"]; Write(\"_m35_orders.txt\", J(rows, Ch(10))); "
            "got=Lines(Read(\"_m35_orders.txt\")); each row Sp(r,\",\"): id=f[0], "
            "amt=Guard(Iv(f[1]),0), tag=f[2]. by_tag map via S(by_tag,tg,G(by_tag,tg,0)+amt) "
            "(bind by_tag={} before the V block). F band(n) early-return: "
            "T n>=15{return \"hi\"} T n>=5{return \"mid\"} return \"lo\". "
            "Print book:30 food:12 misc:3 grand:45 n:5 (label:value per O line), "
            "band_hi:band(20), band_mid:band(7), band_lo:band(3), "
            "guard:Sv(Guard(Iv(\"zz\"),0)) (=0), top:<tag> = alphabetically-first tag "
            "among max-amount tags via Srt(K(by_tag)) walk with T by_tag[k]>bv update."
        ),
        "checks": [
            "book:30",
            "food:12",
            "misc:3",
            "grand:45",
            "n:5",
            "band_hi:hi",
            "band_mid:mid",
            "band_lo:lo",
            "guard:0",
            "top:book",
        ],
    },
]
