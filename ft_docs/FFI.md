# FT FFI / 嵌入（E5 一页）

两个方向：

1. **C 宿主嵌入 FT**（init VM → run source string → get result）
2. **FT 调 C**（`ccall`）

---

## 1. C 宿主嵌入 FT

头文件 + 实现：`ft_embed/ft_embed.h`、`ft_embed/ft_embed.c`（CPython 宿主 `ft.api`）。

```c
#include "ft_embed.h"

int main(void) {
    FT_Embed* e = ft_embed_open(/* ft repo root */ "F:/path/to/ft");
    char buf[256];
    int rc = ft_embed_eval(e, "F main(){O(\"hi\") return 40+2}", buf, sizeof buf);
    /* rc==0, buf == "hi\n42" */
    ft_embed_close(e);
    return rc;
}
```

| API | 作用 |
|---|---|
| `ft_embed_open(root)` | 初始化嵌入 VM（import `ft.api`） |
| `ft_embed_eval(src, out, cap)` | 跑 `main()`，捕获 `O()` + 返回值 |
| `ft_embed_eval_result(...)` | 只要 `main()` 返回值 |
| `ft_embed_eval_expr(expr, ...)` | 包一层 `F main() = expr` |
| `ft_embed_register(name, fn)` | 注册 `ccall` 宿主函数 |
| `ft_embed_close(e)` | 释放（不 `Py_Finalize`） |

MSVC 编译（`vcvars64` 之后）：

```bat
cl /nologo /O2 /utf-8 /std:c11 ^
   /I"%CONDA_PREFIX%\Include" ^
   ft_embed\embed_demo.c ft_embed\ft_embed.c ^
   /Fe:embed_demo.exe /link /LIBPATH:"%CONDA_PREFIX%\libs" python311.lib
```

无 Python.h 时的替代嵌入：**编译链路**（零 Python 运行时）——

```bash
python -m ft buildc app.ft -o app.c   # FT → 自包含 C99
# 在宿主里 #include 生成的函数 / 链接 app.c，直接调 f_main()
```

---

## 2. FT 调 C（`ccall`）

FT 源：

```
F main(){O(ccall("host_double", 21))}
```

| 后端 | 机制 |
|---|---|
| **C**（`ft buildc` / `native` / `buildw`） | 运行时 `ft_host_register("host_double", fn)`；`bi_ccall` 查表调用 |
| **Python VM**（`ft run` / embed） | `ft.builtins.register_ccall(name, fn)` |
| **JS**（`ft build`） | `globalThis.FT_host = { host_double: x => x*2 }` |

C 宿主注册示例：

```c
static Value host_double(Value* a, int64_t n) {
    (void)n;
    return v_int(a[0].i * 2);   /* 生成代码的 Value 运行时 */
}
/* 生成的 main 之前或通过 ft_embed_register: */
ft_host_register("host_double", host_double);
```

Python VM：

```python
from ft.builtins import register_ccall
register_ccall("host_double", lambda x: x * 2)
```

未注册时：运行时报 `ccall: host function ... is not registered`（不静默）。

---

## 验收对照

| # | 验收 | 状态 |
|---|---|---|
| 418 | `ccall` 调 C + 示例 | **实现**（VM/C/JS 三后端 + 本文示例） |
| 419 | 嵌入 API 头文件+示例 | **实现**（`ft_embed.h` / `ft_embed.c`；MSVC 可编，见上） |

相关：`ft_docs/WASM.md`（C→wasm）、`ft_docs/C_LIMITS.md`（C 后端内置覆盖）。
