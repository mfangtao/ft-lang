def rot90(m):
    n = len(m)
    out = []
    for j in range(n):
        row = []
        for i in range(n - 1, -1, -1):
            row.append(m[i][j])
        out.append(row)
    return out


def fmtm(m):
    return " ".join(",".join(str(x) for x in row) for row in m)


def main():
    m = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
    r1 = rot90(m)
    r2 = rot90(r1)
    r3 = rot90(r2)
    print("90:" + fmtm(r1))
    print("180:" + fmtm(r2))
    print("270:" + fmtm(r3))


if __name__ == "__main__":
    main()
