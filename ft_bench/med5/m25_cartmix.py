"""m25_cartmix Python reference (type-strict maps + float totals + files)."""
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


def kind(row):
    return int(row.split(" ")[0])


def key(row):
    return row.split(" ")[1]


def qty(row):
    return int(row.split(" ")[2])


def price_of(row, pid, pnm):
    if kind(row) == 0:
        return pid.get(int(key(row)), 0.0)
    return pnm.get(key(row), 0.0)


def main():
    pid = {10: 2.5, 20: 0.75, 30: 1.25}
    pnm = {"pen": 2.5, "pad": 0.75, "clip": 1.25}
    cart = ["0 10 2", "1 pad 4", "0 20 3", "1 pen 1", "0 30 1"]
    path = "_m25_cart.txt"
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(cart))
    with open(path, encoding="utf-8", newline="") as f:
        got = f.read().split("\n")
    grand = 0.0
    i = 0
    while i < len(got):
        r = got[i]
        total = price_of(r, pid, pnm) * qty(r)
        print("line" + f2s(i) + ":" + f2s(total))
        grand = grand + total
        i = i + 1
    disc = grand / 4.0
    pay = grand - disc
    print("grand:" + f2s(grand))
    print("disc:" + f2s(disc))
    print("pay:" + f2s(pay))
    print("st1:" + f2s(pid.get("10", -1)))
    print("st2:" + f2s(pid.get(10, -1)))
    print("st3:yes" if "pen" in pnm else "st3:no")
    print("st4:yes" if 10 in pnm else "st4:no")
    snap = {"pay": pay}
    with open("_m25_pay.json", "w", encoding="utf-8", newline="") as f:
        f.write(ft_json_s(snap))
    with open("_m25_pay.json", encoding="utf-8", newline="") as f:
        back = json.loads(f.read())
    print("rt:ok" if back["pay"] == pay else "rt:bad")


if __name__ == "__main__":
    main()
