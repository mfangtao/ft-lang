"""Build a standalone zipapp runner: python ft/dist/ft.pyz run file.ft

Also writes ft/dist/README.md describing all runtime options.
"""
from __future__ import annotations

import os
import shutil
import sys
import zipapp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "ft" / "dist"
STAGE = DIST / "_stage"


def main() -> None:
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    # copy ft package
    shutil.copytree(ROOT / "ft", STAGE / "ft", ignore=shutil.ignore_patterns("dist", "__pycache__", "*.pyc"))
    # entry
    (STAGE / "__main__.py").write_text(
        "from ft.cli import main\n"
        "raise SystemExit(main())\n",
        encoding="utf-8",
    )
    DIST.mkdir(parents=True, exist_ok=True)
    out = DIST / "ft.pyz"
    if out.exists():
        out.unlink()
    zipapp.create_archive(STAGE, out, interpreter="/usr/bin/env python3")
    print(f"wrote {out} ({out.stat().st_size} bytes)")

    readme = DIST / "README.md"
    readme.write_text(
        """# FT 独立运行方式

## 1. zipapp（只需 Python 3，无 pip 依赖）

```bash
python ft/dist/ft.pyz run file.ft
python ft/dist/ft.pyz build file.ft      # → file.js
python ft/dist/ft.pyz check file.ft
```

## 2. JavaScript（只需 Node）

```bash
python -m ft build file.ft
node file.js
```

## 3. 原生 C（若有 gcc/clang）

```bash
python -m ft buildc file.ft -o file.c
gcc -O2 -o file file.c
./file
```

详见 `ft_docs/TOOLCHAIN.md`。
""",
        encoding="utf-8",
    )
    print(f"wrote {readme}")


if __name__ == "__main__":
    main()
