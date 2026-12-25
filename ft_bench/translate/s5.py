# Sample 5: numbers & aggregation — nested loops, dict counting with get,
# sorted keys, lambdas, filtered comprehension, sum/min/max/abs.

VENDORS = {"a": [3, 9, 4], "b": [7, 2], "c": [10, 1, 6, 8]}


def total(xs):
    t = 0
    for x in xs:
        t += x
    return t


def report(vendors):
    for name in sorted(vendors.keys()):
        xs = vendors[name]
        print(f"{name}: n={len(xs)} sum={total(xs)} max={max(xs)} min={min(xs)}")


def spread(xs):
    return max(xs) - min(xs)


def evens_squared(nums):
    evens = [n for n in nums if n % 2 == 0]
    acc = []
    for n in evens:
        acc.append(n * n)
    return acc


def count_words(words):
    counts = {}
    for w in words:
        counts[w] = counts.get(w, 0) + 1
    return counts


def main():
    report(VENDORS)
    for name in sorted(VENDORS.keys()):
        print(name + " spread " + str(spread(VENDORS[name])))
    squares = evens_squared(range(1, 7))
    print("squares " + ",".join(map(str, squares)))
    counts = count_words(["ft", "go", "ft", "rust", "ft", "go"])
    keys = sorted(counts.keys())
    for k in keys:
        print(k + "=" + str(counts[k]))
    nums = range(1, 11)
    print("sum1..10 " + str(sum(nums)))
    print("avg " + str(sum(nums) // len(nums)))
    print("abs " + str(abs(-7)) + " pow " + str(2 ** 10))
    print("mod " + str(17 % 5) + " div " + str(17 // 5))
    twice = map(lambda n: n * 2, [1, 2, 3])
    print("twice " + ",".join(map(str, twice)))
    if sum(nums) > 50 and len(nums) == 10:
        print("big")
    else:
        print("small")


if __name__ == "__main__":
    main()
