"""Medium generation benchmark v7 task set (nested maps/lists + parse-sensitive shapes).

Protocol: one-shot FT then Python reference, both complete before first run.
Features exercised: nested map/list/index assign, map-of-maps, list-of-maps,
map-of-lists-of-maps, L8-safe bind-before-block shapes, Flatten/Mp/Srt/K/G.

Each task: id, prompt, checks (whitespace-insensitive substring match against stdout).
Solutions live in ft_bench/med7/<id>.{ft,py}.
"""
from __future__ import annotations

TASKS = [
    {
        "id": "m30_deptree",
        "prompt": (
            "Org tree as nested maps (map-of-maps with list values + parse-sensitive "
            "bind-before-block). tree[name] = {\"kids\":[child names], \"score\":n}. "
            "Nodes: root kids [a,b] score 10; a kids [c,d] score 1; b kids [] score 2; "
            "c kids [] score 3; d kids [e] score 4; e kids [] score 5. "
            "rollup(n) = own score + sum of rollup(kids) (recursive). "
            "depth(n) = 1 if leaf else 1+max(depth(kids)). "
            "leaves(n,out) DFS-appends leaf names to out. "
            "Bind each node map to a name before inserting (L8-safe), and bind "
            "cfg={\"deep\":1} / xs=[{\"k\":5}] before any T-block that reads them. "
            "Print rollup for e,d,c,a,b,root as rollup_<n>:<v>; depth_root:<d>; "
            "depth_a:<d>; leaves:<csv>; n_nodes:<n>; max_score:<n>; "
            "cfg:hi if G(cfg,\"deep\",0)>1 else cfg:lo; "
            "xs:ok if xs[0][\"k\"]>3 else xs:no."
        ),
        "checks": [
            "rollup_e:5",
            "rollup_d:9",
            "rollup_c:3",
            "rollup_a:13",
            "rollup_b:2",
            "rollup_root:25",
            "depth_root:4",
            "depth_a:3",
            "leaves:c,e,b",
            "n_nodes:6",
            "max_score:10",
            "cfg:lo",
            "xs:ok",
        ],
    },
    {
        "id": "m31_matrix",
        "prompt": (
            "Nested list matrix ops + nested index assign (parse-sensitive deep index). "
            "m = [[1,2,3],[4,5,6],[7,8,9]] (3x3). "
            "Build transpose t[i][j]=m[j][i] via nested while + nested assign. "
            "Print m00, m12, t01, t11, t20; row0/row1/row2 sums; "
            "col0/col1/col2 sums; trace (sum of diagonal). "
            "Flatten m to a 1-D list and print flat as comma-separated ints. "
            "Then set m[1][2]=99 and print after_set. "
            "diag = [m[0][0],m[1][1],m[2][2]] printed comma-separated. "
            "Use nested index reads/writes only (no map literals in block-head position)."
        ),
        "checks": [
            "m00:1",
            "m12:6",
            "t01:4",
            "t11:5",
            "t20:3",
            "row0:6",
            "row1:15",
            "row2:24",
            "col0:12",
            "col1:15",
            "col2:18",
            "trace:15",
            "flat:1,2,3,4,5,6,7,8,9",
            "after_set:99",
            "diag:1,5,9",
        ],
    },
    {
        "id": "m32_ledger",
        "prompt": (
            "Nested map-of-lists-of-maps ledger (accounts -> tx list -> {amt,tag} map). "
            "accounts[\"alice\"] = [{amt:10,tag:\"food\"},{amt:5,tag:\"food\"},"
            "{amt:20,tag:\"rent\"}]; "
            "accounts[\"bob\"] = [{amt:7,tag:\"food\"},{amt:50,tag:\"rent\"}]; "
            "accounts[\"carol\"] = [{amt:3,tag:\"fun\"}]. "
            "Bind each tx list to a name before insert (L8-safe). "
            "Walk sorted account names: print name:account_total. "
            "Then walk sorted tags: print tag:tag_total (food 22, fun 3, rent 70). "
            "Print grand:<sum all>, n_tx:<count>, max_acct:<name with highest total>. "
            "Use G/H for safe map reads; string keys only."
        ),
        "checks": [
            "alice:35",
            "bob:57",
            "carol:3",
            "food:22",
            "fun:3",
            "rent:70",
            "grand:95",
            "n_tx:6",
            "max_acct:bob",
        ],
    },
]
