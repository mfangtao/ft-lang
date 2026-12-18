def minidx(xs):
    m = 0
    for i in range(1,len(xs)):
        if xs[i]<xs[m]: m = i
    return m
print(minidx([5,3,8,1]))