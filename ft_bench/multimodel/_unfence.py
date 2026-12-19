from pathlib import Path
import re
import sys

root = Path("ft_bench/multimodel/vendors")
for d in root.iterdir():
    sol = d / "solutions"
    if not sol.is_dir():
        continue
    for f in sol.glob("*.ft"):
        t = f.read_text(encoding="utf-8")
        if t.lstrip().startswith("```"):
            m = re.search(r"```[a-zA-Z]*\n(.*?)```", t, re.S)
            if m:
                f.write_text(m.group(1).strip() + "\n", encoding="utf-8")
                print("unfence", d.name, f.name)
print("ok")
