# LRU cache with capacity 2. Ops applied in order; print get results and final keys (MRU..LRU).
CAP = 2
# each op: "put k v" or "get k"
OPS = [
    "put a 1",
    "put b 2",
    "get a",
    "put c 3",
    "get b",
    "get c",
    "put a 9",
    "get a",
    "get c",
]


def lru_run(cap, ops):
    store = {}
    order = []  # index 0 = LRU, last = MRU
    lines = []
    for op in ops:
        parts = op.split(" ")
        if parts[0] == "put":
            k = parts[1]
            v = int(parts[2])
            if k in store:
                order.remove(k)
            elif len(order) >= cap:
                dead = order.pop(0)
                del store[dead]
            store[k] = v
            order.append(k)
            lines.append("put " + k)
        else:
            k = parts[1]
            if k in store:
                order.remove(k)
                order.append(k)
                lines.append("get " + k + "=" + str(store[k]))
            else:
                lines.append("get " + k + "=miss")
    # final state LRU..MRU
    lines.append("keys:" + ",".join(reversed(order)))
    return lines


def main():
    for line in lru_run(CAP, OPS):
        print(line)


if __name__ == "__main__":
    main()
