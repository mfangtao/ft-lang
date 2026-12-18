"""Operator matrix on the VM: arithmetic, comparison, string, list, map ops.

Each case is one generated pytest test; `python -m ft_tests.test_ops_matrix`
runs the same set without pytest.  Expected values pin documented behavior:
floor division (AGENT_CARD pitfall 2), Python-style `%`, type-strict `==`,
operand-returning `&&/||` (`&/|` are the same), JS-style truthiness.
"""
from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

from ft.api import run

ROOT = Path(__file__).resolve().parents[1]


def run_capture(src: str) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run(src)
    return buf.getvalue()


# (id, expr, expected printed line of O(expr))
EXPR_CASES: list[tuple[str, str, str]] = [
    # ---- integer arithmetic ----
    ("ar_add", "1+2", "3"),
    ("ar_sub", "10-4", "6"),
    ("ar_mul", "3*4", "12"),
    ("ar_div_floor", "7/2", "3"),
    ("ar_mod", "7%3", "1"),
    ("ar_prec_mul_first", "2+3*4", "14"),
    ("ar_prec_paren", "(2+3)*4", "20"),
    ("ar_sub_left_assoc", "1-2-3", "-4"),
    ("ar_div_chain", "100/10/2", "5"),
    ("ar_mul_add", "2*3+4", "10"),
    ("ar_zero_dividend", "0/5", "0"),
    ("ar_small_div", "3/5", "0"),
    ("ar_exact_div", "10/5", "2"),
    ("ar_mod_zero", "9%3", "0"),
    ("ar_mod_one", "1%1", "0"),
    ("ar_neg_sub", "0-5", "-5"),
    ("ar_neg_paren", "-(2+3)", "-5"),
    ("ar_neg_mul", "2*-3", "-6"),
    ("ar_neg_float_mul", "2*-3.5", "-7"),
    ("ar_nested_paren", "((1+2))*((3))", "9"),
    ("ar_big_add", "123456+654321", "777777"),
    ("ar_mul_zero", "42*0", "0"),
    ("ar_sub_negative", "3-10", "-7"),
    ("ar_div_precedence", "8/2/2/2", "1"),
    ("ar_mod_precedence", "2+7%3", "3"),
    ("ar_unary_precedence", "-2*3", "-6"),
    ("ar_three_terms", "1+2+3", "6"),
    ("ar_mixed_ops", "1+2*3-4", "3"),
    ("ar_paren_deep", "(((7)))", "7"),
    ("ar_zero_sub", "0-0", "0"),
    # ---- floor division on negatives (AGENT_CARD pitfall 2) ----
    ("fd_neg_num", "-7/2", "-4"),
    ("fd_neg_den", "7/-2", "-4"),
    ("fd_neg_both", "-7/-2", "3"),
    ("fd_near_zero_a", "-2/3", "-1"),
    ("fd_near_zero_b", "2/-3", "-1"),
    ("fd_pitfall_a", "(0-1)/2", "-1"),
    ("fd_pitfall_b", "(0-7)/2", "-4"),
    ("fd_big", "(0-100)/7", "-15"),
    # ---- modulo (Python sign rules) ----
    ("md_neg_num", "-7%3", "2"),
    ("md_neg_den", "7%-3", "-2"),
    ("md_neg_both", "-7%-3", "-1"),
    ("md_small_a", "-2%3", "1"),
    ("md_small_b", "2%-3", "-1"),
    ("md_five_two", "5%2", "1"),
    ("md_ten_five", "10%5", "0"),
    ("md_one_three", "1%3", "1"),
    # ---- float arithmetic ----
    ("fl_add_int", "1.5+1", "2.5"),
    ("fl_mul_whole", "1.5*2", "3"),
    ("fl_div", "3.0/2", "1.5"),
    ("fl_div2", "7.0/2", "3.5"),
    ("fl_sub", "2.5-1.25", "1.25"),
    ("fl_mul_half", "0.5*4", "2"),
    ("fl_real_div", "1/2.0", "0.5"),
    ("fl_real_div2", "10/4.0", "2.5"),
    ("fl_mod", "7.5%2", "1.5"),
    ("fl_mod2", "7%2.0", "1"),
    ("fl_sci_mul", "1e-3*1000", "1"),
    ("fl_sci_lit", "2.5E2", "250"),
    ("fl_sci_small", "1e-3", "0.001"),
    ("fl_sum_repr", "0.1+0.2", "0.30000000000000004"),
    ("fl_neg", "-2.5", "-2.5"),
    ("fl_whole_print", "100.0", "100"),
    ("fl_half_print", "0.5", "0.5"),
    ("fl_add_floats", "1.25+1.25", "2.5"),
    ("fl_mul_zero", "3.14*0", "0"),
    ("fl_div_floats", "0.75/0.25", "3"),
    # ---- integer comparisons ----
    ("cmp_lt_t", "1<2", "true"),
    ("cmp_lt_f", "2<1", "false"),
    ("cmp_le_t", "2<=2", "true"),
    ("cmp_le_f", "3<=2", "false"),
    ("cmp_gt_t", "3>2", "true"),
    ("cmp_gt_f", "2>2", "false"),
    ("cmp_ge_t", "2>=2", "true"),
    ("cmp_ge_f", "1>=2", "false"),
    ("cmp_eq_t", "1==1", "true"),
    ("cmp_eq_f", "1==2", "false"),
    ("cmp_ne_t", "1!=2", "true"),
    ("cmp_ne_f", "1!=1", "false"),
    # ---- float / mixed numeric comparisons ----
    ("cmpf_lt", "1.5<2", "true"),
    ("cmpf_gt", "1.5>1.4", "true"),
    ("cmpf_eq_int", "2.0==2", "true"),
    ("cmpf_ge", "0.5>=0.5", "true"),
    ("cmpf_ne", "1.0!=1", "false"),
    ("cmpm_lt", "1<1.5", "true"),
    ("cmpm_ge", "2>=1.9", "true"),
    ("cmpm_eq", "3==3.0", "true"),
    ("cmpm_neg", "(0-1)<0", "true"),
    # ---- string comparisons ----
    ("cmps_lt", '"a"<"b"', "true"),
    ("cmps_lt_rev", '"b"<"a"', "false"),
    ("cmps_case", '"a"<"A"', "false"),
    ("cmps_eq", '"abc"=="abc"', "true"),
    ("cmps_eq_f", '"abc"=="abd"', "false"),
    ("cmps_ne", '"abc"!="abd"', "true"),
    ("cmps_empty", '""==""', "true"),
    ("cmps_prefix", '"ab"<"abc"', "true"),
    ("cmps_gt", '"b">"a"', "true"),
    ("cmps_ge", '"a">="a"', "true"),
    # ---- bool / type-strict equality ----
    ("cmpb_eq", "true==true", "true"),
    ("cmpb_ne", "true!=false", "true"),
    ("cmpb_lt", "true<false", "false"),
    ("cmpb_le", "false<=false", "true"),
    ("cmpstrict_num_bool", "1==true", "false"),
    ("cmpstrict_zero_bool", "0==false", "false"),
    ("cmpstrict_str_bool", '""==false', "false"),
    ("cmpstrict_str_num", '"3"==3', "false"),
    ("cmpstrict_null_zero", "null==0", "false"),
    # ---- list comparisons ----
    ("cmpl_eq", "[1,2]==[1,2]", "true"),
    ("cmpl_eq_f", "[1,2]==[1,3]", "false"),
    ("cmpl_lt", "[1]<[2]", "true"),
    ("cmpl_ne", "[1,2]!=[1]", "true"),
    ("cmpl_empty", "[]==[]", "true"),
    ("cmpl_nested", "[[1],[2]]==[[1],[2]]", "true"),
    ("cmpl_str", '["a"]==["a"]', "true"),
    # ---- map / null comparisons ----
    ("cmpmap_eq", '{"a":1}=={"a":1}', "true"),
    ("cmpmap_eq_f", '{"a":1}=={"b":1}', "false"),
    ("cmpmap_ne", '{"a":1}!={"a":2}', "true"),
    ("cmpmap_empty", "{}=={}", "true"),
    ("cmpn_eq", "null==null", "true"),
    ("cmpn_ne", "null!=1", "true"),
    # ---- logical ops (operand-returning) ----
    ("log_not_true", "!true", "false"),
    ("log_not_false", "!false", "true"),
    ("log_not_paren", "!(1>2)", "true"),
    ("log_not_zero", "!0", "true"),
    ("log_not_one", "!1", "false"),
    ("log_not_empty_str", '!""', "true"),
    ("log_not_empty_list", "![]", "true"),
    ("log_not_null", "!null", "true"),
    ("log_not_str", '!"a"', "false"),
    ("log_and_second", "1&&5", "5"),
    ("log_and_falsy", "0&&1", "0"),
    ("log_and_right_zero", "1&&0", "0"),
    ("log_or_first", "3||4", "3"),
    ("log_or_second", "0||3", "3"),
    ("log_or_false", "false||7", "7"),
    ("log_and_null", "null&&1", "null"),
    ("log_amp_second", "1&5", "5"),
    ("log_amp_falsy", "0&5", "0"),
    ("log_pipe_second", "0|5", "5"),
    ("log_pipe_first", "3|4", "3"),
    # ---- ternary c?a:b ----
    ("ter_true", '1>0?"y":"n"', "y"),
    ("ter_false", '0?"a":"b"', "b"),
    ("ter_empty_str", '""?"a":"b"', "b"),
    ("ter_empty_list", '[]?"a":"b"', "b"),
    ("ter_null", 'null?"a":"b"', "b"),
    ("ter_str", '"x"?"a":"b"', "a"),
    ("ter_nested", '1>0?(2>1?"a":"b"):"c"', "a"),
    ("ter_list", "(2>1)?[1]:[2]", "[1]"),
    ("ter_num", "0?1:2", "2"),
    # ---- string ops ----
    ("str_concat", '"a"+"b"', "ab"),
    ("str_concat_num", '"a"+1', "a1"),
    ("str_num_concat", '1+"a"', "1a"),
    ("str_concat_multi", '"ab"+"cd"', "abcd"),
    ("str_concat_empty_l", '""+"x"', "x"),
    ("str_concat_empty_r", '"x"+""', "x"),
    ("str_index0", '"abc"[0]', "a"),
    ("str_index2", '"abc"[2]', "c"),
    ("str_cat_builtin", 'C("a","b")', "ab"),
    ("str_len", 'Z("abc")', "3"),
    ("str_len_empty", 'Z("")', "0"),
    ("str_in_sub", '"bc" in "abc"', "true"),
    ("str_in_missing", '"z" in "abc"', "false"),
    ("str_in_list", '"a" in ["a","b"]', "true"),
    ("str_in_map", '"a" in {"a":1}', "true"),
    ("str_in_map_f", '"z" in {"a":1}', "false"),
    ("str_in_list_f", "3 in [1,2]", "false"),
    ("str_in_list_t", "1 in [1,2]", "true"),
    # ---- list ops ----
    ("lst_concat", "[1,2]+[3]", "[1,2,3]"),
    ("lst_concat_empty_l", "[]+[1]", "[1]"),
    ("lst_concat_empty_r", "[1]+[]", "[1]"),
    ("lst_concat_chain", "[1,2]+[3]+[]", "[1,2,3]"),
    ("lst_index0", "[1,2][0]", "1"),
    ("lst_index1", "[1,2][1]", "2"),
    ("lst_len", "Z([1,2,3])", "3"),
    ("lst_len_empty", "Z([])", "0"),
    ("lst_get", "G([1,2],0)", "1"),
    ("lst_get_oob", "G([1,2],5)", "null"),
    ("lst_get_default", "G([1,2],5,0)", "0"),
    ("lst_rev", "Rv([1,2,3])", "[3,2,1]"),
    ("lst_rev_str_as_list", 'Rv("abc")', "[c,b,a]"),
    ("lst_slice1", "Sl([1,2,3],1)", "[2,3]"),
    ("lst_slice2", "Sl([1,2,3],0,2)", "[1,2]"),
    ("lst_slice_oob_end", "Sl([1,2,3],1,99)", "[2,3]"),
    ("lst_slice_empty", "Sl([1,2,3],2,1)", "[]"),
    ("lst_nested", "[1,[2,[3]]]", "[1,[2,[3]]]"),
    ("lst_cat_builtin", "C([1],[2,3])", "[1,2,3]"),
    ("lst_slice_str", 'Sl("hello",2)', "llo"),
    ("lst_slice_str2", 'Sl("hello",1,3)', "el"),
    ("lst_bool", "[true,false]", "[true,false]"),
    ("lst_mixed", '[1,"a",null]', '[1,a,null]'),
    ("lst_of_maps", '[{"a":1}]', "[{a:1}]"),
    # ---- map ops ----
    ("map_index", '{"a":1}["a"]', "1"),
    ("map_get", 'G({"a":5},"a")', "5"),
    ("map_get_missing", 'G({"a":5},"z")', "null"),
    ("map_get_default", 'G({"a":5},"z",0)', "0"),
    ("map_has_t", 'H({"a":1},"a")', "true"),
    ("map_has_f", 'H({"a":1},"z")', "false"),
    ("map_keys", 'K({"a":1,"b":2})', "[a,b]"),
    ("map_values", 'values({"a":1,"b":2})', "[1,2]"),
    ("map_len", 'Z({"a":1,"b":2})', "2"),
    ("map_nested_index", '{"a":{"b":2}}["a"]["b"]', "2"),
    ("map_empty_keys", "K({})", "[]"),
    ("map_empty_values", "Vls({})", "[]"),
    ("map_num_val", '{"n":42}["n"]', "42"),
    ("map_has_list", "H([1,2],1)", "true"),
    ("map_has_list_f", "H([1,2],9)", "false"),
    # ---- registered long aliases (AGENT_CARD) ----
    ("als_contains", "contains([1,2],2)", "true"),
    ("als_contains_str", 'contains("abc","b")', "true"),
    ("als_find", "find([1,2],2)", "1"),
    ("als_find_str", 'find("abc","c")', "2"),
    ("als_slice", "slice([1,2,3],1)", "[2,3]"),
    ("als_ord", 'ord("A")', "65"),
    ("als_chr", "chr(98)", "b"),
    ("als_del", 'del({"a":1},"a")', "{}"),
    ("als_values_empty", "values({})", "[]"),
]

# (id, full source, exact stdout)
SRC_CASES: list[tuple[str, str, str]] = [
    ("src_push", "F main(){xs=[1] P(xs,2) O(xs)}", "[1,2]\n"),
    ("src_push_twice", "F main(){xs=[] P(xs,1) P(xs,2) O(xs)}", "[1,2]\n"),
    ("src_set", "F main(){xs=[1,2] S(xs,0,9) O(xs)}", "[9,2]\n"),
    ("src_set_tail", "F main(){xs=[1,2] S(xs,1,9) O(xs)}", "[1,9]\n"),
    ("src_map_assign", 'F main(){m={"a":1} m["b"]=2 O(m)}', "{a:1,b:2}\n"),
    ("src_map_overwrite", 'F main(){m={"a":1} m["a"]=2 O(m)}', "{a:2}\n"),
    ("src_del", 'F main(){m={"a":1,"b":2} D(m,"a") O(m)}', "{b:2}\n"),
    ("src_del_missing", 'F main(){m={"a":1} D(m,"z") O(m)}', "{a:1}\n"),
    ("src_field", 'F main(){p={"x":1,"y":2} O(p.x) O(p.y)}', "1\n2\n"),
    ("src_nested_get", 'F main(){m={"a":{"b":2}} O(m["a"]["b"])}', "2\n"),
    ("src_nested_assign", 'F main(){m={"a":{}} m["a"]["b"]=1 O(m)}', "{a:{b:1}}\n"),
    ("src_nested_index_assign", "F main(){xs=[[1,2],[3]] xs[0][1]=9 O(xs)}", "[[1,9],[3]]\n"),
    ("src_reassign", 'F main(){x=5 O(x*2) x="s" O(x+"!")}', "10\ns!\n"),
    ("src_multi_assign", "F main(){a,b=[1,2] O(a) O(b)}", "1\n2\n"),
    ("src_list_copy", "F main(){xs=[1,2] ys=xs P(xs,3) O(xs) O(ys)}", "[1,2,3]\n[1,2,3]\n"),
    ("src_keys_after_del", 'F main(){m={"a":1,"b":2} D(m,"a") O(K(m)) O(Vls(m))}', "[b]\n[2]\n"),
]


_ALL: list = []


def _mk_expr(cid: str, e: str, expected: str):
    def t():
        out = run_capture(f"F main(){{O({e})}}")
        assert out == expected + "\n", (e, out, expected)
    t.__name__ = f"test_{cid}"
    return t


def _mk_src(cid: str, src: str, expected: str):
    def t():
        out = run_capture(src)
        assert out == expected, (src, out, expected)
    t.__name__ = f"test_{cid}"
    return t


for _cid, _e, _ex in EXPR_CASES:
    _fn = _mk_expr(_cid, _e, _ex)
    globals()[_fn.__name__] = _fn
    _ALL.append(_fn)

for _cid, _s, _ex in SRC_CASES:
    _fn = _mk_src(_cid, _s, _ex)
    globals()[_fn.__name__] = _fn
    _ALL.append(_fn)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    for fn in _ALL:
        fn()
        print("OK", fn.__name__)
    print(f"all passed ({len(_ALL)} tests)")
