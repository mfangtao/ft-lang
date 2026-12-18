"""m33_mapclass Python reference (word freq + T-tail classification + early return)."""


def cls(n):
    if n <= 1:
        return "once"
    if n == 2:
        return "twice"
    return "many"


def find_w(d, w):
    if w in d:
        return d[w]
    return 0


def main():
    text = "the cat and the hat and the dog"
    words = text.split(" ")
    freq = {}
    for w in words:
        freq[w] = freq.get(w, 0) + 1
    print("freq_the:" + str(freq.get("the", 0)))
    print("freq_and:" + str(freq.get("and", 0)))
    print("freq_cat:" + str(freq.get("cat", 0)))
    print("freq_hat:" + str(freq.get("hat", 0)))
    print("freq_dog:" + str(freq.get("dog", 0)))
    print("cls_big:" + cls(3))
    print("cls_two:" + cls(2))
    print("cls_one:" + cls(1))
    print("find_hat:" + str(find_w(freq, "hat")))
    print("find_zz:" + str(find_w(freq, "zz")))
    if {"x": 1}.get("x", 0) > 0:
        print("lit:ok")
    else:
        print("lit:no")
    for x in [{"a": 1}]:
        print("pair:" + str(x.get("a", 0)))
    print("n_words:" + str(len(words)))
    print("n_uniq:" + str(len(freq.keys())))
    bc = 0
    bn = ""
    for k in sorted(freq.keys()):
        if freq[k] > bc:
            bc = freq[k]
            bn = k
    print("top:" + bn)


if __name__ == "__main__":
    main()
