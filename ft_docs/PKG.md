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
python -m ft deps [entry] [--dir D] [--lock|--list|--json]
```

## `ft deps`（本地路径导入锁定 + 重复依赖检测）

- 扫描入口的传递 `I "..."` 图，区分 `local` 与 `ft_packages/` 下的 `package` 导入
- `--lock`：把每个已存在本地导入的 sha256 写入 `ft.lock` 的 `local_imports`
- 默认 / `--check`：校验锁定哈希（mismatch / stale / unlocked）+ 缺失导入 + 重复依赖，有问题 exit 1
- `--list`：只列清单与重复项（不锁门）；`--json` 结构化输出
- 重复依赖：同一文件不同拼写（`./lib.ft` vs `lib.ft`）、同名包多目录安装、跨 manifest 冲突版本规格

## 解析

- 版本：`*` / `1.2.3` / `^1.2.3` / `~1.2.3`（取最高满足）
- 路径依赖：`"../math"`；安装进 `ft_packages/` 同级目录
- 锁定：`ft.lock`（name → version/source/sha256；`local_imports` → path-hash）

## 布局

```
ft_packages/<name>/
ft.lock
ft_packages_examples/{math,text,jsonx,stat,timefmt,path,rand,listx}/
```

注意：`I` 为文本展开；`emit_js` 需先 `_expand_text`；map 键须加引号 `{"a":1}`。
