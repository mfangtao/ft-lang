def lcs(a, b):
    n = len(a)
    m = len(b)
    dp = [[0] * (m + 1) for _ in range(n + 1)]
    i = 1
    while i <= n:
        j = 1
        while j <= m:
            if a[i - 1] == b[j - 1]:
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                x = dp[i - 1][j]
                y = dp[i][j - 1]
                dp[i][j] = x
                if y > x:
                    dp[i][j] = y
            j = j + 1
        i = i + 1
    return dp[n]


def main():
    a = "ABCBDAB"
    b = "BDCABA"
    last = lcs(a, b)
    print("lcs:" + str(last[len(last) - 1]))
    print("dp:" + ",".join(str(x) for x in last))


if __name__ == "__main__":
    main()
