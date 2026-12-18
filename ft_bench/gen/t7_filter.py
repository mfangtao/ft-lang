def process(xs):
    out=[]
    for x in xs:
        if x>0:
            out.append(x*x)
    return out
print(process([-2,-1,0,1,2,3]))
