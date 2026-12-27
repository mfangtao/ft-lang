"""Freestanding wasm32 backend: FT (compute + lists + short ASCII strings)
-> C (no libc) -> .wasm.

Supports a practical subset used by cookbook-style programs:
  int arith, vars, if/ternary, while/for, calls, break/return,
  lists as tagged values in linear memory (nested lists ok),
  short ASCII strings (literals, ``Sv``/``to_str``, ``C``/``+`` concat,
  ``O`` print, ``Z`` len, ``==``),
  builtins: O Z G P Sm Mn Mx Ab Iv Srt Rv Sl Lo Rg Sv C Sp J.

  Values are null / bool / int / list / str (tags T_NUL/T_BOO/
  T_INT/T_LST/T_STR).  Freestanding deliberately EXCLUDES floats, maps
  and records so the module needs no libc and only two host imports.

  STRING SLICE (landed, ASCII-only): heap string header (len + pool
  offset) + byte pool; ``A.Str`` literals, ``ft_fmt`` T_STR, ``Sv(x)``
  = VM ``to_str``, ``C``/``+`` concat with ``to_str`` on both sides
  when either side is a string, ``Z``/``==`` on strings.  ``Sp``/``J``
  (split/join, Python ``str.split``/``str.join`` semantics, elements
  and separators ``to_str``'d; empty sep splits into single chars)
  are landed too — substrings share the source's pool offset, join
  appends into the pool.  Non-ASCII string literals are rejected
  (``WasmMinError``) so ``Z`` cannot silently diverge from the VM's
  codepoint length (``len("中") == 1`` vs UTF-8 3 bytes); UTF-8 length
  stays out of subset — use the full C path (``ft buildc``) or the JS
  backend for that.

Produced .wasm is imported into Node (env.print / env.print_str) or
any host that provides those two imports.  Used to produce REAL .wasm
without emscripten/wasi-sdk when VS LLVM clang is present.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Set, Tuple

from . import ast as A
from .parser import parse


class WasmMinError(Exception):
    pass


# Value tags (kept in the emitted C preamble).
T_NUL = 0
T_BOO = 1
T_INT = 2
T_LST = 3
T_STR = 4

# Minimal C runtime.  All FT values are `V {tag, val}`; lists live in a
# static heap of i32 cells so the module is freestanding (no libc).
_C_RT = r"""
/* FT freestanding wasm32 runtime */
typedef struct { int t; int v; } V;

__attribute__((import_module("env"), import_name("print")))
void ft_print(int x);
__attribute__((import_module("env"), import_name("print_str")))
void ft_print_str(const char* p, int n);

#define T_NUL 0
#define T_BOO 1
#define T_INT 2
#define T_LST 3
#define T_STR 4

#define FT_HEAP 65536
static int ft_heap[FT_HEAP];
static int ft_hp = 1;          /* 0 reserved = null handle */

#define FT_SBUF 8192
static char ft_sbuf[FT_SBUF];  /* string byte pool (ASCII) */
static int ft_sp = 0;

static V ft_vn(void) { V r; r.t = T_NUL; r.v = 0; return r; }
static V ft_vi(int x) { V r; r.t = T_INT; r.v = x; return r; }
static V ft_vb(int b) { V r; r.t = T_BOO; r.v = b ? 1 : 0; return r; }
static V ft_vl(int p) { V r; r.t = T_LST; r.v = p; return r; }
static V ft_vs(int p) { V r; r.t = T_STR; r.v = p; return r; }

/* runtime error: print message then trap (node runner exits non-zero,
   parity with VM FTError kind — message text differs, same policy as
   the C backend).  Macro pulls the length from sizeof so no libc strlen
   is ever needed: ubuntu clang rewrites `while (msg[n]) n++)` into a
   strlen import → LinkError (VS LLVM constant-folds it, hence the
   platform split).  Every ft_die call site passes a string literal. */
__attribute__((noreturn))
static void ft_die_n(const char* msg, int n) {
  ft_print_str(msg, n);
  __builtin_trap();
}
#define ft_die(msg) ft_die_n(msg, (int)sizeof(msg) - 1)

static int ft_alloc(int n) {
  int p = ft_hp;
  ft_hp += n;
  if (ft_hp >= FT_HEAP) {
    ft_print(-99999); /* heap exhausted */
  }
  return p;
}

/* ---- strings (ASCII byte pool) ---- */
/* handle p: heap[p]=len, heap[p+1]=byte offset into ft_sbuf */
static int ft_str_from(const char* s, int n) {
  int p = ft_alloc(2);
  int off = ft_sp;
  for (int i = 0; i < n; i++) {
    if (ft_sp < FT_SBUF) ft_sbuf[ft_sp++] = s[i];
    else { ft_print(-99999); break; }
  }
  ft_heap[p] = n;
  ft_heap[p + 1] = off;
  return p;
}
static int ft_str_len(int p) { return ft_heap[p]; }
static const char* ft_str_ptr(int p) { return ft_sbuf + ft_heap[p + 1]; }

/* list handle: heap[p]=len, heap[p+1]=cap, heap[p+2]=data
   element i = two cells at data+2*i : (tag, val) */
static int ft_list_new(int cap) {
  if (cap < 4) cap = 4;
  int p = ft_alloc(3);
  int d = ft_alloc(cap * 2);
  ft_heap[p] = 0;
  ft_heap[p + 1] = cap;
  ft_heap[p + 2] = d;
  return p;
}

static int ft_list_len(int p) { return ft_heap[p]; }

static V ft_list_get(int p, int i) {
  V r;
  int d = ft_heap[p + 2];
  r.t = ft_heap[d + 2 * i];
  r.v = ft_heap[d + 2 * i + 1];
  return r;
}

static void ft_list_set(int p, int i, V v) {
  int d = ft_heap[p + 2];
  ft_heap[d + 2 * i] = v.t;
  ft_heap[d + 2 * i + 1] = v.v;
}

static int ft_list_push(int p, V v) {
  int len = ft_heap[p];
  int cap = ft_heap[p + 1];
  int d = ft_heap[p + 2];
  if (len >= cap) {
    int ncap = cap * 2;
    int nd = ft_alloc(ncap * 2);
    for (int i = 0; i < len * 2; i++) ft_heap[nd + i] = ft_heap[d + i];
    ft_heap[p + 2] = nd;
    ft_heap[p + 1] = ncap;
    d = nd;
  }
  ft_heap[d + 2 * len] = v.t;
  ft_heap[d + 2 * len + 1] = v.v;
  ft_heap[p] = len + 1;
  return p;
}

/* ---- printing ---- */
static char ft_buf[2048];
static int ft_bn;

static void ft_puts(const char* s, int n) {
  for (int i = 0; i < n; i++) {
    if (ft_bn < (int)sizeof(ft_buf) - 1) ft_buf[ft_bn++] = s[i];
  }
}

static void ft_putint(int x) {
  if (x == 0) { ft_puts("0", 1); return; }
  if (x < 0) { ft_puts("-", 1); }
  unsigned u = (unsigned)x;
  if (x < 0) u = (unsigned)(-(x + 1)) + 1u;
  char tmp[16];
  int n = 0;
  while (u) { tmp[n++] = (char)('0' + (u % 10u)); u /= 10u; }
  while (n--) ft_puts(&tmp[n], 1);
}

static void ft_fmt(V x, int depth) {
  if (x.t == T_INT) { ft_putint(x.v); return; }
  if (x.t == T_BOO) {
    if (x.v) ft_puts("true", 4); else ft_puts("false", 5);
    return;
  }
  if (x.t == T_NUL) { ft_puts("null", 4); return; }
  if (x.t == T_STR) { ft_puts(ft_str_ptr(x.v), ft_str_len(x.v)); return; }
  /* list */
  if (depth > 6) { ft_puts("[...]", 5); return; }
  int p = x.v;
  int n = ft_heap[p];
  int d = ft_heap[p + 2];
  ft_puts("[", 1);
  for (int i = 0; i < n; i++) {
    if (i) ft_puts(",", 1);
    V e;
    e.t = ft_heap[d + 2 * i];
    e.v = ft_heap[d + 2 * i + 1];
    ft_fmt(e, depth + 1);
  }
  ft_puts("]", 1);
}

static void ft_show(V x) {
  ft_bn = 0;
  ft_fmt(x, 0);
  ft_print_str(ft_buf, ft_bn);
}

/* to_str(x) -> heap string (identity on T_STR) */
static V ft_to_str(V x) {
  if (x.t == T_STR) return x;
  int save = ft_bn;
  ft_bn = 0;
  ft_fmt(x, 0);
  int n = ft_bn;
  V s = ft_vs(ft_str_from(ft_buf, n));
  ft_bn = save;
  return s;
}

static V ft_str_cat2(V a, V b) {
  V sa = ft_to_str(a), sb = ft_to_str(b);
  int la = ft_str_len(sa.v), lb = ft_str_len(sb.v);
  char tmp[512];
  int n = 0;
  const char* pa = ft_str_ptr(sa.v);
  const char* pb = ft_str_ptr(sb.v);
  for (int i = 0; i < la && n < (int)sizeof(tmp); i++) tmp[n++] = pa[i];
  for (int i = 0; i < lb && n < (int)sizeof(tmp); i++) tmp[n++] = pb[i];
  return ft_vs(ft_str_from(tmp, n));
}

/* substring sharing the source's pool offset (pool is append-only) */
static V ft_substr(int off, int len) {
  int h = ft_alloc(2);
  ft_heap[h] = len;
  ft_heap[h + 1] = off;
  return ft_vs(h);
}

/* Sp(s, sep) -> list of substrings (Python str.split semantics;
   empty sep splits into single chars).  Substrings share the source
   string's byte-pool offset — no copying. */
static V ft_split(V s, V sep) {
  if (s.t != T_STR) s = ft_to_str(s);
  if (sep.t != T_STR) sep = ft_to_str(sep);
  int sl = ft_str_len(s.v);
  int base = ft_heap[s.v + 1];
  const char* p = ft_str_ptr(s.v);
  int sepl = ft_str_len(sep.v);
  const char* q = ft_str_ptr(sep.v);
  int out = ft_list_new(8);
  if (sepl == 0) {
    for (int i = 0; i < sl; i++) ft_list_push(out, ft_substr(base + i, 1));
    return ft_vl(out);
  }
  int start = 0;
  for (;;) {
    int j = -1;
    for (int i = start; i + sepl <= sl; i++) {
      int ok = 1;
      for (int k = 0; k < sepl; k++) if (p[i + k] != q[k]) { ok = 0; break; }
      if (ok) { j = i; break; }
    }
    if (j < 0) {
      ft_list_push(out, ft_substr(base + start, sl - start));
      break;
    }
    ft_list_push(out, ft_substr(base + start, j - start));
    start = j + sepl;
  }
  return ft_vl(out);
}

/* J(xs, sep) -> joined string; each element and the sep to_str'd.
   Non-string elements are materialized BEFORE the join region opens:
   to_str scratch bytes must not land inside [start, ft_sp) or the
   joined result would include them twice. */
static V ft_join(V xs, V sep) {
  if (xs.t != T_LST) return ft_to_str(xs);
  if (sep.t != T_STR) sep = ft_to_str(sep);
  int sepl = ft_str_len(sep.v);
  const char* q = ft_str_ptr(sep.v);
  int n = ft_list_len(xs.v);
  int conv = ft_list_new(n + 1);
  for (int i = 0; i < n; i++) {
    V e = ft_list_get(xs.v, i);
    if (e.t != T_STR) e = ft_to_str(e);
    ft_list_push(conv, e);
  }
  int start = ft_sp;
  for (int i = 0; i < n; i++) {
    if (i > 0) {
      for (int k = 0; k < sepl && ft_sp < FT_SBUF; k++) ft_sbuf[ft_sp++] = q[k];
    }
    V e = ft_list_get(conv, i);
    int l = ft_str_len(e.v);
    const char* p = ft_str_ptr(e.v);
    for (int k = 0; k < l && ft_sp < FT_SBUF; k++) ft_sbuf[ft_sp++] = p[k];
  }
  int h = ft_alloc(2);
  ft_heap[h] = ft_sp - start;
  ft_heap[h + 1] = start;
  return ft_vs(h);
}

/* ---- numeric helpers ---- */
/* VM num() accepts int only (bool rejected) for - * / % and unary -;
   + additionally fast-paths str concat / list concat first. */
static int ft_num_int(V x) {
  if (x.t == T_INT) return x.v;
  ft_die("not a number");
  return 0;
}
static V ft_add(V a, V b) {
  if (a.t == T_STR || b.t == T_STR) return ft_str_cat2(a, b);
  if (a.t == T_LST && b.t == T_LST) {
    int la = ft_list_len(a.v), lb = ft_list_len(b.v);
    int out = ft_list_new(la + lb + 1);
    for (int i = 0; i < la; i++) ft_list_push(out, ft_list_get(a.v, i));
    for (int i = 0; i < lb; i++) ft_list_push(out, ft_list_get(b.v, i));
    return ft_vl(out);
  }
  return ft_vi(ft_num_int(a) + ft_num_int(b));
}
static V ft_cat(V a, V b) {
  if (a.t == T_STR || b.t == T_STR) return ft_str_cat2(a, b);
  if (a.t == T_LST && b.t == T_LST) {
    int la = ft_list_len(a.v), lb = ft_list_len(b.v);
    int out = ft_list_new(la + lb + 1);
    for (int i = 0; i < la; i++) ft_list_push(out, ft_list_get(a.v, i));
    for (int i = 0; i < lb; i++) ft_list_push(out, ft_list_get(b.v, i));
    return ft_vl(out);
  }
  ft_die("not iterable");
  return ft_vn();
}
static V ft_len(V x) {
  if (x.t == T_STR) return ft_vi(ft_str_len(x.v));
  if (x.t == T_LST) return ft_vi(ft_list_len(x.v));
  ft_die("bad arguments for Z");
  return ft_vn();
}
static V ft_sub(V a, V b) { return ft_vi(ft_num_int(a) - ft_num_int(b)); }
static V ft_mul(V a, V b) { return ft_vi(ft_num_int(a) * ft_num_int(b)); }
static V ft_div(V a, V b) {
  int y = ft_num_int(b);
  if (y == 0) ft_die("div0");
  int x = ft_num_int(a);
  /* floor div (Python-style) */
  int q = x / y;
  if ((x % y != 0) && ((x < 0) != (y < 0))) q--;
  return ft_vi(q);
}
static V ft_mod(V a, V b) {
  int y = ft_num_int(b);
  if (y == 0) ft_die("mod0");
  int x = ft_num_int(a);
  int r = x % y;
  if (r != 0 && ((r < 0) != (y < 0))) r += y;
  return ft_vi(r);
}
static V ft_neg(V a) { return ft_vi(-ft_num_int(a)); }

static int ft_truthy(V a) {
  if (a.t == T_BOO) return a.v;
  if (a.t == T_INT) return a.v != 0;
  if (a.t == T_STR) return ft_str_len(a.v) != 0;
  if (a.t == T_LST) return ft_list_len(a.v) != 0;
  return 0;
}
static V ft_not(V a) { return ft_vb(!ft_truthy(a)); }

static V ft_eq(V a, V b) {
  if (a.t != b.t) return ft_vb(0);
  if (a.t == T_STR) {
    int la = ft_str_len(a.v), lb = ft_str_len(b.v);
    if (la != lb) return ft_vb(0);
    const char* pa = ft_str_ptr(a.v);
    const char* pb = ft_str_ptr(b.v);
    for (int i = 0; i < la; i++) if (pa[i] != pb[i]) return ft_vb(0);
    return ft_vb(1);
  }
  if (a.t == T_LST) {
    int la = ft_list_len(a.v), lb = ft_list_len(b.v);
    if (la != lb) return ft_vb(0);
    for (int i = 0; i < la; i++) {
      V x = ft_list_get(a.v, i), y = ft_list_get(b.v, i);
      if (!ft_truthy(ft_eq(x, y))) return ft_vb(0);
    }
    return ft_vb(1);
  }
  return ft_vb(a.v == b.v);
}

/* three-way compare mirroring the VM / C backend v_cmp3: num/bool (bool via
   value), str/str byte-lex with length tiebreak, list/list equality-first
   recursive lexicographic; anything else dies ("cannot compare" kind parity).
   bools compare by value (VM `1<true` is false, `true<2` is true). */
static int ft_cmp3(V a, V b) {
  if ((a.t == T_INT || a.t == T_BOO) && (b.t == T_INT || b.t == T_BOO)) {
    return a.v < b.v ? -1 : (a.v > b.v ? 1 : 0);
  }
  if (a.t == T_STR && b.t == T_STR) {
    int la = ft_str_len(a.v), lb = ft_str_len(b.v);
    int n = la < lb ? la : lb;
    const char* pa = ft_str_ptr(a.v);
    const char* pb = ft_str_ptr(b.v);
    for (int i = 0; i < n; i++) {
      unsigned char ca = (unsigned char)pa[i], cb = (unsigned char)pb[i];
      if (ca != cb) return ca < cb ? -1 : 1;
    }
    return la < lb ? -1 : (la > lb ? 1 : 0);
  }
  if (a.t == T_LST && b.t == T_LST) {
    int la = ft_list_len(a.v), lb = ft_list_len(b.v);
    int n = la < lb ? la : lb;
    for (int i = 0; i < n; i++) {
      V x = ft_list_get(a.v, i), y = ft_list_get(b.v, i);
      /* equality first: Python list cmp tests == before attempting < */
      if (ft_truthy(ft_eq(x, y))) continue;
      int c = ft_cmp3(x, y);
      if (c != 0) return c;
    }
    return la < lb ? -1 : (la > lb ? 1 : 0);
  }
  ft_die("cannot compare");
  return 0;
}
static V ft_lt(V a, V b) { return ft_vb(ft_cmp3(a, b) < 0); }
static V ft_gt(V a, V b) { return ft_vb(ft_cmp3(b, a) < 0); }
static V ft_le(V a, V b) { return ft_vb(ft_cmp3(b, a) >= 0); }
static V ft_ge(V a, V b) { return ft_vb(ft_cmp3(a, b) >= 0); }

static V ft_mklist(int n, V* items) {
  int p = ft_list_new(n + 1);
  for (int i = 0; i < n; i++) ft_list_push(p, items[i]);
  return ft_vl(p);
}
"""

_LIT_HELPERS = r"""
static V ft_lit1(V a) { V xs[1]; xs[0]=a; return ft_mklist(1, xs); }
static V ft_lit2(V a, V b) { V xs[2]; xs[0]=a; xs[1]=b; return ft_mklist(2, xs); }
static V ft_lit3(V a, V b, V c) { V xs[3]; xs[0]=a; xs[1]=b; xs[2]=c; return ft_mklist(3, xs); }
static V ft_lit4(V a, V b, V c, V d) { V xs[4]; xs[0]=a; xs[1]=b; xs[2]=c; xs[3]=d; return ft_mklist(4, xs); }
static V ft_lit5(V a, V b, V c, V d, V e) { V xs[5]; xs[0]=a; xs[1]=b; xs[2]=c; xs[3]=d; xs[4]=e; return ft_mklist(5, xs); }
static V ft_lit6(V a, V b, V c, V d, V e, V f) {
  V xs[6]; xs[0]=a; xs[1]=b; xs[2]=c; xs[3]=d; xs[4]=e; xs[5]=f; return ft_mklist(6, xs); }
static V ft_lit7(V a, V b, V c, V d, V e, V f, V g) {
  V xs[7]; xs[0]=a; xs[1]=b; xs[2]=c; xs[3]=d; xs[4]=e; xs[5]=f; xs[6]=g; return ft_mklist(7, xs); }
static V ft_lit8(V a, V b, V c, V d, V e, V f, V g, V h) {
  V xs[8]; xs[0]=a; xs[1]=b; xs[2]=c; xs[3]=d; xs[4]=e; xs[5]=f; xs[6]=g; xs[7]=h; return ft_mklist(8, xs); }

/* ---- sequence / builtin helpers (VM semantics, error-kind parity) ---- */
static V ft_sum_v(V xs) {
  if (xs.t != T_LST) ft_die("not iterable");
  int s = 0, n = ft_list_len(xs.v), d = ft_heap[xs.v + 2];
  for (int i = 0; i < n; i++) {
    V e; e.t = ft_heap[d + 2 * i]; e.v = ft_heap[d + 2 * i + 1];
    if (e.t != T_INT && e.t != T_BOO) ft_die("not a number");
    s += e.v;
  }
  return ft_vi(s);
}
static V ft_min1(V x) {
  if (x.t == T_LST) {
    int n = ft_list_len(x.v);
    if (n == 0) ft_die("min: empty sequence");
    V m = ft_list_get(x.v, 0);
    for (int i = 1; i < n; i++) {
      V e = ft_list_get(x.v, i);
      if (ft_cmp3(e, m) < 0) m = e;
    }
    return m;
  }
  return x; /* Mn(5) → 5 (min of the 1-tuple) */
}
static V ft_max1(V x) {
  if (x.t == T_LST) {
    int n = ft_list_len(x.v);
    if (n == 0) ft_die("max: empty sequence");
    V m = ft_list_get(x.v, 0);
    for (int i = 1; i < n; i++) {
      V e = ft_list_get(x.v, i);
      if (ft_cmp3(e, m) > 0) m = e;
    }
    return m;
  }
  return x;
}
static V ft_abs(V a) {
  if (a.t != T_INT && a.t != T_BOO) ft_die("Ab: bad operand");
  int x = a.v;
  return ft_vi(x < 0 ? -x : x);
}
static V ft_srt(V xs) {
  int src, n;
  if (xs.t == T_LST) {
    n = ft_list_len(xs.v);
    src = ft_list_new(n + 1);
    for (int i = 0; i < n; i++) ft_list_push(src, ft_list_get(xs.v, i));
  } else if (xs.t == T_STR) {
    n = ft_str_len(xs.v);
    int base = ft_heap[xs.v + 1];
    src = ft_list_new(n + 1);
    for (int i = 0; i < n; i++) ft_list_push(src, ft_substr(base + i, 1));
  } else {
    ft_die("Srt: not a sequence");
    return ft_vn();
  }
  /* stable insertion sort on ft_cmp3 (strict > shift keeps equals put) */
  for (int i = 1; i < n; i++) {
    V key = ft_list_get(src, i);
    int j = i - 1;
    while (j >= 0 && ft_cmp3(ft_list_get(src, j), key) > 0) {
      ft_list_set(src, j + 1, ft_list_get(src, j));
      j--;
    }
    ft_list_set(src, j + 1, key);
  }
  return ft_vl(src);
}
static V ft_rv(V xs) {
  if (xs.t == T_LST) {
    int n = ft_list_len(xs.v);
    int out = ft_list_new(n + 1);
    for (int i = n - 1; i >= 0; i--) ft_list_push(out, ft_list_get(xs.v, i));
    return ft_vl(out);
  }
  if (xs.t == T_STR) {
    int n = ft_str_len(xs.v);
    int base = ft_heap[xs.v + 1];
    int out = ft_list_new(n + 1);
    for (int i = n - 1; i >= 0; i--) ft_list_push(out, ft_substr(base + i, 1));
    return ft_vl(out);
  }
  ft_die("Rv: not reversible");
  return ft_vn();
}
/* Python slice index normalisation (neg wrap, clamp, lo>hi → empty) */
static int ft_norm_idx(int i, int n) {
  if (i < 0) i += n;
  if (i < 0) i = 0;
  if (i > n) i = n;
  return i;
}
/* Sl(xs, a[, b]) — list/str slices with Python s[a:b] semantics; null b
   = to-the-end (VM default / explicit null both mean None). */
static V ft_sl(V xs, V a, V b) {
  if (xs.t != T_LST && xs.t != T_STR) ft_die("Sl: not subscriptable");
  if ((a.t != T_INT && a.t != T_BOO) ||
      (b.t != T_NUL && b.t != T_INT && b.t != T_BOO))
    ft_die("Sl: not subscriptable");
  int n = xs.t == T_LST ? ft_list_len(xs.v) : ft_str_len(xs.v);
  int lo = ft_norm_idx(a.v, n);
  int hi = b.t == T_NUL ? n : ft_norm_idx(b.v, n);
  if (hi < lo) hi = lo;
  if (xs.t == T_STR) return ft_substr(ft_heap[xs.v + 1] + lo, hi - lo);
  int out = ft_list_new(hi - lo + 1);
  for (int i = lo; i < hi; i++) ft_list_push(out, ft_list_get(xs.v, i));
  return ft_vl(out);
}
/* index get: list/str with int/bool key, Python list/str negative wrap;
   else "not indexable" / "out of range" (VM index_get kind parity). */
static V ft_index(V o, V k) {
  if (o.t != T_LST && o.t != T_STR) ft_die("index get: not indexable");
  if (k.t != T_INT && k.t != T_BOO) ft_die("index get: not indexable");
  int i = k.v;
  int n = o.t == T_LST ? ft_list_len(o.v) : ft_str_len(o.v);
  if (i < 0) i += n;
  if (i < 0 || i >= n) ft_die("index get: out of range");
  if (o.t == T_LST) return ft_list_get(o.v, i);
  return ft_substr(ft_heap[o.v + 1] + i, 1);
}
static void ft_index_set(V o, V k, V val) {
  if (o.t != T_LST) ft_die("index set: not assignable");
  if (k.t != T_INT && k.t != T_BOO) ft_die("index set: not assignable");
  int i = k.v;
  int n = ft_list_len(o.v);
  if (i < 0) i += n;
  if (i < 0 || i >= n) ft_die("index set: out of range");
  ft_list_set(o.v, i, val);
}
/* Python int(str) decimal subset: [ws][+-]digits (underscores only between
   digits), full consume; returns 1 and stores on success.  No 0x/float. */
static int ft_parse_dec(const char* p, int n, int* out) {
  int i = 0;
  while (i < n && (p[i]==' '||p[i]=='\t'||p[i]=='\n'||p[i]=='\r'||p[i]=='\f'||p[i]=='\v')) i++;
  int sign = 1;
  if (i < n && (p[i]=='+'||p[i]=='-')) { if (p[i]=='-') sign = -1; i++; }
  int acc = 0, digits = 0;
  int j = i;
  while (j < n) {
    char c = p[j];
    if (c >= '0' && c <= '9') { acc = acc * 10 + (c - '0'); digits++; j++; continue; }
    if (c == '_') {
      if (digits == 0) return 0;
      int k = j;
      while (k < n && p[k] == '_') k++;
      if (k >= n || p[k] < '0' || p[k] > '9') return 0;
      j = k;
      continue;
    }
    break;
  }
  if (digits == 0) return 0;
  while (j < n && (p[j]==' '||p[j]=='\t'||p[j]=='\n'||p[j]=='\r'||p[j]=='\f'||p[j]=='\v')) j++;
  if (j != n) return 0;
  *out = sign * acc;
  return 1;
}
static int ft_parse_hex(const char* p, int n, int* out) {
  if (n < 1) return 0;
  int acc = 0, digits = 0, j = 0;
  while (j < n) {
    char c = p[j];
    int d = -1;
    if (c >= '0' && c <= '9') d = c - '0';
    else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
    else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
    if (d >= 0) { acc = acc * 16 + d; digits++; j++; continue; }
    if (c == '_') {
      if (digits == 0) return 0;
      int k = j;
      while (k < n && p[k] == '_') k++;
      if (k >= n) return 0;
      char nk = p[k];
      int ok = (nk >= '0' && nk <= '9') || (nk >= 'a' && nk <= 'f') || (nk >= 'A' && nk <= 'F');
      if (!ok) return 0;
      j = k;
      continue;
    }
    break;
  }
  if (digits == 0 || j != n) return 0;
  *out = acc;
  return 1;
}
/* Python float() subset: [+-]?digits[.digits][eE[+-]?digits], no
   underscores/inf/nan; value truncated toward zero (VM int(float(s))). */
static int ft_parse_float(const char* p, int n, double* out) {
  int i = 0, sign = 1, any = 0, frac = 0;
  if (i < n && (p[i]=='+'||p[i]=='-')) { if (p[i]=='-') sign = -1; i++; }
  double mant = 0.0;
  while (i < n && p[i] >= '0' && p[i] <= '9') { mant = mant * 10.0 + (p[i]-'0'); i++; any = 1; }
  if (i < n && p[i] == '.') {
    i++;
    while (i < n && p[i] >= '0' && p[i] <= '9') { mant = mant * 10.0 + (p[i]-'0'); frac++; i++; any = 1; }
  }
  if (!any) return 0;
  int exp = 0;
  if (i < n && (p[i]=='e'||p[i]=='E')) {
    i++;
    int esign = 1, eany = 0, eval = 0;
    if (i < n && (p[i]=='+'||p[i]=='-')) { if (p[i]=='-') esign = -1; i++; }
    while (i < n && p[i] >= '0' && p[i] <= '9') { eval = eval * 10 + (p[i]-'0'); i++; eany = 1; }
    if (!eany) return 0;
    exp = esign * eval;
  }
  if (i != n) return 0;
  exp -= frac;
  double scale = 1.0;
  int e = exp < 0 ? -exp : exp;
  for (int k = 0; k < e && k < 400; k++) scale *= 10.0;
  double v = mant * (exp >= 0 ? scale : 1.0 / scale);
  *out = sign * v;
  return 1;
}
/* G(o, k, dflt) — VM _get: non-list → dflt; key int/bool by value, str via
   plain int() (no 0x), else dflt; negative wrap; OOB → dflt. */
static V ft_get(V o, V k, V dflt) {
  if (o.t != T_LST) return dflt;
  int i;
  if (k.t == T_INT || k.t == T_BOO) i = k.v;
  else if (k.t == T_STR) {
    if (!ft_parse_dec(ft_str_ptr(k.v), ft_str_len(k.v), &i)) return dflt;
  } else return dflt;
  int n = ft_list_len(o.v);
  if (i < 0) i += n;
  if (i < 0 || i >= n) return dflt;
  return ft_list_get(o.v, i);
}
/* Iv(x) — VM _int: int/bool pass; str → strip → int(s,10) → 0x →
   int(float(s)); else die (i32 range limit documented in WASM.md). */
static V ft_iv(V x) {
  if (x.t == T_INT || x.t == T_BOO) return ft_vi(x.v);
  if (x.t != T_STR) ft_die("Iv: cannot convert to int");
  const char* p = ft_str_ptr(x.v);
  int n = ft_str_len(x.v);
  int lo = 0, hi = n;
  while (lo < hi && (p[lo]==' '||p[lo]=='\t'||p[lo]=='\n'||p[lo]=='\r'||p[lo]=='\f'||p[lo]=='\v')) lo++;
  while (hi > lo && (p[hi-1]==' '||p[hi-1]=='\t'||p[hi-1]=='\n'||p[hi-1]=='\r'||p[hi-1]=='\f'||p[hi-1]=='\v')) hi--;
  int v;
  if (ft_parse_dec(p + lo, hi - lo, &v)) return ft_vi(v);
  if (hi - lo >= 2 && p[lo] == '0' && (p[lo+1] == 'x' || p[lo+1] == 'X')) {
    if (ft_parse_hex(p + lo + 2, hi - lo - 2, &v)) return ft_vi(v);
  }
  double d;
  if (ft_parse_float(p + lo, hi - lo, &d)) {
    if (!(d >= -2147483648.0 && d <= 2147483647.0))
      ft_die("Iv: cannot convert to int");
    return ft_vi((int)d);
  }
  ft_die("Iv: cannot convert to int");
  return ft_vn();
}
/* P(xs, v) — VM _push requires a list (str/int → attribute error). */
static V ft_push(V xs, V v) {
  if (xs.t != T_LST) ft_die("P: not a list");
  ft_list_push(xs.v, v);
  return xs;
}
"""


class WasmMinGen:
    def __init__(self) -> None:
        self.lines: List[str] = []
        self.indent = 0
        self.fns: Dict[str, A.FnDef] = {}
        self.has_main = False
        self.tmp = 0
        self.locals: Set[str] = set()
        self.param_names: Set[str] = set()
        self.loop_depth = 0

    def w(self, s: str) -> None:
        self.lines.append("  " * self.indent + s)

    def fresh(self, p: str = "t") -> str:
        self.tmp += 1
        return f"{p}{self.tmp}"

    # ------------------------------------------------------------------
    def emit_c(self, src: str) -> str:
        prog = parse(src)
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.fns[d.name] = d
                if d.name == "main":
                    self.has_main = True
            else:
                # import / record decls are outside the freestanding subset
                raise WasmMinError(
                    f"decl not in freestanding subset: {type(d).__name__}"
                )
        out: List[str] = [_C_RT + _LIT_HELPERS]
        body: List[str] = []
        self.lines = body
        for d in prog.decls:
            if isinstance(d, A.FnDef):
                self.emit_fn(d)
        if self.has_main:
            body.append('__attribute__((export_name("ft_run_main")))')
            # main's return value is discarded (VM `ft run` prints nothing;
            # programs that want output call O(...) explicitly)
            body.append("int ft_run_main(void) { (void)f_main(); return 0; }")
        out.append("\n".join(body))
        return "\n".join(out) + "\n"

    def emit_fn(self, d: A.FnDef) -> None:
        self.locals = set()
        self.param_names = {p[0] for p in d.params}
        self.loop_depth = 0
        params = ", ".join(f"V {p[0]}" for p in d.params) or "void"
        self.w(f'__attribute__((export_name("f_{d.name}")))')
        self.w(f"V f_{d.name}({params}) {{")
        self.indent += 1
        body = d.body
        # hoist locals (assigned names not in params)
        self._collect_locals(body, self.param_names)
        for name in sorted(self.locals):
            self.w(f"V {name} = ft_vn();")
        if len(body) == 1 and not isinstance(body[0], (A.Assign, A.While, A.ForEach, A.IfStmt, A.Return, A.Break, A.Continue)):
            self.w(f"return {self.expr(body[0])};")
        else:
            for i, s in enumerate(body):
                self.stmt(s, i == len(body) - 1)
            # if we fell through without return
            self.w("return ft_vn();")
        self.indent -= 1
        self.w("}")
        self.w("")

    def _collect_locals(self, nodes: List[A.Node], bound: Set[str]) -> None:
        for n in nodes:
            if isinstance(n, A.Assign):
                if n.name not in bound:
                    self.locals.add(n.name)
                if n.value is not None:
                    self._collect_locals([n.value], bound)
                for ix in n.indices or []:
                    self._collect_locals([ix], bound)
            elif isinstance(n, A.While):
                self._collect_locals(n.body, bound)
                self._collect_locals([n.cond], bound)
            elif isinstance(n, A.ForEach):
                # loop var is a local too
                if n.var not in bound:
                    self.locals.add(n.var)
                self._collect_locals([n.iterable], bound)
                self._collect_locals(n.body, bound)
            elif isinstance(n, A.IfStmt):
                self._collect_locals([n.cond], bound)
                self._collect_locals(n.then, bound)
                if n.other:
                    self._collect_locals(n.other, bound)
            elif isinstance(n, A.Return):
                if n.value is not None:
                    self._collect_locals([n.value], bound)
            elif isinstance(n, A.Call):
                self._collect_locals(list(n.args), bound)
            elif isinstance(n, A.BinOp):
                self._collect_locals([n.left, n.right], bound)
            elif isinstance(n, A.UnOp):
                self._collect_locals([n.expr], bound)
            elif isinstance(n, A.IfExpr):
                self._collect_locals([n.cond, n.then, n.other], bound)
            elif isinstance(n, A.Index):
                self._collect_locals([n.obj, n.index], bound)
            elif isinstance(n, A.ListLit):
                self._collect_locals(list(n.items), bound)

    # ------------------------------------------------------------------
    def stmt(self, n: A.Node, last: bool) -> None:
        if isinstance(n, A.Assign):
            val = self.expr(n.value)
            if not n.indices:
                self.w(f"{n.name} = {val};")
                if last:
                    # VM: tail assignment yields null, not the assigned value
                    self.w("return ft_vn();")
            else:
                # x[i][j] = v  → walk to deepest container
                idxs = [self.expr(ix) for ix in n.indices]
                # evaluate container path
                base = self.fresh("c")
                self.w(f"V {base} = {n.name};")
                for ix in idxs[:-1]:
                    nx = self.fresh("c")
                    self.w(f"V {nx} = ft_index({base}, {ix});")
                    base = nx
                self.w(f"ft_index_set({base}, {idxs[-1]}, {val});")
                if last:
                    self.w("return ft_vn();")
        elif isinstance(n, A.While):
            self.w(f"while (ft_truthy({self.expr(n.cond)})) {{")
            self.indent += 1
            self.loop_depth += 1
            for s in n.body:
                self.stmt(s, False)
            self.loop_depth -= 1
            self.indent -= 1
            self.w("}")
            if last:
                self.w("return ft_vn();")
        elif isinstance(n, A.ForEach):
            it = n.iterable
            # for x in Rg(n) / Rg(a,b) → integer for (VM _range uses int())
            if isinstance(it, A.Call) and isinstance(it.fn, A.Name) and it.fn.id in ("Rg", "range"):
                args = it.args
                if not 1 <= len(args) <= 2:
                    raise WasmMinError("Rg() one or two args in subset")
                if len(args) == 1:
                    start_e, end_e = "ft_vi(0)", self.expr(args[0])
                else:
                    start_e, end_e = self.expr(args[0]), self.expr(args[1])
                # int temps ($ can't collide with FT identifiers); assign the
                # hoisted V loop var each iteration so the body and the
                # after-loop value see a V (VM keeps the last value)
                sv, ev, iv = self.fresh("ft$rg"), self.fresh("ft$rg"), self.fresh("ft$i")
                self.w(f"V {sv} = ft_iv({start_e});")
                self.w(f"V {ev} = ft_iv({end_e});")
                self.w(f"for (int {iv} = {sv}.v; {iv} < {ev}.v; {iv}++) {{")
                self.indent += 1
                self.loop_depth += 1
                self.w(f"{n.var} = ft_vi({iv});")
                for s in n.body:
                    self.stmt(s, False)
                self.loop_depth -= 1
                self.indent -= 1
                self.w("}")
            else:
                # for x in <list|str> (VM ITER_NEW: list materialisation;
                # str iterates chars; anything else is not iterable)
                seq = self.fresh("s")
                ni = self.fresh("i")
                nn = self.fresh("n")
                self.w(f"V {seq} = {self.expr(it)};")
                self.w(f"int {nn} = 0;")
                self.w(f"if ({seq}.t == T_LST) {nn} = ft_list_len({seq}.v);")
                self.w(f"else if ({seq}.t == T_STR) {nn} = ft_str_len({seq}.v);")
                self.w('else ft_die("not iterable");')
                self.w(f"for (int {ni} = 0; {ni} < {nn}; {ni}++) {{")
                self.indent += 1
                self.w(
                    f"{n.var} = ({seq}.t == T_LST) "
                    f"? ft_list_get({seq}.v, {ni}) "
                    f": ft_substr(ft_heap[{seq}.v + 1] + {ni}, 1);"
                )
                self.loop_depth += 1
                for s in n.body:
                    self.stmt(s, False)
                self.loop_depth -= 1
                self.indent -= 1
                self.w("}")
            if last:
                self.w("return ft_vn();")
        elif isinstance(n, A.IfStmt):
            self.w(f"if (ft_truthy({self.expr(n.cond)})) {{")
            self.indent += 1
            for s in n.then:
                # then-branch keeps `last` even when an else exists (VM:
                # taken-then tail value flows through both arms)
                self.stmt(s, last)
            self.indent -= 1
            if n.other is not None:
                self.w("} else {")
                self.indent += 1
                for s in n.other:
                    self.stmt(s, last)
                self.indent -= 1
            self.w("}")
            if last and n.other is None:
                self.w("return ft_vn();")
        elif isinstance(n, A.Return):
            if n.value is not None:
                self.w(f"return {self.expr(n.value)};")
            else:
                self.w("return ft_vn();")
        elif isinstance(n, A.Break):
            self.w("break;")
            if last:
                self.w("return ft_vn();")
        elif isinstance(n, A.Continue):
            self.w("continue;")
            if last:
                self.w("return ft_vn();")
        else:
            e = self.expr(n)
            if last:
                self.w(f"return {e};")
            else:
                self.w(f"(void)({e});")

    # ------------------------------------------------------------------
    def expr(self, n: A.Node) -> str:
        if isinstance(n, A.Num):
            if n.is_int:
                return f"ft_vi({int(n.value)})"
            raise WasmMinError("floats not in freestanding subset")
        if isinstance(n, A.Str):
            return self._str_lit(n.value)
        if isinstance(n, A.Bool):
            return f"ft_vb({1 if n.value else 0})"
        if isinstance(n, A.Null):
            return "ft_vn()"
        if isinstance(n, A.Name):
            return n.id
        if isinstance(n, A.ListLit):
            if not n.items:
                return "ft_vl(ft_list_new(4))"
            items = ", ".join(self.expr(it) for it in n.items)
            nitems = len(n.items)
            # stack temp array
            arr = self.fresh("la")
            # We need a statement context — use comma/stmt expression via helper.
            # Emit as: ft_mklist_lit via nested calls is easier with a GNU statement expr,
            # but MSVC-clang allows it. Prefer portable: use a small helper pattern.
            return self._list_lit(n)
        if isinstance(n, A.Index):
            # VM index_get: list/str + int/bool key, negative wrap, else die
            return f"ft_index({self.expr(n.obj)}, {self.expr(n.index)})"
        if isinstance(n, A.BinOp):
            op = n.op
            l, r = self.expr(n.left), self.expr(n.right)
            if op == "+":
                return f"ft_add({l}, {r})"
            if op == "-":
                return f"ft_sub({l}, {r})"
            if op == "*":
                return f"ft_mul({l}, {r})"
            if op == "/":
                return f"ft_div({l}, {r})"
            if op == "%":
                return f"ft_mod({l}, {r})"
            if op == "==":
                return f"ft_eq({l}, {r})"
            if op == "!=":
                return f"ft_not(ft_eq({l}, {r}))"
            if op == "<":
                return f"ft_lt({l}, {r})"
            if op == ">":
                return f"ft_gt({l}, {r})"
            if op == "<=":
                return f"ft_le({l}, {r})"
            if op == ">=":
                return f"ft_ge({l}, {r})"
            if op == "&&":
                # deciding-operand (VM/Python and/or); GNU statement expr binds
                # the left value once (clang/emcc/wasi all accept it); the temp
                # carries '$' so no FT identifier can collide with it
                t = self.fresh("ft$t")
                return (f"({{ V {t} = ({l}); "
                        f"ft_truthy({t}) ? ({r}) : {t}; }})")
            if op == "||":
                t = self.fresh("ft$t")
                return (f"({{ V {t} = ({l}); "
                        f"ft_truthy({t}) ? {t} : ({r}); }})")
            raise WasmMinError(f"op {op} not in freestanding subset")
        if isinstance(n, A.UnOp):
            if n.op == "-":
                return f"ft_neg({self.expr(n.expr)})"
            if n.op == "!":
                return f"ft_not({self.expr(n.expr)})"
            raise WasmMinError(f"unop {n.op} not in subset")
        if isinstance(n, A.Call):
            return self.call(n)
        if isinstance(n, A.IfExpr):
            return (
                f"(ft_truthy({self.expr(n.cond)}) ? ({self.expr(n.then)}) "
                f": ({self.expr(n.other)}))"
            )
        raise WasmMinError(f"expr not in freestanding subset: {type(n).__name__}")

    def _str_lit(self, s: str) -> str:
        """Emit a short ASCII string literal as a heap string value."""
        for ch in s:
            o = ord(ch)
            if o > 126 or (o < 32 and ch not in "\n\t\r"):
                raise WasmMinError(
                    "non-ASCII string literal not in freestanding subset "
                    "(ASCII-only; UTF-8 length deferred)"
                )
        out: List[str] = []
        for ch in s:
            if ch == "\\":
                out.append("\\\\")
            elif ch == '"':
                out.append('\\"')
            elif ch == "\n":
                out.append("\\n")
            elif ch == "\t":
                out.append("\\t")
            elif ch == "\r":
                out.append("\\r")
            else:
                out.append(ch)
        body = "".join(out)
        return f'ft_vs(ft_str_from("{body}", {len(s)}))'

    def _list_lit(self, n: A.ListLit) -> str:
        """Emit a list literal as an expression using a helper call with args.

        ft_litN(a,b,c) is defined per-arity in the preamble?  Simpler: use
        ft_mklist_var via nested push from empty.  We generate a single
        expression with statement expressions only if needed; instead we
        use a trick: fold with ft_list_push on a fresh list through a
        helper function generated per call site is too heavy.

        Use C compound-literal + helper:  we emit calls to
        `ft_lit_helper(n, ...)` with V args — need variadic.  Use fixed
        arities 0..8 via macros in the runtime.
        """
        items = [self.expr(it) for it in n.items]
        k = len(items)
        if k == 0:
            return "ft_vl(ft_list_new(4))"
        if k <= 8:
            args = ", ".join(items)
            return f"ft_lit{k}({args})"
        # fallback: nested push chain as statement-free via gcc comma — not portable.
        raise WasmMinError("list literal with >8 items not in freestanding subset")

    def call(self, n: A.Call) -> str:
        if not isinstance(n.fn, A.Name):
            raise WasmMinError("indirect call not in subset")
        name = n.fn.id
        args = n.args

        # ---- builtins ----
        if name in ("O", "print"):
            if len(args) != 1:
                raise WasmMinError("O() one arg in subset")
            return f"(ft_show({self.expr(args[0])}), ft_vn())"
        if name == "Z":  # len (list or string)
            if len(args) != 1:
                raise WasmMinError("Z() one arg in subset")
            return f"ft_len({self.expr(args[0])})"
        if name in ("Sv", "str"):
            return f"ft_to_str({self.expr(args[0])})"
        if name in ("Sp", "split"):
            if len(args) == 2:
                return f"ft_split({self.expr(args[0])}, {self.expr(args[1])})"
            if len(args) == 1:
                # VM default sep is " "
                return f'ft_split({self.expr(args[0])}, ft_vs(ft_str_from(" ", 1)))'
            raise WasmMinError("Sp() one or two args in subset")
        if name in ("J", "join"):
            if len(args) == 2:
                return f"ft_join({self.expr(args[0])}, {self.expr(args[1])})"
            if len(args) == 1:
                # VM default sep is ""
                return f'ft_join({self.expr(args[0])}, ft_vs(ft_str_from("", 0)))'
            raise WasmMinError("J() one or two args in subset")
        if name in ("C", "concat"):
            if len(args) != 2:
                raise WasmMinError("C() two args in subset")
            return f"ft_cat({self.expr(args[0])}, {self.expr(args[1])})"
        if name == "G":  # get (2-3 args, default when key missing/OOB)
            if len(args) == 2:
                return f"ft_get({self.expr(args[0])}, {self.expr(args[1])}, ft_vn())"
            if len(args) == 3:
                return (
                    f"ft_get({self.expr(args[0])}, {self.expr(args[1])}, "
                    f"{self.expr(args[2])})"
                )
            raise WasmMinError("G() two or three args in subset")
        if name == "P":  # push (mutates, returns list)
            if len(args) != 2:
                raise WasmMinError("P() two args in subset")
            return f"ft_push({self.expr(args[0])}, {self.expr(args[1])})"
        if name == "Sm":  # sum
            if len(args) != 1:
                raise WasmMinError("Sm() one arg in subset")
            return f"ft_sum_v({self.expr(args[0])})"
        if name == "Mn":
            return self._minmax_expr(args, is_min=True)
        if name == "Mx":
            return self._minmax_expr(args, is_min=False)
        if name == "Ab":
            if len(args) != 1:
                raise WasmMinError("Ab() one arg in subset")
            return f"ft_abs({self.expr(args[0])})"
        if name == "Iv":
            if len(args) != 1:
                raise WasmMinError("Iv() one arg in subset")
            return f"ft_iv({self.expr(args[0])})"
        if name == "Srt":
            if len(args) != 1:
                raise WasmMinError("Srt() one arg in subset")
            return f"ft_srt({self.expr(args[0])})"
        if name == "Rv":
            if len(args) != 1:
                raise WasmMinError("Rv() one arg in subset")
            return f"ft_rv({self.expr(args[0])})"
        if name == "Sl":
            if len(args) == 3:
                return (
                    f"ft_sl({self.expr(args[0])}, {self.expr(args[1])}, "
                    f"{self.expr(args[2])})"
                )
            if len(args) == 2:
                # VM default b = None (to the end)
                return (
                    f"ft_sl({self.expr(args[0])}, {self.expr(args[1])}, ft_vn())"
                )
            raise WasmMinError("Sl() two or three args in subset")
        if name == "Lo":  # list-of-one / list
            if len(args) == 1:
                return f"ft_lit1({self.expr(args[0])})"
            return self._list_lit(A.ListLit(items=list(args)))
        if name in ("O",):
            return f"(ft_show({self.expr(args[0])}), ft_vn())"

        # user fn
        if name in self.fns:
            fa = ", ".join(self.expr(a) for a in args)
            return f"f_{name}({fa})"
        raise WasmMinError(f"unknown function {name}")

    def _minmax_expr(self, args: List[A.Node], is_min: bool) -> str:
        msg = "min: empty sequence" if is_min else "max: empty sequence"
        if not args:
            # emitter-level guard: VM rejects via arity before running
            return f'(ft_die("{msg}"), ft_vn())'
        if len(args) == 1:
            fn = "ft_min1" if is_min else "ft_max1"
            return f"{fn}({self.expr(args[0])})"
        # variadic: fold with single-eval $ temps + cmp3 (str/list/num ok);
        # keep the FIRST operand on ties (Python min/max scan order)
        out = self.expr(args[0])
        for a in args[1:]:
            t1, t2 = self.fresh("ft$mm"), self.fresh("ft$mm")
            nx = self.expr(a)
            keep_t1 = "<=" if is_min else ">="
            out = (
                f"({{ V {t1} = ({out}); V {t2} = ({nx}); "
                f"ft_cmp3({t1}, {t2}) {keep_t1} 0 ? {t1} : {t2}; }})"
            )
        return out


def emit_freestanding_c(src: str) -> str:
    return WasmMinGen().emit_c(src)


def find_clang() -> Optional[str]:
    p = shutil.which("clang")
    if p:
        return p
    base = r"C:\Program Files\Microsoft Visual Studio"
    for ver in ("18", "2022"):
        for arch in ("x64", "", "ARM64"):
            cand = os.path.join(
                base, ver, "Community", "VC", "Tools", "Llvm",
                arch, "bin", "clang.exe",
            ) if arch else os.path.join(
                base, ver, "Community", "VC", "Tools", "Llvm", "bin", "clang.exe",
            )
            if os.path.isfile(cand):
                return cand
    return None


def compile_wasm(c_path: str, wasm_path: str, clang: str) -> Tuple[bool, str]:
    cmd = [
        clang,
        "--target=wasm32",
        "-nostdlib",
        "-O2",
        "-Wl,--no-entry",
        "-Wl,--export-dynamic",
        "-Wl,--allow-undefined",
        "-o", wasm_path,
        c_path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode == 0, (r.stderr or r.stdout or "").strip()
