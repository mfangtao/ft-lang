def dsum(d):
    t = 0
    for k in d:
        t += d[k]
    return t
print(dsum({"a":1,"b":2,"c":3}))