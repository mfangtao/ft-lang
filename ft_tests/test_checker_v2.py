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


# ---- env type tracking: E201 on known non-literal operands ---------------
def test_e201_env_bool_plus_int():
    assert "E201" in codes("F main(){b=true O(b+1)}")


def test_e201_env_null_times():
    assert "E201" in codes("F main(){x=null O(x*2)}")


def test_e201_env_list_plus_int():
    assert "E201" in codes("F main(){xs=[1] O(xs+1)}")


def test_e201_env_map_plus_map():
    assert "E201" in codes('F main(){m={"a":1} O(m+m)}')


def test_e201_env_reassign_clears_type():
    # x rebinds to a call (unknown) — no flag on later use
    assert "E201" not in codes("F id(v)=v\nF main(){x=1 x=id(x) O(x+1)}")


def test_e201_env_valid_paths_clean():
    assert "E201" not in codes("F main(){x=1 x=x+1 O(x)}")
    assert "E201" not in codes('F main(){s="" s=s+"a" O(s)}')
    assert "E201" not in codes("F main(){xs=[1] ys=[2] O(xs+ys)}")


def test_e201_param_ann_num_plus_str():
    # annotated param `(a:n)` is a known number — num+str family flags
    assert "E201" in codes('F f(a:n){a+"x"}\nF main(){O(f(2))}')


def test_e201_foreach_str_elem():
    # V c "ab" binds c:str; int+str flags (matches literal num+str rule)
    assert "E201" in codes('F main(){s=0 V c "ab"{s=s+c} O(s)}')


# ---- E203: not callable ---------------------------------------------------
def test_e203_call_local_non_fn():
    assert "E203" in codes("F main(){x=5 O(x(1))}")


def test_e203_call_literal():
    assert "E203" in codes("F main(){O(5(1))}")
    assert "E203" in codes('F main(){O("x"())}')


def test_e203_call_str_var():
    assert "E203" in codes('F main(){s="x" O(s(1))}')


def test_e203_call_null_and_map():
    assert "E203" in codes("F main(){x=null O(x())}")
    assert "E203" in codes("F main(){m={} O(m())}")


def test_e203_no_flag_on_valid_calls():
    assert "E203" not in codes("F f(){1}\nF main(){O(f())}")
    assert "E203" not in codes("F main(){f=(a)=>a+1 O(f(1))}")
    assert "E203" not in codes("F main(){O(O(1))}")
    assert "E203" not in codes("F main(){O(Ok(1))}")


# ---- E204: not indexable --------------------------------------------------
def test_e204_index_int_bool_null():
    assert "E204" in codes("F main(){x=5 O(x[0])}")
    assert "E204" in codes("F main(){b=true O(b[0])}")
    assert "E204" in codes("F main(){x=null O(x[0])}")
    assert "E204" in codes("F main(){x=1.5 O(x[0])}")


def test_e204_no_flag_on_indexable():
    assert "E204" not in codes("F main(){xs=[1,2] O(xs[0])}")
    assert "E204" not in codes('F main(){m={"a":1} O(m["a"])}')
    assert "E204" not in codes('F main(){s="ab" O(s[0])}')
    # unknown (call result) never flagged
    assert "E204" not in codes("F f()=[1]\nF main(){O(f()[0])}")


# ---- env W201: annotated param vs known-typed variable --------------------
def test_w201_env_arg_mismatch():
    assert "W201" in codes('F g(x:s){x}\nF main(){n=5 O(g(n))}')


def test_w201_env_arg_ok():
    assert "W201" not in codes('F g(x:n){x}\nF main(){n=5 O(g(n))}')


# ---- return-type inference: call results feed E201/E203/E204/W201 ---------
def test_ret_annotated_call_e201():
    assert "E201" in codes('F f() n = 5\nF main(){O(f()+"x")}')
    assert "E201" in codes('F f() s = "a"\nF main(){O(f()+1)}')
    assert "E201" in codes('F f() l = [1]\nF main(){O(f()+1)}')


def test_ret_annotated_call_clean():
    assert "E201" not in codes('F f() n = 5\nF main(){O(f()+1)}')
    assert "E201" not in codes('F f() s = "a"\nF main(){O(f()+"b")}')


def test_ret_inferred_chain_e201():
    # unannotated chain: b()=5 → int, a()=b()+1 → int
    assert "E201" in codes('F b()=5\nF a()=b()+1\nF main(){O(a()+"x")}')


def test_ret_env_bind_e201():
    assert "E201" in codes('F f() n = 5\nF main(){x=f() O(x+"s")}')


def test_ret_call_arg_w201():
    assert "W201" in codes('F g(x:s)=x\nF f() n = 5\nF main(){O(g(f()))}')
    assert "W201" not in codes('F g(x:n)=x\nF f() n = 5\nF main(){O(g(f()))}')


def test_ret_call_e203_e204():
    # calling / indexing a call result whose return type is non-func / num
    assert "E203" in codes('F f() n = 5\nF main(){O(f()())}')
    assert "E204" in codes('F f() n = 5\nF main(){O(f()[0])}')
    assert "E204" in codes('F f() n = 5\nF main(){x=f() O(x[0])}')


def test_ret_return_stmt():
    assert "E201" in codes('F f(){return 1}\nF main(){O(f()+"x")}')
    # divergent return types stay unknown — never flagged
    assert not any(d.severity == "error" for d in check_source(
        'F f(){T true:{return 1}:{return "a"}}\nF main(){O(f())}'))


def test_ret_no_flag_unknown_forms():
    # unannotated with unknown tail, body-local bind, local shadow, func ret
    assert "E201" not in codes('F f(n)=n\nF main(){O(f(1)+"x")}')
    assert "E201" not in codes('F f(){x=5 x}\nF main(){O(f()+"x")}')
    # local var shadows the top-level fn — result type stays unknown
    assert "E201" not in codes('F f() n = 5\nF main(){f=(a)=>a O(f(1)+"x")}')
    assert "E203" not in codes('F f() f = (a)=>a\nF main(){O(f()(1))}')
    assert not any(d.severity == "error" for d in check_source(
        "F fib(n)=n<2?n:fib(n-1)+fib(n-2)\nF main(){O(fib(10))}"))


# ---- builtin return types (checker v5) ------------------------------------
def test_builtin_ret_e201():
    # Z→int, Lwr→str, Sm→num, Now→int, Write→bool, Since→float
    assert "E201" in codes('F main(){O(Z([1,2])+"x")}')
    assert "E201" in codes('F main(){O(Lwr("A")+1)}')
    assert "E201" in codes('F main(){O(Sm([1,2])+"x")}')
    assert "E201" in codes('F main(){O(Now()-"a")}')
    assert "E201" in codes('F main(){O(Since(0)*"a")}')
    assert "E201" in codes('F main(){b=Write("_chk.tmp","x") O(b+1)}')


def test_builtin_ret_clean_binops():
    assert "E201" not in codes('F main(){O(Z([1,2])+1)}')
    assert "E201" not in codes('F main(){O(Lwr("A")+"b")}')
    assert "E201" not in codes('F main(){O(Floor(1.5)+1)}')
    assert "E201" not in codes('F main(){O(Sm([1,2])*2)}')
    assert "E201" not in codes('F main(){O(Exist("_x")&&true)}')


def test_builtin_ret_e203_e204():
    # call / index a builtin result whose fixed type is non-func / non-indexable
    assert "E203" in codes('F main(){O(Z([1])())}')
    assert "E204" in codes('F main(){O(Z([1])[0])}')
    assert "E204" in codes('F main(){O(Pow(2,3)[0])}')
    assert "E204" in codes('F main(){x=Now() O(x[0])}')


def test_builtin_ret_env_bind():
    assert "E201" in codes('F main(){s=Lwr("A") O(s+1)}')
    assert "E201" not in codes('F main(){s=Lwr("A") O(s+"!")}')
    assert "E201" in codes('F main(){n=Z([1]) O(n+"x")}')
    assert "E201" not in codes('F main(){n=Z([1]) O(n+1)}')


def test_builtin_ret_w201():
    # annotated user-fn param fed a builtin result
    assert "W201" in codes('F g(x:s)=x\nF main(){O(g(Z([1])))}')
    assert "W201" not in codes('F g(x:n)=x\nF main(){O(g(Z([1])))}')
    assert "W201" in codes('F h() s = Z([1])\nF main(){O(h())}')


def test_builtin_ret_special_cases():
    # C: either side str → str; both list → list
    assert "E201" in codes('F main(){xs=[1] O(C(xs,"a")+1)}')
    assert "E201" not in codes('F main(){xs=[1] O(C(xs,[2])+[3])}')
    # P/Sl identity of a known list/str first arg
    assert "E201" in codes('F main(){xs=[1] O(P(xs,2)+1)}')
    assert "E201" in codes('F main(){s="ab" O(Sl(s,0,1)+1)}')
    # Or: known non-null a wins; null a → b
    assert "E201" not in codes('F main(){O(Or(1,"a")+1)}')
    assert "E201" in codes('F main(){O(Or(null,"a")+1)}')
    # Ab / min / clamp keep the numeric type of their args
    assert "E201" in codes('F main(){O(Ab(-1.5)+"x")}')
    assert "E201" not in codes('F main(){O(Ab(-1.5)+1)}')
    assert "E201" in codes('F main(){O(Mn(1,2)+"x")}')
    assert "E201" not in codes('F main(){O(Mn(1.5,2.5)+1)}')
    assert "E201" in codes('F main(){O(Clamp(1,0,2)+"x")}')
    assert "E201" not in codes('F main(){O(Clamp(1,0,2)+1)}')
    # del on a known map → map
    assert "E201" in codes('F main(){m={"a":1} O(D(m,"a")+1)}')
    # min/max of a single unknown list stays unknown (elems may be str)
    assert "E201" not in codes('F main(){xs=["a"] O(Mn(xs)+1)}')


def test_builtin_ret_shadowed():
    # local binding / user fn shadows the builtin name — never claim the table type
    assert "E201" not in codes('F main(){Z=(a)=>a+1 O(Z([1])+"x")}')
    assert "E201" not in codes('F Z() s = "x"\nF main(){O(Z()+"y")}')
    # user fn shadowing a builtin: its own return type wins
    assert "E201" in codes('F Z() s = "x"\nF main(){O(Z()+1)}')


# ---- E205: bad index key on list/str --------------------------------------
def test_e205_list_str_key_get():
    assert "E205" in codes('F main(){xs=[1] O(xs["a"])}')
    assert "E205" in codes('F main(){xs=[1] O(xs[null])}')
    assert "E205" in codes('F main(){xs=[1] O(xs[1.5])}')
    assert "E205" in codes('F main(){xs=[1] O(xs[[1]])}')
    assert "E205" in codes('F main(){s="ab" O(s["x"])}')
    assert "E205" in codes('F main(){s="ab" O(s[null])}')
    # builtin result as key (Lwr → str)
    assert "E205" in codes('F main(){xs=[1] O(xs[Lwr("A")])}')


def test_e205_assign_key():
    assert "E205" in codes('F main(){xs=[1] xs["a"]=2}')
    assert "E205" in codes('F main(){xs=[1] xs[null]=2}')


def test_e205_no_flag():
    # int key ok; bool works at runtime (True==1); map takes any key
    assert "E205" not in codes('F main(){xs=[1] O(xs[0])}')
    assert "E205" not in codes('F main(){xs=[1] O(xs[true])}')
    assert "E205" not in codes('F main(){m={"a":1} O(m[true])}')
    assert "E205" not in codes('F main(){m={"a":1} O(m[1.5])}')
    # unknown key (param, no annotation) never flagged
    assert "E205" not in codes('F g(n){xs=[1] O(xs[n])}\nF main(){O(g(0))}')
    # num annotation may be int at runtime → narrow, not flagged
    assert "E205" not in codes('F g(n:n){xs=[1] O(xs[n])}\nF main(){O(g(0))}')
    # non-indexable object stays E204, not E205
    assert "E205" not in codes('F main(){x=5 O(x["a"])}')
    assert "E204" in codes('F main(){x=5 O(x["a"])}')


def test_e205_message():
    d = diags_with('F main(){xs=[1] O(xs["a"])}', "E205")
    assert len(d) == 1
    assert "int key" in d[0].message and "str" in d[0].message
    assert d[0].severity == "error"


# ---- division result type matches VM floor-div ----------------------------
def test_div_int_stays_int():
    # VM/JS: int/int floors to int → indexable, not a float key
    assert "E205" not in codes('F main(){xs=[1,2,3] n=Z(xs) mid=n/2 O(xs[mid])}')
    assert "E201" not in codes('F main(){n=6 O(n/2+1)}')
    # a float operand → true division → float
    assert "E205" in codes('F main(){xs=[1,2,3] mid=6.0/2 O(xs[mid])}')
    # num operand: runtime int or float → unknown, never flagged
    assert "E205" not in codes('F g(a:n){xs=[1] mid=a/2 O(xs[mid])}\nF main(){O(g(6))}')


# ---- record field types (checker v6) ---------------------------------------
def test_rec_field_env_e201():
    # annotated field `x:n` → p.x is num → num+str flags
    assert "E201" in codes('R Pt{x:n,y:n}\nF main(){p=Pt{x:1,y:2} O(p.x+"a")}')
    assert "E201" not in codes('R Pt{x:n,y:n}\nF main(){p=Pt{x:1,y:2} O(p.x+1)}')


def test_rec_field_inferred_from_literals():
    # untyped field with uniform RecLit literals → inferred (records immutable)
    assert "E201" in codes('R Pt{x}\nF main(){p=Pt{x:1} O(p.x+"a")}')
    assert "E201" not in codes('R Pt{x}\nF main(){p=Pt{x:1} O(p.x+1)}')
    # unknown construction site blocks inference — never flagged
    assert "E201" not in codes('R Pt{x}\nF g(v)=Pt{x:v}\nF main(){p=g("s") O(p.x+1)}')


def test_rec_field_e003_missing_field():
    assert "E003" in codes('R Pt{x:n}\nF main(){p=Pt{x:1} O(p.z)}')
    # existing RecLit-field E003 preserved
    assert "E003" in codes('R Pt{x,y}\nF main(){O(Pt{z:1})}')


def test_rec_field_e203_e204_e205():
    assert "E203" in codes('R Pt{x:n}\nF main(){p=Pt{x:1} O(p.x())}')
    assert "E204" in codes('R Pt{x:n}\nF main(){p=Pt{x:1} O(p.x[0])}')
    assert "E205" in codes('R Pt{xs:l}\nF main(){p=Pt{xs:[1]} O(p.xs["a"])}')
    # valid index / call never flagged
    assert "E204" not in codes('R Pt{xs:l}\nF main(){p=Pt{xs:[1]} O(p.xs[0])}')


def test_rec_field_w201():
    # annotated return vs field type
    assert "W201" in codes('R Pt{x:n}\nF f(p:Pt) s = p.x\nF main(){O(f(Pt{x:1}))}')
    assert "W201" not in codes('R Pt{x:n}\nF f(p:Pt) n = p.x\nF main(){O(f(Pt{x:1}))}')
    # annotated call-arg fed a field value
    assert "W201" in codes('R Pt{x:n}\nF g(s:s)=s\nF main(){p=Pt{x:1} O(g(p.x))}')


def test_rec_field_annotated_param_and_return():
    # `p:Pt` binds env_rec; no W103 for declared record names
    assert "W103" not in codes('R Pt{x:n}\nF f(p:Pt) n = p.x\nF main(){O(f(Pt{x:1}))}')
    # record-returning fn → mk().x typed (fn_rec)
    assert "E201" in codes('R Pt{x:n}\nF mk() Pt = Pt{x:1}\nF main(){O(mk().x+"a")}')
    assert "E003" in codes('R Pt{x:n}\nF mk() Pt = Pt{x:1}\nF main(){O(mk().z)}')
    assert "E201" not in codes('R Pt{x:n}\nF mk() Pt = Pt{x:1}\nF main(){O(mk().x+1)}')


def test_rec_field_nested():
    # record-typed field `inner:Pt` → b.inner.x typed, chains resolve
    src = 'R Pt{x:n}\nR Box{inner:Pt}\nF main(){b=Box{inner:Pt{x:1}} O(b.inner.x+1)}'
    assert not any(d.severity == "error" for d in check_source(src))
    src2 = 'R Pt{x:n}\nR Box{inner:Pt}\nF main(){b=Box{inner:Pt{x:1}} O(b.inner.x+"a")}'
    assert "E201" in codes(src2)
    src3 = 'R Pt{x:n}\nR Box{inner:Pt}\nF main(){b=Box{inner:Pt{x:1}} O(b.inner.z)}'
    assert "E003" in codes(src3)


def test_rec_field_rebind_clears():
    # rebind to a non-record clears env_rec — later field access unknown
    assert "E003" not in codes('R Pt{x:n}\nF main(){p=Pt{x:1} p=5 O(p)}')
    # shadowed record-returning fn name → no claim
    assert "E201" not in codes('R Pt{x:n}\nF mk() Pt = Pt{x:1}\nF main(){mk=(a)=>a O(mk(1)+"x")}')


def test_rec_lit_value_vs_field_ann_w201():
    assert "W201" in codes('R Pt{x:n}\nF main(){p=Pt{x:"s"} O(p.x)}')
    assert "W201" not in codes('R Pt{x:n}\nF main(){p=Pt{x:1} O(p.x)}')
    # record-typed field mismatch
    assert "W201" in codes('R Pt{x:n}\nR Box{inner:Pt}\nF main(){b=Box{inner:"nope"} O(b)}')


# ---- multi-assign destructuring element types (checker v6) ------------------
def test_multi_assign_elem_types():
    # a, b = 1, 2 → both int (ListLit desugar); str literal value → str elems
    assert "E201" in codes('F main(){a,b="hi" O(a+1)}')
    assert "E201" not in codes('F main(){a,b=1,2 O(a+b)}')
    # mixed / unknown element types stay unknown — never flagged
    assert "E201" not in codes('F main(){a,b=1,"x" O(a+1)}')
    assert "E201" not in codes('F g(v)=v\nF main(){a,b=g(1),g(2) O(a+"x")}')


# ---- for-each over env-tracked containers (checker v6) ----------------------
def test_foreach_env_elem():
    # xs=[1,2] records elem type int → V x xs binds x:int
    assert "E201" in codes('F main(){xs=[1,2] V x xs{O(x+"a")}}')
    assert "E201" not in codes('F main(){xs=[1,2] V x xs{O(x+1)}}')
    # string alias carries elem str
    assert "E201" in codes('F main(){s="ab" t=s V c t{O(c+1)}}')
    # rebind to unknown clears the elem type
    assert "E201" not in codes('F g(v)=v\nF main(){xs=[1,2] xs=g(xs) V x xs{O(x+"a")}}')


# ---- E206: field access on known non-record (checker v7) --------------------
def test_e206_field_on_non_record():
    # runtime `field on <t>` for these types — always an error
    assert "E206" in codes('F main(){x=5 O(x.y)}')
    assert "E206" in codes('F main(){x=1.5 O(x.foo)}')
    assert "E206" in codes('F main(){s="ab" O(s.foo)}')
    assert "E206" in codes('F main(){b=true O(b.foo)}')
    assert "E206" in codes('F main(){n=null O(n.foo)}')
    assert "E206" in codes('F main(){xs=[1] O(xs.foo)}')
    assert "E206" in codes('F main(){f=(x)=>x O(f.foo)}')
    d = diags_with('F main(){x=5 O(x.y)}', "E206")
    assert len(d) == 1 and d[0].severity == "error"
    assert "int" in d[0].message


def test_e206_from_annotations_and_inference():
    # annotated params (n/s/l) and builtin/fn return types feed the check
    assert "E206" in codes('F g(a:n)=a.foo\nF main(){O(g(1))}')
    assert "E206" in codes('F g(a:s)=a.foo\nF main(){O(g("x"))}')
    assert "E206" in codes('F main(){O(Z([1]).foo)}')
    assert "E206" in codes('F f() n = 1\nF main(){O(f().foo)}')
    # nested: field typed int then .foo on it
    assert "E206" in codes('R Pt{x:n}\nF main(){p=Pt{x:1} O(p.x.foo)}')
    # for-each elem type
    assert "E206" in codes('F main(){V x [1,2]{O(x.foo)}}')


def test_e206_not_flagged():
    # map field access returns null at runtime — legal, never flagged
    assert "E206" not in codes('F main(){d={"a":1} O(d.foo)}')
    assert "E206" not in codes('F g(a:m)=a.foo\nF main(){O(g({}))}')
    # record / Result field access is legal
    assert "E206" not in codes('R Pt{x:n}\nF main(){p=Pt{x:1} O(p.x)}')
    assert "E206" not in codes('F main(){r=Ok(1) O(r.v)}')
    # unknown types are never flagged
    assert "E206" not in codes('F g(v)=v\nF main(){O(g(1).foo)}')
    # missing field on a tracked record stays E003, not E206
    src = 'R Pt{x:n}\nF mk() Pt = Pt{x:1}\nF main(){O(mk().z)}'
    assert "E003" in codes(src) and "E206" not in codes(src)


def test_div_num_provenance_param_path():
    # `/` with a num operand (param `a:n`) yields num, not unknown — so the
    # result feeds E201/E203/E204/E206 like any other known type (ROADMAP30_F #159)
    assert "E201" in codes('F f(a:n)=a/2\nF main(){O(f(1)+"x")}')
    assert "E201" in codes('F f(a:n){O(a/2+"x")}\nF main(){f(1)}')
    assert "E203" in codes('F f(a:n)=a/2\nF main(){O(f(1)())}')
    assert "E204" in codes('F f(a:n)=a/2\nF main(){O(f(1)[0])}')
    assert "E206" in codes('F f(a:n)=a/2\nF main(){O(f(1).x)}')
    d = diags_with('F f(a:n)=a/2\nF main(){O(f(1)+"x")}', "E201")
    assert len(d) == 1 and "num" in d[0].message


def test_div_num_provenance_container_path():
    # container element types (list literal / foreach) feed `/` provenance too
    assert "E201" in codes('F main(){xs=[1.5,2.5] V x xs{O(x/2+"x")}}')
    assert "E201" in codes('F main(){xs=[1,2] V x xs{O(x/2+"x")}}')
    # int/int still floors to int (v5 rule unchanged)
    assert "E201" in codes('F main(){a=1 O(a/2+"x")}')
    # float operand → float
    assert "E201" in codes('F main(){O(1.5/2+"x")}')


def test_div_num_provenance_not_flagged():
    # num as an index key is not always-fail (may be int) — never E205
    assert "E205" not in codes('F f(a:n)=a/2\nF main(){xs=[1] O(xs[f(1)])}')
    # annotated return matching num → no W201
    assert "W201" not in codes('F f(a:n) n = a/2\nF main(){O(f(1))}')
    # annotation contradiction is a real W201
    assert "W201" in codes('F f(a:n) s = a/2\nF main(){O(f(1))}')
    # pure numeric use stays clean
    assert not codes('F f(a:n)=a/2\nF main(){O(f(1)*2)}')


# ---- && / || deciding-operand result type ----------------------------------
def test_and_or_operand_type():
    # the result IS one of the operands (Python and/or), not always bool:
    # both sides same known type → that type (feeds E201/E203/E204 like a value)
    assert "E201" in codes('F main(){x=1&&2 O(x+"s")}')   # int+str policy
    d = diags_with('F main(){x=1&&2 O(x(1))}', "E203")
    assert len(d) == 1 and "int" in d[0].message           # accurate type, not bool
    assert "E204" in codes('F main(){x=1&&2 O(x[0])}')
    # str||str types as str (str+num is the E201 num/str family)
    assert "E201" in codes('F main(){x="a"||"b" O(x+1)}')
    # bool&&bool still types as bool — bool+str coerces at runtime, no diag
    assert not codes('F main(){x=true&&false O(x+"s")}')
    # mixed / unknown operand types stay unknown (never flagged)
    assert not codes('F main(){x=1&&"a" O(x)}')
    assert not codes('F g(v)=v\nF main(){O(g(1&&2))}')


def test_and_or_no_w201_on_args():
    # `1&&2` is int, so passing it to an n-annotated param is clean
    # (typed as bool before, which produced a spurious W201)
    assert "W201" not in codes('F g(x:n)=x\nF main(){O(g(1&&2))}')
    # ... while a str-annotated param still warns, and bool&&bool stays bool
    assert "W201" in codes('F g(x:s)=x\nF main(){O(g(1&&2))}')
    assert "W201" in codes('F g(x:n)=x\nF main(){O(g(true&&false))}')


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
