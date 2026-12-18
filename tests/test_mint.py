"""Tests for Mint language (v2 syntax)."""
from mint.interpreter import run_source
from mint.parser import parse
from mint.lexer import tokenize
import io
import contextlib


def run(src: str):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run_source(src)
    return buf.getvalue()


def test_fib():
    out = run(open("examples/fib.mint", encoding="utf-8").read())
    assert "5" in out
    assert "55" in out


def test_list():
    out = run(open("examples/list.mint", encoding="utf-8").read())
    assert "15" in out
    assert "[11,12,13,14,15]" in out
    assert "65" in out


def test_struct():
    out = run(open("examples/struct.mint", encoding="utf-8").read())
    assert "25" in out
    assert "hello ada" in out


def test_wordcount():
    out = run(open("examples/wordcount.mint", encoding="utf-8").read())
    assert "a" in out


def test_ops():
    out = run("""
f main(){
  print(1+2*3)
  print(10/3)
  print(10%3)
  print(true&&false)
  print(true||false)
  print(!true)
  print("x"+"y")
}
""")
    assert "7" in out
    assert "3" in out
    assert "1" in out
    assert "false" in out
    assert "true" in out
    assert "false" in out
    assert "xy" in out


def test_if_case_ternary():
    out = run("""
f main(){
  x=3
  print(x>2?"big":"small")
  print(if x>2 {"big"} else {"small"})
  print(case x {0=>"z",1=>"o",_=>"m"})
  print(case 1 {let n=>n+10})
}
""")
    assert "big" in out
    assert "m" in out
    assert "11" in out


def test_while_for():
    out = run("""
f main(){
  i=0 t=0
  while i<5{i=i+1 t=t+i}
  print(t)
  s=0
  for x in [1,2,3]{s=s+x}
  print(s)
}
""")
    assert "15" in out
    assert "6" in out


def test_lambda():
    out = run("""
f main(){
  add=fn(a,b){a+b}
  print(add(20,22))
}
""")
    assert "42" in out


def test_arrow_lambda():
    out = run("""
f main(){
  add=(a,b)=>a+b
  print(add(1,2))
}
""")
    assert "3" in out


def test_index_assign():
    out = run("""
f main(){
  d={}
  d["a"]=1
  d["a"]=d["a"]+1
  print(d["a"])
}
""")
    assert "2" in out


def test_parse_only():
    parse("f add(a,b){a+b}")
    assert tokenize("f x(){1}")[0].kind == "kw"


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("all passed")
