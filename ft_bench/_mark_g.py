from pathlib import Path

p = Path(r"F:\项目\自创编程语言\ft_docs\ROADMAP30_F.md")
t = p.read_text(encoding="utf-8")
pairs = [
    ("| 151 | `return` 早退（函数内） | 测试+三后端 | |",
     "| 151 | `return` 早退（函数内） | 测试+三后端 | ✅ |"),
    ("| 152 | `T` 块可作表达式返回值 | `F f(){T c{1}:{2}}` 有值 | |",
     "| 152 | `T` 块可作表达式返回值 | `F f(){T c{1}:{2}}` 有值 | ✅ |"),
    ("| 155 | Prompt 卡嵌入坑 #2/#14 | AGENT_CARD | |",
     "| 155 | Prompt 卡嵌入坑 #2/#14 | AGENT_CARD | ✅ |"),
    ("| 161 | map 缺键：`G` 默认 vs 索引抛错 | 文档+测试 | |",
     "| 161 | map 缺键：`G` 默认 vs 索引抛错 | 文档+测试 | ✅ |"),
    ("| 162 | C 后端新内置补齐或声明限制 | 文档 | |",
     "| 162 | C 后端新内置补齐或声明限制 | 文档 | ✅ |"),
]
for a, b in pairs:
    t = t.replace(a, b)
t = t.replace("## 批次 G1 — 生成正确率（151–156）【优先】",
              "## 批次 G1 — 生成正确率（151–156）— 部分验收")
p.write_text(t, encoding="utf-8")
print("ok")
