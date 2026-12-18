"""m23_counter Python reference (file IO + JSON + time)."""
import datetime
import json


def fmt_time(epoch):
    dt = datetime.datetime.fromtimestamp(int(epoch), datetime.timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_state():
    s = {}
    s["count"] = 0
    s["first"] = 0
    s["last"] = 0
    s["hist"] = []
    return s


def save(path, st):
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(st, sort_keys=True, separators=(",", ":")))


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.loads(f.read())


def bump(st, e):
    st["count"] = st["count"] + 1
    if st["count"] == 1:
        st["first"] = e
    st["last"] = e
    st["hist"].append(fmt_time(e))


def step_all(st, epochs):
    for e in epochs:
        bump(st, e)


def day_span(st):
    return (st["last"] - st["first"]) // 86400


def fmt_hist(h):
    return "|".join(h)


def show(back, js):
    print("count:" + str(back["count"]))
    print("first:" + fmt_time(back["first"]))
    print("last:" + fmt_time(back["last"]))
    print("hist:" + fmt_hist(back["hist"]))
    print("span_days:" + str(day_span(back)))
    now = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
    print("age:nonneg" if now - back["last"] >= 0 else "age:neg")
    print("json:" + js)


def main():
    path = "_m23_state.json"
    st = seed_state()
    save(path, st)
    st = load(path)
    epochs = [0, 86400, 172800]
    step_all(st, epochs)
    save(path, st)
    import os
    print("exist:yes" if os.path.exists(path) else "exist:no")
    js = json.dumps(st, sort_keys=True, separators=(",", ":"))
    back = load(path)
    show(back, js)


if __name__ == "__main__":
    main()
