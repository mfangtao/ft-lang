# Sample 4: strings — strip/lower/replace/split/join, slicing,
# startswith/endswith/find, f-strings, ternary.


def slugify(line):
    s = line.strip().lower()
    s = s.replace(",", "")
    s = s.replace(".", "")
    s = s.replace("  ", " ")
    return s.replace(" ", "-")


def initials(name):
    out = []
    for part in name.split(" "):
        if len(part) > 0:
            out.append(part[0].upper() + ".")
    return "".join(out)


def shorten(text, width):
    if len(text) <= width:
        return text
    return text[0:width] + "..."


def tag_count(tags, tag):
    n = 0
    for t in tags.split(","):
        if t.strip().lower() == tag:
            n += 1
    return n


def yesno(flag):
    return "yes" if flag else "no"


def main():
    print(slugify("  Hello, World.  "))
    print(slugify("A  B"))
    print(initials("ada lovelace"))
    print(initials("grace brewster hopper"))
    print(shorten("translation", 4))
    print(shorten("ft", 4))
    tags = "core, Lint, core, fmt"
    print(tag_count(tags, "core"))
    print(tag_count(tags, "lint"))
    print(tag_count(tags, "missing"))
    line = "ft-lang: open source language"
    print(yesno(line.startswith("ft")))
    print(yesno(line.endswith("age")))
    print(yesno("rust" in line))
    print(line.find(":"))
    print(line.find("zzz"))
    print(f"{line} ({len(line)})")


if __name__ == "__main__":
    main()
