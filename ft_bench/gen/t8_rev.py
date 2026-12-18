def rev(s):
    t=""
    for i in range(len(s)):
        t=s[i]+t
    return t
print(rev("hello"))
