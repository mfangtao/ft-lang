def dist(a, b):
    n = len(a)
    m = len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    i = 0
    while i <= n:
        dp[i][0] = i
        i = i + 1
    j = 0
    while j <= m:
        dp[0][j] = j
        j = j + 1
    i = 1
    while i <= n:
        j = 1
        while j <= m:
            cost = 1
            if a[i - 1] == b[j - 1]:
                cost = 0
            x = dp[i - 1][j] + 1
            y = dp[i][j - 1] + 1
            z = dp[i - 1][j - 1] + cost
            best = x
            if y < best:
                best = y
            if z < best:
                best = z
            dp[i][j] = best
            j = j + 1
        i = i + 1
    return dp[n][m]


def main():
    d1 = dist("kitten", "sitting")
    d2 = dist("flaw", "lawn")
    d3 = dist("", "abc")
    print("d1:" + str(d1))
    print("d2:" + str(d2))
    print("d3:" + str(d3))
    print("total:" + str(d1 + d2 + d3))


if __name__ == "__main__":
    main()
