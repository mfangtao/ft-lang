"""m35_orders Python reference (order book + Guard parse + early-return bands)."""


def band(n):
    if n >= 15:
        return "hi"
    if n >= 5:
        return "mid"
    return "lo"


def guard_int(s):
    try:
        return int(s, 10)
    except ValueError:
        return 0


def main():
    rows = ["1,10,book", "2,5,food", "3,20,book", "4,7,food", "5,3,misc"]
    with open("_m35_orders.txt", "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(rows))
    with open("_m35_orders.txt", encoding="utf-8", newline="") as f:
        got = f.read().split("\n")
    by_tag = {}
    grand = 0
    n = 0
    for r in got:
        fields = r.split(",")
        oid = fields[0]
        amt = guard_int(fields[1])
        tag = fields[2]
        by_tag[tag] = by_tag.get(tag, 0) + amt
        grand = grand + amt
        n = n + 1
    print("book:" + str(by_tag.get("book", 0)))
    print("food:" + str(by_tag.get("food", 0)))
    print("misc:" + str(by_tag.get("misc", 0)))
    print("grand:" + str(grand))
    print("n:" + str(n))
    print("band_hi:" + band(20))
    print("band_mid:" + band(7))
    print("band_lo:" + band(3))
    print("guard:" + str(guard_int("zz")))
    bc = 0
    bn = ""
    for k in sorted(by_tag.keys()):
        if by_tag[k] > bc:
            bc = by_tag[k]
            bn = k
    print("top:" + bn)


if __name__ == "__main__":
    main()
