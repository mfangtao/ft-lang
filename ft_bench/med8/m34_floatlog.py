"""m34_floatlog Python reference (file round-trip + float stats + Round half-away)."""
import json
import math


def f2s(x):
    if isinstance(x, float) and x == int(x):
        return str(int(x))
    return str(x)


def jconv(o):
    if isinstance(o, float) and o == int(o):
        return int(o)
    if isinstance(o, dict):
        return {k: jconv(v) for k, v in o.items()}
    if isinstance(o, list):
        return [jconv(v) for v in o]
    return o


def ft_json_s(o):
    return json.dumps(jconv(o), sort_keys=True, separators=(",", ":"))


def ft_round(x):
    return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)


def main():
    rows = ["s1 2.0", "s1 4.0", "s2 1.0", "s2 3.0"]
    path = "_m34_log.txt"
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(rows))
    with open(path, encoding="utf-8", newline="") as f:
        got = f.read().split("\n")
    sums = {}
    cnts = {}
    total = 0.0
    count = 0
    for r in got:
        fields = r.split(" ")
        k = fields[0]
        v = float(fields[1])
        cnts[k] = cnts.get(k, 0) + 1
        sums[k] = sums.get(k, 0.0) + v
        total = total + v
        count = count + 1
    mean_s1 = sums["s1"] / cnts["s1"]
    mean_s2 = sums["s2"] / cnts["s2"]
    grand = total / count
    print("s1:" + f2s(mean_s1))
    print("s2:" + f2s(mean_s2))
    print("grand:" + f2s(grand))
    print("round_half:" + f2s(ft_round(2.5)))
    print("round_1_5:" + f2s(ft_round(1.5)))
    print("round_2_4:" + f2s(ft_round(2.4)))
    print("floor:" + f2s(math.floor(2.7)))
    print("ceil:" + f2s(math.ceil(2.1)))
    print("ymean:" + ("f" if isinstance(grand, float) else "n"))
    print("yn:" + ("f" if isinstance(count, float) else "n"))
    snap = {"grand": grand, "n": 4}
    with open("_m34_snap.json", "w", encoding="utf-8", newline="") as f:
        f.write(ft_json_s(snap))
    with open("_m34_snap.json", encoding="utf-8", newline="") as f:
        b = json.loads(f.read())
    if b["n"] == 4 and b["grand"] == grand:
        print("rt:ok")
    else:
        print("rt:no")
    print("n_rows:" + f2s(len(got)))


if __name__ == "__main__":
    main()
