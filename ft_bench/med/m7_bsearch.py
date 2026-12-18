# Binary search + lower_bound on a sorted list of ints.
DATA = [1, 3, 5, 7, 9, 11, 15, 19]
TARGETS = [7, 1, 19, 6, 20, 15]


def bsearch(xs, t):
    lo = 0
    hi = len(xs) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if xs[mid] == t:
            return mid
        if xs[mid] < t:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1


def lower_bound(xs, t):
    lo = 0
    hi = len(xs)
    while lo < hi:
        mid = (lo + hi) // 2
        if xs[mid] < t:
            lo = mid + 1
        else:
            hi = mid
    return lo


def main():
    for t in TARGETS:
        i = bsearch(DATA, t)
        j = lower_bound(DATA, t)
        print("t=" + str(t) + " idx=" + str(i) + " lb=" + str(j))


if __name__ == "__main__":
    main()
