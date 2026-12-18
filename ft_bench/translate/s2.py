# Sample 2: for / while / elif / multi-assign / arithmetic.


def sum_to(n):
    total = 0
    for i in range(1, n + 1):
        total += i
    return total


def gcd(a, b):
    while b != 0:
        a, b = b, a % b
    return a


def bucket(x):
    if x < 0:
        return "neg"
    elif x == 0:
        return "zero"
    elif x < 10:
        return "small"
    else:
        return "big"


def main():
    print(sum_to(10))
    print(gcd(12, 18))
    print(bucket(-3))
    print(bucket(0))
    print(bucket(4))
    print(bucket(40))
    n = 1
    acc = 1
    while n < 5:
        acc = acc * n
        n = n + 1
    print(acc)


if __name__ == "__main__":
    main()
