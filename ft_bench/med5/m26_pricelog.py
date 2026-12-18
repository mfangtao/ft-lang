"""m26_pricelog Python reference (float deltas + per-ticker maps + file snapshot)."""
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


def tk(row):
    return row.split(" ")[0]


def px(row):
    return float(row.split(" ")[1])


def main():
    ticks = ["AAPL 1.5", "AAPL 2.5", "MSFT 4.0", "MSFT 6.0", "GOOG 10.0"]
    path = "_m26_px.txt"
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(ticks))
    with open(path, encoding="utf-8", newline="") as f:
        got = f.read().split("\n")
    first = {}
    last = {}
    n = {}
    sm = {}
    for r in got:
        t = tk(r)
        p = px(r)
        if t not in n:
            first[t] = p
        last[t] = p
        n[t] = n.get(t, 0) + 1
        sm[t] = sm.get(t, 0.0) + p
    for t in sorted(n):
        print(
            t
            + ":first="
            + f2s(first[t])
            + " last="
            + f2s(last[t])
            + " n="
            + f2s(n[t])
            + " mean="
            + f2s(sm[t] / n[t])
            + " delta="
            + f2s(last[t] - first[t])
        )
    all_sum = 0.0
    all_n = 0
    for r in got:
        all_sum = all_sum + px(r)
        all_n = all_n + 1
    amean = all_sum / all_n
    print("all:" + f2s(amean))
    print("ym:" + ("f" if isinstance(amean, float) else "n"))
    mx = last[sorted(last)[0]]
    for t in last:
        if last[t] > mx:
            mx = last[t]
    print("ymax:" + ("f" if isinstance(mx, float) else "n"))
    print("nmax:" + f2s(len(last)))
    nm = {1: "AAPL"}
    print("kn:" + nm.get(1, "?"))
    print("ks:" + nm.get("1", "miss"))
    with open(path, "a", encoding="utf-8", newline="") as f:
        f.write("\nEND")
    with open(path, encoding="utf-8", newline="") as f:
        got2 = f.read().split("\n")
    print("rows:" + f2s(len(got2)))
    snap = {}
    for t in last:
        snap[t] = last[t]
    with open("_m26_snap.json", "w", encoding="utf-8", newline="") as f:
        f.write(ft_json_s(snap))
    with open("_m26_snap.json", encoding="utf-8", newline="") as f:
        back = json.loads(f.read())
    print("snap:" + ft_json_s(back))


if __name__ == "__main__":
    main()
