# FT Token 实测（o200k_base）

后端：`gpt-tokenizer` / **o200k_base**（GPT-4o / o-series BPE）  
语料：`ft_bench/snippets.py` 中 6 组语义等价实现（FT 片段均已实际跑通）

## 总计

| 语言 | Tokens | 字符 | 相对 FT |
|---|---:|---:|---:|
| **FT** | **293** | 586 | 1.00x |
| JavaScript | 305 | 807 | 1.04x |
| Lua | 338 | 921 | 1.15x |
| Python | 377 | 1064 | 1.29x |
| S-expr | 410 | 960 | 1.40x |

## 分案例

| 案例 | FT | Python | JS | Lua | S-expr | 最优 |
|---|---:|---:|---:|---:|---:|---|
| fib | 28 | 31 | 27 | 32 | 36 | javascript |
| sum_list | 44 | 53 | 45 | 48 | 51 | **ft** |
| word_count | 38 | 55 | 50 | 56 | 64 | **ft** |
| pipeline | 43 | 51 | 45 | 53 | 57 | **ft** |
| struct_fn | 82 | 112 | 72 | 72 | 115 | javascript |
| control | 58 | 75 | 66 | 77 | 87 | **ft** |

## 复现

```bash
python ft_bench/snippets.py   # 生成 payload.json，并执行 FT 片段
node ft_bench/count.mjs       # o200k 计数
```

## 说明

- `fib` 一项 JS 略优 1 token（命名切片差异）。
- `struct_fn` 中 JS 无类型对象更短；FT/Python 含记录定义。
- 字符数与 Token 数不对齐：Python 字符最多但 Token 不如 S-expr 多。
