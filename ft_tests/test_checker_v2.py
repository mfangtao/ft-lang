"""Type checker v2 tests: literal types, E201 binop mismatch, W201 annotation mismatch.

Runtime still coerces (e.g. `1 + "a"` -> `"1a"`); these checks are static-only
strictness at `ft check` level. Codes documented in ft_docs/DIAG_CODES.md.
"""
from ft.checker import check_source, infer_type
from ft.parser import parse
from ft import ast as A


def codes(src):
    return {d.code for d in check_source(src)}


def diags_with(src, code):
    return [d for d in check_source(src) if d.code == code]


# ---- literal type inference -----------------------------------------------
def test_infer_literal_types():
    prog = parse('F main(){a=1 b=1.5 c="x" d=true e=[1] f={k:1} g=Pt{x:1} h=Ok(1)}')
    body = [d for d in prog.decls if getattr(d, "name", "") == "main"][0].body
    vals = {st.name: infer_type(st.value) for st in body if isinstance(st, A.Assign)}
    assert vals["a"] == "int"
    assert vals["b"] == "float"
    assert vals["c"] == "str"
    assert vals["d"] == "bool"
    assert vals["e"] == "list"
    assert vals["f"] == "map"
    assert vals["g"] == "record"
    assert vals["h"] == "Result"


# ---- E201: incompatible binary-op literals -------------------------------
def test_e201_num_plus_str():
    assert "E201" in codes('F main(){O(1+"a")}')


def test_e201_str_plus_num():
    assert "E201" in codes('F main(){O("a"+1)}')


def test_e201_arith_with_str():
    assert "E201" in codes('F main(){O(2*"x")}')
    assert "E201" in codes('F main(){O(2-"x")}')


def test_e201_message():
    d = diags_with('F main(){O(1+"a")}', "E201")
    assert len(d) == 1
    assert "int" in d[0].message and "str" in d[0].message
    assert d[0].severity == "error"


def test_no_e201_valid_binops():
    # numeric arith, string concat, list concat — all fine
    assert "E201" not in codes('F main(){O(1+2*3)}')
    assert "E201" not in codes('F main(){O("a"+"b")}')
    assert "E201" not in codes('F main(){O([1]+[2])}')


def test_no_e201_unknown_operands():
    # variables / calls are unknown — never flagged
    assert "E201" not in codes('F add(a,b)=a+b\nF main(){O(add(1,2))}')
    assert "E201" not in codes('F f(n)=n\nF main(){O(f(1)+"x")}')


# ---- W201: annotated param vs call-arg literal ---------------------------
def test_w201_param_literal_mismatch():
    assert "W201" in codes('F g(x:s)=x\nF main(){O(g(5))}')


def test_w201_param_ok_no_warn():
    assert "W201" not in codes('F g(x:s)=x\nF main(){O(g("hi"))}')
    assert "W201" not in codes('F g(x:n)=x\nF main(){O(g(5))}')


def test_w201_param_unannotated_never_flags():
    assert "W201" not in codes('F g(x)=x\nF main(){O(g(5))}')


def test_w201_param_message():
    d = diags_with('F g(x:s)=x\nF main(){O(g(5))}', "W201")
    assert any("parameter" in x.message and "int" in x.message for x in d)
    assert all(x.severity == "warn" for x in d)


# ---- W201: return type vs tail literal -----------------------------------
def test_w201_return_literal_mismatch():
    assert "W201" in codes('F h() s = 5\nF main(){O(h())}')


def test_w201_return_ok_no_warn():
    assert "W201" not in codes('F h() s = "hi"\nF main(){O(h())}')
    assert "W201" not in codes('F h() n = 5\nF main(){O(h())}')


def test_w201_return_unannotated_never_flags():
    assert "W201" not in codes('F h() = 5\nF main(){O(h())}')


def test_w201_return_message():
    d = diags_with('F h() s = 5\nF main(){O(h())}', "W201")
    assert any("declares" in x.message and "returns" in x.message for x in d)


# ---- regressions: existing codes preserved -------------------------------
def test_existing_codes_still_fire():
    c = codes("F add(a,b)=a+b\nF main(){O(add(1)) O(nope)}")
    assert "E001" in c and "E002" in c
    c2 = codes("R Pt{x,y}\nF f(n: int)=1\nF main(){p=Pt{z:1} O(p.x)}")
    assert "E003" in c2 and "W103" in c2 and "W101" in c2


def test_no_false_positive_on_fib():
    src = "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10))}"
    c = codes(src)
    assert "E201" not in c and "W201" not in c
    assert not any(d.severity == "error" for d in check_source(src))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
