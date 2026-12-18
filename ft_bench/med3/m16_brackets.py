def match(s):
    st = []
    i = 0
    while i < len(s):
        c = s[i]
        if c in "([{":
            st.append(c)
        if c == ")":
            if not st:
                return False
            if st[-1] != "(":
                return False
            st = st[:-1]
        if c == "]":
            if not st:
                return False
            if st[-1] != "[":
                return False
            st = st[:-1]
        if c == "}":
            if not st:
                return False
            if st[-1] != "{":
                return False
            st = st[:-1]
        i = i + 1
    return len(st) == 0


def main():
    cases = ["()[]{}", "([)]", "(]", "{[()]}", "", "]", "((())"]
    ok = 0
    for s in cases:
        r = match(s)
        print("{}={}".format(s, "true" if r else "false"))
        if r:
            ok = ok + 1
    print("ok:" + str(ok))


if __name__ == "__main__":
    main()
