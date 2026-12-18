# Integer expression evaluator: + - * / parentheses, spaces, floor div.
# Recursive descent. Grammar: expr = term ((+|-) term)*; term = fact ((*|/) fact)*; fact = num | ( expr ) | - fact
SRC = "2+3*(4-1)-6/2"


def main():
    s = SRC
    pos = [0]

    def peek():
        i = pos[0]
        while i < len(s) and s[i] == " ":
            i = i + 1
        return s[i] if i < len(s) else ""

    def eat():
        c = peek()
        pos[0] = pos[0] + 1
        # skip spaces after
        while pos[0] < len(s) and s[pos[0]] == " ":
            pos[0] = pos[0] + 1
        return c

    def parse_expr():
        v = parse_term()
        while peek() == "+" or peek() == "-":
            op = eat()
            r = parse_term()
            v = v + r if op == "+" else v - r
        return v

    def parse_term():
        v = parse_fact()
        while peek() == "*" or peek() == "/":
            op = eat()
            r = parse_fact()
            v = v * r if op == "*" else v // r
        return v

    def parse_fact():
        c = peek()
        if c == "(":
            eat()
            v = parse_expr()
            eat()
            return v
        if c == "-":
            eat()
            return -parse_fact()
        return parse_num()

    def parse_num():
        n = 0
        while peek().isdigit():
            n = n * 10 + int(eat())
        return n

    print(parse_expr())


if __name__ == "__main__":
    main()
