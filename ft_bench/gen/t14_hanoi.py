def h(n):
    return 0 if n<1 else 2*h(n-1)+1
print(h(5))