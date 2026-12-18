def vowels(s):
    t = 0
    for c in s:
        if c in "aeiou":
            t += 1
    return t
print(vowels("hello world"))