# FT 独立运行方式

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
