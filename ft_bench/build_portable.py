"""Build dist/ft-portable.zip: ft package, ft.pyz, README, SPEC, prompt card, examples."""
from __future__ import annotations

import shutil
import sys
import zipapp
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
OUT = DIST / "ft-portable.zip"


def build_pyz(stage: Path) -> Path:
    ft_stage = stage / "_pyz"
    shutil.copytree(ROOT / "ft", ft_stage / "ft",
                    ignore=shutil.ignore_patterns("dist", "__pycache__", "*.pyc"))
    (ft_stage / "__main__.py").write_text(
        "from ft.cli import main\nraise SystemExit(main())\n", encoding="utf-8")
    pyz = stage / "ft.pyz"
    zipapp.create_archive(ft_stage, pyz, interpreter="/usr/bin/env python3")
    shutil.rmtree(ft_stage)
    return pyz


def main() -> int:
    stage = DIST / "_stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)

    build_pyz(stage)

    # Windows/Unix launchers under bin/ (do not collide with package dir ft/)
    bindir = stage / "bin"
    bindir.mkdir()
    (bindir / "ft.cmd").write_text(
        '@echo off\r\n'
        'setlocal\r\n'
        'set "DIR=%~dp0.."\r\n'
        'where python >nul 2>nul\r\n'
        'if %errorlevel%==0 (\r\n'
        '  python "%DIR%\\ft.pyz" %*\r\n'
        '  exit /b %errorlevel%\r\n'
        ')\r\n'
        'where py >nul 2>nul\r\n'
        'if %errorlevel%==0 (\r\n'
        '  py -3 "%DIR%\\ft.pyz" %*\r\n'
        '  exit /b %errorlevel%\r\n'
        ')\r\n'
        'echo ft: Python 3 not found on PATH 1>&2\r\n'
        'exit /b 1\r\n',
        encoding="ascii",
    )
    (bindir / "ft.sh").write_text(
        "#!/bin/sh\n"
        "DIR=$(CDPATH= cd -- \"$(dirname -- \"$0\")/..\" && pwd)\n"
        "exec python3 \"$DIR/ft.pyz\" \"$@\"\n",
        encoding="ascii",
    )

    shutil.copytree(ROOT / "ft", stage / "ft",
                    ignore=shutil.ignore_patterns("dist", "__pycache__", "*.pyc"))
    # native C VM runtime (ftvm.c/ftvm.h) so `ft buildx`/`ft nativevm` work offline
    shutil.copytree(ROOT / "ft_native", stage / "ft_native",
                    ignore=shutil.ignore_patterns("__pycache__", "*.obj", "*.o", "*.exe"))
    shutil.copytree(ROOT / "ft_docs" / "cookbook", stage / "cookbook")

    docs = stage / "docs"
    docs.mkdir()
    shutil.copy(ROOT / "README.md", docs / "README.md")
    shutil.copy(ROOT / "ft_docs" / "SPEC.md", docs / "SPEC.md")
    shutil.copy(ROOT / "ft_docs" / "PROMPT.md", docs / "PROMPT.md")
    shutil.copy(ROOT / "ft_docs" / "NATIVE_VM.md", docs / "NATIVE_VM.md")
    perf = ROOT / "ft_docs" / "PERF.md"
    if perf.exists():
        shutil.copy(perf, docs / "PERF.md")
    card = ROOT / "ft_docs" / "AGENT_CARD.md"
    if card.exists():
        shutil.copy(card, docs / "AGENT_CARD.md")
    shutil.copy(ROOT / "ft_bench" / "prompt_card.txt", docs / "prompt_card.txt")

    examples = stage / "examples"
    examples.mkdir()
    for f in (ROOT / "ft_examples").glob("*.ft"):
        shutil.copy(f, examples / f.name)

    (stage / "README.md").write_text(
        """# FT 便携包 / FT Portable Pack

解压后即可运行，只需 Python 3。/ Unzip and run, needs only Python 3.

```bash
python ft.pyz run examples/fib.ft          # 栈 VM 运行
python ft.pyz check examples/fib.ft        # 静态检查
python ft.pyz tok examples/fib.ft          # 词法/token 统计
python ft.pyz build examples/fib.ft -o fib.js   # 生成独立 JS
python ft.pyz buildx examples/fib.ft -o fib     # 原生 ftvm exe（需 gcc/cl）
python ft.pyz nativevm examples/fib.ft     # 原生构建到临时目录并运行
```

目录 / Layout:
- `ft.pyz`  独立 zipapp 运行器 / standalone runner
- `ft/`     Python 包源码（含 codegen_native.py）/ package source
- `ft_native/`  原生 C VM（ftvm.c/ftvm.h）/ native C VM runtime
- `cookbook/`  可运行示例（含 expect 输出）/ runnable examples
- `examples/`  小示例 / tiny examples
- `docs/`   SPEC / PROMPT / NATIVE_VM / AGENT_CARD / prompt_card
""", encoding="utf-8")

    DIST.mkdir(exist_ok=True)
    if OUT.exists():
        OUT.unlink()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(stage.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(stage).as_posix())
    shutil.rmtree(stage)
    n = len(zipfile.ZipFile(OUT).namelist())
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {n} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
