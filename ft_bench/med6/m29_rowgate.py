"""m29_rowgate Python reference (return / T-tail / Guard)."""


def f2s(x):
    if isinstance(x, float) and x == int(x):
        return str(int(x))
    return str(x)


def name_of(row):
    return row.split(" ")[0]


def row_status(row):
    f = row.split(" ")
    if len(f) != 2:
        return "bad-fields"
    if len(f[0]) == 0:
        return "bad-name"
    try:
        v = int(f[1])
    except Exception:
        return "bad-num"
    if v is None:
        return "bad-num"
    if v < 0 or v > 100:
        return "bad-range"
    return "ok"


def letter(score):
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    return "D"


def main():
    rows = [
        "alice 88",
        "bob bad",
        "carol 95",
        "dave",
        "erin 72",
        "frank 100",
        "gina -5",
        "hank 88 extra",
    ]
    c_ok = 0
    c_bf = 0
    c_bn = 0
    c_bnm = 0
    c_br = 0
    gA = 0
    gB = 0
    gC = 0
    gD = 0
    i = 0
    while i < len(rows):
        r = rows[i]
        st = row_status(r)
        print("status:" + f2s(i) + ":" + st)
        if st == "ok":
            sc = int(r.split(" ")[1])
            L = letter(sc)
            print("letter:" + name_of(r) + ":" + L)
            if L == "A":
                gA = gA + 1
            if L == "B":
                gB = gB + 1
            if L == "C":
                gC = gC + 1
            if L == "D":
                gD = gD + 1
            c_ok = c_ok + 1
        if st == "bad-fields":
            c_bf = c_bf + 1
        if st == "bad-name":
            c_bnm = c_bnm + 1
        if st == "bad-num":
            c_bn = c_bn + 1
        if st == "bad-range":
            c_br = c_br + 1
        i = i + 1
    print("ok:" + f2s(c_ok))
    print("bad_fields:" + f2s(c_bf))
    print("bad_name:" + f2s(c_bnm))
    print("bad_num:" + f2s(c_bn))
    print("bad_range:" + f2s(c_br))
    print("A:" + f2s(gA))
    print("B:" + f2s(gB))
    print("C:" + f2s(gC))
    print("D:" + f2s(gD))


if __name__ == "__main__":
    main()
