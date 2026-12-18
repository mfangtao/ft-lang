# JSON-ish parse of a flat map: {"a":1,"b":"x","c":true,"d":null}
# Values: integer, "string", true, false, null. No nesting.
SRC = '{"a":1,"b":"x","c":true,"d":null,"e":-3}'


def parse_flat(src):
    i = 0
    n = len(src)
    obj = {}
    # skip '{'
    i = 1
    while i < n and src[i] != "}":
        if src[i] == ",":
            i = i + 1
            continue
        # key
        assert src[i] == '"'
        i = i + 1
        k = ""
        while src[i] != '"':
            k = k + src[i]
            i = i + 1
        i = i + 1
        # colon
        while src[i] != ":":
            i = i + 1
        i = i + 1
        # value
        if src[i] == '"':
            i = i + 1
            v = ""
            while src[i] != '"':
                v = v + src[i]
                i = i + 1
            i = i + 1
            obj[k] = v
        elif src[i] == "t":
            obj[k] = True
            i = i + 4
        elif src[i] == "f":
            obj[k] = False
            i = i + 5
        elif src[i] == "n":
            obj[k] = None
            i = i + 4
        else:
            sign = 1
            if src[i] == "-":
                sign = -1
                i = i + 1
            num = 0
            while src[i].isdigit():
                num = num * 10 + int(src[i])
                i = i + 1
            obj[k] = sign * num
    return obj


def sorted_keys(d):
    ks = list(d.keys())
    out = []
    work = ks
    while work:
        best = 0
        j = 1
        while j < len(work):
            if work[j] < work[best]:
                best = j
            j = j + 1
        out.append(work[best])
        work = work[:best] + work[best + 1 :]
    return out


def fmt(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    return str(v)


def main():
    obj = parse_flat(SRC)
    for k in sorted_keys(obj):
        print(k + "=" + fmt(obj[k]))
    print("nkeys:" + str(len(obj)))


if __name__ == "__main__":
    main()
