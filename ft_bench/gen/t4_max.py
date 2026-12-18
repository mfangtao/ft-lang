def max(xs):
    t=xs[0]
    for x in xs:
        if x>t:
            t=x
    return t
print(max([3,9,2,8]))
