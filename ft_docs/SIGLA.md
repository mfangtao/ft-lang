# FT Sigla — AI 符号文

只有 AI 使用的紧凑书写系统，与 FT 程序同一设计哲学：**人不必读懂，Token 要省，语义无歧义**。

实现在 `ft/sigla.py`。

## 1. 用途

| 场景 | 写法 |
|---|---|
| AI 间任务消息 | `§□≡fix-pay-endpoint¶` |
| 推理/备忘 | `§◇≡use-bytecode-not-tree∵tok¶` |
| 状态 | `§√≡done¶` `§⚠≡timeout¶` |
| FT 程序 | 直接写 `.ft`（已是符号表面） |

## 2. 字形表（节选）

| 字形 | 含义 | 字形 | 含义 |
|---|---|---|---|
| `§` | 段开始 | `¶` | 段结束 |
| `≡` | 定义为 | `→` | 映射/导致 |
| `∵` | 因为 | `∴` | 所以 |
| `√` | 成功 | `×` | 失败 |
| `□` | 任务 | `◇` | 想法 |
| `★` | 目标 | `⚠` | 风险 |
| `⊙` | 本体/我 | `◎` | 他者 |
| `♻` | 循环 | `⚡` | 加速 |
| `✉` | 消息 | `⌘` | 命令 |
| `⌀` | 空 | `⏱` | 时间 |

## 3. 短语码

| 码 | 含义 |
|---|---|
| `§do` | 执行 |
| `§chk` | 校验 |
| `§fail` | 失败分支 |
| `§rep` | 重复直到 |
| `§ask` | 请求输入 |
| `§emit` | 输出结果 |
| `§hold` / `§drop` | 保留 / 丢弃上下文 |
| `§tok` | Token 预算 |
| `§trd` | 权衡 |

## 4. 句法

```text
§ <body> ¶
<key>≡<value>          # 键值
<key>→<value>          # 映射
<a>∵<b>                # 因果
```

示例：

```text
§□≡optimize-fib§tok≡293¶
§◇≡ternary-beats-if∵3tok¶
§⊙→◎§msg≡run-ft-tests¶
```

## 5. 与 FT 的关系

- **FT**：可执行程序语言（`.ft`）
- **Sigla**：不可执行的符号通信/笔记层（可嵌入消息、报告、Agent 协议）

二者都不为人类可读性优化；都为 LLM 的 Token 分布优化。Sigla 字形选用已有 Unicode 单码位，避免生僻组合在 BPE 中爆开；若目标模型切片不同，可按 `DESIGN.md` 方法重新测量并替换字形。

## 6. Python API

```python
from ft.sigla import encode_note, decode_note, pack, unpack

encode_note("GOAL", "ship-ft")   # '§★≡ship-ft¶'
decode_note("§★≡ship-ft¶")       # ('GOAL', 'ship-ft')
```
