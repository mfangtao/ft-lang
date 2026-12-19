# 火山方舟 · multimodel 首稿实测

日期：2026-12-19 · 温度 0.2 · 任务 `ft_bench/multimodel`（10 题）· system 含 **AGENT_CARD**  
协议：`score_vendor.py --card` → 未围栏代码块 → `run_multimodel.py --solutions`

## 结果

| 模型 | 首稿精确匹配 | 备注 |
|---|---:|---|
| **deepseek-v4-pro-ga** | **9/10** | 仅 `t02` 解析错（`{` 后数字） |
| deepseek-v4-flash-ga | 6/10* | *含围栏残留时 2/10；去围栏后 6/10 |
| deepseek-chat（官方 API，此前） | 7/10 | 同一 agent card |
| deepseek-chat 无 card | 0/10 | 全是 Python 风格 |

未开通（ModelNotOpen）：doubao-seed-2-2-turbo、kimi-k3-1-pro、glm-5-4 等。

## 失败模式（跨模型）

1. **Markdown 围栏**污染（```text 等）——extract 已支持任意语言标记  
2. **`C` 只接 2 参**，模型写成 3 参  
3. **`W`/`while` 等伪关键字**（应为 `~`）  
4. **`T` 尾块/`{` 语法**边界  

## 与 MiMo 自评对比

| 来源 | 首稿 |
|---|---:|
| MiMo 同源（自评上界） | 10/10 |
| **第三方（v4 Pro）** | **9/10** |
| 第三方（Flash/Chat+card） | 6–7/10 |
| 无 card | 0/10 |

**结论**：带 `AGENT_CARD` 时，强模型可接近满分；**无卡必挂**。生成流水线应固定注入 agent card + `ft check`。

## 复跑

```bash
export DEEPSEEK_API_KEY=ark-...
export DEEPSEEK_BASE=https://ark.cn-beijing.volces.com/api/v3
python ft_bench/multimodel/score_vendor.py --vendor ark_dsv4pro \
  --model deepseek-v4-pro-ga-260813 --card
python ft_bench/multimodel/run_multimodel.py \
  --solutions ft_bench/multimodel/vendors/ark_dsv4pro/solutions \
  --out ft_bench/multimodel/vendors/ark_dsv4pro/results.json
```

产物目录：`vendors/ark_dsv4pro|ark_dsv4flash|deepseek_card/`
