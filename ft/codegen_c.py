"""Compile FT AST to a single self-contained C99 file.

The generated C embeds a tiny tagged value runtime (int/float/string/
list/map/record/function) plus all FT builtins, so the binary runs with
no Python and no Node.  Semantics follow ft/vm.py (the reference).
"""
from __future__ import annotations

from typing import List, Optional, Tuple

from . import ast as A
from .parser import parse
from .version import __version__

# ---------------------------------------------------------------------------
# C runtime: value model, collections, environment, printing
# ---------------------------------------------------------------------------

_RT_CORE = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
#include <setjmp.h>
#include <time.h>
#include <errno.h>
#include <sys/stat.h>

/* ---- OS threads (Win32 / pthreads) for Go/Wait/Sleep/Chan/Put/Take/Par ----
   Real threads match ftvm (ft_native/ftvm.c). wasm / FT_NO_THREADS fall back
   to sequential Go (JS-backend style). Shared heap values are not locked. */
#if defined(__wasm__)
#define FT_NO_THREADS 1
#endif

#if defined(FT_NO_THREADS)
typedef int FtMutex;
typedef int FtCond;
typedef int FtThread;
#define FT_TLS
static void ft_mutex_init(FtMutex *m) { (void)m; }
static void ft_mutex_lock(FtMutex *m) { (void)m; }
static void ft_mutex_unlock(FtMutex *m) { (void)m; }
static void ft_cond_init(FtCond *c) { (void)c; }
static void ft_cond_wait(FtCond *c, FtMutex *m) { (void)c; (void)m; }
static void ft_cond_signal(FtCond *c) { (void)c; }
static void ft_cond_broadcast(FtCond *c) { (void)c; }
static void ft_sleep_ms(int64_t ms) { (void)ms; }
#elif defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
typedef CRITICAL_SECTION FtMutex;
typedef CONDITION_VARIABLE FtCond;
typedef HANDLE FtThread;
#if defined(_MSC_VER)
#define FT_TLS __declspec(thread)
#else
#define FT_TLS __thread
#endif
static void ft_mutex_init(FtMutex *m) { InitializeCriticalSection(m); }
static void ft_mutex_lock(FtMutex *m) { EnterCriticalSection(m); }
static void ft_mutex_unlock(FtMutex *m) { LeaveCriticalSection(m); }
static void ft_cond_init(FtCond *c) { InitializeConditionVariable(c); }
static void ft_cond_wait(FtCond *c, FtMutex *m) { SleepConditionVariableCS(c, m, INFINITE); }
static void ft_cond_signal(FtCond *c) { WakeConditionVariable(c); }
static void ft_cond_broadcast(FtCond *c) { WakeAllConditionVariable(c); }
static void ft_sleep_ms(int64_t ms) {
    if (ms <= 0) return;
    if (ms > 0x7fffffff) ms = 0x7fffffff;
    Sleep((DWORD)ms);
}
#else
#include <pthread.h>
typedef pthread_mutex_t FtMutex;
typedef pthread_cond_t  FtCond;
typedef pthread_t       FtThread;
#if defined(_MSC_VER)
#define FT_TLS __declspec(thread)
#else
#define FT_TLS __thread
#endif
static void ft_mutex_init(FtMutex *m) { pthread_mutex_init(m, NULL); }
static void ft_mutex_lock(FtMutex *m) { pthread_mutex_lock(m); }
static void ft_mutex_unlock(FtMutex *m) { pthread_mutex_unlock(m); }
static void ft_cond_init(FtCond *c) { pthread_cond_init(c, NULL); }
static void ft_cond_wait(FtCond *c, FtMutex *m) { pthread_cond_wait(c, m); }
static void ft_cond_signal(FtCond *c) { pthread_cond_signal(c); }
static void ft_cond_broadcast(FtCond *c) { pthread_cond_broadcast(c); }
static void ft_sleep_ms(int64_t ms) {
    if (ms <= 0) return;
    {
        struct timespec ts;
        ts.tv_sec = (time_t)(ms / 1000);
        ts.tv_nsec = (long)((ms % 1000) * 1000000L);
        nanosleep(&ts, NULL);
    }
}
#endif

/* line-atomic O() across Go threads; mutexes inited in main */
static FtMutex g_print_mu;
static FtMutex g_tasks_mu;
static void ft_print_lock(void) { ft_mutex_lock(&g_print_mu); }
static void ft_print_unlock(void) { ft_mutex_unlock(&g_print_mu); }

typedef struct Env Env;
typedef struct Value Value;
typedef Value (*FnCode)(Value* a, int64_t na, Env* env);

typedef struct Str { int64_t n; char b[]; } Str;
typedef struct List { int64_t n, cap; Value* it; } List;
typedef struct Map { int64_t n, cap; Value* ks; Value* vs; } Map;
typedef struct Rec { const char* t; int64_t n; const char** fn; Value* fv; } Rec;
typedef struct FnV { FnCode code; Env* env; const char* name; int64_t arity; } FnV;

struct Value { int tag; int64_t i; double f; void* p; };
struct Env { Env* parent; int64_t n, cap; const char** nm; Value* vl; };

#define T_NUL 0
#define T_BOO 1
#define T_INT 2
#define T_FLT 3
#define T_STR 4
#define T_LST 5
#define T_MAP 6
#define T_REC 7
#define T_FUN 8
#define T_TUP 9
#define T_TASK 10
#define T_CHAN 11

#define FT_GUARD_MAX 32
static FT_TLS jmp_buf FT_GUARDS[FT_GUARD_MAX];
static FT_TLS int FT_GUARD_N = 0;
static FT_TLS char FT_LAST_ERR[512];

static void ft_die(const char* msg) {
    snprintf(FT_LAST_ERR, sizeof FT_LAST_ERR, "%s", msg ? msg : "error");
    if (FT_GUARD_N > 0) {
        FT_GUARD_N--;
        longjmp(FT_GUARDS[FT_GUARD_N], 1);
    }
    fprintf(stderr, "ft error: %s\n", FT_LAST_ERR);
    exit(1);
}
static void ft_die1(const char* what, const char* name) {
    char t[256];
    snprintf(t, sizeof t, "%s %s", what, name);
    ft_die(t);
}

static Value v_nul(void) { Value v; v.tag = T_NUL; v.i = 0; v.f = 0; v.p = 0; return v; }
static Value v_boo(int b) { Value v; v.tag = T_BOO; v.i = b ? 1 : 0; v.f = 0; v.p = 0; return v; }
static Value v_int(int64_t x) { Value v; v.tag = T_INT; v.i = x; v.f = 0; v.p = 0; return v; }
static Value v_flt(double x) { Value v; v.tag = T_FLT; v.i = 0; v.f = x; v.p = 0; return v; }

static Value v_str_n(const char* s, int64_t n) {
    Str* p = (Str*)malloc(sizeof(Str) + (size_t)n + 1);
    if (!p) ft_die("oom");
    p->n = n;
    if (n) memcpy(p->b, s, (size_t)n);
    p->b[n] = 0;
    Value v; v.tag = T_STR; v.i = 0; v.f = 0; v.p = p; return v;
}
static Value v_str(const char* s) { return v_str_n(s, (int64_t)strlen(s)); }

static List* list_new(int64_t cap) {
    List* p = (List*)malloc(sizeof(List));
    if (!p) ft_die("oom");
    p->n = 0;
    p->cap = cap > 4 ? cap : 4;
    p->it = (Value*)malloc(sizeof(Value) * (size_t)p->cap);
    if (!p->it) ft_die("oom");
    return p;
}
static void list_push(List* p, Value v) {
    if (p->n >= p->cap) {
        p->cap *= 2;
        p->it = (Value*)realloc(p->it, sizeof(Value) * (size_t)p->cap);
        if (!p->it) ft_die("oom");
    }
    p->it[p->n++] = v;
}
static Value v_lst(List* p) { Value v; v.tag = T_LST; v.i = 0; v.f = 0; v.p = p; return v; }
static Value v_tup(List* p) { Value v; v.tag = T_TUP; v.i = 0; v.f = 0; v.p = p; return v; }

static Map* map_new(void) {
    Map* p = (Map*)malloc(sizeof(Map));
    if (!p) ft_die("oom");
    p->n = 0; p->cap = 4;
    p->ks = (Value*)malloc(sizeof(Value) * 4);
    p->vs = (Value*)malloc(sizeof(Value) * 4);
    if (!p->ks || !p->vs) ft_die("oom");
    return p;
}
static Value v_map(Map* p) { Value v; v.tag = T_MAP; v.i = 0; v.f = 0; v.p = p; return v; }

static int is_num_tag(int t) { return t == T_BOO || t == T_INT || t == T_FLT; }
static int is_seq_tag(int t) { return t == T_LST || t == T_TUP; }

static int v_eq(Value a, Value b);

static int64_t map_find(Map* m, Value k) {
    int64_t i;
    for (i = 0; i < m->n; i++) if (v_eq(m->ks[i], k)) return i;
    return -1;
}
static void key_check(Value k) {
    if (!(k.tag == T_NUL || k.tag == T_BOO || k.tag == T_INT || k.tag == T_FLT || k.tag == T_STR))
        ft_die("unhashable key");
}
static void map_set(Map* m, Value k, Value v) {
    key_check(k);
    int64_t i = map_find(m, k);
    if (i >= 0) { m->vs[i] = v; return; }
    if (m->n >= m->cap) {
        m->cap *= 2;
        m->ks = (Value*)realloc(m->ks, sizeof(Value) * (size_t)m->cap);
        m->vs = (Value*)realloc(m->vs, sizeof(Value) * (size_t)m->cap);
        if (!m->ks || !m->vs) ft_die("oom");
    }
    m->ks[m->n] = k; m->vs[m->n] = v; m->n++;
}
static int map_get(Map* m, Value k, Value* out) {
    int64_t i = map_find(m, k);
    if (i < 0) return 0;
    if (out) *out = m->vs[i];
    return 1;
}

static Value v_rec(const char* t, int64_t n, const char** fn, Value* fv) {
    Rec* p = (Rec*)malloc(sizeof(Rec));
    if (!p) ft_die("oom");
    p->t = t; p->n = n; p->fn = fn; p->fv = fv;
    Value v; v.tag = T_REC; v.i = 0; v.f = 0; v.p = p; return v;
}

static Value v_fn(FnCode code, Env* env, const char* name, int64_t arity) {
    FnV* f = (FnV*)malloc(sizeof(FnV));
    if (!f) ft_die("oom");
    f->code = code; f->env = env; f->name = name; f->arity = arity;
    Value v; v.tag = T_FUN; v.i = 0; v.f = 0; v.p = f; return v;
}

static Env* env_new(Env* parent) {
    Env* e = (Env*)malloc(sizeof(Env));
    if (!e) ft_die("oom");
    e->parent = parent; e->n = 0; e->cap = 4;
    e->nm = (const char**)malloc(sizeof(char*) * 4);
    e->vl = (Value*)malloc(sizeof(Value) * 4);
    if (!e->nm || !e->vl) ft_die("oom");
    return e;
}
static void env_define(Env* e, const char* name, Value v) {
    int64_t i;
    for (i = 0; i < e->n; i++) {
        if (strcmp(e->nm[i], name) == 0) { e->vl[i] = v; return; }
    }
    if (e->n >= e->cap) {
        e->cap *= 2;
        e->nm = (const char**)realloc(e->nm, sizeof(char*) * (size_t)e->cap);
        e->vl = (Value*)realloc(e->vl, sizeof(Value) * (size_t)e->cap);
        if (!e->nm || !e->vl) ft_die("oom");
    }
    e->nm[e->n] = name;
    e->vl[e->n] = v;
    e->n++;
}

/* ---- strings / buffers ---- */

typedef struct Buf { char* b; int64_t n, cap; } Buf;
static void buf_add(Buf* bf, const char* s, int64_t n) {
    if (bf->n + n + 1 > bf->cap) {
        while (bf->n + n + 1 > bf->cap) bf->cap = bf->cap ? bf->cap * 2 : 64;
        bf->b = (char*)realloc(bf->b, (size_t)bf->cap);
        if (!bf->b) ft_die("oom");
    }
    memcpy(bf->b + bf->n, s, (size_t)n);
    bf->n += n;
    bf->b[bf->n] = 0;
}
static void buf_puts(Buf* bf, const char* s) { buf_add(bf, s, (int64_t)strlen(s)); }
static void buf_ch(Buf* bf, char c) { buf_add(bf, &c, 1); }
static Value buf_str(Buf* bf) {
    Value v = v_str_n(bf->b ? bf->b : "", bf->n);
    free(bf->b);
    return v;
}

/* codepoint-aware helpers (Python str semantics) */
static int64_t u8_cp_len(unsigned char c) {
    if (c < 0x80) return 1;
    if ((c & 0xE0) == 0xC0) return 2;
    if ((c & 0xF0) == 0xE0) return 3;
    if ((c & 0xF8) == 0xF0) return 4;
    return 1;
}
static int64_t u8_count(const char* s, int64_t n) {
    int64_t i = 0, c = 0;
    while (i < n) { i += u8_cp_len((unsigned char)s[i]); c++; }
    return c;
}
static int64_t u8_off(const char* s, int64_t n, int64_t idx) {
    int64_t i = 0, c = 0;
    if (idx < 0) return -1;
    while (i < n && c < idx) { i += u8_cp_len((unsigned char)s[i]); c++; }
    return (c == idx) ? i : -1;
}
static long u8_decode(const char* s, int64_t n, int64_t* adv) {
    unsigned char c = (unsigned char)s[0];
    int64_t l = u8_cp_len(c);
    if (l > n) l = n;
    long cp;
    if (l == 1) cp = c;
    else if (l == 2) cp = ((c & 0x1F) << 6) | ((unsigned char)s[1] & 0x3F);
    else if (l == 3) cp = ((c & 0x0F) << 12) | (((unsigned char)s[1] & 0x3F) << 6) | ((unsigned char)s[2] & 0x3F);
    else cp = ((c & 0x07) << 18) | (((unsigned char)s[1] & 0x3F) << 12) | (((unsigned char)s[2] & 0x3F) << 6) | ((unsigned char)s[3] & 0x3F);
    if (adv) *adv = l;
    return cp;
}
static Value u8_encode(long cp) {
    char b[4];
    int64_t n;
    if (cp < 0) ft_die("chr: negative codepoint");
    if (cp < 0x80) { b[0] = (char)cp; n = 1; }
    else if (cp < 0x800) { b[0] = (char)(0xC0 | (cp >> 6)); b[1] = (char)(0x80 | (cp & 0x3F)); n = 2; }
    else if (cp < 0x10000) { b[0] = (char)(0xE0 | (cp >> 12)); b[1] = (char)(0x80 | ((cp >> 6) & 0x3F)); b[2] = (char)(0x80 | (cp & 0x3F)); n = 3; }
    else if (cp <= 0x10FFFF) { b[0] = (char)(0xF0 | (cp >> 18)); b[1] = (char)(0x80 | ((cp >> 12) & 0x3F)); b[2] = (char)(0x80 | ((cp >> 6) & 0x3F)); b[3] = (char)(0x80 | (cp & 0x3F)); n = 4; }
    else ft_die("chr: codepoint out of range");
    return v_str_n(b, n);
}
"""

# ---------------------------------------------------------------------------
# C runtime: equality, ordering, formatting (str/repr), arithmetic
# ---------------------------------------------------------------------------

_RT_OPS = r"""
static int v_eq(Value a, Value b) {
    if (a.tag == T_NUL && b.tag == T_NUL) return 1;
    if (a.tag == T_BOO || b.tag == T_BOO) {
        /* type-strict: bools never equal numbers (1 == true is false) */
        return a.tag == T_BOO && b.tag == T_BOO && a.i == b.i;
    }
    if (is_num_tag(a.tag) && is_num_tag(b.tag)) {
        if (a.tag == T_INT && b.tag == T_INT) return a.i == b.i;
        double x = (a.tag == T_FLT) ? a.f : (double)a.i;
        double y = (b.tag == T_FLT) ? b.f : (double)b.i;
        return x == y;
    }
    if (a.tag == T_STR && b.tag == T_STR) {
        Str* x = (Str*)a.p; Str* y = (Str*)b.p;
        return x->n == y->n && memcmp(x->b, y->b, (size_t)x->n) == 0;
    }
    if (is_seq_tag(a.tag) && a.tag == b.tag) {
        List* x = (List*)a.p; List* y = (List*)b.p;
        int64_t i;
        if (x->n != y->n) return 0;
        for (i = 0; i < x->n; i++) if (!v_eq(x->it[i], y->it[i])) return 0;
        return 1;
    }
    if (a.tag == T_MAP && b.tag == T_MAP) {
        Map* x = (Map*)a.p; Map* y = (Map*)b.p;
        int64_t i;
        if (x->n != y->n) return 0;
        for (i = 0; i < x->n; i++) {
            Value v;
            if (!map_get(y, x->ks[i], &v)) return 0;
            if (!v_eq(x->vs[i], v)) return 0;
        }
        return 1;
    }
    if (a.tag == T_REC && b.tag == T_REC) {
        Rec* x = (Rec*)a.p; Rec* y = (Rec*)b.p;
        int64_t i, j;
        if (strcmp(x->t, y->t) != 0 || x->n != y->n) return 0;
        for (i = 0; i < x->n; i++) {
            int ok = 0;
            for (j = 0; j < y->n; j++) {
                if (strcmp(x->fn[i], y->fn[j]) == 0) {
                    if (!v_eq(x->fv[i], y->fv[j])) return 0;
                    ok = 1;
                    break;
                }
            }
            if (!ok) return 0;
        }
        return 1;
    }
    if (a.tag == T_FUN && b.tag == T_FUN) return a.p == b.p;
    if (a.tag == T_TASK && b.tag == T_TASK) return a.p == b.p;
    if (a.tag == T_CHAN && b.tag == T_CHAN) return a.p == b.p;
    return 0;
}

static double num_f(Value v, const char* what) {
    if (v.tag == T_INT) return (double)v.i;
    if (v.tag == T_FLT) return v.f;
    (void)what;
    ft_die("not a number");
    return 0;
}
static int both_int(Value a, Value b) { return a.tag == T_INT && b.tag == T_INT; }

/* three-way compare mirroring the VM: num/bool (bool via v.i), str/str,
   list/list lexicographic (recursive); anything else dies. NaN floats fall
   through x<y / x>y both false -> 0 (unordered treated as equal, matching
   the pre-existing scalar v_lt behaviour). */
static int v_cmp3(Value a, Value b) {
    if (is_num_tag(a.tag) && is_num_tag(b.tag)) {
        if ((a.tag == T_INT || a.tag == T_BOO) && (b.tag == T_INT || b.tag == T_BOO))
            return a.i < b.i ? -1 : (a.i > b.i ? 1 : 0);
        {
            double x = (a.tag == T_FLT) ? a.f : (double)a.i;
            double y = (b.tag == T_FLT) ? b.f : (double)b.i;
            return x < y ? -1 : (x > y ? 1 : 0);
        }
    }
    if (a.tag == T_STR && b.tag == T_STR) {
        Str* x = (Str*)a.p; Str* y = (Str*)b.p;
        int64_t n = x->n < y->n ? x->n : y->n;
        int c = memcmp(x->b, y->b, (size_t)n);
        if (c != 0) return c < 0 ? -1 : 1;
        return x->n < y->n ? -1 : (x->n > y->n ? 1 : 0);
    }
    if (a.tag == T_LST && b.tag == T_LST) {
        List* x = (List*)a.p; List* y = (List*)b.p;
        int64_t n = x->n < y->n ? x->n : y->n, i;
        for (i = 0; i < n; i++) {
            /* equality first: equal map/record/null elements must not die
               (VM/Python list cmp tests == before attempting <) */
            if (v_eq(x->it[i], y->it[i])) continue;
            int c = v_cmp3(x->it[i], y->it[i]);
            /* cross-type numerics (1 vs true, 1 vs 1.0) compare equal here
               while v_eq says unequal — Python == treats them equal → continue */
            if (c != 0) return c;
        }
        return x->n < y->n ? -1 : (x->n > y->n ? 1 : 0);
    }
    ft_die("not comparable");
    return 0;
}
static int v_lt(Value a, Value b) { return v_cmp3(a, b) < 0; }
static int v_gt(Value a, Value b) { return v_cmp3(b, a) < 0; }
static int v_le(Value a, Value b) { return v_cmp3(b, a) >= 0; }
static int v_ge(Value a, Value b) { return v_cmp3(a, b) >= 0; }

static int v_truthy(Value v) {
    switch (v.tag) {
    case T_NUL: return 0;
    case T_BOO: case T_INT: return v.i != 0;
    case T_FLT: return v.f != 0;
    case T_STR: return ((Str*)v.p)->n != 0;
    case T_LST: case T_TUP: return ((List*)v.p)->n != 0;
    case T_MAP: return ((Map*)v.p)->n != 0;
    case T_TASK: case T_FUN: return 1;
    case T_CHAN: return 1;
    default: return 1;
    }
}

static void fmt_float(Buf* bf, double d, int repr_mode) {
    char tmp[64];
    if (d != d) { buf_puts(bf, "nan"); return; }
    if (d > 1e308) { buf_puts(bf, "inf"); return; }
    if (d < -1e308) { buf_puts(bf, "-inf"); return; }
    if (d == floor(d)) {
        if (d >= -9.22e18 && d < 9.22e18) {
            snprintf(tmp, sizeof tmp, "%lld", (long long)(int64_t)d);
            buf_puts(bf, tmp);
            if (repr_mode) buf_puts(bf, ".0");
            return;
        }
        if (!repr_mode) {
            snprintf(tmp, sizeof tmp, "%.0f", d);
            buf_puts(bf, tmp);
            return;
        }
    }
    {
        int prec;
        for (prec = 15; prec <= 17; prec++) {
            snprintf(tmp, sizeof tmp, "%.*g", prec, d);
            if (strtod(tmp, NULL) == d) break;
        }
        buf_puts(bf, tmp);
    }
}

static void py_repr_str(Buf* bf, const char* s, int64_t n) {
    int64_t i;
    int has_sq = 0, has_dq = 0;
    char q;
    for (i = 0; i < n; i++) {
        if (s[i] == '\'') has_sq = 1;
        if (s[i] == '"') has_dq = 1;
    }
    q = (has_sq && !has_dq) ? '"' : '\'';
    buf_ch(bf, q);
    for (i = 0; i < n; i++) {
        unsigned char c = (unsigned char)s[i];
        if (c == (unsigned char)q || c == '\\') { buf_ch(bf, '\\'); buf_ch(bf, (char)c); }
        else if (c == '\n') buf_puts(bf, "\\n");
        else if (c == '\t') buf_puts(bf, "\\t");
        else if (c == '\r') buf_puts(bf, "\\r");
        else if (c < 32 || c == 127) {
            char t[8];
            snprintf(t, sizeof t, "\\x%02x", c);
            buf_puts(bf, t);
        } else buf_ch(bf, (char)c);
    }
    buf_ch(bf, q);
}

static void fmt_repr(Buf* bf, Value v);
static void fmt_str(Buf* bf, Value v);

static void fmt_seq(Buf* bf, List* l, const char* open, const char* close, const char* sep, int repr_mode) {
    int64_t i;
    buf_puts(bf, open);
    for (i = 0; i < l->n; i++) {
        if (i) buf_puts(bf, sep);
        if (repr_mode) fmt_repr(bf, l->it[i]); else fmt_str(bf, l->it[i]);
    }
    buf_puts(bf, close);
}

static void fmt_map_repr(Buf* bf, Map* m) {
    int64_t i;
    buf_ch(bf, '{');
    for (i = 0; i < m->n; i++) {
        if (i) buf_puts(bf, ", ");
        fmt_repr(bf, m->ks[i]);
        buf_puts(bf, ": ");
        fmt_repr(bf, m->vs[i]);
    }
    buf_ch(bf, '}');
}
static void fmt_map_str(Buf* bf, Map* m) {
    int64_t i;
    buf_ch(bf, '{');
    for (i = 0; i < m->n; i++) {
        if (i) buf_ch(bf, ',');
        fmt_str(bf, m->ks[i]);
        buf_ch(bf, ':');
        fmt_str(bf, m->vs[i]);
    }
    buf_ch(bf, '}');
}

static void fmt_rec(Buf* bf, Rec* r, int repr_mode) {
    int64_t i;
    buf_puts(bf, r->t);
    buf_ch(bf, '{');
    for (i = 0; i < r->n; i++) {
        if (i) buf_puts(bf, repr_mode ? ", " : ",");
        buf_puts(bf, r->fn[i]);
        buf_ch(bf, ':');
        if (repr_mode) fmt_repr(bf, r->fv[i]); else fmt_str(bf, r->fv[i]);
    }
    buf_ch(bf, '}');
}

/* FT/VM to_str */
static void fmt_str(Buf* bf, Value v) {
    switch (v.tag) {
    case T_NUL: buf_puts(bf, "null"); break;
    case T_BOO: buf_puts(bf, v.i ? "true" : "false"); break;
    case T_INT: {
        char t[32];
        snprintf(t, sizeof t, "%lld", (long long)v.i);
        buf_puts(bf, t);
        break;
    }
    case T_FLT: fmt_float(bf, v.f, 0); break;
    case T_STR: {
        Str* s = (Str*)v.p;
        buf_add(bf, s->b, s->n);
        break;
    }
    case T_LST: fmt_seq(bf, (List*)v.p, "[", "]", ",", 0); break;
    case T_TUP: {
        List* l = (List*)v.p;
        if (l->n == 1) {
            buf_ch(bf, '(');
            fmt_repr(bf, l->it[0]);
            buf_puts(bf, ",)");
        } else fmt_seq(bf, l, "(", ")", ", ", 1);
        break;
    }
    case T_MAP: fmt_map_str(bf, (Map*)v.p); break;
    case T_REC: fmt_rec(bf, (Rec*)v.p, 0); break;
    case T_FUN: {
        FnV* f = (FnV*)v.p;
        buf_puts(bf, "<fn ");
        buf_puts(bf, f->name ? f->name : "?");
        buf_ch(bf, '>');
        break;
    }
    case T_TASK: buf_puts(bf, "<task>"); break;
    case T_CHAN: buf_puts(bf, "<chan>"); break;
    }
}

/* Python repr (used inside tuple printing, matching VM's str(tuple)) */
static void fmt_repr(Buf* bf, Value v) {
    switch (v.tag) {
    case T_NUL: buf_puts(bf, "None"); break;
    case T_BOO: buf_puts(bf, v.i ? "True" : "False"); break;
    case T_INT: {
        char t[32];
        snprintf(t, sizeof t, "%lld", (long long)v.i);
        buf_puts(bf, t);
        break;
    }
    case T_FLT: fmt_float(bf, v.f, 1); break;
    case T_STR: py_repr_str(bf, ((Str*)v.p)->b, ((Str*)v.p)->n); break;
    case T_LST: fmt_seq(bf, (List*)v.p, "[", "]", ", ", 1); break;
    case T_TUP: fmt_seq(bf, (List*)v.p, "(", ")", ", ", 1); break;
    case T_MAP: fmt_map_repr(bf, (Map*)v.p); break;
    case T_REC: fmt_rec(bf, (Rec*)v.p, 1); break;
    case T_FUN: fmt_str(bf, v); break;
    case T_TASK: case T_CHAN: fmt_str(bf, v); break;
    }
}

static Value v_to_str(Value v) {
    Buf bf;
    bf.b = 0; bf.n = 0; bf.cap = 0;
    fmt_str(&bf, v);
    return buf_str(&bf);
}

static Value v_add(Value a, Value b) {
    if (a.tag == T_STR || b.tag == T_STR) {
        Buf bf;
        bf.b = 0; bf.n = 0; bf.cap = 0;
        fmt_str(&bf, a);
        fmt_str(&bf, b);
        return buf_str(&bf);
    }
    if (is_seq_tag(a.tag) && is_seq_tag(b.tag)) {
        List* x = (List*)a.p; List* y = (List*)b.p;
        List* r = list_new(x->n + y->n);
        int64_t i;
        for (i = 0; i < x->n; i++) list_push(r, x->it[i]);
        for (i = 0; i < y->n; i++) list_push(r, y->it[i]);
        return v_lst(r);
    }
    if (both_int(a, b)) return v_int((int64_t)((uint64_t)a.i + (uint64_t)b.i));
    return v_flt(num_f(a, "+") + num_f(b, "+"));
}
static Value v_sub(Value a, Value b) {
    if (both_int(a, b)) return v_int((int64_t)((uint64_t)a.i - (uint64_t)b.i));
    return v_flt(num_f(a, "-") - num_f(b, "-"));
}
static Value v_mul(Value a, Value b) {
    if (both_int(a, b)) return v_int((int64_t)((uint64_t)a.i * (uint64_t)b.i));
    return v_flt(num_f(a, "*") * num_f(b, "*"));
}
static Value v_div(Value a, Value b) {
    if (both_int(a, b)) {
        if (b.i == 0) ft_die("div0");
        if (a.i == INT64_MIN && b.i == -1) return v_int(INT64_MIN);
        {
            int64_t q = a.i / b.i;
            if ((a.i % b.i != 0) && ((a.i < 0) != (b.i < 0))) q--;
            return v_int(q);
        }
    }
    {
        double x = num_f(a, "/"), y = num_f(b, "/");
        if (y == 0) ft_die("div0");
        return v_flt(x / y);
    }
}
static Value v_mod(Value a, Value b) {
    if (both_int(a, b)) {
        if (b.i == 0) ft_die("div0");
        if (a.i == INT64_MIN && b.i == -1) return v_int(0);
        {
            int64_t r = a.i % b.i;
            if (r != 0 && ((r < 0) != (b.i < 0))) r += b.i;
            return v_int(r);
        }
    }
    {
        double x = num_f(a, "%"), y = num_f(b, "%");
        double r;
        if (y == 0) ft_die("div0");
        r = fmod(x, y);
        if (r != 0 && ((r < 0) != (y < 0))) r += y;
        return v_flt(r);
    }
}
static Value v_neg(Value a) {
    if (a.tag == T_INT) return v_int((int64_t)(0 - (uint64_t)a.i));
    return v_flt(-num_f(a, "neg"));
}

static Value v_index_get(Value obj, Value ix) {
    if (obj.tag == T_STR) {
        Str* s = (Str*)obj.p;
        int64_t i, off, cnt;
        if (ix.tag != T_INT && ix.tag != T_BOO) ft_die("index get: bad index");
        i = ix.i;
        cnt = u8_count(s->b, s->n);
        if (i < 0) i += cnt;
        /* idx == char count is a valid slice END (u8_off) but not a char */
        if (i < 0 || i >= cnt) ft_die("index get: out of range");
        off = u8_off(s->b, s->n, i);
        {
            int64_t adv = u8_cp_len((unsigned char)s->b[off]);
            return v_str_n(s->b + off, adv);
        }
    }
    if (is_seq_tag(obj.tag)) {
        List* l = (List*)obj.p;
        int64_t i;
        if (ix.tag != T_INT && ix.tag != T_BOO) ft_die("index get: bad index");
        i = ix.i;
        if (i < 0) i += l->n;
        if (i < 0 || i >= l->n) ft_die("index get: out of range");
        return l->it[i];
    }
    if (obj.tag == T_MAP) {
        Value v;
        if (!map_get((Map*)obj.p, ix, &v)) ft_die("index get: key not found");
        return v;
    }
    ft_die("index get: not indexable");
    return v_nul();
}
static void v_index_set(Value obj, Value ix, Value val) {
    if (is_seq_tag(obj.tag)) {
        List* l = (List*)obj.p;
        int64_t i;
        if (ix.tag != T_INT && ix.tag != T_BOO) ft_die("index set: bad index");
        i = ix.i;
        if (i < 0) i += l->n;
        if (i < 0 || i >= l->n) ft_die("index set: out of range");
        l->it[i] = val;
        return;
    }
    if (obj.tag == T_MAP) { map_set((Map*)obj.p, ix, val); return; }
    ft_die("index set: not assignable");
}
static Value v_field_get(Value obj, const char* name) {
    if (obj.tag == T_REC) {
        Rec* r = (Rec*)obj.p;
        int64_t i;
        for (i = 0; i < r->n; i++) if (strcmp(r->fn[i], name) == 0) return r->fv[i];
        ft_die1("no field", name);
    }
    if (obj.tag == T_MAP) {
        Value v;
        if (map_get((Map*)obj.p, v_str(name), &v)) return v;
        return v_nul();
    }
    ft_die("field on non-record");
    return v_nul();
}

static Value v_call(Value f, Value* args, int64_t na) {
    FnV* fn;
    if (f.tag != T_FUN) ft_die("not callable");
    fn = (FnV*)f.p;
    if (fn->arity >= 0 && na != fn->arity) {
        char t[96];
        snprintf(t, sizeof t, "%s expects %lld args, got %lld",
                 fn->name ? fn->name : "fn", (long long)fn->arity, (long long)na);
        ft_die(t);
    }
    return fn->code(args, na, fn->env);
}

/* materialize ForEach iterable like VM's ITER_NEW (snapshot) */
static Value v_iter_list(Value it) {
    if (it.tag == T_LST || it.tag == T_TUP) {
        List* s = (List*)it.p;
        List* r = list_new(s->n);
        int64_t i;
        for (i = 0; i < s->n; i++) list_push(r, s->it[i]);
        return v_lst(r);
    }
    if (it.tag == T_MAP) {
        Map* m = (Map*)it.p;
        List* r = list_new(m->n);
        int64_t i;
        for (i = 0; i < m->n; i++) {
            List* pair = list_new(2);
            list_push(pair, m->ks[i]);
            list_push(pair, m->vs[i]);
            list_push(r, v_lst(pair));
        }
        return v_lst(r);
    }
    if (it.tag == T_STR) {
        Str* s = (Str*)it.p;
        List* r = list_new(u8_count(s->b, s->n));
        int64_t i = 0;
        while (i < s->n) {
            int64_t adv = u8_cp_len((unsigned char)s->b[i]);
            list_push(r, v_str_n(s->b + i, adv));
            i += adv;
        }
        return v_lst(r);
    }
    ft_die("not iterable");
    return v_nul();
}
"""

# ---------------------------------------------------------------------------
# C runtime: builtins
# ---------------------------------------------------------------------------

_RT_BUILTINS = r"""
static int try_int(Value v, int64_t* out) {
    if (v.tag == T_INT || v.tag == T_BOO) { *out = v.i; return 1; }
    if (v.tag == T_FLT) {
        if (v.f != floor(v.f) || v.f < -9.22e18 || v.f >= 9.22e18) return 0;
        *out = (int64_t)v.f;
        return 1;
    }
    if (v.tag == T_STR) {
        Str* s = (Str*)v.p;
        char* end = 0;
        long long r;
        char tmp[64];
        if (s->n <= 0 || s->n > 60) return 0;
        memcpy(tmp, s->b, (size_t)s->n);
        tmp[s->n] = 0;
        r = strtoll(tmp, &end, 10);
        while (end && (*end == ' ' || *end == '\t' || *end == '\n' || *end == '\r')) end++;
        if (!end || *end != 0 || end == tmp) return 0;
        *out = (int64_t)r;
        return 1;
    }
    return 0;
}
/* like try_int but truncates finite floats toward zero (VM int(7.1)==7);
   NaN / inf / out-of-int64-range floats are rejected. */
static int try_int_trunc(Value v, int64_t* out) {
    if (v.tag == T_FLT) {
        double f = v.f;
        if (!(f >= -9.22e18 && f < 9.22e18)) return 0;
        *out = (int64_t)f;
        return 1;
    }
    return try_int(v, out);
}

typedef struct { const char* name; FnCode code; } BDef;
static FnCode bi_find(const char* name);
static Value bi_lookup(const char* name) {
    FnCode c = bi_find(name);
    if (!c) ft_die1("undefined name", name);
    return v_fn(c, NULL, name, -1);
}
static Value env_get(Env* e, const char* name) {
    Env* f = e;
    for (; f; f = f->parent) {
        int64_t i;
        for (i = 0; i < f->n; i++) if (strcmp(f->nm[i], name) == 0) return f->vl[i];
    }
    return bi_lookup(name);
}

static Value need(Value* a, int64_t n, int64_t i, const char* what) {
    if (i >= n) ft_die1("missing argument for", what);
    return a[i];
}
static Value opt(Value* a, int64_t n, int64_t i, Value dflt) {
    return i < n ? a[i] : dflt;
}
static void arg_err(const char* what) {
    char t[128];
    snprintf(t, sizeof t, "bad arguments for %s", what);
    ft_die(t);
}

static Value bi_O(Value* a, int64_t n, Env* e) {
    Value x;
    (void)e;
    if (n > 1) arg_err("O");
    x = opt(a, n, 0, v_nul());
    {
        Value s = v_to_str(x);
        ft_print_lock();
        fwrite(((Str*)s.p)->b, 1, (size_t)((Str*)s.p)->n, stdout);
        fputc('\n', stdout);
        fflush(stdout);
        ft_print_unlock();
    }
    return v_nul();
}
static Value bi_Z(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Z");
    (void)e;
    if (x.tag == T_STR) {
        Str* s = (Str*)x.p;
        return v_int(u8_count(s->b, s->n));
    }
    if (is_seq_tag(x.tag)) return v_int(((List*)x.p)->n);
    if (x.tag == T_MAP) return v_int(((Map*)x.p)->n);
    arg_err("Z");
    return v_nul();
}
static Value bi_P(Value* a, int64_t n, Env* e) {
    Value xs, x;
    (void)e;
    xs = need(a, n, 0, "P");
    x = need(a, n, 1, "P");
    if (xs.tag != T_LST) arg_err("P");
    list_push((List*)xs.p, x);
    return xs;
}
static Value bi_G(Value* a, int64_t n, Env* e) {
    Value d, k, dflt;
    (void)e;
    d = need(a, n, 0, "G");
    k = need(a, n, 1, "G");
    dflt = opt(a, n, 2, v_nul());
    if (d.tag == T_MAP) {
        Value v;
        return map_get((Map*)d.p, k, &v) ? v : dflt;
    }
    if (d.tag == T_LST) {
        int64_t i;
        List* l = (List*)d.p;
        if (!try_int(k, &i)) return dflt;
        if (i < 0) i += l->n;
        if (i < 0 || i >= l->n) return dflt;
        return l->it[i];
    }
    return dflt;
}
static Value bi_S(Value* a, int64_t n, Env* e) {
    Value d, k, v;
    (void)e;
    d = need(a, n, 0, "S");
    k = need(a, n, 1, "S");
    v = need(a, n, 2, "S");
    v_index_set(d, k, v);
    return d;
}
static Value bi_C(Value* a, int64_t n, Env* e) {
    (void)e;
    return v_add(need(a, n, 0, "C"), need(a, n, 1, "C"));
}
static Value bi_Rg(Value* a, int64_t n, Env* e) {
    int64_t lo, hi, i, cnt;
    Value x;
    List* r;
    (void)e;
    if (n >= 2) {
        if (!try_int_trunc(need(a, n, 0, "Rg"), &lo)) arg_err("Rg");
        if (!try_int_trunc(need(a, n, 1, "Rg"), &hi)) arg_err("Rg");
    } else {
        lo = 0;
        if (!try_int_trunc(need(a, n, 0, "Rg"), &hi)) arg_err("Rg");
    }
    cnt = hi > lo ? hi - lo : 0;
    r = list_new(cnt > 0 ? cnt : 0);
    for (i = 0; i < cnt; i++) list_push(r, v_int(lo + i));
    return v_lst(r);
}
static Value bi_Sp(Value* a, int64_t n, Env* e) {
    Value sv, sepv;
    Str *s, *sep;
    List* r;
    (void)e;
    sv = need(a, n, 0, "Sp");
    sepv = opt(a, n, 1, v_str(" "));
    if (sv.tag != T_STR || sepv.tag != T_STR) arg_err("Sp");
    s = (Str*)sv.p;
    sep = (Str*)sepv.p;
    r = list_new(4);
    if (sep->n == 0) {
        int64_t i = 0;
        while (i < s->n) {
            int64_t adv = u8_cp_len((unsigned char)s->b[i]);
            list_push(r, v_str_n(s->b + i, adv));
            i += adv;
        }
    } else {
        int64_t start = 0, i = 0;
        while (i + sep->n <= s->n) {
            if (memcmp(s->b + i, sep->b, (size_t)sep->n) == 0) {
                list_push(r, v_str_n(s->b + start, i - start));
                i += sep->n;
                start = i;
            } else i++;
        }
        list_push(r, v_str_n(s->b + start, s->n - start));
    }
    return v_lst(r);
}
static Value bi_J(Value* a, int64_t n, Env* e) {
    Value xsv, sepv;
    Str* sep;
    Buf bf;
    List* l = 0;
    Str* sstr = 0;
    int64_t i, cnt;
    (void)e;
    xsv = need(a, n, 0, "J");
    sepv = opt(a, n, 1, v_str(""));
    if (sepv.tag != T_STR) arg_err("J");
    sep = (Str*)sepv.p;
    bf.b = 0; bf.n = 0; bf.cap = 0;
    if (xsv.tag == T_STR) {
        sstr = (Str*)xsv.p;
        cnt = u8_count(sstr->b, sstr->n);
    } else if (is_seq_tag(xsv.tag)) {
        l = (List*)xsv.p;
        cnt = l->n;
    } else arg_err("J");
    for (i = 0; i < cnt; i++) {
        Value item;
        if (i) buf_add(&bf, sep->b, sep->n);
        if (sstr) {
            int64_t off = u8_off(sstr->b, sstr->n, i);
            int64_t adv = u8_cp_len((unsigned char)sstr->b[off]);
            item = v_str_n(sstr->b + off, adv);
        } else item = l->it[i];
        {
            Value sv = v_to_str(item);
            buf_add(&bf, ((Str*)sv.p)->b, ((Str*)sv.p)->n);
        }
    }
    return buf_str(&bf);
}
static Value bi_K(Value* a, int64_t n, Env* e) {
    Value d = need(a, n, 0, "K");
    Map* m;
    List* r;
    int64_t i;
    (void)e;
    if (d.tag != T_MAP) arg_err("K");
    m = (Map*)d.p;
    r = list_new(m->n);
    for (i = 0; i < m->n; i++) list_push(r, m->ks[i]);
    return v_lst(r);
}
static Value bi_Vls(Value* a, int64_t n, Env* e) {
    Value d = need(a, n, 0, "Vls");
    Map* m;
    List* r;
    int64_t i;
    (void)e;
    if (d.tag != T_MAP) arg_err("Vls");
    m = (Map*)d.p;
    r = list_new(m->n);
    for (i = 0; i < m->n; i++) list_push(r, m->vs[i]);
    return v_lst(r);
}
static Value bi_H(Value* a, int64_t n, Env* e) {
    Value d, k;
    (void)e;
    d = need(a, n, 0, "H");
    k = need(a, n, 1, "H");
    if (d.tag == T_MAP) {
        Value v;
        return v_boo(map_get((Map*)d.p, k, &v));
    }
    if (is_seq_tag(d.tag)) {
        List* l = (List*)d.p;
        int64_t i;
        for (i = 0; i < l->n; i++) if (v_eq(l->it[i], k)) return v_boo(1);
        return v_boo(0);
    }
    if (d.tag == T_STR) {
        Str* s = (Str*)d.p;
        Value sv = v_to_str(k);
        Str* sub = (Str*)sv.p;
        if (sub->n == 0) return v_boo(1);
        if (sub->n > s->n) return v_boo(0);
        {
            int64_t i;
            for (i = 0; i + sub->n <= s->n; i++)
                if (memcmp(s->b + i, sub->b, (size_t)sub->n) == 0) return v_boo(1);
        }
        return v_boo(0);
    }
    arg_err("H");
    return v_nul();
}
static Value bi_D(Value* a, int64_t n, Env* e) {
    Value d, k;
    (void)e;
    d = need(a, n, 0, "D");
    k = need(a, n, 1, "D");
    if (d.tag != T_MAP) arg_err("D");
    {
        Map* m = (Map*)d.p;
        int64_t i = map_find(m, k);
        if (i >= 0) {
            int64_t j;
            for (j = i; j + 1 < m->n; j++) { m->ks[j] = m->ks[j + 1]; m->vs[j] = m->vs[j + 1]; }
            m->n--;
        }
    }
    return d;
}
static Value bi_Y(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Y");
    (void)e;
    switch (x.tag) {
    case T_BOO: return v_str("b");
    case T_INT: return v_str("n");
    case T_FLT: return v_str("f");
    case T_STR: return v_str("s");
    case T_LST: return v_str("l");
    case T_MAP: return v_str("m");
    case T_REC: return v_str(((Rec*)x.p)->t);
    case T_FUN: return v_str("F");
    case T_TASK: return v_str("t");
    case T_CHAN: return v_str("c");
    default: return v_str("u");
    }
}
static Value bi_Iv(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Iv");
    (void)e;
    if (x.tag == T_BOO || x.tag == T_INT) return v_int(x.i);
    if (x.tag == T_FLT) return v_int((int64_t)x.f);
    if (x.tag == T_STR) {
        int64_t r;
        if (!try_int(x, &r)) arg_err("Iv");
        return v_int(r);
    }
    arg_err("Iv");
    return v_nul();
}
static Value bi_Fv(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Fv");
    (void)e;
    if (x.tag == T_BOO) return v_flt((double)x.i);
    if (x.tag == T_INT) return v_flt((double)x.i);
    if (x.tag == T_FLT) return x;
    if (x.tag == T_STR) {
        Str* s = (Str*)x.p;
        char tmp[64];
        char* end = 0;
        double d;
        if (s->n <= 0 || s->n >= 60) arg_err("Fv");
        memcpy(tmp, s->b, (size_t)s->n);
        tmp[s->n] = 0;
        d = strtod(tmp, &end);
        if (!end || *end != 0) arg_err("Fv");
        return v_flt(d);
    }
    arg_err("Fv");
    return v_nul();
}
static Value bi_Sv(Value* a, int64_t n, Env* e) {
    (void)e;
    return v_to_str(need(a, n, 0, "Sv"));
}
static Value bi_Bv(Value* a, int64_t n, Env* e) {
    (void)e;
    return v_boo(v_truthy(need(a, n, 0, "Bv")));
}
static Value bi_Sm(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Sm");
    List* l;
    int64_t i, isum = 0;
    double dsum = 0;
    int any_flt = 0;
    (void)e;
    if (!is_seq_tag(x.tag)) arg_err("Sm");
    l = (List*)x.p;
    for (i = 0; i < l->n; i++) {
        Value v = l->it[i];
        if (v.tag == T_INT || v.tag == T_BOO) isum = (int64_t)((uint64_t)isum + (uint64_t)v.i);
        else if (v.tag == T_FLT) {
            if (!any_flt) { dsum = (double)isum; any_flt = 1; }
            dsum += v.f;
        } else arg_err("Sm");
    }
    return any_flt ? v_flt(dsum) : v_int(isum);
}
static Value bi_Mn(Value* a, int64_t n, Env* e) {
    Value x;
    Value best;
    int64_t i, start;
    (void)e;
    if (n == 0) arg_err("Mn");
    x = a[0];
    if (n == 1 && x.tag == T_LST) {
        List* l = (List*)x.p;
        if (l->n == 0) arg_err("Mn");
        best = l->it[0];
        start = 1;
        for (i = start; i < l->n; i++) if (v_lt(l->it[i], best)) best = l->it[i];
        return best;
    }
    best = x;
    for (i = 1; i < n; i++) if (v_lt(a[i], best)) best = a[i];
    return best;
}
static Value bi_Mx(Value* a, int64_t n, Env* e) {
    Value x;
    Value best;
    int64_t i;
    (void)e;
    if (n == 0) arg_err("Mx");
    x = a[0];
    if (n == 1 && x.tag == T_LST) {
        List* l = (List*)x.p;
        if (l->n == 0) arg_err("Mx");
        best = l->it[0];
        for (i = 1; i < l->n; i++) if (v_lt(best, l->it[i])) best = l->it[i];
        return best;
    }
    best = x;
    for (i = 1; i < n; i++) if (v_lt(best, a[i])) best = a[i];
    return best;
}
static Value bi_Ab(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Ab");
    (void)e;
    if (x.tag == T_INT) return v_int(x.i < 0 ? (int64_t)(0 - (uint64_t)x.i) : x.i);
    return v_flt(fabs(num_f(x, "Ab")));
}
static Value bi_Rv(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Rv");
    List* r;
    int64_t i;
    (void)e;
    if (is_seq_tag(x.tag)) {
        List* l = (List*)x.p;
        r = list_new(l->n);
        for (i = l->n - 1; i >= 0; i--) list_push(r, l->it[i]);
        return v_lst(r);
    }
    if (x.tag == T_STR) {
        Str* s = (Str*)x.p;
        r = list_new(u8_count(s->b, s->n));
        i = s->n;
        while (i > 0) {
            int64_t j = i - 1;
            while (j > 0 && ((unsigned char)s->b[j] & 0xC0) == 0x80) j--;
            list_push(r, v_str_n(s->b + j, i - j));
            i = j;
        }
        return v_lst(r);
    }
    arg_err("Rv");
    return v_nul();
}
static Value bi_Cn(Value* a, int64_t n, Env* e) {
    (void)e;
    return bi_H(a, n, e);
}
static Value bi_Fd(Value* a, int64_t n, Env* e) {
    Value xs, x;
    List* l;
    int64_t i;
    (void)e;
    xs = need(a, n, 0, "Fd");
    x = need(a, n, 1, "Fd");
    if (xs.tag == T_MAP) {
        Map* m = (Map*)xs.p;
        for (i = 0; i < m->n; i++) if (v_eq(m->ks[i], x)) return v_int(i);
        return v_int(-1);
    }
    if (xs.tag == T_STR) {
        Str* s = (Str*)xs.p;
        int64_t idx = 0;
        i = 0;
        while (i < s->n) {
            int64_t adv = u8_cp_len((unsigned char)s->b[i]);
            if (v_eq(v_str_n(s->b + i, adv), x)) return v_int(idx);
            i += adv;
            idx++;
        }
        return v_int(-1);
    }
    if (!is_seq_tag(xs.tag)) arg_err("Fd");
    l = (List*)xs.p;
    for (i = 0; i < l->n; i++) if (v_eq(l->it[i], x)) return v_int(i);
    return v_int(-1);
}
static Value bi_Sl(Value* a, int64_t n, Env* e) {
    Value xs, av, bv;
    int64_t len, st = 0, en, i;
    int has_end;
    (void)e;
    xs = need(a, n, 0, "Sl");
    av = need(a, n, 1, "Sl");
    bv = opt(a, n, 2, v_nul());
    has_end = !(n < 3 || bv.tag == T_NUL);
    if (xs.tag == T_STR) {
        Str* s = (Str*)xs.p;
        len = u8_count(s->b, s->n);
        if (!try_int(av, &st)) arg_err("Sl");
        en = len;
        if (has_end) { if (!try_int(bv, &en)) arg_err("Sl"); }
        if (st < 0) st += len;
        if (en < 0) en += len;
        if (st < 0) st = 0;
        if (en < 0) en = 0;
        if (st > len) st = len;
        if (en > len) en = len;
        if (en < st) en = st;
        {
            int64_t o1 = u8_off(s->b, s->n, st);
            int64_t o2 = u8_off(s->b, s->n, en);
            return v_str_n(s->b + o1, o2 - o1);
        }
    }
    if (is_seq_tag(xs.tag)) {
        List* l = (List*)xs.p;
        List* r;
        len = l->n;
        if (!try_int(av, &st)) arg_err("Sl");
        en = len;
        if (has_end) { if (!try_int(bv, &en)) arg_err("Sl"); }
        if (st < 0) st += len;
        if (en < 0) en += len;
        if (st < 0) st = 0;
        if (en < 0) en = 0;
        if (st > len) st = len;
        if (en > len) en = len;
        if (en < st) en = st;
        r = list_new(en - st);
        for (i = st; i < en; i++) list_push(r, l->it[i]);
        return v_lst(r);
    }
    arg_err("Sl");
    return v_nul();
}
static Value bi_Od(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Od");
    Str* s;
    (void)e;
    if (x.tag != T_STR) arg_err("Od");
    s = (Str*)x.p;
    if (s->n <= 0) arg_err("Od");
    return v_int(u8_decode(s->b, s->n, NULL));
}
static Value bi_Ch(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Ch");
    int64_t cp;
    (void)e;
    if (!try_int(x, &cp)) arg_err("Ch");
    return u8_encode((long)cp);
}

static int64_t ft_argc = 0;
static char** ft_argv = 0;

static List* seq_list(Value x, const char* what) {
    int64_t i;
    if (is_seq_tag(x.tag)) {
        List* l = (List*)x.p;
        List* r = list_new(l->n);
        for (i = 0; i < l->n; i++) list_push(r, l->it[i]);
        return r;
    }
    if (x.tag == T_STR) {
        Str* s = (Str*)x.p;
        List* r = list_new(u8_count(s->b, s->n));
        i = 0;
        while (i < s->n) {
            int64_t adv = u8_cp_len((unsigned char)s->b[i]);
            list_push(r, v_str_n(s->b + i, adv));
            i += adv;
        }
        return r;
    }
    if (x.tag == T_MAP) {
        Map* m = (Map*)x.p;
        List* r = list_new(m->n);
        for (i = 0; i < m->n; i++) {
            List* pair = list_new(2);
            list_push(pair, m->ks[i]);
            list_push(pair, m->vs[i]);
            list_push(r, v_lst(pair));
        }
        return r;
    }
    arg_err(what);
    return 0;
}

/* stable merge sort (ascending via v_lt) */
static void v_msort(Value* a, Value* tmp, int64_t n) {
    int64_t m, i, j, k;
    if (n < 2) return;
    m = n / 2;
    v_msort(a, tmp, m);
    v_msort(a + m, tmp + m, n - m);
    i = 0; j = m; k = 0;
    while (i < m && j < n) {
        if (v_lt(a[j], a[i])) tmp[k++] = a[j++];
        else tmp[k++] = a[i++];
    }
    while (i < m) tmp[k++] = a[i++];
    while (j < n) tmp[k++] = a[j++];
    memcpy(a, tmp, sizeof(Value) * (size_t)n);
}

typedef struct { Value k, v; } KV;
static void kv_msort(KV* a, KV* tmp, int64_t n) {
    int64_t m, i, j, k;
    if (n < 2) return;
    m = n / 2;
    kv_msort(a, tmp, m);
    kv_msort(a + m, tmp + m, n - m);
    i = 0; j = m; k = 0;
    while (i < m && j < n) {
        if (v_lt(a[j].k, a[i].k)) tmp[k++] = a[j++];
        else tmp[k++] = a[i++];
    }
    while (i < m) tmp[k++] = a[i++];
    while (j < n) tmp[k++] = a[j++];
    memcpy(a, tmp, sizeof(KV) * (size_t)n);
}

static Value bi_Srt(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Srt");
    List* l; Value* tmp;
    (void)e;
    l = seq_list(x, "Srt");
    tmp = (Value*)malloc(sizeof(Value) * (size_t)(l->n > 0 ? l->n : 1));
    if (!tmp) ft_die("oom");
    v_msort(l->it, tmp, l->n);
    free(tmp);
    return v_lst(l);
}
static Value bi_SrtK(Value* a, int64_t n, Env* e) {
    Value x, f;
    List *l, *r;
    KV *arr, *tmp;
    int64_t i, m;
    (void)e;
    x = need(a, n, 0, "SrtK");
    f = need(a, n, 1, "SrtK");
    l = seq_list(x, "SrtK");
    m = l->n;
    arr = (KV*)malloc(sizeof(KV) * (size_t)(m > 0 ? m : 1));
    tmp = (KV*)malloc(sizeof(KV) * (size_t)(m > 0 ? m : 1));
    if (!arr || !tmp) ft_die("oom");
    for (i = 0; i < m; i++) {
        arr[i].v = l->it[i];
        arr[i].k = v_call(f, &l->it[i], 1);
    }
    kv_msort(arr, tmp, m);
    r = list_new(m);
    for (i = 0; i < m; i++) list_push(r, arr[i].v);
    free(arr); free(tmp);
    return v_lst(r);
}
static Value bi_Flt(Value* a, int64_t n, Env* e) {
    Value x, f;
    List *l, *r;
    int64_t i;
    (void)e;
    x = need(a, n, 0, "Flt");
    f = need(a, n, 1, "Flt");
    l = seq_list(x, "Flt");
    r = list_new(l->n);
    for (i = 0; i < l->n; i++)
        if (v_truthy(v_call(f, &l->it[i], 1))) list_push(r, l->it[i]);
    return v_lst(r);
}
static Value bi_Mp(Value* a, int64_t n, Env* e) {
    Value x, f;
    List *l, *r;
    int64_t i;
    (void)e;
    x = need(a, n, 0, "Mp");
    f = need(a, n, 1, "Mp");
    l = seq_list(x, "Mp");
    r = list_new(l->n);
    for (i = 0; i < l->n; i++) list_push(r, v_call(f, &l->it[i], 1));
    return v_lst(r);
}
static Value bi_Enum(Value* a, int64_t n, Env* e) {
    List *l, *r;
    int64_t i;
    (void)e;
    l = seq_list(need(a, n, 0, "Enum"), "Enum");
    r = list_new(l->n);
    for (i = 0; i < l->n; i++) {
        List* pair = list_new(2);
        list_push(pair, v_int(i));
        list_push(pair, l->it[i]);
        list_push(r, v_lst(pair));
    }
    return v_lst(r);
}
static Value bi_Zip(Value* a, int64_t n, Env* e) {
    List *x, *y, *r;
    int64_t i, m;
    (void)e;
    x = seq_list(need(a, n, 0, "Zip"), "Zip");
    y = seq_list(need(a, n, 1, "Zip"), "Zip");
    m = x->n < y->n ? x->n : y->n;
    r = list_new(m);
    for (i = 0; i < m; i++) {
        List* pair = list_new(2);
        list_push(pair, x->it[i]);
        list_push(pair, y->it[i]);
        list_push(r, v_lst(pair));
    }
    return v_lst(r);
}
static Value bi_Chunk(Value* a, int64_t n, Env* e) {
    Value xs;
    int64_t k, i, m;
    List *items, *r;
    (void)e;
    xs = need(a, n, 0, "Chunk");
    if (!try_int(need(a, n, 1, "Chunk"), &k)) arg_err("Chunk");
    if (k <= 0) ft_die("Chunk: size must be > 0");
    items = seq_list(xs, "Chunk");
    m = items->n;
    r = list_new(m / k + 1);
    for (i = 0; i < m; i += k) {
        int64_t j, en = i + k < m ? i + k : m;
        if (xs.tag == T_STR) {
            Buf bf;
            bf.b = 0; bf.n = 0; bf.cap = 0;
            for (j = i; j < en; j++) {
                Str* s = (Str*)items->it[j].p;
                buf_add(&bf, s->b, s->n);
            }
            list_push(r, buf_str(&bf));
        } else {
            List* piece = list_new(en - i);
            for (j = i; j < en; j++) list_push(piece, items->it[j]);
            list_push(r, v_lst(piece));
        }
    }
    return v_lst(r);
}
static Value bi_Uniq(Value* a, int64_t n, Env* e) {
    List *l, *r;
    int64_t i, j;
    (void)e;
    l = seq_list(need(a, n, 0, "Uniq"), "Uniq");
    r = list_new(l->n);
    for (i = 0; i < l->n; i++) {
        int seen = 0;
        for (j = 0; j < r->n; j++) if (v_eq(r->it[j], l->it[i])) { seen = 1; break; }
        if (!seen) list_push(r, l->it[i]);
    }
    return v_lst(r);
}
static void flatten_into(List* out, Value x) {
    if (x.tag == T_LST || x.tag == T_TUP) {
        List* l = (List*)x.p;
        int64_t i;
        for (i = 0; i < l->n; i++) flatten_into(out, l->it[i]);
    } else list_push(out, x);
}
static Value bi_Flatten(Value* a, int64_t n, Env* e) {
    List* r = list_new(8);
    (void)e;
    flatten_into(r, need(a, n, 0, "Flatten"));
    return v_lst(r);
}
static Value bi_Starts(Value* a, int64_t n, Env* e) {
    Value sv, pv;
    Str *s, *p;
    (void)e;
    sv = need(a, n, 0, "Starts");
    pv = need(a, n, 1, "Starts");
    if (sv.tag != T_STR || pv.tag != T_STR) arg_err("Starts");
    s = (Str*)sv.p; p = (Str*)pv.p;
    return v_boo(p->n <= s->n && memcmp(s->b, p->b, (size_t)p->n) == 0);
}
static Value bi_Ends(Value* a, int64_t n, Env* e) {
    Value sv, pv;
    Str *s, *p;
    (void)e;
    sv = need(a, n, 0, "Ends");
    pv = need(a, n, 1, "Ends");
    if (sv.tag != T_STR || pv.tag != T_STR) arg_err("Ends");
    s = (Str*)sv.p; p = (Str*)pv.p;
    return v_boo(p->n <= s->n && memcmp(s->b + (s->n - p->n), p->b, (size_t)p->n) == 0);
}
static int is_ft_ws(char c) {
    return c == ' ' || c == '\t' || c == '\n' || c == '\r' || c == '\f' || c == '\v';
}
static Value bi_Trim(Value* a, int64_t n, Env* e) {
    Value sv;
    Str* s;
    int64_t st, en;
    (void)e;
    sv = need(a, n, 0, "Trim");
    if (sv.tag != T_STR) arg_err("Trim");
    s = (Str*)sv.p;
    st = 0; en = s->n;
    while (st < en && is_ft_ws(s->b[st])) st++;
    while (en > st && is_ft_ws(s->b[en - 1])) en--;
    return v_str_n(s->b + st, en - st);
}
static Value bi_Upr(Value* a, int64_t n, Env* e) {
    Value sv;
    Str* s;
    Buf bf;
    int64_t i;
    (void)e;
    sv = need(a, n, 0, "Upr");
    if (sv.tag != T_STR) arg_err("Upr");
    s = (Str*)sv.p;
    bf.b = 0; bf.n = 0; bf.cap = 0;
    for (i = 0; i < s->n; i++) {
        char c = s->b[i];
        if (c >= 'a' && c <= 'z') c = (char)(c - 32);
        buf_ch(&bf, c);
    }
    return buf_str(&bf);
}
static Value bi_Lwr(Value* a, int64_t n, Env* e) {
    Value sv;
    Str* s;
    Buf bf;
    int64_t i;
    (void)e;
    sv = need(a, n, 0, "Lwr");
    if (sv.tag != T_STR) arg_err("Lwr");
    s = (Str*)sv.p;
    bf.b = 0; bf.n = 0; bf.cap = 0;
    for (i = 0; i < s->n; i++) {
        char c = s->b[i];
        if (c >= 'A' && c <= 'Z') c = (char)(c + 32);
        buf_ch(&bf, c);
    }
    return buf_str(&bf);
}
static Value bi_Rep(Value* a, int64_t n, Env* e) {
    Value sv, av, bv;
    Str *s, *p, *r;
    Buf bf;
    int64_t i, start;
    (void)e;
    sv = need(a, n, 0, "Rep");
    av = need(a, n, 1, "Rep");
    bv = need(a, n, 2, "Rep");
    if (sv.tag != T_STR || av.tag != T_STR || bv.tag != T_STR) arg_err("Rep");
    s = (Str*)sv.p; p = (Str*)av.p; r = (Str*)bv.p;
    if (p->n == 0) return sv;
    bf.b = 0; bf.n = 0; bf.cap = 0;
    start = 0; i = 0;
    while (i + p->n <= s->n) {
        if (memcmp(s->b + i, p->b, (size_t)p->n) == 0) {
            buf_add(&bf, s->b + start, i - start);
            buf_add(&bf, r->b, r->n);
            i += p->n;
            start = i;
        } else i++;
    }
    buf_add(&bf, s->b + start, s->n - start);
    return buf_str(&bf);
}
static Value bi_Env(Value* a, int64_t n, Env* e) {
    Value ks;
    Str* k;
    const char* v;
    char tmp[512];
    (void)e;
    ks = need(a, n, 0, "Env");
    if (ks.tag != T_STR) ks = v_to_str(ks);
    k = (Str*)ks.p;
    if (k->n <= 0 || k->n >= 500) return v_nul();
    memcpy(tmp, k->b, (size_t)k->n);
    tmp[k->n] = 0;
    v = getenv(tmp);
    return v ? v_str(v) : v_nul();
}
static Value bi_Argv(Value* a, int64_t n, Env* e) {
    List* r;
    int64_t i;
    (void)a; (void)n; (void)e;
    r = list_new(ft_argc > 1 ? ft_argc - 1 : 0);
    for (i = 1; i < ft_argc; i++) list_push(r, v_str(ft_argv[i]));
    return v_lst(r);
}
static Value bi_Exit(Value* a, int64_t n, Env* e) {
    int64_t c = 0;
    (void)e;
    if (n > 0 && !try_int(a[0], &c)) arg_err("Exit");
    exit((int)c);
    return v_nul();
}
static int ft_log_rank(const char* s) {
    if (strcmp(s, "debug") == 0) return 0;
    if (strcmp(s, "info") == 0) return 1;
    if (strcmp(s, "warn") == 0) return 2;
    if (strcmp(s, "error") == 0) return 3;
    if (strcmp(s, "off") == 0) return 4;
    return -1;
}
static Value bi_Log(Value* a, int64_t n, Env* e) {
    Value lv, ms;
    char lbuf[32];
    const char* env;
    int r, thr, i;
    (void)e;
    lv = need(a, n, 0, "Log");
    ms = need(a, n, 1, "Log");
    if (lv.tag != T_STR) lv = v_to_str(lv);
    for (i = 0; i < (int)((Str*)lv.p)->n && i < 31; i++) {
        char c = ((Str*)lv.p)->b[i];
        lbuf[i] = (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c;
    }
    lbuf[i] = 0;
    r = ft_log_rank(lbuf);
    if (r < 0 || r > 3) {
        char t[128];
        snprintf(t, sizeof t, "Log: unknown level %s (want debug|info|warn|error)", lbuf);
        ft_die(t);
    }
    env = getenv("FT_LOG_LEVEL");
    if (!env) thr = 1;
    else {
        char ebuf[32];
        for (i = 0; env[i] && i < 31; i++) {
            char c = env[i];
            ebuf[i] = (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c;
        }
        ebuf[i] = 0;
        thr = ft_log_rank(ebuf);
        if (thr < 0) thr = 1;
    }
    if (r >= thr) {
        ms = v_to_str(ms);
        fprintf(stderr, "[%s] %.*s\n", lbuf, (int)((Str*)ms.p)->n, ((Str*)ms.p)->b);
    }
    return v_nul();
}
static Value bi_Assert(Value* a, int64_t n, Env* e) {
    Value c, m, ms;
    Buf bf;
    (void)e;
    c = need(a, n, 0, "Assert");
    m = opt(a, n, 1, v_str("assert failed"));
    if (v_truthy(c)) return v_nul();
    ms = v_to_str(m);
    bf.b = 0; bf.n = 0; bf.cap = 0;
    buf_puts(&bf, "assert failed: ");
    buf_add(&bf, ((Str*)ms.p)->b, ((Str*)ms.p)->n);
    ft_die(bf.b ? bf.b : "assert failed");
    return v_nul();
}
static Value bi_Floor(Value* a, int64_t n, Env* e) {
    (void)e;
    return v_int((int64_t)floor(num_f(need(a, n, 0, "Floor"), "Floor")));
}
static Value bi_Ceil(Value* a, int64_t n, Env* e) {
    (void)e;
    return v_int((int64_t)ceil(num_f(need(a, n, 0, "Ceil"), "Ceil")));
}
static Value bi_Round(Value* a, int64_t n, Env* e) {
    double x;
    (void)e;
    x = num_f(need(a, n, 0, "Round"), "Round");
    return v_int((int64_t)(x >= 0 ? floor(x + 0.5) : -floor(-x + 0.5)));
}
static Value bi_Pow(Value* a, int64_t n, Env* e) {
    Value av, bv;
    double x, y;
    (void)e;
    av = need(a, n, 0, "Pow");
    bv = need(a, n, 1, "Pow");
    if (both_int(av, bv) && bv.i >= 0) {
        int64_t r = 1, base = av.i, eb = bv.i;
        while (eb > 0) {
            if (eb & 1) r *= base;
            base *= base;
            eb >>= 1;
        }
        return v_int(r);
    }
    x = num_f(av, "Pow");
    y = num_f(bv, "Pow");
    if (x < 0 && y != floor(y)) ft_die("Pow: negative base with non-integer exponent");
    return v_flt(pow(x, y));
}
static Value bi_Sqrt(Value* a, int64_t n, Env* e) {
    double x;
    (void)e;
    x = num_f(need(a, n, 0, "Sqrt"), "Sqrt");
    if (x < 0) ft_die("Sqrt: negative input");
    return v_flt(sqrt(x));
}
static Value bi_Clamp(Value* a, int64_t n, Env* e) {
    Value x, lo, hi;
    double v, lo_d, hi_d;
    (void)e;
    x = need(a, n, 0, "Clamp");
    lo = need(a, n, 1, "Clamp");
    hi = need(a, n, 2, "Clamp");
    v = num_f(x, "Clamp");
    lo_d = num_f(lo, "Clamp");
    hi_d = num_f(hi, "Clamp");
    if (lo_d > hi_d) ft_die("Clamp: lo > hi");
    if (v < lo_d) return lo;
    if (v > hi_d) return hi;
    return x;
}
static Value bi_Fmt(Value* a, int64_t n, Env* e) {
    Value ts;
    Str* s;
    Buf bf;
    int64_t i, auto_idx = 0, nargs;
    (void)e;
    if (n < 1) arg_err("Fmt");
    ts = v_to_str(a[0]);
    s = (Str*)ts.p;
    bf.b = 0; bf.n = 0; bf.cap = 0;
    nargs = n - 1;
    i = 0;
    while (i < s->n) {
        char ch = s->b[i];
        if (ch == '{') {
            if (i + 1 < s->n && s->b[i + 1] == '{') { buf_ch(&bf, '{'); i += 2; continue; }
            {
                int64_t j = i + 1;
                int64_t slen, idx, k = 0, p;
                while (j < s->n && s->b[j] != '}') j++;
                if (j >= s->n) ft_die("Fmt: unmatched '{'");
                slen = j - (i + 1);
                if (slen == 0) { idx = auto_idx; auto_idx++; }
                else {
                    for (p = i + 1; p < j; p++) {
                        if (s->b[p] < '0' || s->b[p] > '9') ft_die("Fmt: bad placeholder");
                        k = k * 10 + (s->b[p] - '0');
                    }
                    if (k < 1) ft_die("Fmt: index must be >= 1");
                    idx = k - 1;
                    if (auto_idx < k) auto_idx = k;
                }
                if (idx >= nargs) ft_die("Fmt: not enough arguments");
                {
                    Value vs = v_to_str(a[1 + idx]);
                    buf_add(&bf, ((Str*)vs.p)->b, ((Str*)vs.p)->n);
                }
                i = j + 1;
            }
            continue;
        }
        if (ch == '}') {
            if (i + 1 < s->n && s->b[i + 1] == '}') { buf_ch(&bf, '}'); i += 2; continue; }
            ft_die("Fmt: unmatched '}'");
        }
        buf_ch(&bf, ch);
        i++;
    }
    return buf_str(&bf);
}
static Value bi_Guard(Value* a, int64_t n, Env* e) {
    Value thunk, fb, r;
    (void)e;
    thunk = need(a, n, 0, "Guard");
    fb = opt(a, n, 1, v_nul());
    if (FT_GUARD_N >= FT_GUARD_MAX) ft_die("Guard: too deep");
    if (setjmp(FT_GUARDS[FT_GUARD_N]) == 0) {
        FT_GUARD_N++;
        r = v_call(thunk, NULL, 0);
        FT_GUARD_N--;
        return r;
    }
    return fb;
}
static Value bi_Or(Value* a, int64_t n, Env* e) {
    Value x, y;
    (void)e;
    x = need(a, n, 0, "Or");
    y = need(a, n, 1, "Or");
    return (x.tag == T_NUL) ? y : x;
}
static Value bi_Ok(Value* a, int64_t n, Env* e) {
    static const char* fn[] = {"v"};
    Value* fv;
    (void)e;
    fv = (Value*)malloc(sizeof(Value));
    if (!fv) ft_die("oom");
    fv[0] = need(a, n, 0, "Ok");
    return v_rec("Ok", 1, fn, fv);
}
static Value bi_Err(Value* a, int64_t n, Env* e) {
    static const char* fn[] = {"e"};
    Value* fv;
    (void)e;
    fv = (Value*)malloc(sizeof(Value));
    if (!fv) ft_die("oom");
    fv[0] = need(a, n, 0, "Err");
    return v_rec("Err", 1, fn, fv);
}
static Value bi_IsErr(Value* a, int64_t n, Env* e) {
    Value r;
    (void)e;
    r = need(a, n, 0, "IsErr");
    return v_boo(r.tag == T_REC && strcmp(((Rec*)r.p)->t, "Err") == 0);
}
static Value bi_Unwrap(Value* a, int64_t n, Env* e) {
    Value r;
    (void)e;
    r = need(a, n, 0, "Unwrap");
    if (r.tag == T_REC) {
        Rec* rc = (Rec*)r.p;
        if (strcmp(rc->t, "Ok") == 0) return v_field_get(r, "v");
        if (strcmp(rc->t, "Err") == 0) {
            Value s = v_to_str(v_field_get(r, "e"));
            char t[256];
            snprintf(t, sizeof t, "Unwrap: Err %s", ((Str*)s.p)->b);
            ft_die(t);
        }
    }
    ft_die("Unwrap: not a Result");
    return v_nul();
}

/* ---- concurrency: Go / Wait / Sleep / Chan / Put / Take / Par ----
   Real OS threads (Win32 / pthreads), matching ft_native/ftvm.c.
   Sequential fallback under FT_NO_THREADS / wasm (JS-backend style). */

struct FtTask {
    FtMutex  mu;
    FtCond   cv;
    int      done;
    Value    result;
    int      has_err;
    char     errmsg[512];
    FtThread th;
    int      joined;
    int      spawned;
    Value    fn;
    Value   *args;
    int64_t  argc;
};

typedef struct FtChanNode {
    Value v;
    struct FtChanNode *next;
} FtChanNode;

struct FtChan {
    FtMutex mu;
    FtCond  cv;
    FtChanNode *head, *tail;
};

/* registry of every Go() task — joined at process end (join-all on exit) */
static struct FtTask **g_tasks;
static int g_ntasks, g_task_cap;

static void task_register(struct FtTask *t) {
    ft_mutex_lock(&g_tasks_mu);
    if (g_ntasks >= g_task_cap) {
        g_task_cap = g_task_cap ? g_task_cap * 2 : 8;
        g_tasks = (struct FtTask **)realloc(g_tasks, sizeof(struct FtTask *) * (size_t)g_task_cap);
        if (!g_tasks) { ft_mutex_unlock(&g_tasks_mu); ft_die("oom"); }
    }
    g_tasks[g_ntasks++] = t;
    ft_mutex_unlock(&g_tasks_mu);
}

static void task_wait_done(struct FtTask *t) {
    ft_mutex_lock(&t->mu);
    while (!t->done) ft_cond_wait(&t->cv, &t->mu);
    ft_mutex_unlock(&t->mu);
    if (t->spawned && !t->joined) {
#if defined(FT_NO_THREADS)
        t->joined = 1;
#elif defined(_WIN32)
        WaitForSingleObject(t->th, INFINITE);
        CloseHandle(t->th);
        t->joined = 1;
#else
        pthread_join(t->th, NULL);
        t->joined = 1;
#endif
    }
}

static void join_pending_tasks(void) {
    int i, n;
    struct FtTask **ts;
    ft_mutex_lock(&g_tasks_mu);
    n = g_ntasks;
    ts = g_tasks;
    ft_mutex_unlock(&g_tasks_mu);
    for (i = 0; i < n; i++) {
        if (ts[i]) task_wait_done(ts[i]);
    }
}

static void ft_task_main(void *arg) {
    struct FtTask *t = (struct FtTask *)arg;
    /* capture uncaught ft_die on this thread and surface on Wait */
    if (FT_GUARD_MAX < 1) ft_die("Guard: too deep");
    if (setjmp(FT_GUARDS[FT_GUARD_N]) == 0) {
        FT_GUARD_N++;
        t->result = v_call(t->fn, t->args, t->argc);
        FT_GUARD_N--;
        t->has_err = 0;
    } else {
        t->has_err = 1;
        memcpy(t->errmsg, FT_LAST_ERR, sizeof t->errmsg);
        t->errmsg[sizeof t->errmsg - 1] = 0;
    }
    ft_mutex_lock(&t->mu);
    t->done = 1;
    ft_cond_broadcast(&t->cv);
    ft_mutex_unlock(&t->mu);
}

#if defined(FT_NO_THREADS)
static int ft_thread_spawn(FtThread *th, void *arg) {
    (void)th;
    ft_task_main(arg);
    return 0; /* already ran; no OS thread to join */
}
#elif defined(_WIN32)
static DWORD WINAPI ft_thread_trampoline(LPVOID p) {
    ft_task_main(p);
    return 0;
}
static int ft_thread_spawn(FtThread *th, void *arg) {
    HANDLE h = CreateThread(NULL, 0, ft_thread_trampoline, arg, 0, NULL);
    if (!h) return 0;
    *th = h;
    return 1;
}
#else
static int ft_thread_spawn(FtThread *th, void *arg) {
    return pthread_create(th, NULL, (void *(*)(void *))ft_task_main, arg) == 0;
}
#endif

static int is_callable(Value v) {
    return v.tag == T_FUN;
}

static Value make_task(Value fn, Value *args, int64_t argc) {
    struct FtTask *t = (struct FtTask *)calloc(1, sizeof(struct FtTask));
    int64_t i;
    if (!t) ft_die("oom");
    ft_mutex_init(&t->mu);
    ft_cond_init(&t->cv);
    t->fn = fn;
    t->argc = argc;
    t->args = NULL;
    if (argc > 0) {
        t->args = (Value *)malloc(sizeof(Value) * (size_t)argc);
        if (!t->args) ft_die("oom");
        for (i = 0; i < argc; i++) t->args[i] = args[i];
    }
    task_register(t);
    if (!ft_thread_spawn(&t->th, t)) {
#if !defined(FT_NO_THREADS)
        /* spawn failed: run inline so Wait still yields a value */
        ft_task_main(t);
#endif
        t->spawned = 0;
        t->joined = 1;
    } else {
        t->spawned = 1;
    }
    {
        Value v;
        v.tag = T_TASK; v.i = 0; v.f = 0; v.p = t;
        return v;
    }
}

static Value wait_one(Value x) {
    struct FtTask *t;
    if (x.tag != T_TASK)
        ft_die("Wait: expected a Task from Go(...)");
    t = (struct FtTask *)x.p;
    task_wait_done(t);
    if (t->has_err) {
        char tmsg[560];
        snprintf(tmsg, sizeof tmsg, "%s", t->errmsg);
        ft_die(tmsg);
    }
    return t->result;
}

static Value bi_Go(Value* a, int64_t n, Env* e) {
    (void)e;
    if (n < 1) ft_die("Go: first argument must be a function");
    if (!is_callable(a[0]))
        ft_die("Go: first argument must be a function");
    return make_task(a[0], n > 1 ? a + 1 : NULL, n - 1);
}

static Value bi_Wait(Value* a, int64_t n, Env* e) {
    Value x = need(a, n, 0, "Wait");
    (void)e;
    if (x.tag == T_LST || x.tag == T_TUP) {
        List* l = (List*)x.p;
        List* r = list_new(l->n);
        int64_t i;
        for (i = 0; i < l->n; i++) list_push(r, wait_one(l->it[i]));
        return v_lst(r);
    }
    return wait_one(x);
}

static Value bi_Sleep(Value* a, int64_t n, Env* e) {
    int64_t ms;
    (void)e;
    if (!try_int(need(a, n, 0, "Sleep"), &ms)) arg_err("Sleep");
    ft_sleep_ms(ms);
    return v_nul();
}

static Value bi_Chan(Value* a, int64_t n, Env* e) {
    struct FtChan *c;
    Value v;
    (void)a; (void)n; (void)e;
    c = (struct FtChan *)calloc(1, sizeof(struct FtChan));
    if (!c) ft_die("oom");
    ft_mutex_init(&c->mu);
    ft_cond_init(&c->cv);
    v.tag = T_CHAN; v.i = 0; v.f = 0; v.p = c;
    return v;
}

static Value bi_Put(Value* a, int64_t n, Env* e) {
    Value ch, val;
    struct FtChan *c;
    FtChanNode *node;
    (void)e;
    ch = need(a, n, 0, "Put");
    val = need(a, n, 1, "Put");
    if (ch.tag != T_CHAN)
        ft_die("Put: first argument must be a Chan");
    c = (struct FtChan *)ch.p;
    node = (FtChanNode *)malloc(sizeof(FtChanNode));
    if (!node) ft_die("oom");
    node->v = val;
    node->next = NULL;
    ft_mutex_lock(&c->mu);
    if (c->tail) c->tail->next = node;
    else c->head = node;
    c->tail = node;
    ft_cond_signal(&c->cv);
    ft_mutex_unlock(&c->mu);
    return val;
}

static Value bi_Take(Value* a, int64_t n, Env* e) {
    Value ch;
    struct FtChan *c;
    FtChanNode *node;
    Value v;
    (void)e;
    ch = need(a, n, 0, "Take");
    if (ch.tag != T_CHAN)
        ft_die("Take: first argument must be a Chan");
    c = (struct FtChan *)ch.p;
    ft_mutex_lock(&c->mu);
#if defined(FT_NO_THREADS)
    if (!c->head) {
        ft_mutex_unlock(&c->mu);
        ft_die("Take: empty chan (sequential backend)");
    }
#else
    while (!c->head) ft_cond_wait(&c->cv, &c->mu);
#endif
    node = c->head;
    c->head = node->next;
    if (!c->head) c->tail = NULL;
    ft_mutex_unlock(&c->mu);
    v = node->v;
    free(node);
    return v;
}

static Value bi_Par(Value* a, int64_t n, Env* e) {
    Value xs, fn, seq;
    List *sl, *tasks, *out;
    int64_t i, k;
    (void)e;
    xs = need(a, n, 0, "Par");
    fn = need(a, n, 1, "Par");
    if (!is_callable(fn))
        ft_die("Par: second argument must be a function");
    seq = v_iter_list(xs);
    sl = (List*)seq.p;
    k = sl->n;
    tasks = list_new(k);
    for (i = 0; i < k; i++) {
        Value arg = sl->it[i];
        list_push(tasks, make_task(fn, &arg, 1));
    }
    out = list_new(k);
    for (i = 0; i < k; i++)
        list_push(out, wait_one(tasks->it[i]));
    return v_lst(out);
}

/* ---- host FFI (ccall) ------------------------------------------------ */
typedef Value (*FtHostFn)(Value* a, int64_t n);
#define FT_HOST_MAX 64
static const char* FT_HOST_NM[FT_HOST_MAX];
static FtHostFn FT_HOST_FN[FT_HOST_MAX];
static int FT_HOST_N = 0;

static void ft_host_register(const char* name, FtHostFn fn) {
    int i;
    for (i = 0; i < FT_HOST_N; i++) {
        if (strcmp(FT_HOST_NM[i], name) == 0) { FT_HOST_FN[i] = fn; return; }
    }
    if (FT_HOST_N >= FT_HOST_MAX) ft_die("ccall: host table full");
    FT_HOST_NM[FT_HOST_N] = name;
    FT_HOST_FN[FT_HOST_N] = fn;
    FT_HOST_N++;
}

static FtHostFn ft_host_lookup(const char* name) {
    int i;
    for (i = 0; i < FT_HOST_N; i++)
        if (strcmp(FT_HOST_NM[i], name) == 0) return FT_HOST_FN[i];
    return NULL;
}

static Value bi_ccall(Value* a, int64_t n, Env* e) {
    Value nm;
    FtHostFn fn;
    (void)e;
    if (n < 1) arg_err("ccall");
    nm = a[0];
    if (nm.tag != T_STR) arg_err("ccall");
    fn = ft_host_lookup(((Str*)nm.p)->b);
    if (!fn) {
        char t[256];
        snprintf(t, sizeof t, "ccall: host function %s is not registered",
                 ((Str*)nm.p)->b);
        ft_die(t);
    }
    return fn(a + 1, n - 1);
}

/* ---- time ---- */
static double wall_time(void) {
    return (double)time(NULL);
}
static double dbl_arg(Value v, const char* what) {
    if (v.tag == T_BOO || v.tag == T_INT) return (double)v.i;
    if (v.tag == T_FLT) return v.f;
    if (v.tag == T_STR) {
        Str* s = (Str*)v.p;
        char tmp[64];
        char* end = 0;
        int64_t i = 0, j;
        double d;
        while (i < s->n && (s->b[i] == ' ' || s->b[i] == '\t' ||
                            s->b[i] == '\n' || s->b[i] == '\r')) i++;
        j = s->n;
        while (j > i && (s->b[j-1] == ' ' || s->b[j-1] == '\t' ||
                         s->b[j-1] == '\n' || s->b[j-1] == '\r')) j--;
        if (j - i <= 0 || j - i >= 60) arg_err(what);
        memcpy(tmp, s->b + i, (size_t)(j - i));
        tmp[j - i] = 0;
        d = strtod(tmp, &end);
        if (!end || *end != 0) arg_err(what);
        return d;
    }
    arg_err(what);
    return 0;
}

/* ---- JSON serialize (dict keys sorted by str form) ---- */
static void json_quote(Buf* bf, const char* s, int64_t n) {
    int64_t i;
    char tmp[8];
    buf_ch(bf, '"');
    for (i = 0; i < n; i++) {
        unsigned char c = (unsigned char)s[i];
        switch (c) {
        case '"':  buf_puts(bf, "\\\""); break;
        case '\\': buf_puts(bf, "\\\\"); break;
        case '\b': buf_puts(bf, "\\b"); break;
        case '\f': buf_puts(bf, "\\f"); break;
        case '\n': buf_puts(bf, "\\n"); break;
        case '\r': buf_puts(bf, "\\r"); break;
        case '\t': buf_puts(bf, "\\t"); break;
        default:
            if (c < 0x20) {
                snprintf(tmp, sizeof tmp, "\\u%04x", (unsigned)c);
                buf_puts(bf, tmp);
            } else {
                buf_ch(bf, (char)c);
            }
        }
    }
    buf_ch(bf, '"');
}
static void json_flt(double d, Buf* bf) {
    char tmp[64];
    int prec;
    if (!isfinite(d)) ft_die("JsonS: non-finite number");
    if (d == floor(d)) {
        if (d >= -9007199254740992.0 && d <= 9007199254740992.0)
            snprintf(tmp, sizeof tmp, "%lld", (long long)d);
        else
            snprintf(tmp, sizeof tmp, "%.0f", d);
        buf_puts(bf, tmp);
        return;
    }
    for (prec = 15; prec <= 17; prec++) {
        snprintf(tmp, sizeof tmp, "%.*g", prec, d);
        if (strtod(tmp, NULL) == d) break;
    }
    buf_puts(bf, tmp);
}
static void json_s_rec(Value v, Buf* bf);

typedef struct { char* ks; int64_t kn; Value val; } JsonMapKV;

static void json_s_rec(Value v, Buf* bf) {
    char tmp[32];
    switch (v.tag) {
    case T_NUL:
        buf_puts(bf, "null");
        break;
    case T_BOO:
        buf_puts(bf, v.i ? "true" : "false");
        break;
    case T_INT:
        snprintf(tmp, sizeof tmp, "%lld", (long long)v.i);
        buf_puts(bf, tmp);
        break;
    case T_FLT:
        json_flt(v.f, bf);
        break;
    case T_STR:
        json_quote(bf, ((Str*)v.p)->b, ((Str*)v.p)->n);
        break;
    case T_LST: {
        List* l = (List*)v.p;
        int64_t i;
        buf_ch(bf, '[');
        for (i = 0; i < l->n; i++) {
            if (i) buf_ch(bf, ',');
            json_s_rec(l->it[i], bf);
        }
        buf_ch(bf, ']');
        break;
    }
    case T_MAP: {
        Map* m = (Map*)v.p;
        int64_t i, j, n = m->n;
        JsonMapKV* items = (JsonMapKV*)malloc(sizeof(JsonMapKV) * (size_t)(n ? n : 1));
        if (!items) ft_die("oom");
        for (i = 0; i < n; i++) {
            Value ks = v_to_str(m->ks[i]);
            Str* sp = (Str*)ks.p;
            items[i].ks = (char*)malloc((size_t)sp->n + 1);
            if (!items[i].ks) ft_die("oom");
            memcpy(items[i].ks, sp->b, (size_t)sp->n);
            items[i].ks[sp->n] = 0;
            items[i].kn = sp->n;
            items[i].val = m->vs[i];
        }
        for (i = 1; i < n; i++) {
            JsonMapKV key = items[i];
            j = i - 1;
            while (j >= 0) {
                int64_t nn = items[j].kn < key.kn ? items[j].kn : key.kn;
                int c = memcmp(items[j].ks, key.ks, (size_t)nn);
                if (c == 0) c = items[j].kn < key.kn ? -1 : (items[j].kn > key.kn ? 1 : 0);
                if (c <= 0) break;
                items[j + 1] = items[j];
                j--;
            }
            items[j + 1] = key;
        }
        buf_ch(bf, '{');
        for (i = 0; i < n; i++) {
            if (i) buf_ch(bf, ',');
            json_quote(bf, items[i].ks, items[i].kn);
            buf_ch(bf, ':');
            json_s_rec(items[i].val, bf);
        }
        buf_ch(bf, '}');
        for (i = 0; i < n; i++) free(items[i].ks);
        free(items);
        break;
    }
    default:
        ft_die("JsonS: unsupported type");
    }
}
static Value bi_JsonS(Value* a, int64_t n, Env* e) {
    Buf bf;
    (void)e;
    if (n < 1) arg_err("JsonS");
    bf.b = 0; bf.n = 0; bf.cap = 0;
    json_s_rec(a[0], &bf);
    return buf_str(&bf);
}

/* ---- JSON parse (subset + NaN/Infinity like Python json.loads) ---- */
typedef struct { const char* s; int64_t i, n; } JPar;

static void jp_err(void) { ft_die("JsonP: invalid JSON"); }
static void jp_ws(JPar* p) {
    while (p->i < p->n && (p->s[p->i] == ' ' || p->s[p->i] == '\t' ||
                           p->s[p->i] == '\n' || p->s[p->i] == '\r'))
        p->i++;
}
static Value jp_val(JPar* p);
static int jp_hex4(JPar* p, unsigned* out) {
    unsigned v = 0;
    int k;
    for (k = 0; k < 4; k++) {
        char c;
        if (p->i >= p->n) return 0;
        c = p->s[p->i++];
        v <<= 4;
        if (c >= '0' && c <= '9') v |= (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f') v |= (unsigned)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') v |= (unsigned)(c - 'A' + 10);
        else return 0;
    }
    *out = v;
    return 1;
}
static void jp_utf8(unsigned cp, Buf* bf) {
    char b[4];
    int k;
    if (cp < 0x80) { b[0] = (char)cp; k = 1; }
    else if (cp < 0x800) {
        b[0] = (char)(0xC0 | (cp >> 6));
        b[1] = (char)(0x80 | (cp & 0x3F)); k = 2;
    } else if (cp < 0x10000) {
        b[0] = (char)(0xE0 | (cp >> 12));
        b[1] = (char)(0x80 | ((cp >> 6) & 0x3F));
        b[2] = (char)(0x80 | (cp & 0x3F)); k = 3;
    } else {
        b[0] = (char)(0xF0 | (cp >> 18));
        b[1] = (char)(0x80 | ((cp >> 12) & 0x3F));
        b[2] = (char)(0x80 | ((cp >> 6) & 0x3F));
        b[3] = (char)(0x80 | (cp & 0x3F)); k = 4;
    }
    buf_add(bf, b, k);
}
static Value jp_str(JPar* p) {
    Buf bf;
    if (p->i >= p->n || p->s[p->i] != '"') jp_err();
    p->i++;
    bf.b = 0; bf.n = 0; bf.cap = 0;
    while (p->i < p->n) {
        unsigned char c = (unsigned char)p->s[p->i];
        if (c == '"') {
            p->i++;
            return buf_str(&bf);
        }
        if (c == '\\') {
            char e;
            p->i++;
            if (p->i >= p->n) jp_err();
            e = p->s[p->i++];
            switch (e) {
            case '"':  buf_ch(&bf, '"'); break;
            case '\\': buf_ch(&bf, '\\'); break;
            case '/':  buf_ch(&bf, '/'); break;
            case 'b':  buf_ch(&bf, '\b'); break;
            case 'f':  buf_ch(&bf, '\f'); break;
            case 'n':  buf_ch(&bf, '\n'); break;
            case 'r':  buf_ch(&bf, '\r'); break;
            case 't':  buf_ch(&bf, '\t'); break;
            case 'u': {
                unsigned cp;
                if (!jp_hex4(p, &cp)) jp_err();
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (p->i + 1 < p->n && p->s[p->i] == '\\' && p->s[p->i + 1] == 'u') {
                        unsigned lo;
                        p->i += 2;
                        if (!jp_hex4(p, &lo)) jp_err();
                        if (lo >= 0xDC00 && lo <= 0xDFFF)
                            cp = 0x10000u + ((cp - 0xD800u) << 10) + (lo - 0xDC00u);
                        else
                            cp = 0xFFFD;
                    } else {
                        cp = 0xFFFD;
                    }
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                    cp = 0xFFFD;
                }
                jp_utf8(cp, &bf);
                break;
            }
            default:
                jp_err();
            }
            continue;
        }
        if (c < 0x20) jp_err();
        buf_ch(&bf, (char)c);
        p->i++;
    }
    jp_err();
    return v_nul();
}
static Value jp_num(JPar* p) {
    int64_t start = p->i;
    int isflt = 0;
    char tmp[64];
    int64_t len;
    if (p->i < p->n && p->s[p->i] == '-') p->i++;
    if (p->i >= p->n || p->s[p->i] < '0' || p->s[p->i] > '9') jp_err();
    if (p->s[p->i] == '0') p->i++;
    else while (p->i < p->n && p->s[p->i] >= '0' && p->s[p->i] <= '9') p->i++;
    if (p->i < p->n && p->s[p->i] == '.') {
        isflt = 1;
        p->i++;
        if (p->i >= p->n || p->s[p->i] < '0' || p->s[p->i] > '9') jp_err();
        while (p->i < p->n && p->s[p->i] >= '0' && p->s[p->i] <= '9') p->i++;
    }
    if (p->i < p->n && (p->s[p->i] == 'e' || p->s[p->i] == 'E')) {
        isflt = 1;
        p->i++;
        if (p->i < p->n && (p->s[p->i] == '+' || p->s[p->i] == '-')) p->i++;
        if (p->i >= p->n || p->s[p->i] < '0' || p->s[p->i] > '9') jp_err();
        while (p->i < p->n && p->s[p->i] >= '0' && p->s[p->i] <= '9') p->i++;
    }
    len = p->i - start;
    if (len >= (int64_t)sizeof tmp) jp_err();
    memcpy(tmp, p->s + start, (size_t)len);
    tmp[len] = 0;
    if (!isflt) {
        errno = 0;
        {
            long long iv = strtoll(tmp, NULL, 10);
            if (errno == 0) return v_int((int64_t)iv);
        }
    }
    return v_flt(strtod(tmp, NULL));
}
static Value jp_val(JPar* p) {
    char c;
    jp_ws(p);
    if (p->i >= p->n) jp_err();
    c = p->s[p->i];
    if (c == '{') {
        Value m = v_map(map_new());
        p->i++;
        jp_ws(p);
        if (p->i < p->n && p->s[p->i] == '}') { p->i++; return m; }
        for (;;) {
            Value k, v;
            jp_ws(p);
            k = jp_str(p);
            jp_ws(p);
            if (p->i >= p->n || p->s[p->i] != ':') jp_err();
            p->i++;
            v = jp_val(p);
            map_set((Map*)m.p, k, v);
            jp_ws(p);
            if (p->i < p->n && p->s[p->i] == ',') { p->i++; continue; }
            if (p->i < p->n && p->s[p->i] == '}') { p->i++; return m; }
            jp_err();
        }
    }
    if (c == '[') {
        Value arr = v_lst(list_new(4));
        p->i++;
        jp_ws(p);
        if (p->i < p->n && p->s[p->i] == ']') { p->i++; return arr; }
        for (;;) {
            list_push((List*)arr.p, jp_val(p));
            jp_ws(p);
            if (p->i < p->n && p->s[p->i] == ',') { p->i++; continue; }
            if (p->i < p->n && p->s[p->i] == ']') { p->i++; return arr; }
            jp_err();
        }
    }
    if (c == '"') return jp_str(p);
    if (p->i + 9 <= p->n && memcmp(p->s + p->i, "-Infinity", 9) == 0) {
        p->i += 9;
        return v_flt(-INFINITY);
    }
    if (c == '-' || (c >= '0' && c <= '9')) return jp_num(p);
    if (p->i + 4 <= p->n && memcmp(p->s + p->i, "true", 4) == 0) {
        p->i += 4;
        return v_boo(1);
    }
    if (p->i + 5 <= p->n && memcmp(p->s + p->i, "false", 5) == 0) {
        p->i += 5;
        return v_boo(0);
    }
    if (p->i + 4 <= p->n && memcmp(p->s + p->i, "null", 4) == 0) {
        p->i += 4;
        return v_nul();
    }
    if (p->i + 3 <= p->n && memcmp(p->s + p->i, "NaN", 3) == 0) {
        p->i += 3;
        return v_flt((double)NAN);
    }
    if (p->i + 8 <= p->n && memcmp(p->s + p->i, "Infinity", 8) == 0) {
        p->i += 8;
        return v_flt(INFINITY);
    }
    jp_err();
    return v_nul();
}
static Value bi_JsonP(Value* a, int64_t n, Env* e) {
    Value s;
    JPar p;
    Value v;
    (void)e;
    if (n < 1) arg_err("JsonP");
    s = v_to_str(need(a, n, 0, "JsonP"));
    p.s = ((Str*)s.p)->b;
    p.i = 0;
    p.n = ((Str*)s.p)->n;
    v = jp_val(&p);
    jp_ws(&p);
    if (p.i != p.n) jp_err();
    return v;
}

/* ---- time builtins ---- */
static Value bi_Now(Value* a, int64_t n, Env* e) {
    (void)a; (void)n; (void)e;
    return v_int((int64_t)wall_time());
}
static Value bi_FmtTime(Value* a, int64_t n, Env* e) {
    double t;
    time_t tt;
    struct tm* tms;
    char out[64];
    (void)e;
    if (n < 1) arg_err("FmtTime");
    t = dbl_arg(a[0], "FmtTime");
    tt = (time_t)t;
    tms = gmtime(&tt);
    if (!tms) ft_die("FmtTime: bad time");
    if (strftime(out, sizeof out, "%Y-%m-%dT%H:%M:%SZ", tms) == 0)
        ft_die("FmtTime: bad time");
    return v_str(out);
}
static Value bi_Since(Value* a, int64_t n, Env* e) {
    (void)e;
    if (n < 1) arg_err("Since");
    return v_flt(wall_time() - dbl_arg(a[0], "Since"));
}
static Value bi_FtVer(Value* a, int64_t n, Env* e) {
    (void)a; (void)n; (void)e;
    return v_str("__FT_VERSION__");
}

/* ---- glob match on Unicode code points (* any run, ? one char) ---- */
static Value bi_Match(Value* a, int64_t n, Env* e) {
    Value sv, pv;
    Str *s, *pat;
    long* S;
    long* P;
    int64_t ns, np, i, j, star, mark, k;
    int matched = 1;
    (void)e;
    if (n < 2) arg_err("Match");
    sv = v_to_str(need(a, n, 0, "Match"));
    pv = v_to_str(need(a, n, 1, "Match"));
    s = (Str*)sv.p;
    pat = (Str*)pv.p;
    ns = u8_count(s->b, s->n);
    np = u8_count(pat->b, pat->n);
    S = (long*)malloc(sizeof(long) * (size_t)(ns ? ns : 1));
    P = (long*)malloc(sizeof(long) * (size_t)(np ? np : 1));
    if (!S || !P) ft_die("oom");
    for (k = 0, i = 0; i < s->n; ) {
        int64_t adv = 0;
        S[k++] = u8_decode(s->b + i, s->n - i, &adv);
        i += adv;
    }
    for (k = 0, i = 0; i < pat->n; ) {
        int64_t adv = 0;
        P[k++] = u8_decode(pat->b + i, pat->n - i, &adv);
        i += adv;
    }
    i = 0; j = 0; star = -1; mark = 0;
    while (i < ns) {
        if (j < np && P[j] == '?') { i++; j++; }
        else if (j < np && P[j] == S[i]) { i++; j++; }
        else if (j < np && P[j] == '*') { star = j; mark = i; j++; }
        else if (star >= 0) { j = star + 1; mark += 1; i = mark; }
        else { matched = 0; break; }
    }
    if (matched) {
        while (j < np && P[j] == '*') j++;
        matched = (j == np);
    }
    free(S);
    free(P);
    return v_boo(matched);
}

/* ---- file I/O (binary-safe; Read returns null on failure) ---- */
static int64_t int_arg(Value v, const char* what) {
    if (v.tag == T_BOO || v.tag == T_INT) return v.i;
    if (v.tag == T_FLT) return (int64_t)v.f;
    if (v.tag == T_STR) {
        Str* s = (Str*)v.p;
        int64_t i = 0, j = s->n;
        char tmp[64];
        char* end = 0;
        long long r;
        while (i < j && (s->b[i] == ' ' || s->b[i] == '\t' ||
                         s->b[i] == '\n' || s->b[i] == '\r')) i++;
        while (j > i && (s->b[j-1] == ' ' || s->b[j-1] == '\t' ||
                         s->b[j-1] == '\n' || s->b[j-1] == '\r')) j--;
        if (j - i <= 0 || j - i >= 60) arg_err(what);
        memcpy(tmp, s->b + i, (size_t)(j - i));
        tmp[j - i] = 0;
        r = strtoll(tmp, &end, 10);
        if (end && *end == 0 && end != tmp) return (int64_t)r;
        if (tmp[0] == '0' && (tmp[1] == 'x' || tmp[1] == 'X')) {
            end = 0;
            r = strtoll(tmp, &end, 16);
            if (end && *end == 0 && end != tmp) return (int64_t)r;
        }
        end = 0;
        {
            double d = strtod(tmp, &end);
            if (end && *end == 0 && end != tmp && d == d &&
                d > -9.22e18 && d < 9.22e18)
                return (int64_t)d;
        }
    }
    arg_err(what);
    return 0;
}
static Value bi_Read(Value* a, int64_t n, Env* e) {
    Value pv;
    FILE* f;
    Buf bf;
    (void)e;
    if (n < 1) arg_err("Read");
    pv = v_to_str(need(a, n, 0, "Read"));
    f = fopen(((Str*)pv.p)->b, "rb");
    if (!f) return v_nul();
    bf.b = 0; bf.n = 0; bf.cap = 0;
    for (;;) {
        char chunk[4096];
        size_t got = fread(chunk, 1, sizeof chunk, f);
        if (got == 0) break;
        buf_add(&bf, chunk, (int64_t)got);
    }
    fclose(f);
    return buf_str(&bf);
}
static Value bi_Write(Value* a, int64_t n, Env* e) {
    Value pv, sv;
    Str *p, *s;
    FILE* f;
    int ok;
    (void)e;
    if (n < 2) arg_err("Write");
    pv = v_to_str(need(a, n, 0, "Write"));
    sv = v_to_str(need(a, n, 1, "Write"));
    p = (Str*)pv.p; s = (Str*)sv.p;
    f = fopen(p->b, "wb");
    if (!f) return v_boo(0);
    ok = (s->n == 0) || (fwrite(s->b, 1, (size_t)s->n, f) == (size_t)s->n);
    if (fclose(f) != 0) ok = 0;
    return v_boo(ok);
}
static Value bi_Exist(Value* a, int64_t n, Env* e) {
    Value pv;
    struct stat st;
    (void)e;
    if (n < 1) arg_err("Exist");
    pv = v_to_str(need(a, n, 0, "Exist"));
    return v_boo(stat(((Str*)pv.p)->b, &st) == 0);
}
static Value bi_App(Value* a, int64_t n, Env* e) {
    Value pv, sv;
    Str *p, *s;
    FILE* f;
    int ok;
    (void)e;
    if (n < 2) arg_err("App");
    pv = v_to_str(need(a, n, 0, "App"));
    sv = v_to_str(need(a, n, 1, "App"));
    p = (Str*)pv.p; s = (Str*)sv.p;
    f = fopen(p->b, "ab");
    if (!f) return v_boo(0);
    ok = (s->n == 0) || (fwrite(s->b, 1, (size_t)s->n, f) == (size_t)s->n);
    if (fclose(f) != 0) ok = 0;
    return v_boo(ok);
}
/* Conf(path): simple key=value config -> map<str,str> (VM parity).
   Missing file -> null; BOM stripped; split on \n; trim space/tab/CR;
   skip blank + full-line `#`; first `=` splits; dup keys last wins;
   bad line/empty key -> ft_die with 1-based line number (Guard-catchable). */
static int conf_ws(char c) { return c == ' ' || c == '\t' || c == '\r'; }
static Value bi_Conf(Value* a, int64_t n, Env* e) {
    Value pv;
    FILE* f;
    Buf bf;
    char* s;
    int64_t len, off, line, i;
    Map* m;
    (void)e;
    if (n < 1) arg_err("Conf");
    pv = v_to_str(need(a, n, 0, "Conf"));
    f = fopen(((Str*)pv.p)->b, "rb");
    if (!f) return v_nul();
    bf.b = 0; bf.n = 0; bf.cap = 0;
    for (;;) {
        char chunk[4096];
        size_t got = fread(chunk, 1, sizeof chunk, f);
        if (got == 0) break;
        buf_add(&bf, chunk, (int64_t)got);
    }
    fclose(f);
    s = bf.b ? bf.b : "";
    len = bf.n;
    off = 0;
    if (len >= 3 && (unsigned char)s[0] == 0xEF &&
        (unsigned char)s[1] == 0xBB && (unsigned char)s[2] == 0xBF) off = 3;
    m = map_new();
    line = 1;
    i = off;
    while (i < len) {
        int64_t j = i, a0, b0, eq = -1, k;
        while (j < len && s[j] != '\n') j++;
        a0 = i; b0 = j;
        while (a0 < b0 && conf_ws(s[a0])) a0++;
        while (b0 > a0 && conf_ws(s[b0 - 1])) b0--;
        if (a0 < b0 && s[a0] != '#') {
            for (k = a0; k < b0; k++) if (s[k] == '=') { eq = k; break; }
            if (eq < 0) {
                char msg[80];
                snprintf(msg, sizeof msg, "Conf: line %lld: expected key=value",
                         (long long)line);
                free(bf.b);
                ft_die(msg);
            }
            {
                int64_t ks = a0, ke = eq, vs, ve;
                while (ks < ke && conf_ws(s[ks])) ks++;
                while (ke > ks && conf_ws(s[ke - 1])) ke--;
                if (ks == ke) {
                    char msg[80];
                    snprintf(msg, sizeof msg, "Conf: line %lld: empty key",
                             (long long)line);
                    free(bf.b);
                    ft_die(msg);
                }
                vs = eq + 1; ve = b0;
                while (vs < ve && conf_ws(s[vs])) vs++;
                while (ve > vs && conf_ws(s[ve - 1])) ve--;
                map_set(m, v_str_n(s + ks, ke - ks), v_str_n(s + vs, ve - vs));
            }
        }
        i = j + 1;
        line++;
    }
    free(bf.b);
    return v_map(m);
}
/* split on \n; CRLF leaves a trailing \r stripped per line; drop last empty */
static Value bi_Lines(Value* a, int64_t n, Env* e) {
    Value sv;
    Str* s;
    List* r;
    int64_t start, i, len;
    (void)e;
    if (n < 1) arg_err("Lines");
    sv = v_to_str(need(a, n, 0, "Lines"));
    s = (Str*)sv.p;
    len = s->n;
    r = list_new(4);
    if (len == 0) return v_lst(r);
    start = 0;
    for (i = 0; i <= len; i++) {
        if (i == len || s->b[i] == '\n') {
            int64_t ln = i - start;
            if (ln > 0 && s->b[start + ln - 1] == '\r') ln--;
            /* VM: pop the final segment when empty AFTER the \r strip
               (covers both trailing \n and a lone trailing \r segment) */
            if (i == len && ln == 0) break;
            list_push(r, v_str_n(s->b + start, ln));
            start = i + 1;
        }
    }
    return v_lst(r);
}
/* first n lines joined by \n (no trailing newline) — Head(s,n) */
static Value bi_Head(Value* a, int64_t n, Env* e) {
    Value sv;
    Str* s;
    int64_t k, len, start, i, taken;
    Buf bf;
    (void)e;
    if (n < 2) arg_err("Head");
    sv = v_to_str(need(a, n, 0, "Head"));
    s = (Str*)sv.p;
    k = int_arg(need(a, n, 1, "Head"), "Head");
    len = s->n;
    if (k <= 0 || len == 0) return v_str_n("", 0);
    bf.b = 0; bf.n = 0; bf.cap = 0;
    start = 0; taken = 0;
    for (i = 0; i <= len && taken < k; i++) {
        if (i == len || s->b[i] == '\n') {
            int64_t ln = i - start;
            if (ln > 0 && s->b[start + ln - 1] == '\r') ln--;
            if (i == len && ln == 0) break;
            if (taken) buf_ch(&bf, '\n');
            buf_add(&bf, s->b + start, ln);
            taken++;
            start = i + 1;
        }
    }
    return buf_str(&bf);
}
/* word count: maximal runs of non-ASCII-whitespace bytes (UTF-8 safe —
   continuation bytes are never ASCII whitespace, so byte scan == codepoint scan) */
static Value bi_Wc(Value* a, int64_t n, Env* e) {
    Value sv;
    Str* s;
    int64_t i, count = 0;
    int inw = 0;
    (void)e;
    if (n < 1) arg_err("Wc");
    sv = v_to_str(need(a, n, 0, "Wc"));
    s = (Str*)sv.p;
    for (i = 0; i < s->n; i++) {
        char ch = s->b[i];
        int ws = (ch == ' ' || (ch >= 9 && ch <= 13));
        if (ws) inw = 0;
        else if (!inw) { inw = 1; count++; }
    }
    return v_int(count);
}
/* left-pad with spaces to w code points (Python len semantics) */
static Value bi_Pad(Value* a, int64_t n, Env* e) {
    Value sv;
    Str* s;
    int64_t w, len, padn, k;
    Buf bf;
    (void)e;
    if (n < 2) arg_err("Pad");
    sv = v_to_str(need(a, n, 0, "Pad"));
    s = (Str*)sv.p;
    w = int_arg(need(a, n, 1, "Pad"), "Pad");
    len = u8_count(s->b, s->n);
    if (w <= len) return sv;
    padn = w - len;
    bf.b = 0; bf.n = 0; bf.cap = 0;
    for (k = 0; k < padn; k++) buf_ch(&bf, ' ');
    buf_add(&bf, s->b, s->n);
    return buf_str(&bf);
}

static const BDef BI_TABLE[] = {
    {"ccall", bi_ccall},
    {"O", bi_O}, {"print", bi_O},
    {"Z", bi_Z}, {"len", bi_Z},
    {"P", bi_P}, {"push", bi_P},
    {"G", bi_G}, {"get", bi_G},
    {"S", bi_S}, {"set", bi_S},
    {"C", bi_C}, {"concat", bi_C},
    {"Rg", bi_Rg}, {"range", bi_Rg},
    {"Sp", bi_Sp}, {"split", bi_Sp},
    {"J", bi_J}, {"join", bi_J},
    {"K", bi_K}, {"keys", bi_K},
    {"Vls", bi_Vls}, {"values", bi_Vls},
    {"H", bi_H}, {"has", bi_H},
    {"D", bi_D}, {"del", bi_D},
    {"Y", bi_Y}, {"type", bi_Y},
    {"Iv", bi_Iv}, {"int", bi_Iv},
    {"Fv", bi_Fv}, {"float", bi_Fv},
    {"Sv", bi_Sv}, {"str", bi_Sv},
    {"Bv", bi_Bv}, {"bool", bi_Bv},
    {"Sm", bi_Sm}, {"sum", bi_Sm},
    {"Mn", bi_Mn}, {"min", bi_Mn},
    {"Mx", bi_Mx}, {"max", bi_Mx},
    {"Ab", bi_Ab}, {"abs", bi_Ab},
    {"Rv", bi_Rv},
    {"Cn", bi_Cn}, {"contains", bi_Cn},
    {"Fd", bi_Fd}, {"find", bi_Fd},
    {"Sl", bi_Sl}, {"slice", bi_Sl},
    {"Od", bi_Od}, {"ord", bi_Od},
    {"Ch", bi_Ch}, {"chr", bi_Ch},
    {"rev", bi_Rv}, {"Rev", bi_Rv},
    {"Srt", bi_Srt}, {"sort", bi_Srt},
    {"SrtK", bi_SrtK}, {"sortBy", bi_SrtK},
    {"Flt", bi_Flt}, {"filter", bi_Flt},
    {"Mp", bi_Mp}, {"map", bi_Mp},
    {"Enum", bi_Enum}, {"enumerate", bi_Enum},
    {"Zip", bi_Zip}, {"zip", bi_Zip},
    {"Chunk", bi_Chunk}, {"chunk", bi_Chunk},
    {"Uniq", bi_Uniq}, {"uniq", bi_Uniq},
    {"Flatten", bi_Flatten}, {"flatten", bi_Flatten},
    {"Starts", bi_Starts}, {"starts", bi_Starts},
    {"Ends", bi_Ends}, {"ends", bi_Ends},
    {"Trim", bi_Trim}, {"trim", bi_Trim},
    {"Upr", bi_Upr}, {"upper", bi_Upr},
    {"Lwr", bi_Lwr}, {"lower", bi_Lwr},
    {"Rep", bi_Rep}, {"replace", bi_Rep},
    {"Env", bi_Env}, {"env", bi_Env},
    {"Argv", bi_Argv}, {"argv", bi_Argv},
    {"Exit", bi_Exit}, {"exit", bi_Exit},
    {"Log", bi_Log},
    {"Assert", bi_Assert}, {"assert", bi_Assert},
    {"Floor", bi_Floor}, {"floor", bi_Floor},
    {"Ceil", bi_Ceil}, {"ceil", bi_Ceil},
    {"Round", bi_Round}, {"round", bi_Round},
    {"Pow", bi_Pow}, {"pow", bi_Pow},
    {"Sqrt", bi_Sqrt}, {"sqrt", bi_Sqrt},
    {"Clamp", bi_Clamp}, {"clamp", bi_Clamp},
    {"Fmt", bi_Fmt},
    {"Guard", bi_Guard},
    {"Or", bi_Or},
    {"Ok", bi_Ok},
    {"Err", bi_Err},
    {"Unwrap", bi_Unwrap},
    {"IsErr", bi_IsErr},
    {"Go", bi_Go}, {"go", bi_Go},
    {"Wait", bi_Wait}, {"wait", bi_Wait},
    {"Sleep", bi_Sleep}, {"sleep", bi_Sleep},
    {"Chan", bi_Chan},
    {"Put", bi_Put},
    {"Take", bi_Take},
    {"Par", bi_Par},
    {"JsonP", bi_JsonP},
    {"JsonS", bi_JsonS},
    {"Now", bi_Now},
    {"FmtTime", bi_FmtTime},
    {"Since", bi_Since},
    {"FtVer", bi_FtVer},
    {"Match", bi_Match},
    {"Read", bi_Read},
    {"Write", bi_Write},
    {"Exist", bi_Exist},
    {"App", bi_App},
    {"Conf", bi_Conf},
    {"Lines", bi_Lines},
    {"Pad", bi_Pad},
    {"Wc", bi_Wc},
    {"Head", bi_Head},
    {NULL, NULL}
};
static FnCode bi_find(const char* name) {
    int i;
    for (i = 0; BI_TABLE[i].name; i++)
        if (strcmp(BI_TABLE[i].name, name) == 0) return BI_TABLE[i].code;
    return NULL;
}
"""

C_RUNTIME = (_RT_CORE + _RT_OPS + _RT_BUILTINS).replace(
    "__FT_VERSION__", __version__)


# ---------------------------------------------------------------------------
# Codegen: FT AST -> C statements/expressions (A-normal form for eval order)
# ---------------------------------------------------------------------------

def c_str(s: str) -> str:
    """C string literal (UTF-8 source, /utf-8 for MSVC)."""
    out = ['"']
    for ch in s:
        o = ord(ch)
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
        elif o < 32 or o == 127:
            out.append("\\%03o" % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


class CGen:
    EXPR_TYPES = (
        A.Num, A.Str, A.Bool, A.Null, A.Name, A.BinOp, A.UnOp, A.Call,
        A.Index, A.Field, A.ListLit, A.MapLit, A.RecLit, A.Lambda, A.IfExpr,
    )

    def __init__(self) -> None:
        self.indent = 0
        self.temp = 0
        self.fn_ids: dict = {}
        self.lam_id = 0
        self.pending: List[dict] = []
        self.forward: List[str] = []
        self.bodies: List[str] = []
        self.lines: List[str] = []
        self.has_main = False
        self.guard_ok = True  # False when "Guard" is shadowed in the fn body
        self.top_binds: List[Tuple[str, str, int]] = []  # (c_name, ft_name, arity)

    def w(self, s: str) -> None:
        self.lines.append("    " * self.indent + s)

    def new_temp(self, prefix: str = "t") -> str:
        self.temp += 1
        return "%s%d" % (prefix, self.temp)

    @staticmethod
    def is_expr(n: A.Node) -> bool:
        return not isinstance(n, (A.Assign, A.MultiAssign, A.Break, A.Continue,
                                  A.Return,
                                  A.While, A.ForEach, A.IfStmt, A.FnDef, A.RecDef))

    def fn_cname(self, name: str) -> str:
        self.fn_ids[name] = self.fn_ids.get(name, 0) + 1
        suffix = "" if self.fn_ids[name] == 1 else "_%d" % self.fn_ids[name]
        return "f_%s%s" % (name, suffix)

    def add_fn(self, cname: str, name: str, params: List[str], body: List[A.Node],
               guard_ok: Optional[bool] = None) -> None:
        if guard_ok is None:
            guard_ok = not A.binds_name(body, list(params), "Guard")
        self.forward.append(cname)
        self.pending.append({
            "cname": cname, "name": name, "params": params, "body": body,
            "guard_ok": guard_ok,
        })

    # ---- expressions ----

    def gen_expr(self, n: A.Node) -> str:
        t = self.new_temp()
        if isinstance(n, A.Num):
            if n.is_int:
                self.w("Value %s = v_int(%sLL);" % (t, int(n.value)))
            else:
                self.w("Value %s = v_flt(%s);" % (t, repr(float(n.value))))
            return t
        if isinstance(n, A.Str):
            self.w("Value %s = v_str(%s);" % (t, c_str(n.value)))
            return t
        if isinstance(n, A.Bool):
            self.w("Value %s = v_boo(%d);" % (t, 1 if n.value else 0))
            return t
        if isinstance(n, A.Null):
            self.w("Value %s = v_nul();" % t)
            return t
        if isinstance(n, A.Name):
            self.w("Value %s = env_get(fe, %s);" % (t, c_str(n.id)))
            return t
        if isinstance(n, A.BinOp):
            op = n.op
            if op in ("&&", "||"):
                # short-circuit returning the deciding operand (VM/Python and/or)
                l = self.gen_expr(n.left)
                self.w("Value %s;" % t)
                if op == "&&":
                    self.w("if (!v_truthy(%s)) { %s = %s; } else {" % (l, t, l))
                else:
                    self.w("if (v_truthy(%s)) { %s = %s; } else {" % (l, t, l))
                self.indent += 1
                r = self.gen_expr(n.right)
                self.w("%s = %s;" % (t, r))
                self.indent -= 1
                self.w("}")
                return t
            l = self.gen_expr(n.left)
            r = self.gen_expr(n.right)
            if op == "+":
                self.w("Value %s = v_add(%s, %s);" % (t, l, r))
            elif op == "-":
                self.w("Value %s = v_sub(%s, %s);" % (t, l, r))
            elif op == "*":
                self.w("Value %s = v_mul(%s, %s);" % (t, l, r))
            elif op == "/":
                self.w("Value %s = v_div(%s, %s);" % (t, l, r))
            elif op == "%":
                self.w("Value %s = v_mod(%s, %s);" % (t, l, r))
            elif op == "==":
                self.w("Value %s = v_boo(v_eq(%s, %s));" % (t, l, r))
            elif op == "!=":
                self.w("Value %s = v_boo(!v_eq(%s, %s));" % (t, l, r))
            elif op == "<":
                self.w("Value %s = v_boo(v_lt(%s, %s));" % (t, l, r))
            elif op == ">":
                self.w("Value %s = v_boo(v_gt(%s, %s));" % (t, l, r))
            elif op == "<=":
                self.w("Value %s = v_boo(v_le(%s, %s));" % (t, l, r))
            elif op == ">=":
                self.w("Value %s = v_boo(v_ge(%s, %s));" % (t, l, r))
            else:
                raise RuntimeError("codegen: op %s" % op)
            return t
        if isinstance(n, A.UnOp):
            v = self.gen_expr(n.expr)
            if n.op == "-":
                self.w("Value %s = v_neg(%s);" % (t, v))
            elif n.op == "!":
                self.w("Value %s = v_boo(!v_truthy(%s));" % (t, v))
            else:
                raise RuntimeError("codegen: unop %s" % n.op)
            return t
        if isinstance(n, A.Call):
            if (isinstance(n.fn, A.Name) and n.fn.id == "Guard" and len(n.args) == 2
                    and self.guard_ok and n.fn.id not in self.fn_ids):
                # Guard(e, f) special form: first arg becomes a zero-arg thunk.
                # If the user already wrote a zero-arg lambda, use it as the thunk
                # (parity with the VM, which passes the lambda itself through).
                if isinstance(n.args[0], A.Lambda) and not n.args[0].params:
                    args = [n.args[0], n.args[1]]
                else:
                    thunk = A.Lambda(params=[], body=n.args[0],
                                     line=getattr(n, "line", 0), col=getattr(n, "col", 0))
                    args = [thunk, n.args[1]]
            else:
                args = list(n.args)
            f = self.gen_expr(n.fn)
            argt = [self.gen_expr(a) for a in args]
            if argt:
                av = self.new_temp("av")
                self.w("Value %s[%d];" % (av, len(argt)))
                for i, a in enumerate(argt):
                    self.w("%s[%d] = %s;" % (av, i, a))
                self.w("Value %s = v_call(%s, %s, %d);" % (t, f, av, len(argt)))
            else:
                self.w("Value %s = v_call(%s, NULL, 0);" % (t, f))
            return t
        if isinstance(n, A.Index):
            o = self.gen_expr(n.obj)
            i = self.gen_expr(n.index)
            self.w("Value %s = v_index_get(%s, %s);" % (t, o, i))
            return t
        if isinstance(n, A.Field):
            o = self.gen_expr(n.obj)
            self.w("Value %s = v_field_get(%s, %s);" % (t, o, c_str(n.name)))
            return t
        if isinstance(n, A.ListLit):
            items = [self.gen_expr(i) for i in n.items]
            self.w("Value %s = v_lst(list_new(%d));" % (t, len(items)))
            for it in items:
                self.w("list_push((List*)%s.p, %s);" % (t, it))
            return t
        if isinstance(n, A.MapLit):
            self.w("Value %s = v_map(map_new());" % t)
            for k, v in n.pairs:
                kt = self.gen_expr(k)
                vt = self.gen_expr(v)
                self.w("map_set((Map*)%s.p, %s, %s);" % (t, kt, vt))
            return t
        if isinstance(n, A.RecLit):
            vals = [self.gen_expr(v) for _, v in n.pairs]
            fn = self.new_temp("fn")
            vv = self.new_temp("fv")
            names = ", ".join(c_str(k) for k, _ in n.pairs) or "0"
            if n.pairs:
                self.w("const char* %s[] = {%s};" % (fn, names))
                self.w("Value %s[%d];" % (vv, len(vals)))
                for i, v in enumerate(vals):
                    self.w("%s[%d] = %s;" % (vv, i, v))
            else:
                self.w("const char** %s = NULL;" % fn)
                self.w("Value* %s = NULL;" % vv)
            self.w("Value %s = v_rec(%s, %d, %s, %s);" % (t, c_str(n.name), len(vals), fn, vv))
            return t
        if isinstance(n, A.Lambda):
            self.lam_id += 1
            cname = "lam_%d" % self.lam_id
            params = [p[0] for p in n.params]
            self.add_fn(cname, "<lambda>", params, [n.body], guard_ok=self.guard_ok)
            self.w("Value %s = v_fn(%s, fe, \"<lambda>\", %d);" % (t, cname, len(params)))
            return t
        if isinstance(n, A.IfExpr):
            c = self.gen_expr(n.cond)
            self.w("Value %s = v_nul();" % t)
            self.w("if (v_truthy(%s)) {" % c)
            self.indent += 1
            th = self.gen_expr(n.then)
            self.w("%s = %s;" % (t, th))
            self.indent -= 1
            self.w("} else {")
            self.indent += 1
            el = self.gen_expr(n.other)
            self.w("%s = %s;" % (t, el))
            self.indent -= 1
            self.w("}")
            return t
        raise RuntimeError("codegen: %s" % type(n).__name__)

    # ---- statements ----

    def gen_stmt(self, n: A.Node, is_last: bool, out_r: str) -> None:
        if isinstance(n, A.Return):
            if n.value is not None:
                t = self.gen_expr(n.value)
                self.w("return %s;" % t)
            else:
                self.w("return v_nul();")
            return
        if isinstance(n, A.Break):
            self.w("break;")
            return
        if isinstance(n, A.Continue):
            self.w("continue;")
            return
        if isinstance(n, A.Assign):
            if n.indices:
                # VM evaluates value first, then indices left-to-right
                vt = self.gen_expr(n.value)
                idxs = [self.gen_expr(ix) for ix in n.indices]
                ot = self.new_temp("c")
                self.w("Value %s = env_get(fe, %s);" % (ot, c_str(n.name)))
                for it in idxs[:-1]:
                    nxt = self.new_temp("c")
                    self.w("Value %s = v_index_get(%s, %s);" % (nxt, ot, it))
                    ot = nxt
                self.w("v_index_set(%s, %s, %s);" % (ot, idxs[-1], vt))
            else:
                vt = self.gen_expr(n.value)
                self.w("env_define(fe, %s, %s);" % (c_str(n.name), vt))
        elif isinstance(n, A.MultiAssign):
            # a, b = e  →  t=e; a=t[0]; b=t[1]
            vt = self.gen_expr(n.value)
            for i, name in enumerate(n.names):
                it = self.new_temp("mi")
                self.w("Value %s = v_int(%d);" % (it, i))
                self.w("env_define(fe, %s, v_index_get(%s, %s));"
                       % (c_str(name), vt, it))
        elif isinstance(n, A.While):
            self.w("for (;;) {")
            self.indent += 1
            c = self.gen_expr(n.cond)
            self.w("if (!v_truthy(%s)) break;" % c)
            for s in n.body:
                self.gen_stmt(s, False, out_r)
            self.indent -= 1
            self.w("}")
        elif isinstance(n, A.ForEach):
            iv = self.gen_expr(n.iterable)
            seq = self.new_temp("sq")
            idx = self.new_temp("i")
            self.w("Value %s = v_iter_list(%s);" % (seq, iv))
            self.w("int64_t %s;" % idx)
            self.w("for (%s = 0; %s < ((List*)%s.p)->n; %s++) {" % (idx, idx, seq, idx))
            self.indent += 1
            self.w("env_define(fe, %s, ((List*)%s.p)->it[%s]);" % (c_str(n.var), seq, idx))
            for s in n.body:
                self.gen_stmt(s, False, out_r)
            self.indent -= 1
            self.w("}")
        elif isinstance(n, A.IfStmt):
            # tail position (is_last): each branch's last statement feeds out_r
            c = self.gen_expr(n.cond)
            self.w("if (v_truthy(%s)) {" % c)
            self.indent += 1
            if is_last and not n.then:
                self.w("%s = v_nul();" % out_r)
            for i, s in enumerate(n.then):
                self.gen_stmt(s, is_last and i == len(n.then) - 1, out_r)
            self.indent -= 1
            if n.other is not None:
                self.w("} else {")
                self.indent += 1
                if is_last and not n.other:
                    self.w("%s = v_nul();" % out_r)
                for i, s in enumerate(n.other):
                    self.gen_stmt(s, is_last and i == len(n.other) - 1, out_r)
                self.indent -= 1
            self.w("}")
        elif isinstance(n, A.FnDef):
            cname = self.fn_cname(n.name)
            self.add_fn(cname, n.name, [p[0] for p in n.params], n.body)
            self.w("env_define(fe, %s, v_fn(%s, fe, %s, %d));"
                   % (c_str(n.name), cname, c_str(n.name), len(n.params)))
        else:
            t = self.gen_expr(n)
            if is_last:
                self.w("%s = %s;" % (out_r, t))
            # non-last expression statements are evaluated and discarded

    def emit_function(self, f: dict) -> None:
        saved_lines, saved_indent = self.lines, self.indent
        saved_guard = self.guard_ok
        self.guard_ok = f.get("guard_ok", True)
        self.lines, self.indent = [], 0
        cname, params, body = f["cname"], f["params"], f["body"]
        self.w("static Value %s(Value* a, int64_t na, Env* env) {" % cname)
        self.indent += 1
        self.w("(void)a; (void)na;")
        self.w("Env* fe = env_new(env);")
        for i, p in enumerate(params):
            self.w("env_define(fe, %s, a[%d]);" % (c_str(p), i))
        self.w("Value __r = v_nul();")
        if not body:
            pass
        else:
            for i, s in enumerate(body):
                last = i == len(body) - 1
                self.gen_stmt(s, last, "__r")
        self.w("return __r;")
        self.indent -= 1
        self.w("}")
        self.bodies.append("\n".join(self.lines))
        self.lines, self.indent = saved_lines, saved_indent
        self.guard_ok = saved_guard

    def gen_program(self, prog: A.Program) -> str:
        for d in prog.decls:
            if isinstance(d, A.Import):
                raise RuntimeError("unexpanded import: %s" % d.path)
            if isinstance(d, A.FnDef):
                cname = self.fn_cname(d.name)
                params = [p[0] for p in d.params]
                self.top_binds.append((cname, d.name, len(params)))
                if d.name == "main":
                    self.has_main = True
                self.add_fn(cname, d.name, params, d.body)
            elif isinstance(d, A.RecDef):
                pass
        while self.pending:
            self.emit_function(self.pending.pop(0))

        out: List[str] = []
        out.append("/* generated by ft buildc — self-contained C99 */")
        out.append(C_RUNTIME.strip())
        out.append("")
        for cname in self.forward:
            out.append("static Value %s(Value* a, int64_t na, Env* env);" % cname)
        out.append("")
        out.extend(self.bodies)
        out.append("")
        out.append("int main(int argc, char** argv) {")
        out.append("    ft_argc = argc; ft_argv = argv;")
        out.append("    ft_mutex_init(&g_print_mu);")
        out.append("    ft_mutex_init(&g_tasks_mu);")
        out.append("    Env* G = env_new(NULL);")
        for cname, name, arity in self.top_binds:
            out.append("    env_define(G, %s, v_fn(%s, G, %s, %d));"
                       % (c_str(name), cname, c_str(name), arity))
        if self.has_main:
            out.append("    {")
            out.append("        Value mv = env_get(G, \"main\");")
            out.append("        v_call(mv, NULL, 0);")
            out.append("    }")
        else:
            out.append("    ft_die(\"no main()\");")
        out.append("    join_pending_tasks();")
        out.append("    return 0;")
        out.append("}")
        return "\n".join(out) + "\n"


def _c_builtin_names() -> frozenset:
    """Names registered in BI_TABLE (kept in sync by parsing the C source)."""
    import re
    return frozenset(re.findall(r'\{"([^"]+)", bi_', _RT_BUILTINS))


C_BUILTIN_NAMES = _c_builtin_names()


class CBackendError(RuntimeError):
    """ft buildc / ft native cannot lower a program to C99."""


def _collect_bound(nodes: List[A.Node], bound: set, names: set) -> None:
    """Record free Name refs under `bound` locals; add unsupported VM builtins."""
    from .builtins import BUILTINS

    def rec(n: A.Node, loc: set) -> None:
        if n is None:
            return
        if isinstance(n, A.Name):
            if n.id not in loc and n.id not in C_BUILTIN_NAMES and n.id in BUILTINS:
                names.add(n.id)
            return
        if isinstance(n, (A.Num, A.Str, A.Bool, A.Null, A.Break, A.Continue)):
            return
        if isinstance(n, A.BinOp):
            rec(n.left, loc); rec(n.right, loc); return
        if isinstance(n, A.UnOp):
            rec(n.expr, loc); return
        if isinstance(n, A.Call):
            rec(n.fn, loc)
            for a in n.args:
                rec(a, loc)
            return
        if isinstance(n, A.Index):
            rec(n.obj, loc); rec(n.index, loc); return
        if isinstance(n, A.Field):
            rec(n.obj, loc); return
        if isinstance(n, A.ListLit):
            for i in n.items:
                rec(i, loc)
            return
        if isinstance(n, A.MapLit):
            for k, v in n.pairs:
                rec(k, loc); rec(v, loc)
            return
        if isinstance(n, A.RecLit):
            for _, v in n.pairs:
                rec(v, loc)
            return
        if isinstance(n, A.Lambda):
            loc2 = set(loc) | {p[0] for p in n.params}
            rec(n.body, loc2)
            return
        if isinstance(n, A.IfExpr):
            rec(n.cond, loc); rec(n.then, loc); rec(n.other, loc); return
        if isinstance(n, A.Block):
            for s in n.stmts:
                rec(s, loc)
            return
        if isinstance(n, A.Assign):
            rec(n.value, loc)
            for ix in n.indices:
                rec(ix, loc)
            if not n.indices:
                loc.add(n.name)
            elif (n.name not in loc and n.name not in C_BUILTIN_NAMES
                  and n.name in BUILTINS):
                names.add(n.name)
            return
        if isinstance(n, A.MultiAssign):
            rec(n.value, loc)
            loc.update(n.names)
            return
        if isinstance(n, A.Return):
            if n.value is not None:
                rec(n.value, loc)
            return
        if isinstance(n, A.While):
            rec(n.cond, loc)
            for s in n.body:
                rec(s, loc)
            return
        if isinstance(n, A.ForEach):
            rec(n.iterable, loc)
            loc.add(n.var)
            for s in n.body:
                rec(s, loc)
            return
        if isinstance(n, A.IfStmt):
            rec(n.cond, loc)
            for s in n.then:
                rec(s, loc)
            if n.other:
                for s in n.other:
                    rec(s, loc)
            return
        if isinstance(n, A.FnDef):
            loc.add(n.name)
            loc2 = set(loc) | {p[0] for p in n.params}
            for s in n.body:
                rec(s, loc2)
            return
        if isinstance(n, A.RecDef):
            return

    for n in nodes:
        rec(n, bound)


def find_unsupported_builtins(prog: A.Program) -> List[str]:
    """VM builtin names used as free refs that the C runtime does not implement.

    User shadowing (params / assigns / loop vars / nested defs) is respected.
    """
    bound: set = set()
    names: set = set()
    # Top-level defs are visible program-wide.
    for d in prog.decls:
        if isinstance(d, (A.FnDef, A.RecDef)):
            bound.add(d.name)
    for d in prog.decls:
        if isinstance(d, A.FnDef):
            loc = set(bound) | {p[0] for p in d.params}
            _collect_bound(d.body, loc, names)
        elif not isinstance(d, (A.RecDef, A.Import)):
            _collect_bound([d], bound, names)
    return sorted(names)


def emit_c(src: str, base_dir: str = ".") -> str:
    """Compile FT source (imports expanded) to a standalone C99 program."""
    from .api import _expand_text
    src = _expand_text(src, base_dir, set())
    prog = parse(src)
    missing = find_unsupported_builtins(prog)
    if missing:
        raise CBackendError(
            "C backend does not implement builtin(s): %s "
            "(ft buildc refuses to emit silent env_get; see ft_docs/C_LIMITS.md)"
            % ", ".join(missing)
        )
    return CGen().gen_program(prog)


# ---------------------------------------------------------------------------
# Host compiler discovery (MSVC / gcc / clang / MinGW)
# ---------------------------------------------------------------------------

def find_c_compiler() -> Optional[dict]:
    """Return {kind, cc, vcvars} for the first usable C compiler, or None."""
    import glob
    import os
    import shutil

    # cl.exe (MSVC) via vcvars64.bat
    if shutil.which("cl"):
        return {"kind": "cl", "cc": shutil.which("cl"), "vcvars": None}
    pats = [
        r"C:\Program Files\Microsoft Visual Studio\*\*\VC\Auxiliary\Build\vcvars64.bat",
        r"C:\Program Files (x86)\Microsoft Visual Studio\*\*\VC\Auxiliary\Build\vcvars64.bat",
    ]
    for pat in pats:
        hits = sorted(glob.glob(pat), reverse=True)
        if hits:
            return {"kind": "cl", "cc": "cl", "vcvars": hits[0]}

    for kind in ("gcc", "clang", "cc", "tcc"):
        path = shutil.which(kind)
        if path:
            return {"kind": kind, "cc": path, "vcvars": None}
    return None


def compile_c_to_exe(c_path: str, exe_path: str, compiler: Optional[dict] = None) -> Tuple[bool, str, str]:
    """Compile one .c file to an executable. Returns (ok, command, output)."""
    import subprocess
    import os

    compiler = compiler or find_c_compiler()
    if not compiler:
        return False, "", "no C compiler found (install gcc/clang/MSVC)"
    out_dir = os.path.dirname(os.path.abspath(exe_path)) or "."
    c_abs = os.path.abspath(c_path)
    exe_abs = os.path.abspath(exe_path)
    if compiler["kind"] == "cl":
        vcvars = compiler.get("vcvars")
        esc = lambda p: p.replace('"', '""')
        if vcvars:
            cmd = 'cmd /c ""%s" >nul 2>&1 && cl /nologo /O2 /utf-8 /std:c11 \"%s\" /Fe:\"%s""' % (
                esc(vcvars), esc(c_abs), esc(exe_abs))
        else:
            cmd = 'cmd /c "cl /nologo /O2 /utf-8 /std:c11 \"%s\" /Fe:\"%s""' % (esc(c_abs), esc(exe_abs))
    else:
        # -pthread: Go/Wait/Chan use pthreads on Unix; harmless on MinGW.
        cmd = '"%s" -O2 -std=c99 -pthread -o "%s" "%s" -lm' % (
            compiler["cc"], exe_abs, c_abs)
    try:
        r = subprocess.run(cmd, shell=True, cwd=out_dir, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except Exception as e:
        return False, cmd, str(e)
    out = (r.stdout or "") + (r.stderr or "")
    # cl writes .obj next to cwd; clean quietly
    if compiler["kind"] == "cl":
        import glob as _g
        for obj in _g.glob(os.path.join(out_dir, "*.obj")):
            try:
                os.remove(obj)
            except OSError:
                pass
    return r.returncode == 0, cmd, out
