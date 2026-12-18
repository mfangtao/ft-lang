"""m24_sensorstats Python reference (float boxing + type-strict maps + files)."""
import json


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


def nm(row):
    return row.split(" ")[0]


def vl(row):
    return float(row.split(" ")[1])


def main():
    rows = ["a 1.0", "a 3.0", "b 2.0", "b 4.0", "c 6.0"]
    path = "_m24_s.txt"
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(rows))
    with open(path, encoding="utf-8", newline="") as f:
        got = f.read().split("\n")
    cnt = {}
    sums = {}
    for r in got:
        k = nm(r)
        cnt[k] = cnt.get(k, 0) + 1
        sums[k] = sums.get(k, 0.0) + vl(r)
    total_sum = 0.0
    total_n = 0
    for k in sorted(cnt):
        print("avg_" + k + ":" + f2s(sums[k] / cnt[k]))
        total_sum = total_sum + sums[k]
        total_n = total_n + cnt[k]
    mean = total_sum / total_n
    print("mean:" + f2s(mean))
    print("ym:" + ("f" if isinstance(mean, float) else "n"))
    print("yn:" + ("f" if isinstance(total_n, float) else "n"))
    import math

    def ft_round(x):
        return math.floor(x + 0.5) if x >= 0 else -math.floor(-x + 0.5)

    print("round:" + f2s(ft_round(mean)))
    print("floor:" + f2s(math.floor(mean)))
    print("ceil:" + f2s(math.ceil(mean)))
    ids = {}
    ids[1] = "one"
    ids["1"] = "str1"
    print("idn:" + ids.get(1, "?"))
    print("ids:" + ids.get("1", "?"))
    print("idz:" + f2s(len(ids)))
    snap = {"mean": mean, "n": total_n}
    with open("_m24_s.json", "w", encoding="utf-8", newline="") as f:
        f.write(ft_json_s(snap))
    with open("_m24_s.json", encoding="utf-8", newline="") as f:
        back = json.loads(f.read())
    print("rt:" + ft_json_s(back))
    ok = back["mean"] == mean and back["n"] == total_n
    print("ok:yes" if ok else "ok:no")


if __name__ == "__main__":
    main()
