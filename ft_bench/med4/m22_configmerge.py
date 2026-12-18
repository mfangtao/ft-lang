"""m22_configmerge Python reference (file IO + JSON deep merge)."""
import json


def is_map(x):
    return isinstance(x, dict)


def count_keys(d):
    return len(list(d.keys()))


def get_path(d, p):
    parts = p.split(".")
    cur = d
    for k in parts:
        cur = cur.get(k, None)
    return cur


def merge(a, b):
    out = {}
    for k in a:
        out[k] = a[k]
    for k in b:
        if k in a and is_map(a[k]) and is_map(b[k]):
            out[k] = merge(a[k], b[k])
        else:
            out[k] = b[k]
    return out


def main():
    base = json.loads(
        '{"name":"app","debug":false,"server":{"host":"localhost","port":80},'
        '"tags":["a"]}'
    )
    over = json.loads('{"debug":true,"server":{"port":443},"tags":["b","c"]}')
    m = merge(base, over)
    js = json.dumps(m, sort_keys=True, separators=(",", ":"))
    path = "_m22_cfg.json"
    with open(path, "w", encoding="utf-8") as f:
        f.write(js)
    with open(path, encoding="utf-8") as f:
        m2 = json.loads(f.read())
    print("merged:" + js)
    print("name:" + get_path(m, "name"))
    print("host:" + get_path(m, "server.host"))
    print("port:" + str(get_path(m, "server.port")))
    print("debug:yes" if get_path(m, "debug") else "debug:no")
    print("tags:" + ",".join(get_path(m, "tags")))
    print("top_keys:" + str(count_keys(m)))
    print("roundtrip:ok"
          if json.dumps(m2, sort_keys=True, separators=(",", ":")) == js
          else "roundtrip:bad")


if __name__ == "__main__":
    main()
