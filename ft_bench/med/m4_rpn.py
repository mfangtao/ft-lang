# Stack-based RPN calculator over a token string.
# Tokens: integers and + - * /. Floor div for ints.
SRC = "3 4 + 2 * 7 -"


def main():
    toks = SRC.split(" ")
    stack = []
    for t in toks:
        if t == "+" or t == "-" or t == "*" or t == "/":
            b = stack.pop()
            a = stack.pop()
            if t == "+":
                stack.append(a + b)
            elif t == "-":
                stack.append(a - b)
            elif t == "*":
                stack.append(a * b)
            else:
                stack.append(a // b)
        else:
            stack.append(int(t))
    print(stack[0])
    print("depth:" + str(len(stack)))


if __name__ == "__main__":
    main()
