# CSV aggregate: sum scores by name, print name:total sorted, then grand total.
DATA = [
    "alice,10",
    "bob,5",
    "alice,3",
    "carol,7",
    "bob,2",
    "alice,0",
    "dave,4",
]


def parse_row(line):
    parts = line.split(",")
    return parts[0], int(parts[1])


def aggregate(rows):
    totals = {}
    for line in rows:
        name, score = parse_row(line)
        totals[name] = totals.get(name, 0) + score
    return totals


def sorted_keys(d):
    ks = list(d.keys())
    # insertion-free simple sort (selection)
    out = []
    work = list(ks)
    while work:
        best_i = 0
        i = 1
        while i < len(work):
            if work[i] < work[best_i]:
                best_i = i
            i = i + 1
        out.append(work[best_i])
        work = work[:best_i] + work[best_i + 1 :]
    return out


def main():
    totals = aggregate(DATA)
    grand = 0
    for name in sorted_keys(totals):
        v = totals[name]
        grand = grand + v
        print(name + ":" + str(v))
    print("total:" + str(grand))


if __name__ == "__main__":
    main()
