"""m27_opsafe Python reference (return / T-tail / Guard)."""


def f2s(x):
    if isinstance(x, float) and x == int(x):
        return str(int(x))
    return str(x)


def kind(n):
    if n < 0:
        return "neg"
    if n == 0:
        return "zero"
    return "pos"


def cmp(a, b):
    if a < b:
        return "lt"
    if a == b:
        return "eq"
    return "gt"


def abs_n(n):
    if n < 0:
        return 0 - n
    return n


def safe_div(a, b):
    if b == 0:
        return None
    if isinstance(a, float) or isinstance(b, float):
        return a / b
    return a // b


def safe_mod(a, b):
    try:
        return a % b
    except Exception:
        return None


def apply_(op, a, b):
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        return safe_div(a, b)
    if op == "%":
        return safe_mod(a, b)
    return None


def fmt_job(op, a, b):
    r = apply_(op, a, b)
    if r is None:
        return op + ":" + f2s(a) + "," + f2s(b) + "=err"
    return op + ":" + f2s(a) + "," + f2s(b) + "=" + f2s(r) + "(" + kind(r) + ")"


def parse_n(s):
    try:
        return int(s)
    except Exception:
        return None


def main():
    jobs = [
        ["+", 10, 3],
        ["-", 10, 3],
        ["*", 7, 2],
        ["/", 7, 2],
        ["/", 10, 0],
        ["%", -3, 2],
        ["%", 7, 0],
        ["#", 4, 5],
    ]
    n_ok = 0
    n_err = 0
    for j in jobs:
        print(fmt_job(j[0], j[1], j[2]))
        r = apply_(j[0], j[1], j[2])
        if r is None:
            n_err = n_err + 1
        else:
            n_ok = n_ok + 1
    print("ok:" + f2s(n_ok))
    print("err:" + f2s(n_err))
    print("kinds:" + kind(0) + "," + kind(-1) + "," + kind(1))
    print("cmp:" + cmp(1, 2) + "," + cmp(2, 2) + "," + cmp(3, 2))
    print("abs:" + f2s(abs_n(-5)) + "," + f2s(abs_n(5)))
    a = parse_n("42")
    b = parse_n("x")
    print("parse:" + f2s(a) + "," + kind(a))
    if b is None:
        print("parse:bad")
    else:
        print("parse:" + f2s(b))
    print(
        "mix:"
        + cmp(safe_div(7, 2), safe_div(8, 2))
        + ","
        + kind(safe_mod(7, 2))
    )


if __name__ == "__main__":
    main()
