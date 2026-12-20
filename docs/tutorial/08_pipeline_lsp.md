# 第 8 课 · 工具链与 LSP / Pipeline & LSP

日常四连：`ft check`（静态检查，`--json` 出诊断）、`ft fmt`（规范化源码，`-w` 写回）、
`ft gen`（check → fmt --check → run，生成管道）、`ft test`（跑断言测试）。

`ft test` 自动收集三类文件：`*_test.ft`、含 `Assert(` 的 `.ft`、带 `// test:` 行的文件。
`Assert(cond, msg)` 失败即报错；配合 `Ok/Err/Unwrap/IsErr` 的 Result 约定写可测逻辑。

进阶：`ft build`→独立 JS、`ft buildc`/`ft native`→C、`ft buildw`→WASM 路径、
`ft buildx`/`ft nativevm`→原生 ftvm exe——**要速度走这条**（`fib(22)` ~10 ms vs VM ~171 ms，
例：`python -m ft nativevm ft_examples/fib.ft`）；
`ft lsp` 起语言服务（诊断/补全/跳转，编辑器按 [`ft_docs/LSP.md`](../../ft_docs/LSP.md) 接入）、
`ft repl` 交互、`ft doctor` 自检环境。

```ft
// test: lesson 8 — asserts + tooling pipeline
F double(x)=x*2
F main(){
  Assert(double(21)==42,"double works")
  Assert(Z("abc")==3,"len works")
  r=Ok(double(2))
  T IsErr(r){ O(r.e) }:{ O(Unwrap(r)) }
  O("pipeline checks passed")
}
```

片段文件：[`ft_docs/tutorial/snippets/08_pipeline.ft`](../../ft_docs/tutorial/snippets/08_pipeline.ft)
验收：`python -m ft test ft_docs/tutorial/snippets/08_pipeline.ft` → ok。

**下一步**：完整小项目 [`examples/wordtool/`](../../examples/wordtool/)——读文本/文件、词频 Top-N、
`-n/-f` 旗标、`Assert` 测试，约 70 行 FT；
或走官方 [生成流水线](../GEN_PIPELINE.md)（AGENT_CARD + `prompt.md` → 评分 → 修复）。
