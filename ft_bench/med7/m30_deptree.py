def kids(tree, n):
    return tree.get(n, {}).get("kids", [])


def score(tree, n):
    return tree.get(n, {}).get("score", 0)


def rollup(tree, n):
    t = score(tree, n)
    for k in kids(tree, n):
        t = t + rollup(tree, k)
    return t


def depth(tree, n):
    ks = kids(tree, n)
    if len(ks) == 0:
        return 1
    m = 0
    for k in ks:
        d = depth(tree, k)
        if d > m:
            m = d
    return m + 1


def leaves(tree, n, out):
    ks = kids(tree, n)
    if len(ks) == 0:
        out.append(n)
        return
    for k in ks:
        leaves(tree, k, out)


def main():
    tree = {}
    root = {"kids": ["a", "b"], "score": 10}
    tree["root"] = root
    nd_a = {"kids": ["c", "d"], "score": 1}
    tree["a"] = nd_a
    nd_b = {"kids": [], "score": 2}
    tree["b"] = nd_b
    nd_c = {"kids": [], "score": 3}
    tree["c"] = nd_c
    nd_d = {"kids": ["e"], "score": 4}
    tree["d"] = nd_d
    nd_e = {"kids": [], "score": 5}
    tree["e"] = nd_e
    print("rollup_e:" + str(rollup(tree, "e")))
    print("rollup_d:" + str(rollup(tree, "d")))
    print("rollup_c:" + str(rollup(tree, "c")))
    print("rollup_a:" + str(rollup(tree, "a")))
    print("rollup_b:" + str(rollup(tree, "b")))
    print("rollup_root:" + str(rollup(tree, "root")))
    print("depth_root:" + str(depth(tree, "root")))
    print("depth_a:" + str(depth(tree, "a")))
    lv = []
    leaves(tree, "root", lv)
    print("leaves:" + ",".join(lv))
    print("n_nodes:" + str(len(tree)))
    mx = 0
    for k in sorted(tree.keys()):
        s = score(tree, k)
        if s > mx:
            mx = s
    print("max_score:" + str(mx))
    cfg = {"deep": 1}
    if cfg.get("deep", 0) > 1:
        print("cfg:hi")
    else:
        print("cfg:lo")
    xs = [{"k": 5}]
    if xs[0]["k"] > 3:
        print("xs:ok")
    else:
        print("xs:no")


if __name__ == "__main__":
    main()
