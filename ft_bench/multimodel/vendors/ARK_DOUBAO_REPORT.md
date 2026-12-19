# 火山方舟 · multimodel 对比（AGENT_CARD · thinking off）

日期：2026-12-19 · 10 题精确 stdout · T=0.2

## 总表

| 模型 | 首稿 | 说明 |
|---|---:|---|
| **deepseek-v4-pro-ga** | **9/10** | 仅 t02 解析边界 |
| **doubao-seed-2-0-pro** | **9/10** | 伪关键字 `RETURN` 一次 |
| **doubao-seed-evolving** | **9/10** | 多写 `I "io.ft"` 依赖 |
| doubao-seed-2-1-pro（260915） | 8/10 | `O` 多参、作用域 |
| doubao-seed-2-1-pro（260628） | 8/10 | 同上 + `W` 伪关键字 |
| doubao-seed-2-1-turbo | 8/10 | `T`/`{` 边界 |
| deepseek-v4-flash-ga | 6/10 | 围栏/多参/`W` |
| **doubao-seed-2-0-mini** | **2/10** | 解析与语义错误密集 |
| deepseek-chat 无卡 | 0/10 | 全是 Python 风格 |

## 结论

1. **Pro 档稳定在 8–9/10**（DeepSeek Pro / 豆包 2.0 Pro / evolving）。  
2. **Mini 不可用**于 FT 首稿（2/10）。  
3. 失败共性：`O`/`C` 参数个数、伪关键字（`while`/`RETURN`/`W`）、`T` 与 `{` 边界、多余 import。  
4. **AGENT_CARD 必须注入**；去掉 card 的对照见 `deepseek_card/REPORT.md`（0/10→7/10）。

## 产物

- `vendors/ark_doubao_*/` 各模型解 + results.json  
- `ark_doubao_summary.json`  
- 批处理：`run_ark_doubao.py` · 可用性：`probe_ark_models.py`
