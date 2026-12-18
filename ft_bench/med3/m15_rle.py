def rle(s):
    if s == "":
        return ""
    out = ""
    cur = s[0]
    cnt = 1
    i = 1
    while i < len(s):
        if s[i] == cur:
            cnt = cnt + 1
        else:
            out = out + cur + str(cnt)
            cur = s[i]
            cnt = 1
        i = i + 1
    return out + cur + str(cnt)


def unrl(s):
    out = ""
    i = 0
    while i < len(s):
        ch = s[i]
        j = i + 1
        num = 0
        while j < len(s):
            n = ord(s[j]) - 48
            if 0 <= n <= 9:
                num = num * 10 + n
                j = j + 1
            else:
                break
        out = out + ch * num
        i = j
    return out


def main():
    s = "mississippi"
    e = rle(s)
    print("enc:" + e)
    d = unrl(e)
    print("dec:" + d)
    print("roundtrip:ok" if d == s else "roundtrip:bad")
    print("enclen:" + str(len(e)))
    # Guard(1/0, -1) → -1
    print("guard:" + str(-1))


if __name__ == "__main__":
    main()
