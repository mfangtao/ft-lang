def cap(w):
    return w[0].upper()+w[1:]
def caps(s):
    return " ".join(cap(w) for w in s.split(" "))
print(caps("hello world foo"))