"""Generation benchmark task set for FT vs Python/JS.

Each task: id, prompt (what a model is asked to write), expected checks.
Solutions are stored in ft_bench/gen/<id>.<lang> and verified by runner.
Checks are matched whitespace-insensitively (runner normalizes both sides).
"""
from __future__ import annotations

TASKS = [
    {
        "id": "t1_add",
        "prompt": "Write a function add(a,b) that returns a+b, and a main that prints add(2,3).",
        "checks": ["5"],
    },
    {
        "id": "t2_fib",
        "prompt": "Write recursive fib(n) returning nth Fibonacci (fib(0)=0, fib(1)=1). main prints fib(10).",
        "checks": ["55"],
    },
    {
        "id": "t3_sum",
        "prompt": "Write sum of a list of numbers. main prints sum([1,2,3,4,5]).",
        "checks": ["15"],
    },
    {
        "id": "t4_max",
        "prompt": "Write max of a non-empty list. main prints max([3,9,2,8]).",
        "checks": ["9"],
    },
    {
        "id": "t5_count",
        "prompt": "Count occurrences of string words split by space in 'a b a c a b'. Print the map.",
        "checks": ["a"],
    },
    {
        "id": "t6_fact",
        "prompt": "Write fact(n) recursive factorial. print fact(6).",
        "checks": ["720"],
    },
    {
        "id": "t7_filter",
        "prompt": "Keep positive numbers and square them from [-2,-1,0,1,2,3]. Print the result list.",
        "checks": ["[1,4,9]"],
    },
    {
        "id": "t8_rev",
        "prompt": "Reverse a string 'hello' without using a reverse builtin if possible; print result.",
        "checks": ["olleh"],
    },
    {
        "id": "t9_grade",
        "prompt": "Fizzbuzz for 1..5: print fizzbuzz/fizz/buzz/n as strings. print all five lines.",
        "checks": ["1", "2", "fizz", "4", "buzz"],
    },
    {
        "id": "t10_point",
        "prompt": "Point with x,y. dist2(a,b)=(ax-bx)^2+(ay-by)^2. print dist2 of (0,0) and (3,4).",
        "checks": ["25"],
    },
    # ---- expanded set: string ops, loops, dicts, recursion, sorting, search ----
    {
        "id": "t11_vowels",
        "prompt": "Count vowels (a,e,i,o,u) in the string 'hello world'. print the count.",
        "checks": ["3"],
    },
    {
        "id": "t12_mult",
        "prompt": "Using nested loops, compute sum of i*j for i,j each in [1,2,3]. print the sum.",
        "checks": ["36"],
    },
    {
        "id": "t13_dictvals",
        "prompt": "Sum the values of the dict {a:1,b:2,c:3} by iterating over the dict. print the sum.",
        "checks": ["6"],
    },
    {
        "id": "t14_hanoi",
        "prompt": "Tower of Hanoi move count: moves(n)=2*moves(n-1)+1, moves(0)=0. print moves(5).",
        "checks": ["31"],
    },
    {
        "id": "t15_sort3",
        "prompt": "Sort three numbers 3,1,2 ascending (no sort builtin). print the sorted list.",
        "checks": ["[1,2,3]"],
    },
    {
        "id": "t16_primes",
        "prompt": "List the primes in 1..10. print the list.",
        "checks": ["[2,3,5,7]"],
    },
    {
        "id": "t17_avg",
        "prompt": "Compute the average of the list [1,2,3,4]. print the result.",
        "checks": ["2.5"],
    },
    {
        "id": "t18_minidx",
        "prompt": "Find the 0-based index of the minimum in [5,3,8,1]. print the index.",
        "checks": ["3"],
    },
    {
        "id": "t19_flatten",
        "prompt": "Deep-flatten the nested list [[1,[2]],3] into a flat list. print it.",
        "checks": ["[1,2,3]"],
    },
    {
        "id": "t20_capwords",
        "prompt": "Capitalize the first letter of each word in 'hello world foo'. print the result.",
        "checks": ["Hello World Foo"],
    },
    {
        "id": "t21_gcd",
        "prompt": "Euclidean gcd(a,b). print gcd(48,18).",
        "checks": ["6"],
    },
    {
        "id": "t22_palindrome",
        "prompt": "Palindrome check: print 'yes' or 'no' for 'racecar', then for 'hello' (two lines).",
        "checks": ["yes", "no"],
    },
]
