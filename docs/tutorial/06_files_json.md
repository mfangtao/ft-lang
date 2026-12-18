# 第 6 课 · 文件与 JSON / Files & JSON

文件四件套：`Read(p)` 读全文（缺失返回 `null`）、`Write(p,s)` 覆盖写、`App(p,s)` 追加、
`Exist(p)` 判存在。写操作返回 `true`/`false`。

JSON 子集：`JsonS(v)` 序列化（键名排序）、`JsonP(s)` 解析（数组/对象/串/数/布尔/null）。
解析失败抛运行时错误，可用 `Guard(JsonP(bad),null)` 兜底。

行处理配 `Lines(s)`（按 `\n` 切列表，结尾换行不产生空行）。
字段访问 `d.lang` 等价 `G(d,"lang")`；嵌套 `d.tags[0]` 直接下标。

```ft
F main(){
  p="_tut_tmp.json"
  data={"lang":"ft","tags":["tiny","fast"],"n":2}
  O(Write(p,JsonS(data)))
  s=Read(p)
  d=JsonP(s)
  O(d.lang)
  O(d.tags[0])
  O(H(d,"n"))
  O(Exist(p))
}
```

片段文件：[`ft_docs/tutorial/snippets/06_files_json.ft`](../../ft_docs/tutorial/snippets/06_files_json.ft)
输出：`true / ft / tiny / true / true`。

> 注意：C 后端不支持文件/JSON/时间组内置（`buildc` 编译期报错），这些跑 VM/JS 即可。
