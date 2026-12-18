def main():
    m = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]
    print("m00:" + str(m[0][0]))
    print("m12:" + str(m[1][2]))
    t = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
    i = 0
    while i < 3:
        j = 0
        while j < 3:
            t[i][j] = m[j][i]
            j = j + 1
        i = i + 1
    print("t01:" + str(t[0][1]))
    print("t11:" + str(t[1][1]))
    print("t20:" + str(t[2][0]))
    print("row0:" + str(sum(m[0])))
    print("row1:" + str(sum(m[1])))
    print("row2:" + str(sum(m[2])))
    print("col0:" + str(m[0][0] + m[1][0] + m[2][0]))
    print("col1:" + str(m[0][1] + m[1][1] + m[2][1]))
    print("col2:" + str(m[0][2] + m[1][2] + m[2][2]))
    print("trace:" + str(m[0][0] + m[1][1] + m[2][2]))
    flat = [x for row in m for x in row]
    print("flat:" + ",".join(str(x) for x in flat))
    m[1][2] = 99
    print("after_set:" + str(m[1][2]))
    diag = [m[0][0], m[1][1], m[2][2]]
    print("diag:" + ",".join(str(x) for x in diag))


if __name__ == "__main__":
    main()
