def main():
    accounts = {}
    tx_a = [
        {"amt": 10, "tag": "food"},
        {"amt": 5, "tag": "food"},
        {"amt": 20, "tag": "rent"},
    ]
    accounts["alice"] = tx_a
    tx_b = [{"amt": 7, "tag": "food"}, {"amt": 50, "tag": "rent"}]
    accounts["bob"] = tx_b
    tx_c = [{"amt": 3, "tag": "fun"}]
    accounts["carol"] = tx_c
    by_tag = {}
    grand = 0
    n_tx = 0
    for name in sorted(accounts.keys()):
        tot = 0
        for tx in accounts[name]:
            a = tx["amt"]
            tg = tx["tag"]
            tot = tot + a
            grand = grand + a
            n_tx = n_tx + 1
            by_tag[tg] = by_tag.get(tg, 0) + a
        print(name + ":" + str(tot))
    for tg in sorted(by_tag.keys()):
        print(tg + ":" + str(by_tag[tg]))
    print("grand:" + str(grand))
    print("n_tx:" + str(n_tx))
    mx = ""
    mxv = 0 - 1
    for name in sorted(accounts.keys()):
        tot = 0
        for tx in accounts[name]:
            tot = tot + tx["amt"]
        if tot > mxv:
            mxv = tot
            mx = name
    print("max_acct:" + mx)


if __name__ == "__main__":
    main()
