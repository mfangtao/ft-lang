def val(c):
    if c == "I":
        return 1
    if c == "V":
        return 5
    if c == "X":
        return 10
    if c == "L":
        return 50
    if c == "C":
        return 100
    if c == "D":
        return 500
    if c == "M":
        return 1000
    raise ValueError("bad roman")


def to_int(s):
    n = 0
    i = 0
    while i < len(s):
        cur = val(s[i])
        if i + 1 < len(s) and val(s[i + 1]) > cur:
            n = n + (val(s[i + 1]) - cur)
            i = i + 2
        else:
            n = n + cur
            i = i + 1
    return n


def from_int(n):
    if n <= 0:
        return "?"
    parts = [
        [1000, "M"], [900, "CM"], [500, "D"], [400, "CD"],
        [100, "C"], [90, "XC"], [50, "L"], [40, "XL"],
        [10, "X"], [9, "IX"], [5, "V"], [4, "IV"], [1, "I"],
    ]
    out = ""
    k = 0
    while k < len(parts):
        p = parts[k]
        while n >= p[0]:
            out = out + p[1]
            n = n - p[0]
        k = k + 1
    return out


def main():
    t1 = to_int("MCMXCIV")
    t2 = to_int("LVIII")
    t3 = to_int("IX")
    print("t1:" + str(t1))
    print("t2:" + str(t2))
    print("t3:" + str(t3))
    f1 = from_int(1994)
    f2 = from_int(58)
    f3 = from_int(3)
    print("f1:" + f1)
    print("f2:" + f2)
    print("f3:" + f3)
    ok = t1 == 1994 and t2 == 58 and t3 == 9 and f1 == "MCMXCIV" and f2 == "LVIII" and f3 == "III"
    print("check:ok" if ok else "check:bad")


if __name__ == "__main__":
    main()
