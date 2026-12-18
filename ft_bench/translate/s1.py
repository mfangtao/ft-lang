# Sample 1: def / return / if-else / print / main guard.


def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)


def classify(x):
    if x > 0:
        return "pos"
    else:
        return "nonpos"


def main():
    print(fib(10))
    print(classify(5))
    print(classify(-2))


if __name__ == "__main__":
    main()
