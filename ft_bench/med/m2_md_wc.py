# Markdown word count: strip markers, count words / headings / code spans.
TEXT = """# Title
Some *bold* and `code` here.

## Sub
- item one
- item two with `x` and `y`

Final `z` line.
"""


def strip_md(s):
    out = ""
    i = 0
    while i < len(s):
        c = s[i]
        if c in "#*-`":
            i = i + 1
        else:
            out = out + c
            i = i + 1
    return out


def is_word_char(c):
    return c.isalnum()


def count_words(s):
    n = 0
    in_w = False
    for c in s:
        if is_word_char(c):
            if not in_w:
                n = n + 1
            in_w = True
        else:
            in_w = False
    return n


def count_headings(text):
    n = 0
    for line in text.split("\n"):
        if line.startswith("#"):
            n = n + 1
    return n


def count_codes(text):
    n = 0
    in_code = False
    for c in text:
        if c == "`":
            if in_code:
                n = n + 1
            in_code = not in_code
    return n


def main():
    words = count_words(strip_md(TEXT))
    heads = count_headings(TEXT)
    codes = count_codes(TEXT)
    print("words:" + str(words))
    print("headings:" + str(heads))
    print("codes:" + str(codes))


if __name__ == "__main__":
    main()
