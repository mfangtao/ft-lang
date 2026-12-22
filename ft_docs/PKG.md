# FT 包管理（ft.pkg / ft pkg）

## 清单 `ft.pkg`（JSON）

```json
{
  "name": "math",
  "version": "0.1.0",
  "entry": "math.ft",
  "license": "MIT",
  "description": "math helpers",
  "deps": { "other": "^0.1.0", "local": "../local" },
  "ft_version": "1.3.1"
}
```

## 命令

```bash
python -m ft pkg init [dir] [--name N] [--entry E]
python -m ft pkg publish [dir] --registry <reg>
python -m ft pkg install name [--registry reg] [--path dir] [--version spec]
python -m ft pkg list
python -m ft build --pkg [dir]
```

## 解析

- 版本：`*` / `1.2.3` / `^1.2.3` / `~1.2.3`（取最高满足）
- 路径依赖：`"../math"`；安装进 `ft_packages/` 同级目录
- 锁定：`ft.lock`（name → version/source/sha256）

## 布局

```
ft_packages/<name>/
ft.lock
ft_packages_examples/{math,text,jsonx,stat,timefmt,path,rand,listx}/
```

注意：`I` 为文本展开；`emit_js` 需先 `_expand_text`；map 键须加引号 `{"a":1}`。
