"""Medium generation benchmark v4 task set (file IO + JSON + time era).

Protocol: one-shot FT then Python reference, both complete before first run.
Features exercised: Read/Write/App/Exist, JsonP/JsonS, Now/FmtTime/Since, Lines.

Each task: id, prompt, checks (whitespace-insensitive substring match against stdout).
Solutions live in ft_bench/med4/<id>.{ft,py}.
"""
from __future__ import annotations

TASKS = [
    {
        "id": "m21_logstats",
        "prompt": (
            "Log-tail stats. Write a 5-line access log (each line '<epoch> <LEVEL> <msg>') "
            "to a file, read it back, parse epochs and levels. Report total lines, tail=last "
            "3 lines, counts of ERROR/WARN/INFO over the whole log, earliest epoch as "
            "FmtTime, latest epoch as FmtTime, span (latest-earliest), integer average epoch, "
            "a JSON object of per-level counts (JsonS, keys sorted), and how many ERROR rows "
            "are in the tail. Use Read/Write/Lines/FmtTime/JsonS."
        ),
        "checks": [
            "total:5",
            "tail:3",
            "errors:2",
            "warns:1",
            "infos:2",
            "first:1970-01-01T00:01:40Z",
            "last:1970-01-01T00:05:00Z",
            "span:200",
            "avg:200",
            'levels:{"ERROR":2,"INFO":2,"WARN":1}',
            "tail_errors:2",
        ],
    },
    {
        "id": "m22_configmerge",
        "prompt": (
            "Deep-merge two JSON configs. Parse base "
            '{"name":"app","debug":false,"server":{"host":"localhost","port":80},"tags":["a"]} '
            'and override {"debug":true,"server":{"port":443},"tags":["b","c"]}. Deep merge: '
            "recurse when both sides are objects, else override wins. Serialize merged with "
            "JsonS, write to a file, read back, re-parse and verify a round-trip. Print "
            "merged:<json>, host, port, debug as yes/no, tags joined by comma, roundtrip:ok|bad. "
            "Use JsonP/JsonS/Read/Write and a recursive merge."
        ),
        "checks": [
            'merged:{"debug":true,"name":"app","server":{"host":"localhost","port":443},'
            '"tags":["b","c"]}',
            "name:app",
            "host:localhost",
            "port:443",
            "debug:yes",
            "tags:b,c",
            "top_keys:4",
            "roundtrip:ok",
        ],
    },
    {
        "id": "m23_counter",
        "prompt": (
            "Timestamped counter via a JSON state file. Seed state "
            '{"count":0,"first":0,"last":0,"hist":[]}, write and read it back with JsonS/JsonP. '
            "Then step through epochs [0,86400,172800]: each step increments count, on the "
            "first step sets first=e, always sets last=e, and appends FmtTime(e) to hist. "
            "Write the final state back, read it, and report count, FmtTime(first), "
            "FmtTime(last), hist joined by '|', span in whole days ((last-first)/86400), "
            "whether Since(last)>=0 (age:nonneg|neg), and the final JsonS. Use "
            "Read/Write/JsonP/JsonS/FmtTime/Since/Exist."
        ),
        "checks": [
            "exist:yes",
            "count:3",
            "first:1970-01-01T00:00:00Z",
            "last:1970-01-03T00:00:00Z",
            "hist:1970-01-01T00:00:00Z|1970-01-02T00:00:00Z|1970-01-03T00:00:00Z",
            "span_days:2",
            "age:nonneg",
            'json:{"count":3,"first":0,"hist":["1970-01-01T00:00:00Z",'
            '"1970-01-02T00:00:00Z","1970-01-03T00:00:00Z"],"last":172800}',
        ],
    },
]
