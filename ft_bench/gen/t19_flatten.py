def fl(xs):
    out = []
    for x in xs:
        if isinstance(x,list): out.extend(fl(x))
        else: out.append(x)
    return out
print(fl([[1,[2]],3]))