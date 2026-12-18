def isort(iv):
    i = 1
    while i < len(iv):
        cur = iv[i]
        j = i - 1
        while j >= 0:
            if iv[j][0] > cur[0]:
                iv[j + 1] = iv[j]
                j -= 1
            else:
                break
        iv[j + 1] = cur
        i += 1
    return iv


def merge(iv):
    iv = isort(iv)
    out = []
    for x in iv:
        if not out:
            out.append([x[0], x[1]])
        elif x[0] <= out[-1][1]:
            if x[1] > out[-1][1]:
                out[-1][1] = x[1]
        else:
            out.append([x[0], x[1]])
    return out


def main():
    iv = [[1, 3], [2, 6], [8, 10], [15, 18], [18, 20]]
    m = merge(iv)
    for x in m:
        print(str(x[0]) + "-" + str(x[1]))
    print("n:" + str(len(m)))


if __name__ == "__main__":
    main()
