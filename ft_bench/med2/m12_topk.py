def less(a, b):
    return (a[1] > b[1]) if a[1] != b[1] else (a[0] < b[0])


def srt_pairs(xs):
    i = 1
    while i < len(xs):
        cur = xs[i]
        j = i - 1
        while j >= 0:
            if less(cur, xs[j]):
                xs[j + 1] = xs[j]
                j -= 1
            else:
                break
        xs[j + 1] = cur
        i += 1
    return xs


def main():
    text = "the cat sat on the mat the cat the dog"
    d = {}
    for w in text.split(" "):
        d[w] = d.get(w, 0) + 1
    ps = [[k, d[k]] for k in d]
    ps = srt_pairs(ps)
    for i in range(3):
        p = ps[i]
        print(str(i + 1) + ":" + p[0] + "=" + str(p[1]))
    print("nwords:" + str(len(ps)))


if __name__ == "__main__":
    main()
