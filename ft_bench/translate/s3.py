# Sample 3: top-level script (implicit main), dict, methods, comprehension.

words = ["pear", "fig", "apple", "fig"]
counts = {}
for w in words:
    counts[w] = counts.get(w, 0) + 1

print(counts)
print(len(words))
print(sorted(counts.keys()))

total = 0
for w in words:
    total = total + len(w)
print(total)

upper = [w.upper() for w in words]
print(upper)

msg = "  hello ft  "
print(msg.strip())
print(msg.strip().upper())

if total > 10:
    print("long")
else:
    print("short")
