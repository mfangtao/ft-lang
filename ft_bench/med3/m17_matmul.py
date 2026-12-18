def matmul(A, B):
    n = len(A)
    m = len(B[0])
    k = len(B)
    C = []
    i = 0
    while i < n:
        row = []
        j = 0
        while j < m:
            s = 0
            t = 0
            while t < k:
                s = s + A[i][t] * B[t][j]
                t = t + 1
            row.append(s)
            j = j + 1
        C.append(row)
        i = i + 1
    return C


def main():
    A = [[1, 2, 3], [4, 5, 6]]
    B = [[7, 8], [9, 10], [11, 12]]
    C = matmul(A, B)
    for row in C:
        print(",".join(str(x) for x in row))
    print("shape:{}x{}".format(len(C), len(C[0])))
    print("trace:" + str(C[0][0] + C[1][1]))


if __name__ == "__main__":
    main()
