def pal(s):
    return s==s[::-1]
print("yes" if pal("racecar") else "no")
print("yes" if pal("hello") else "no")