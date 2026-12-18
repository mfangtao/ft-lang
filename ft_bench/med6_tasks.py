"""Medium generation benchmark v6 task set (return / T-tail / Guard).

Protocol: one-shot FT then Python reference, both complete before first run.
Features exercised: `return` early-exit, T-tail as function tail, Guard special form.

Each task: id, prompt, checks (whitespace-insensitive substring match against stdout).
Solutions live in ft_bench/med6/<id>.{ft,py}.
"""
from __future__ import annotations

TASKS = [
    {
        "id": "m27_opsafe",
        "prompt": (
            "Safe integer batch calculator (return / T-tail / Guard). "
            "kind(n) is a T-tail that returns 'neg'/'zero'/'pos'. "
            "safe_div(a,b) returns null via bare-value tail when b==0, else a/b "
            "(floor div for ints). apply(op,a,b) early-returns each op result; "
            "unknown op returns null; '%' wraps the op in Guard so div0 → null. "
            "fmt_job(op,a,b) returns 'op:a,b=r(kind)' or 'op:a,b=err' when the "
            "result is null. jobs = [[+,10,3],[-,10,3],[*,7,2],[/,7,2],[/,10,0],"
            "[%,-3,2],[%,7,0],[#,4,5]]. Print one fmt_job line per job, then "
            "ok:<n non-null>, err:<n null>, kinds:kind(0),kind(-1),kind(1)."
        ),
        "checks": [
            "+:10,3=13(pos)",
            "-:10,3=7(pos)",
            "*:7,2=14(pos)",
            "/:7,2=3(pos)",
            "/:10,0=err",
            "%:-3,2=1(pos)",
            "%:7,0=err",
            "#:4,5=err",
            "ok:5",
            "err:3",
            "kinds:zero,neg,pos",
        ],
    },
    {
        "id": "m28_rpn",
        "prompt": (
            "RPN evaluator with stack + Guard + early return. Each case is a "
            "list of tokens (int strings or + - * / %). run_rpn returns the final "
            "stack value when exactly one remains, else null via early return. "
            "Underflow (stack < 2 on an op), a bad token (Guard(Iv), null), or a "
            "guarded-op failure all return null. cases: "
            '[["3","4","+","2","*"], ["10","3","-","2","/"], ["5","0","/"], '
            '["1","+"], ["6","7"], ["2","3","*","4","+"]]. '
            "Print case<i>:<value or err> for each, then ok:<n> err:<n> "
            "(value 14,3,err,err,err,10). Use return for early exits and T-tail "
            "in a helper that classifies a result as 'val' or 'err'."
        ),
        "checks": [
            "case0:14",
            "case1:3",
            "case2:err",
            "case3:err",
            "case4:err",
            "case5:10",
            "ok:3",
            "err:3",
        ],
    },
    {
        "id": "m29_rowgate",
        "prompt": (
            "Row-gate pipeline (return / T-tail / Guard). rows = "
            '["alice 88","bob bad","carol 95","dave","erin 72","frank 100",'
            '"gina -5","hank 88 extra"]. row_status(row) early-returns '
            "'bad-fields' if Sp(row,' ') length != 2, 'bad-name' if the name is "
            "empty, 'bad-num' when Guard(Iv(score),null) is null, 'bad-range' if "
            "the score is outside 0..100, else 'ok'. letter(score) is nested "
            "T-tail: >=90 A, >=80 B, >=70 C, else D. Print status:<row index>:<s> "
            "and letter:<name>:<letter> only for ok rows. Then counts "
            "ok/bad-fields/bad-name/bad-num/bad-range, and grades:A,B,C,D counts. "
            "Expected statuses: ok,bad-num,ok,bad-fields,ok,ok,bad-range,bad-fields. "
            "Letters: alice B, carol A, erin C, frank A."
        ),
        "checks": [
            "status:0:ok",
            "status:1:bad-num",
            "status:2:ok",
            "status:3:bad-fields",
            "status:4:ok",
            "status:5:ok",
            "status:6:bad-range",
            "status:7:bad-fields",
            "letter:alice:B",
            "letter:carol:A",
            "letter:erin:C",
            "letter:frank:A",
            "ok:4",
            "bad_fields:2",
            "bad_num:1",
            "bad_range:1",
            "A:2",
            "B:1",
            "C:1",
            "D:0",
        ],
    },
]
