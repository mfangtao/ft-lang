# AI Onboarding · 给其它 AI 的一页接入说明

**Audience:** any LLM / agent (GPT, Claude, DeepSeek, Gemini, local models…) that should **write and ship FT**.  
**Audience 中文:** 任何需要**编写并交付 FT** 的大模型 / Agent。

FT does not live inside the model. The model **generates `.ft` source**; the FT toolchain **runs, checks, and grades** it.

FT 不在模型里。模型只**生成 `.ft` 源码**；运行、检查、评分都在 **FT 工具链**侧完成。

---

## 0. One command card · 一页卡

Prefer the live one-pager (≤ 8000 chars, builtins + pitfalls from the real tables):

优先用运行时生成的一页卡（内建 + 陷阱来自真实表）：

```bash
python -m ft docs --card
```

Full cheat sheet (grammar + builtins + 20+ pitfalls): [`ft_docs/AGENT_CARD.md`](../ft_docs/AGENT_CARD.md)

完整语法/内建/陷阱：[`ft_docs/AGENT_CARD.md`](../ft_docs/AGENT_CARD.md)

---

## 1. Minimal loop · 最小闭环

| Step | Who | What |
|---|---|---|
| 1. Context | You | Put **AGENT_CARD** (or `ft docs --card`) into the system / first message |
| 2. Task | User / harness | Prompt only: I/O, constraints, examples of **behavior** — never `expected.txt` / `gold.ft` |
| 3. Generate | Model | One complete `.ft` (usually one `F main(){...}`), single fenced block |
| 4. Verify | FT CLI | `check` → `fmt` → `run` (or one-shot `ft gen`) |
| 5. Repair | Model | Feed back **verbatim** `check` / runtime errors; regenerate; repeat (bounded) |
| 6. Ship | FT CLI | `buildx` / `nativevm` / `build --release` |

| 步骤 | 谁 | 做什么 |
|---|---|---|
| 1. 上下文 | 你 | 系统提示放入 **AGENT_CARD**（或 `ft docs --card`） |
| 2. 任务 | 用户/脚本 | 只给需求与行为说明；**不要**给 `expected.txt` / `gold.ft` |
| 3. 生成 | 模型 | 完整 `.ft`（通常单个 `F main(){...}`），单个代码块 |
| 4. 验证 | FT CLI | `check` → `fmt` → `run`（或一条龙 `ft gen`） |
| 5. 修复 | 模型 | **原样**回灌 `check`/运行错误，再生成（限制轮数） |
| 6. 出货 | FT CLI | `buildx` / `nativevm` / `build --release` |

```text
AGENT_CARD + task  ──generate──▶  prog.ft  ──check/fmt/run──▶  ok | errors
                                      ▲                           │
                                      └──────── feedback ─────────┘
```

---

## 2. Verify locally · 本地验证

```bash
python -m ft check prog.ft          # static diagnostics (ok / codes)
python -m ft fmt prog.ft            # canonical form; --check for CI
python -m ft run prog.ft            # execute on the Python VM
python -m ft gen prog.ft            # check → fmt → run in one go
python -m ft lint prog.ft --fix -w  # mechanical draft fixes (L001–L018)
```

Machine-readable gate for agents/CI:

给 Agent / CI 的机器可读门禁：

```bash
python -m ft check --json prog.ft   # JSON diagnostics array
```

Ship builds (after green check):

```bash
python -m ft buildx prog.ft -o prog # native exe via ftvm
python -m ft nativevm prog.ft       # build to temp and run
python -m ft build --release prog.ft  # .js + .c + .exe (O2)
```

---

## 3. Rules the model must follow · 模型必须遵守

1. **Language:** only FT syntax from the card — not Python/JS/伪代码. Ext `.ft`.
2. **Output:** one complete program; `O()` to print; last expression / `return` for values.
3. **No oracle leakage:** never see `expected.txt`, `gold.ft`, or hidden tests during **generate**.
4. **Honest scores:** first-pass is frozen; lint/repair do **not** rewrite first-pass credit.
5. **Pitfalls (read twice):** `T` is if-statement, `?:` is ternary; int `/` is floor div; `1==true` is false; `C` is strings/lists only; `f(x)` must be tight (space before `(` starts a new statement).

1. **语言：** 只用卡片里的 FT 语法，不是 Python/JS。扩展名 `.ft`。
2. **输出：** 完整可运行程序；打印用 `O()`；值用尾表达式 / `return`。
3. **不泄题：** generate 阶段不看 `expected.txt` / `gold.ft`。
4. **分数诚实：** 首稿分冻结；lint/repair 不回写首稿分。
5. **陷阱：** `T` vs `?:`、整数 `/` 地板除、`1==false` 类型严格、`C` 只收串/表、`f(x)` 紧贴调用。

Full pitfalls: [`ft_docs/AGENT_CARD.md`](../ft_docs/AGENT_CARD.md) · lint rules: `ft lint`

---

## 4. Scored pipeline (optional) · 可选打分流水线

When you need **first / lint / after-repair** numbers (vendor comparison, CI):

需要首稿 / lint / 修复后三数时（多模型对比、CI）：

```powershell
$env:DEEPSEEK_API_KEY = "..."   # or ARK_API_KEY / OPENAI_API_KEY
python scripts/gen_pipeline.py --vendor me --model MODEL
```

Protocol (generate → lint --fix → grade → repair): [`docs/GEN_PIPELINE.md`](GEN_PIPELINE.md)  
Blind first-pass benchmark rules: [`ft_bench/multimodel/RUNBOOK.md`](../ft_bench/multimodel/RUNBOOK.md)

协议：[`docs/GEN_PIPELINE.md`](GEN_PIPELINE.md) · 盲测规则：[`ft_bench/multimodel/RUNBOOK.md`](../ft_bench/multimodel/RUNBOOK.md)

---

## 5. Copy-paste system prompt (EN / 中文)

**English**

```text
You write FT (Fluent Tokens) programs. Follow the FT Agent Card exactly.
Rules: single fenced ft code block; complete runnable program; O() prints;
no semicolons; T is if-statement; ?: is ternary; int / is floor division;
f(x) glued; do not invent keywords (F R V T I only).
Do not use Python/JS syntax. If unsure about a builtin, prefer the card's table.
```

**中文**

```text
你编写 FT（Fluent Tokens）程序，严格遵循 FT Agent Card。
规则：单个 ft 代码块；完整可运行；O() 打印；无分号；
T 是 if 语句、?: 是三元；整数 / 为地板除；f(x) 紧贴；
不要发明关键字（仅 F R V T I）。不要用 Python/JS 语法。
内建不确定时以卡片表为准。
```

---

## 6. Further reading · 延伸阅读

| Topic | Doc |
|---|---|
| Install / 5-min start | [README](../README.md) · [README.en](../README.en.md) |
| Language spec | [`ft_docs/SPEC.md`](../ft_docs/SPEC.md) |
| Toolchain commands | [`ft_docs/TOOLCHAIN.md`](../ft_docs/TOOLCHAIN.md) |
| Team / CI adoption | [`docs/ADOPTION.md`](ADOPTION.md) |
| Tutorial (8 lessons) | [`docs/tutorial/`](tutorial/) |
| Site | https://mfangtao.github.io/ft-lang/ |
| LSP / editors | [`ft_docs/LSP.md`](../ft_docs/LSP.md) · [`editors/`](../editors/) |

---

*Official AI entry: AGENT_CARD + FT CLI. Scores: first / lint / after repair — never wash the first-pass number.*  
*官方 AI 入口：AGENT_CARD + FT CLI。分数三段：first / lint / after repair——首稿分不回洗。*
