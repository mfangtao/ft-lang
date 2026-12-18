# Mint Token 实测结果

计量后端：`gpt-tokenizer` / **o200k_base**（GPT-4o / o-series 同款 BPE）

## 总计（6 个等价算法）

| 语言 | Tokens | 字符 | 相对 Mint |
|---|---:|---:|---:|
| mint | 343 | 760 | 1.000x |
| javascript | 348 | 896 | 1.015x |
| lua | 380 | 1027 | 1.108x |
| python | 421 | 1165 | 1.227x |
| sexpr | 453 | 1034 | 1.321x |

## 分案例

| 案例 | Mint | Python | JS | Lua | S-expr | 最优 |
|---|---:|---:|---:|---:|---:|---|
| fib | 28 | 31 | 27 | 32 | 36 | javascript |
| sum_list | 45 | 53 | 45 | 48 | 51 | mint |
| word_count | 49 | 59 | 50 | 56 | 64 | mint |
| pipeline | 44 | 51 | 45 | 53 | 57 | mint |
| struct_fn | 83 | 112 | 72 | 72 | 115 | javascript |
| control | 94 | 115 | 109 | 119 | 130 | mint |
