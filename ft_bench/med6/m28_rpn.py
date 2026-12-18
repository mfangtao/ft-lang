"""m28_rpn Python reference (return / T-tail / Guard)."""


def f2s(x):
    if isinstance(x, float) and x == int(x):
        return str(int(x))
    return str(x)


def apply_(op, a, b):
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        if b == 0:
            return None
        return a // b
    if op == "%":
        if b == 0:
            return None
        return a % b
    return None


def run_rpn(toks):
    st = []
    for t in toks:
        if t in ("+", "-", "*", "/", "%"):
            if len(st) < 2:
                return None
            b = st[len(st) - 1]
            st = st[0 : len(st) - 1]
            a = st[len(st) - 1]
            st = st[0 : len(st) - 1]
            r = apply_(t, a, b)
            if r is None:
                return None
            st = st + [r]
        else:
            try:
                v = int(t)
            except Exception:
                return None
            if v is None:
                return None
            st = st + [v]
    if len(st) == 1:
        return st[0]
    return None


def label(r):
    if r is None:
        return "err"
    return f2s(r)


def kind(r):
    if r is None:
        return "err"
    if r < 0:
        return "neg"
    if r == 0:
        return "zero"
    return "pos"


def main():
    cases = [
        ["3", "4", "+", "2", "*"],
        ["10", "3", "-", "2", "/"],
        ["5", "0", "/"],
        ["1", "+"],
        ["6", "7"],
        ["2", "3", "*", "4", "+"],
    ]
    n_ok = 0
    n_err = 0
    i = 0
    while i < len(cases):
        r = run_rpn(cases[i])
        print("case" + f2s(i) + ":" + label(r))
        if r is None:
            n_err = n_err + 1
        else:
            n_ok = n_ok + 1
        i = i + 1
    print("ok:" + f2s(n_ok))
    print("err:" + f2s(n_err))
    print(
        "kinds:"
        + kind(run_rpn(["3", "4", "+"]))
        + ","
        + kind(run_rpn(["5", "0", "/"]))
    )


if __name__ == "__main__":
    main()
