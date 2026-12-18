# FT 并发 / Concurrency (E7)

最小真实并发原语：`Go` + `Wait` + `Sleep` + 通道 `Chan`/`Put`/`Take`，以及并行 map `Par`。

## API

| 名称 | 签名 | 说明 |
|---|---|---|
| `Go(fn, ...)` | → Task | 在新线程执行 `fn(...)`，立即返回 Task。不 Wait 也会在进程结束前 join。 |
| `Wait(t)` | → value | 等待单个 Task，返回其返回值；错误在 Wait 处抛出。 |
| `Wait([t1,t2,…])` | → list | 按列表顺序 join，返回值列表（与完成顺序无关）。 |
| `Sleep(ms)` | → null | 阻塞当前线程毫秒。 |
| `Chan()` | → Chan | 无界 MPMC 队列。 |
| `Put(ch, v)` | → v | 入队（不阻塞）。 |
| `Take(ch)` | → value | 出队（空则阻塞）。 |
| `Par(xs, fn)` | → list | 对 xs 并行 map（每项一个 Go），Wait 全部。 |

别名：`go` `wait` `sleep`。类型标签：`Y(task)="t"`，`Y(ch)="c"`。

## 后端策略

| 后端 | 行为 |
|---|---|
| **Python VM** (`ft run`) | **真线程**（`threading`）。`Go` 即开线程；`Wait` join；`Sleep` 真睡眠。 |
| **native ftvm** (`ft buildx` / `ft nativevm`) | **真线程**（Win32 / pthreads）。解释器栈 thread-local；`Chan` 无界队列；退出前 join-all。`ccall` 仍编译期拒绝。 |
| **JS** (`ft build` → node) | **顺序执行**：`Go(fn)` 立即调用并缓存结果，`Wait` 取结果。无并行加速。`Sleep` 为空操作。 |
| **C99 独立后端** (`ft buildc`) | **真线程**（Win32 / pthreads），与 ftvm 同设计：Task/Chan 值类型、无界 MPMC、退出前 join-all。`Y(task)="t"` / `Y(chan)="c"`。wasm/`FT_NO_THREADS` 下 `Go` 顺序执行（同 JS）。 |

## 示例（可运行）

```
F add(a,b){ return a+b }

F main(){
  t=Go(add,1,2)
  O(Wait(t))          // 3

  ts=[Go(add,1,1),Go(add,2,2)]
  O(Wait(ts))         // [2,4]

  O(Par([1,2,3],(x)=>x*x))  // [1,4,9]
}
```

通道：

```
F produce(ch){ Put(ch,10) Put(ch,20) return 0 }

F main(){
  ch=Chan()
  t=Go(produce,ch)
  O(Take(ch))
  O(Take(ch))
  Wait(t)
}
```

## 限制（必须读）

1. **无数据竞争保护**：共享 list/map/record 的写入不加锁。并发写同一容器可能损坏。用 `Chan` 传值，或让每个任务写自己的结构再 `Wait` 汇总。
2. **FT 无闭包捕获的函数局部变量**：子函数看不到调用方局部变量。共享状态请**作为参数传入**可变容器（list/map/Chan）。
3. **打印交错**：并发 `O()` 行可能交错。测试勿断言打印顺序，只断言 `Wait` 后的值。
4. **Lambda 体是表达式**：`()=>…` 不能写语句块。多语句任务请用命名函数 `F work(){…}`。
5. **`Wait` 非 Task 会报错**；Task 只能 `Wait` 一次结果语义（重复 Wait 返回同一结果）。
6. **JS 后端无并行**：需要真并行请用 VM 或 native ftvm（`ft buildx`）。
7. **递归深度**按线程计（thread-local），互不影响。native ftvm 同（解释器栈 TLS）。

## 设计取舍

- 选 **OS 线程**（`threading`）而不是绿色线程：Python VM 的 `exec_proto` 每次调用有独立栈，线程开销可接受；JS 侧留待 async。
- 选 **Task 句柄 + Wait** 而不是强制 join-on-exit-only：允许 fire-and-forget，也允许取回值。
- 通道 **无界**：`Put` 不阻塞，语义简单。需要有界队列可在包层封装计数信号量。
- 未做 CSP select / 超时 Wait / 取消——留给后续（见 ROADMAP 417 定时器）。

## 测试

`ft_tests/test_concurrency.py`（14 项）覆盖：值可见、参数传递、lambda、Wait 列表顺序、共享 list 副作用、Sleep 并行重叠、Chan、Par、fire-and-forget、错误信息。

native ftvm 差分：`ft_tests/test_native_vm.py` 的 `go_*` / `chan_*` / `par_*` /
`task_type` / `sleep_seq` 对等用例 + `wait_err` 错误格式（`Wait` 重抛保留原
`line:col`）。

```bash
python -m pytest ft_tests/test_concurrency.py -q
python -m ft_tests.test_native_vm
python ft_bench/run_cookbook.py   # 含 31–40 并发/算法样例
```
