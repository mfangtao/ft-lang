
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

static int ft_as_int(V x) {
  if (x.t == T_INT) return x.v;
  if (x.t == T_BOO) return x.v;
  return x.v;
}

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
static V ft_add(V a, V b) {
  if (a.t == T_STR || b.t == T_STR) return ft_str_cat2(a, b);
  if (a.t == T_LST || b.t == T_LST) {
    /* list concat */
    if (a.t != T_LST || b.t != T_LST) return ft_vn();
    int la = ft_list_len(a.v), lb = ft_list_len(b.v);
    int out = ft_list_new(la + lb + 1);
    for (int i = 0; i < la; i++) ft_list_push(out, ft_list_get(a.v, i));
    for (int i = 0; i < lb; i++) ft_list_push(out, ft_list_get(b.v, i));
    return ft_vl(out);
  }
  return ft_vi(ft_as_int(a) + ft_as_int(b));
}
static V ft_cat(V a, V b) {
  if (a.t == T_STR || b.t == T_STR) return ft_str_cat2(a, b);
  if (a.t == T_LST || b.t == T_LST) {
    if (a.t != T_LST || b.t != T_LST) return ft_vn();
    int la = ft_list_len(a.v), lb = ft_list_len(b.v);
    int out = ft_list_new(la + lb + 1);
    for (int i = 0; i < la; i++) ft_list_push(out, ft_list_get(a.v, i));
    for (int i = 0; i < lb; i++) ft_list_push(out, ft_list_get(b.v, i));
    return ft_vl(out);
  }
  return ft_vn();
}
static V ft_len(V x) {
  if (x.t == T_STR) return ft_vi(ft_str_len(x.v));
  return ft_vi(ft_list_len(x.v));
}
static V ft_sub(V a, V b) { return ft_vi(ft_as_int(a) - ft_as_int(b)); }
static V ft_mul(V a, V b) { return ft_vi(ft_as_int(a) * ft_as_int(b)); }
static V ft_div(V a, V b) {
  int x = ft_as_int(a), y = ft_as_int(b);
  if (y == 0) return ft_vi(0);
  /* floor div (Python-style) */
  int q = x / y;
  if ((x % y != 0) && ((x < 0) != (y < 0))) q--;
  return ft_vi(q);
}
static V ft_mod(V a, V b) {
  int x = ft_as_int(a), y = ft_as_int(b);
  if (y == 0) return ft_vi(0);
  int r = x % y;
  if (r != 0 && ((r < 0) != (y < 0))) r += y;
  return ft_vi(r);
}
static V ft_neg(V a) { return ft_vi(-ft_as_int(a)); }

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

static V ft_lt(V a, V b) { return ft_vb(ft_as_int(a) < ft_as_int(b)); }
static V ft_gt(V a, V b) { return ft_vb(ft_as_int(a) > ft_as_int(b)); }
static V ft_le(V a, V b) { return ft_vb(ft_as_int(a) <= ft_as_int(b)); }
static V ft_ge(V a, V b) { return ft_vb(ft_as_int(a) >= ft_as_int(b)); }

static V ft_mklist(int n, V* items) {
  int p = ft_list_new(n + 1);
  for (int i = 0; i < n; i++) ft_list_push(p, items[i]);
  return ft_vl(p);
}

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

static V ft_sum(int p) {
  int s = 0, n = ft_list_len(p), d = ft_heap[p + 2];
  for (int i = 0; i < n; i++) {
    V e; e.t = ft_heap[d + 2 * i]; e.v = ft_heap[d + 2 * i + 1];
    s += ft_as_int(e);
  }
  return ft_vi(s);
}
static V ft_min_list(int p) {
  int n = ft_list_len(p);
  if (n <= 0) return ft_vn();
  V m = ft_list_get(p, 0);
  for (int i = 1; i < n; i++) {
    V e = ft_list_get(p, i);
    if (ft_as_int(e) < ft_as_int(m)) m = e;
  }
  return m;
}
static V ft_max_list(int p) {
  int n = ft_list_len(p);
  if (n <= 0) return ft_vn();
  V m = ft_list_get(p, 0);
  for (int i = 1; i < n; i++) {
    V e = ft_list_get(p, i);
    if (ft_as_int(e) > ft_as_int(m)) m = e;
  }
  return m;
}
static V ft_abs(V a) {
  int x = ft_as_int(a);
  return ft_vi(x < 0 ? -x : x);
}
static V ft_srt(int p) {
  int n = ft_list_len(p);
  int out = ft_list_new(n + 1);
  for (int i = 0; i < n; i++) ft_list_push(out, ft_list_get(p, i));
  /* insertion sort on ints (stable) */
  for (int i = 1; i < n; i++) {
    V key = ft_list_get(out, i);
    int j = i - 1;
    while (j >= 0 && ft_as_int(ft_list_get(out, j)) > ft_as_int(key)) {
      ft_list_set(out, j + 1, ft_list_get(out, j));
      j--;
    }
    ft_list_set(out, j + 1, key);
  }
  return ft_vl(out);
}
static V ft_rv(int p) {
  int n = ft_list_len(p);
  int out = ft_list_new(n + 1);
  for (int i = n - 1; i >= 0; i--) ft_list_push(out, ft_list_get(p, i));
  return ft_vl(out);
}
static V ft_sl(int p, int a, int b) {
  int n = ft_list_len(p);
  if (a < 0) a = 0;
  if (b > n) b = n;
  int out = ft_list_new((b > a ? b - a : 0) + 1);
  for (int i = a; i < b; i++) ft_list_push(out, ft_list_get(p, i));
  return ft_vl(out);
}

__attribute__((export_name("f_sieve")))
V f_sieve(V n) {
  V flags = ft_vn();
  V i = ft_vn();
  V j = ft_vn();
  V k = ft_vn();
  V out = ft_vn();
  V p = ft_vn();
  flags = ft_vl(ft_list_new(4));
  i = ft_vi(0);
  while (ft_truthy(ft_le(i, n))) {
    (void)(ft_vl(ft_list_push((flags).v, ft_vi(1))));
    i = ft_add(i, ft_vi(1));
  }
  if (ft_truthy(ft_ge(n, ft_vi(0)))) {
    V c1 = flags;
    ft_list_set(c1.v, ft_as_int(ft_vi(0)), ft_vi(0));
  }
  if (ft_truthy(ft_ge(n, ft_vi(1)))) {
    V c2 = flags;
    ft_list_set(c2.v, ft_as_int(ft_vi(1)), ft_vi(0));
  }
  p = ft_vi(2);
  while (ft_truthy(ft_le(ft_mul(p, p), n))) {
    if (ft_truthy(ft_eq(ft_list_get((flags).v, ft_as_int(p)), ft_vi(1)))) {
      k = ft_mul(p, p);
      while (ft_truthy(ft_le(k, n))) {
        V c3 = flags;
        ft_list_set(c3.v, ft_as_int(k), ft_vi(0));
        k = ft_add(k, p);
      }
    }
    p = ft_add(p, ft_vi(1));
  }
  out = ft_vl(ft_list_new(4));
  j = ft_vi(2);
  while (ft_truthy(ft_le(j, n))) {
    if (ft_truthy(ft_eq(ft_list_get((flags).v, ft_as_int(j)), ft_vi(1)))) {
      (void)(ft_vl(ft_list_push((out).v, j)));
    }
    j = ft_add(j, ft_vi(1));
  }
  return out;
  return ft_vn();
}

__attribute__((export_name("f_main")))
V f_main(void) {
  (void)((ft_show(f_sieve(ft_vi(10))), ft_vn()));
  (void)((ft_show(f_sieve(ft_vi(30))), ft_vn()));
  return (ft_show(ft_sum((f_sieve(ft_vi(20))).v)), ft_vn());
  return ft_vn();
}

__attribute__((export_name("ft_run_main")))
int ft_run_main(void) { V r = f_main(); if (r.t != T_NUL) ft_show(r); return 0; }
