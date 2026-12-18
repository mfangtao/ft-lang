# Simple text template renderer: replace {{key}} from a flat map. Unknown keys left as-is.
TPL = "Hello {{name}}! You are {{age}}. Unknown={{nope}}. End {{name}}."
DATA = {"name": "Ada", "age": 36}


def render(tpl, data):
    out = ""
    i = 0
    n = len(tpl)
    while i < n:
        if i + 1 < n and tpl[i] == "{" and tpl[i + 1] == "{":
            j = i + 2
            key = ""
            while j < n and not (tpl[j] == "}" and j + 1 < n and tpl[j + 1] == "}"):
                key = key + tpl[j]
                j = j + 1
            if j + 1 < n and tpl[j] == "}":
                if key in data:
                    out = out + str(data[key])
                    i = j + 2
                else:
                    out = out + tpl[i : j + 2]
                    i = j + 2
            else:
                out = out + tpl[i]
                i = i + 1
        else:
            out = out + tpl[i]
            i = i + 1
    return out


def main():
    print(render(TPL, DATA))
    print("len=" + str(len(render(TPL, DATA))))


if __name__ == "__main__":
    main()
