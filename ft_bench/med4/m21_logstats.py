"""m21_logstats Python reference (file IO + time)."""
import datetime
import json


def fmt_time(epoch):
    dt = datetime.datetime.fromtimestamp(int(epoch), datetime.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def ep(row):
    return int(row.split(" ")[0])


def lv(row):
    return row.split(" ")[1]


def msg(row):
    return row.split(" ")[2]


def bump(cnt, k):
    cnt[k] = cnt.get(k, 0) + 1


def main():
    rows = ["100 INFO start", "150 WARN slow", "200 ERROR timeout",
            "250 INFO retry", "300 ERROR crash"]
    log = "\n".join(rows)
    path = "_m21_log.txt"
    with open(path, "w", encoding="utf-8") as f:
        f.write(log)
    with open(path, encoding="utf-8") as f:
        got = f.read().split("\n")
    counts = {}
    mn = ep(got[0])
    mx = ep(got[0])
    acc = 0
    total = 0
    for r in got:
        bump(counts, lv(r))
        e = ep(r)
        if e < mn:
            mn = e
        if e > mx:
            mx = e
        acc += e
        total += 1
    tail_err = 0
    k = len(got) - 3
    while k < len(got):
        if lv(got[k]) == "ERROR":
            tail_err += 1
        k += 1
    print("total:" + str(total))
    print("tail:" + str(3))
    print("errors:" + str(counts.get("ERROR", 0)))
    print("warns:" + str(counts.get("WARN", 0)))
    print("infos:" + str(counts.get("INFO", 0)))
    print("first:" + fmt_time(mn))
    print("last:" + fmt_time(mx))
    print("span:" + str(mx - mn))
    print("avg:" + str(acc // total))
    print("levels:" + json.dumps(counts, sort_keys=True, separators=(",", ":")))
    print("tail_first:" + msg(got[len(got) - 3]))
    print("tail_errors:" + str(tail_err))


if __name__ == "__main__":
    main()
