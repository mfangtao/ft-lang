def pascal(n):
    rows = []
    r = 0
    while r <= n:
        row = [1]
        c = 1
        while c < r:
            prev = rows[r - 1]
            row.append(prev[c - 1] + prev[c])
            c = c + 1
        if r > 0:
            row.append(1)
        rows.append(row)
        r = r + 1
    return rows


def rowstr(row):
    return " ".join(str(x) for x in row)


def main():
    rows = pascal(7)
    for row in rows:
        print(rowstr(row))
    print("rows:" + str(len(rows)))
    print("last:" + rowstr(rows[len(rows) - 1]))


if __name__ == "__main__":
    main()
