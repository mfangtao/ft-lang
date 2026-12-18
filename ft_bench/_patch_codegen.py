from pathlib import Path

p = Path(r"F:\项目\自创编程语言\ft\codegen_js.py")
t = p.read_text(encoding="utf-8")
needle = "const has=H, type=Y, int=Iv, str=Sv, float=Fv, bool=Bv, sum=Sm, min=Mn, max=Mx, abs=Ab;"
idx = t.find(needle)
if idx < 0:
    raise SystemExit("not found")
insert = needle + "\nfunction FT_div(a,b){ if (b===0) throw new Error('div0'); return (Number.isInteger(a)&&Number.isInteger(b)) ? Math.trunc(a/b) : a/b; }\nfunction FT_map(pairs){ const d={}; for (const [k,v] of pairs) d[k]=v; return d; }"
t = t[:idx] + insert + t[idx+len(needle):]
p.write_text(t, encoding="utf-8")
print("ok")
