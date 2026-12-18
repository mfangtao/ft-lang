def sieve(n):
    is_p = [True] * (n + 1)
    is_p[0] = False
    is_p[1] = False
    p = 2
    while p * p <= n:
        if is_p[p]:
            k = p * p
            while k <= n:
                is_p[k] = False
                k = k + p
        p = p + 1
    out = []
    for i in range(2, n + 1):
        if is_p[i]:
            out.append(i)
    return out


def main():
    ps = sieve(59)
    print("primes:" + ",".join(str(x) for x in ps))
    print("count:" + str(len(ps)))
    print("sum:" + str(sum(ps)))


if __name__ == "__main__":
    main()
