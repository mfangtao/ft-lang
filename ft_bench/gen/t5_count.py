def count(s):
    d={}
    for w in s.split(" "):
        if w!="":
            d[w]=d.get(w,0)+1
    return d
print(count("a b a c a b"))
