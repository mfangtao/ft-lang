def shc(c, sh):
    n = ord(c)
    if 97 <= n <= 122:
        return chr(97 + (n - 97 + sh) % 26)
    if 65 <= n <= 90:
        return chr(65 + (n - 65 + sh) % 26)
    return c


def enc(s, sh):
    return "".join(shc(c, sh) for c in s)


def main():
    pt = "attack at dawn"
    e = enc(pt, 3)
    print("encode:" + e)
    d = enc(e, 23)
    print("decode:" + d)
    print("roundtrip:ok" if d == pt else "roundtrip:bad")
    ct, target = "khoor", "hello"
    found = -1
    for k in range(26):
        if enc(ct, k) == target:
            found = k
    print("found:" + str(found))


if __name__ == "__main__":
    main()
