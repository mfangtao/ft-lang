# N-sample first-pass eval — deepseek-v4-pro-ga-260813

- date: 2026-12-21 · temperature 0.2 · tasks 30 · samples **20**
- protocol: blind first-pass (prompt.md only; AGENT_CARD in system)
- vendor dir: `ft_bench/multimodel/vendors/ark_dsv4pro_n20/`

## Score distribution (first-pass, exact stdout)

- mean **26.2/30** · sample var **2.1684** · std **1.4726** · min 23 · max 28

| sample | score |
|---:|---:|
| s01 | 28/30 |
| s02 | 27/30 |
| s03 | 26/30 |
| s04 | 28/30 |
| s05 | 25/30 |
| s06 | 24/30 |
| s07 | 26/30 |
| s08 | 27/30 |
| s09 | 25/30 |
| s10 | 27/30 |
| s11 | 27/30 |
| s12 | 28/30 |
| s13 | 23/30 |
| s14 | 26/30 |
| s15 | 27/30 |
| s16 | 26/30 |
| s17 | 25/30 |
| s18 | 24/30 |
| s19 | 28/30 |
| s20 | 27/30 |

## Per-task pass rate

| task | pass | rate |
|---|---:|---:|
| t01_wordstats | 20/20 | 1.0 |
| t02_inventory | 19/20 | 0.95 |
| t03_caesar | 20/20 | 1.0 |
| t04_matrix | 20/20 | 1.0 |
| t05_runlen | 19/20 | 0.95 |
| t06_stats | 20/20 | 1.0 |
| t07_logfile | 20/20 | 1.0 |
| t08_brackets | 20/20 | 1.0 |
| t09_gradebook | 19/20 | 0.95 |
| t10_json_roundtrip | 20/20 | 1.0 |
| t11_csv_sales | 20/20 | 1.0 |
| t12_todo | 19/20 | 0.95 |
| t13_roman | 19/20 | 0.95 |
| t14_wordwrap | 20/20 | 1.0 |
| t15_ledger | 20/20 | 1.0 |
| t16_rpn | 20/20 | 1.0 |
| t17_grid_reach | 20/20 | 1.0 |
| t18_template | 20/20 | 1.0 |
| t19_cal | 1/20 | 0.05 |
| t20_records | 4/20 | 0.2 |
| t21_vigenere | 19/20 | 0.95 |
| t22_ini_parse | 16/20 | 0.8 |
| t23_morse | 18/20 | 0.9 |
| t24_csv_quoted | 20/20 | 1.0 |
| t25_tokenize | 14/20 | 0.7 |
| t26_shopping | 20/20 | 1.0 |
| t27_json_sales | 12/20 | 0.6 |
| t28_ini_merge | 18/20 | 0.9 |
| t29_glob | 20/20 | 1.0 |
| t30_rank_stats | 7/20 | 0.35 |

Tasks never 100% stable: t02_inventory, t05_runlen, t09_gradebook, t12_todo, t13_roman, t19_cal, t20_records, t21_vigenere, t22_ini_parse, t23_morse, t25_tokenize, t27_json_sales, t28_ini_merge, t30_rank_stats

## 解读

1. **稳态估计**：Pro + 卡首稿 **26.2/30 = 87.3%**（95% CI ≈ ±0.69 题 ≈ ±2.3pp），
   与 ARK_CARD_ABLATION 的「≈85–90%」单次观察一致，现在有 N=20 的均值/方差背书。
2. **单次抽样不可讲故事**：20 次全部落在 23–28（77%–93%），单次报「9/10」或
   「24/30」都可能偏 ±7pp；协议应报多次均值（本目录即证据）。
3. **方差来源集中**：t19_cal（5%）、t20_records（20%）、t30_rank_stats（35%）、
   t27_json_sales（60%）、t25_tokenize（70%）是掉分主力；其余 25 题 ≥90%。
4. **下一步含义**：要冲 10/10 稳态，优先把这 5 题的高频错误固化进
   `ft lint --fix` 或生成流水线 repair，而不是继续微调卡片。
