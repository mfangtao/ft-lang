# DeepSeek (deepseek-chat) · multimodel 首稿实测

日期：2026-12-19 · 温度 0.2 · 任务集 `ft_bench/multimodel`（10 题）

## 对照

| 条件 | 首稿精确匹配 | 说明 |
|---|---:|---|
| **仅 task `prompt.md`** | **0/10** | 全是 parse 失败：模型写成 Python 风格（`while`/`if/else`/`return`/`Print`/`Len`） |
| **prompt + `AGENT_CARD.md`** | **7/10** | `t03–t06,t08–t10` 全过；`t01` 多参 `C`、`t02` 未定义名、`t07` 误输出 markdown 围栏 |

## 结论（诚实）

1. **FT 语法不是自然隐含的**——没有 agent card 时，任何模型都会退化成 Python 写法。  
2. **`AGENT_CARD` 是必要上下文**，不是可选优化；与 MiMo 自评 10/10（同作者提示+工具）对比，DeepSeek 7/10 是真实第三方下界。  
3. 失败集中在：**多参内置（`C` 只 2 参）**、**变量作用域**、**把说明文字夹进源码**。  

## 产物

- 生成器：`ft_bench/multimodel/score_vendor.py`（`--card` 可开关）  
- 解：`vendors/deepseek/solutions/`（0/10）与 `vendors/deepseek_card/solutions/`（7/10）  
- 评分 JSON：`vendors/*/results.json`  

## 复跑

```bash
export DEEPSEEK_API_KEY=...
python ft_bench/multimodel/score_vendor.py --vendor deepseek_card --card
python ft_bench/multimodel/run_multimodel.py \
  --solutions ft_bench/multimodel/vendors/deepseek_card/solutions \
  --out ft_bench/multimodel/vendors/deepseek_card/results.json
```

密钥不入库、不打印。
