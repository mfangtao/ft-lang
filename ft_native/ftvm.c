/* FT native bytecode VM — stack interpreter matching ft/vm.py semantics. */
#if !defined(_WIN32) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif
#if !defined(_WIN32) && !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200809L
#endif
#include "ftvm.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <setjmp.h>
#include <stdarg.h>
#include <time.h>
#include <errno.h>
#include <sys/stat.h>
#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

/* ---- threads (Win32 / pthreads) ----
   Interpreter state (stack, iterators, error slots, guard) is thread-local so
   Go() can run real OS threads. Shared values (lists/maps/records/Chan) are
   not locked — same contract as the Python VM (see ft_docs/CONCURRENCY.md). */
#if defined(_WIN32)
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
static void ft_task_main(void *arg); /* defined with concurrency builtins */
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
static void ft_thread_join(FtThread th) {
    WaitForSingleObject(th, INFINITE);
    CloseHandle(th);
}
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
static void ft_task_main(void *arg); /* defined with concurrency builtins */
static int ft_thread_spawn(FtThread *th, void *arg) {
    return pthread_create(th, NULL, (void *(*)(void *))ft_task_main, arg) == 0;
}
static void ft_thread_join(FtThread th) { pthread_join(th, NULL); }
static void ft_sleep_ms(int64_t ms) {
    if (ms <= 0) return;
    struct timespec ts;
    ts.tv_sec = (time_t)(ms / 1000);
    ts.tv_nsec = (long)((ms % 1000) * 1000000L);
    nanosleep(&ts, NULL);
}
#endif

#define STACK_MAX   8192
#define MAX_DEPTH   256
#define ARENA_CHUNK 65536

/* ---- globals (interpreter state is per-thread) ---- */
static FT_TLS Value g_stack[STACK_MAX];
static FT_TLS int   g_sp;
static FT_TLS int   g_depth;
static const ModuleDef *g_mod;
static Frame *g_globals;
static char **g_argv;
static int    g_argc;

/* error longjmp target (Guard) */
typedef struct {
    jmp_buf  env;
    int      active;
    int      saved_sp;
    int      saved_depth;
} GuardCtx;

static FT_TLS GuardCtx *g_guard;
static FT_TLS char g_errmsg[512];
static FT_TLS int  g_err_line, g_err_col;      /* last synced source pos (innermost op) */
static FT_TLS int  g_cur_ins_line, g_cur_ins_col; /* currently executing instruction's own pos */

/* line-atomic O() across Go threads */
static FtMutex g_print_mu;
static void print_lock(void) { ft_mutex_lock(&g_print_mu); }
static void print_unlock(void) { ft_mutex_unlock(&g_print_mu); }

/* ---- forward ---- */
static Value exec_proto(const Proto *p, Frame *frame);
static Value call_value(Value fn, Value *args, int32_t argc);
static void  ft_error(const char *fmt, ...);
static int   ft_truthy(Value v);
static int   ft_eq(Value a, Value b);
static char *ft_to_str(Value x, int64_t *out_len); /* malloc'd */
static Value make_str(const char *s, int64_t n);
static Value make_str_cstr(const char *s);
static Value make_list(int64_t n);
static Value make_map(void);
static Value make_null(void);
static Value make_bool(int b);
static Value make_int(int64_t i);
static Value make_flt(double d);

/* ---- small helpers ---- */
static Value make_null(void) { Value v; v.t = VT_NUL; v.u.i = 0; v.pad = 0; return v; }
static Value make_bool(int b) { Value v; v.t = VT_BOL; v.u.b = b ? 1 : 0; v.pad = 0; return v; }
static Value make_int(int64_t i) { Value v; v.t = VT_INT; v.u.i = i; v.pad = 0; return v; }
static Value make_flt(double d) { Value v; v.t = VT_FLT; v.u.d = d; v.pad = 0; return v; }

static void *xmalloc(size_t n) {
    void *p = malloc(n ? n : 1);
    if (!p) { fprintf(stderr, "ft: out of memory\n"); exit(2); }
    return p;
}

static void *xrealloc(void *p, size_t n) {
    void *q = realloc(p, n ? n : 1);
    if (!q) { fprintf(stderr, "ft: out of memory\n"); exit(2); }
    return q;
}

static Value make_str(const char *s, int64_t n) {
    Value v;
    FtStr *st = (FtStr *)xmalloc(sizeof(FtStr));
    st->n = n;
    st->b = (char *)xmalloc((size_t)n + 1);
    if (n && s) memcpy(st->b, s, (size_t)n);
    st->b[n] = 0;
    v.t = VT_STR; v.u.s = st; v.pad = 0;
    return v;
}

static Value make_str_cstr(const char *s) {
    return make_str(s, s ? (int64_t)strlen(s) : 0);
}

static Value make_list(int64_t n) {
    Value v;
    FtLst *l = (FtLst *)xmalloc(sizeof(FtLst));
    l->n = 0;
    l->cap = n > 4 ? n : 4;
    l->it = (Value *)xmalloc(sizeof(Value) * (size_t)l->cap);
    v.t = VT_LST; v.u.l = l; v.pad = 0;
    return v;
}

static void list_push(FtLst *l, Value x) {
    if (l->n >= l->cap) {
        l->cap = l->cap ? l->cap * 2 : 4;
        l->it = (Value *)xrealloc(l->it, sizeof(Value) * (size_t)l->cap);
    }
    l->it[l->n++] = x;
}

static Value make_map(void) {
    Value v;
    FtMap *m = (FtMap *)xmalloc(sizeof(FtMap));
    m->n = 0; m->cap = 4;
    m->ks = (Value *)xmalloc(sizeof(Value) * 4);
    m->vs = (Value *)xmalloc(sizeof(Value) * 4);
    v.t = VT_MAP; v.u.m = m; v.pad = 0;
    return v;
}

static void map_grow(FtMap *m) {
    if (m->n >= m->cap) {
        m->cap = m->cap ? m->cap * 2 : 4;
        m->ks = (Value *)xrealloc(m->ks, sizeof(Value) * (size_t)m->cap);
        m->vs = (Value *)xrealloc(m->vs, sizeof(Value) * (size_t)m->cap);
    }
}

/* find key by ft_eq; return index or -1 */
static int64_t map_find(FtMap *m, Value k) {
    for (int64_t i = 0; i < m->n; i++) {
        if (ft_eq(m->ks[i], k)) return i;
    }
    return -1;
}

static void map_set(FtMap *m, Value k, Value v) {
    int64_t i = map_find(m, k);
    if (i >= 0) { m->vs[i] = v; return; }
    map_grow(m);
    m->ks[m->n] = k;
    m->vs[m->n] = v;
    m->n++;
}

/* ---- frames ---- */
typedef struct Bind {
    const char *name;
    Value       v;
    struct Bind *next;
} Bind;

struct Frame {
    Bind  *binds;
    Frame *parent;
    Bind  *spare;      /* recycled binds from a previous pooled life */
    Frame *pool_next;  /* thread-local free-list link */
    int    pinned;     /* captured as a closure → never pooled */
};

/* Per-thread free list: call_value acquires/releases here so hot recursion
   (fib22 ≈57k calls) costs zero mallocs after warmup. TLS because Go tasks
   run call_value on their own threads. */
static FT_TLS Frame *g_frame_free = NULL;

static Frame *frame_new(Frame *parent) {
    Frame *f = (Frame *)xmalloc(sizeof(Frame));
    f->binds = NULL;
    f->spare = NULL;
    f->pool_next = NULL;
    f->pinned = 0;
    f->parent = parent;
    return f;
}

static Frame *frame_acquire(Frame *parent) {
    Frame *f = g_frame_free;
    if (!f) return frame_new(parent);
    g_frame_free = f->pool_next;
    /* Names must not leak across lives: visible binds start empty; the
       storage from previous lives already sits in `spare` (frame_release
       moves them there). */
    f->binds = NULL;
    f->parent = parent;
    f->pool_next = NULL;
    return f;
}

static void frame_release(Frame *f) {
    /* A closure may still point at this frame: keep it alive (the pre-pool
       code never freed frames either, so this preserves that contract). */
    if (f->pinned) return;
    /* Recycle visible binds into spare so frame_define can reuse the
       storage next life without malloc. */
    while (f->binds) {
        Bind *b = f->binds;
        f->binds = b->next;
        b->next = f->spare;
        f->spare = b;
    }
    f->pool_next = g_frame_free;
    g_frame_free = f;
}

static Bind *frame_find_local(Frame *f, const char *name) {
    for (Bind *b = f->binds; b; b = b->next) {
        if (b->name == name || strcmp(b->name, name) == 0) return b;
    }
    return NULL;
}

static void frame_define(Frame *f, const char *name, Value v) {
    Bind *b = frame_find_local(f, name);
    if (b) { b->v = v; return; }
    if (f->spare) { b = f->spare; f->spare = b->next; }
    else b = (Bind *)xmalloc(sizeof(Bind));
    b->name = name;
    b->v = v;
    b->next = f->binds;
    f->binds = b;
}

static int frame_get(Frame *f, const char *name, Value *out) {
    for (; f; f = f->parent) {
        Bind *b = frame_find_local(f, name);
        if (b) { *out = b->v; return 1; }
    }
    return 0;
}

/* ---- builtins registry ---- */
typedef Value (*BifFn)(Value *args, int32_t argc);

static Value bif_O(Value *a, int32_t n);
static Value bif_Z(Value *a, int32_t n);
static Value bif_P(Value *a, int32_t n);
static Value bif_G(Value *a, int32_t n);
static Value bif_S(Value *a, int32_t n);
static Value bif_C(Value *a, int32_t n);
static Value bif_Rg(Value *a, int32_t n);
static Value bif_Sp(Value *a, int32_t n);
static Value bif_J(Value *a, int32_t n);
static Value bif_K(Value *a, int32_t n);
static Value bif_Vls(Value *a, int32_t n);
static Value bif_H(Value *a, int32_t n);
static Value bif_D(Value *a, int32_t n);
static Value bif_Y(Value *a, int32_t n);
static Value bif_Iv(Value *a, int32_t n);
static Value bif_Fv(Value *a, int32_t n);
static Value bif_Sv(Value *a, int32_t n);
static Value bif_Bv(Value *a, int32_t n);
static Value bif_Sm(Value *a, int32_t n);
static Value bif_Mn(Value *a, int32_t n);
static Value bif_Mx(Value *a, int32_t n);
static Value bif_Ab(Value *a, int32_t n);
static Value bif_Rv(Value *a, int32_t n);
static Value bif_Cn(Value *a, int32_t n);
static Value bif_Fd(Value *a, int32_t n);
static Value bif_Sl(Value *a, int32_t n);
static Value bif_Od(Value *a, int32_t n);
static Value bif_Ch(Value *a, int32_t n);
static Value bif_Srt(Value *a, int32_t n);
static Value bif_Uniq(Value *a, int32_t n);
/* materialize list→copy, str→chars, map→[[k,v],…] (matches ft/builtins._seq) */
static Value seq_copy(Value x, const char *what);
static int cmp_deep(Value a, Value b, int *ok);
static Value bif_Flatten(Value *a, int32_t n);
static Value bif_Enum(Value *a, int32_t n);
static Value bif_Zip(Value *a, int32_t n);
static Value bif_Starts(Value *a, int32_t n);
static Value bif_Ends(Value *a, int32_t n);
static Value bif_Trim(Value *a, int32_t n);
static Value bif_Upr(Value *a, int32_t n);
static Value bif_Lwr(Value *a, int32_t n);
static Value bif_Rep(Value *a, int32_t n);
static Value bif_Fmt(Value *a, int32_t n);
static Value bif_Guard(Value *a, int32_t n);
static Value bif_Or(Value *a, int32_t n);
static Value bif_Exit(Value *a, int32_t n);
static Value bif_Log(Value *a, int32_t n);
static Value bif_Assert(Value *a, int32_t n);
static Value bif_Floor(Value *a, int32_t n);
static Value bif_Ceil(Value *a, int32_t n);
static Value bif_Round(Value *a, int32_t n);
static Value bif_Pow(Value *a, int32_t n);
static Value bif_Sqrt(Value *a, int32_t n);
static Value bif_Lines(Value *a, int32_t n);
static Value bif_Pad(Value *a, int32_t n);
static Value bif_Wc(Value *a, int32_t n);
static Value bif_Head(Value *a, int32_t n);
static Value bif_Argv(Value *a, int32_t n);
static Value bif_Env(Value *a, int32_t n);
static Value bif_Ok(Value *a, int32_t n);
static Value bif_Err(Value *a, int32_t n);
static Value bif_IsErr(Value *a, int32_t n);
static Value bif_Unwrap(Value *a, int32_t n);
static Value bif_Flt(Value *a, int32_t n);
static Value bif_Mp(Value *a, int32_t n);
static Value bif_Chunk(Value *a, int32_t n);
static Value bif_Clamp(Value *a, int32_t n);
static Value bif_SrtK(Value *a, int32_t n);
static Value bif_Read(Value *a, int32_t n);
static Value bif_Write(Value *a, int32_t n);
static Value bif_Exist(Value *a, int32_t n);
static Value bif_App(Value *a, int32_t n);
static Value bif_Conf(Value *a, int32_t n);
static Value bif_JsonP(Value *a, int32_t n);
static Value bif_JsonS(Value *a, int32_t n);
static Value bif_Now(Value *a, int32_t n);
static Value bif_FmtTime(Value *a, int32_t n);
static Value bif_Since(Value *a, int32_t n);
static Value bif_Match(Value *a, int32_t n);
static Value bif_Go(Value *a, int32_t n);
static Value bif_Wait(Value *a, int32_t n);
static Value bif_Sleep(Value *a, int32_t n);
static Value bif_Chan(Value *a, int32_t n);
static Value bif_Put(Value *a, int32_t n);
static Value bif_Take(Value *a, int32_t n);
static Value bif_Par(Value *a, int32_t n);

enum {
    BIF_O = 1, BIF_Z, BIF_P, BIF_G, BIF_S, BIF_C, BIF_Rg, BIF_Sp, BIF_J,
    BIF_K, BIF_Vls, BIF_H, BIF_D, BIF_Y, BIF_Iv, BIF_Fv, BIF_Sv, BIF_Bv,
    BIF_Sm, BIF_Mn, BIF_Mx, BIF_Ab, BIF_Rv, BIF_Cn, BIF_Fd, BIF_Sl,
    BIF_Od, BIF_Ch, BIF_Srt, BIF_Uniq, BIF_Flatten, BIF_Enum, BIF_Zip,
    BIF_Starts, BIF_Ends, BIF_Trim, BIF_Upr, BIF_Lwr, BIF_Rep,
    BIF_Fmt, BIF_Guard, BIF_Or, BIF_Exit, BIF_Log, BIF_Assert,
    BIF_Floor, BIF_Ceil, BIF_Round, BIF_Pow, BIF_Sqrt,
    BIF_Lines, BIF_Pad, BIF_Wc, BIF_Head, BIF_Argv, BIF_Env,
    BIF_Ok, BIF_Err, BIF_IsErr, BIF_Unwrap,
    BIF_Flt, BIF_Mp, BIF_Chunk, BIF_Clamp,
    BIF_SrtK, BIF_Read, BIF_Write, BIF_Exist, BIF_App,
    BIF_JsonP, BIF_JsonS, BIF_Now, BIF_FmtTime, BIF_Since, BIF_Match,
    BIF_Go, BIF_Wait, BIF_Sleep, BIF_Chan, BIF_Put, BIF_Take, BIF_Par,
    BIF_Conf
};

typedef struct { const char *name; int32_t id; BifFn fn; } BifDef;

static const BifDef BIFS[] = {
    {"O", BIF_O, bif_O}, {"print", BIF_O, bif_O},
    {"Z", BIF_Z, bif_Z}, {"len", BIF_Z, bif_Z},
    {"P", BIF_P, bif_P}, {"push", BIF_P, bif_P},
    {"G", BIF_G, bif_G}, {"get", BIF_G, bif_G},
    {"S", BIF_S, bif_S}, {"set", BIF_S, bif_S},
    {"C", BIF_C, bif_C}, {"concat", BIF_C, bif_C},
    {"Rg", BIF_Rg, bif_Rg}, {"range", BIF_Rg, bif_Rg},
    {"Sp", BIF_Sp, bif_Sp}, {"split", BIF_Sp, bif_Sp},
    {"J", BIF_J, bif_J}, {"join", BIF_J, bif_J},
    {"K", BIF_K, bif_K}, {"keys", BIF_K, bif_K},
    {"Vls", BIF_Vls, bif_Vls}, {"values", BIF_Vls, bif_Vls},
    {"H", BIF_H, bif_H}, {"has", BIF_H, bif_H},
    {"D", BIF_D, bif_D}, {"del", BIF_D, bif_D},
    {"Y", BIF_Y, bif_Y}, {"type", BIF_Y, bif_Y},
    {"Iv", BIF_Iv, bif_Iv}, {"int", BIF_Iv, bif_Iv},
    {"Fv", BIF_Fv, bif_Fv}, {"float", BIF_Fv, bif_Fv},
    {"Sv", BIF_Sv, bif_Sv}, {"str", BIF_Sv, bif_Sv},
    {"Bv", BIF_Bv, bif_Bv}, {"bool", BIF_Bv, bif_Bv},
    {"Sm", BIF_Sm, bif_Sm}, {"sum", BIF_Sm, bif_Sm},
    {"Mn", BIF_Mn, bif_Mn}, {"min", BIF_Mn, bif_Mn},
    {"Mx", BIF_Mx, bif_Mx}, {"max", BIF_Mx, bif_Mx},
    {"Ab", BIF_Ab, bif_Ab}, {"abs", BIF_Ab, bif_Ab},
    {"Rv", BIF_Rv, bif_Rv}, {"Rev", BIF_Rv, bif_Rv}, {"rev", BIF_Rv, bif_Rv},
    {"Cn", BIF_Cn, bif_Cn}, {"contains", BIF_Cn, bif_Cn},
    {"Fd", BIF_Fd, bif_Fd}, {"find", BIF_Fd, bif_Fd},
    {"Sl", BIF_Sl, bif_Sl}, {"slice", BIF_Sl, bif_Sl},
    {"Od", BIF_Od, bif_Od}, {"ord", BIF_Od, bif_Od},
    {"Ch", BIF_Ch, bif_Ch}, {"chr", BIF_Ch, bif_Ch},
    {"Srt", BIF_Srt, bif_Srt}, {"sort", BIF_Srt, bif_Srt},
    {"Uniq", BIF_Uniq, bif_Uniq}, {"uniq", BIF_Uniq, bif_Uniq},
    {"Flatten", BIF_Flatten, bif_Flatten}, {"flatten", BIF_Flatten, bif_Flatten},
    {"Enum", BIF_Enum, bif_Enum}, {"enumerate", BIF_Enum, bif_Enum},
    {"Zip", BIF_Zip, bif_Zip}, {"zip", BIF_Zip, bif_Zip},
    {"Starts", BIF_Starts, bif_Starts}, {"starts", BIF_Starts, bif_Starts},
    {"Ends", BIF_Ends, bif_Ends}, {"ends", BIF_Ends, bif_Ends},
    {"Trim", BIF_Trim, bif_Trim}, {"trim", BIF_Trim, bif_Trim},
    {"Upr", BIF_Upr, bif_Upr}, {"upper", BIF_Upr, bif_Upr},
    {"Lwr", BIF_Lwr, bif_Lwr}, {"lower", BIF_Lwr, bif_Lwr},
    {"Rep", BIF_Rep, bif_Rep}, {"replace", BIF_Rep, bif_Rep},
    {"Fmt", BIF_Fmt, bif_Fmt},
    {"Guard", BIF_Guard, bif_Guard},
    {"Or", BIF_Or, bif_Or},
    {"Exit", BIF_Exit, bif_Exit}, {"exit", BIF_Exit, bif_Exit},
    {"Log", BIF_Log, bif_Log},
    {"Assert", BIF_Assert, bif_Assert}, {"assert", BIF_Assert, bif_Assert},
    {"Floor", BIF_Floor, bif_Floor}, {"floor", BIF_Floor, bif_Floor},
    {"Ceil", BIF_Ceil, bif_Ceil}, {"ceil", BIF_Ceil, bif_Ceil},
    {"Round", BIF_Round, bif_Round}, {"round", BIF_Round, bif_Round},
    {"Pow", BIF_Pow, bif_Pow}, {"pow", BIF_Pow, bif_Pow},
    {"Sqrt", BIF_Sqrt, bif_Sqrt}, {"sqrt", BIF_Sqrt, bif_Sqrt},
    {"Lines", BIF_Lines, bif_Lines},
    {"Pad", BIF_Pad, bif_Pad},
    {"Wc", BIF_Wc, bif_Wc},
    {"Head", BIF_Head, bif_Head},
    {"Argv", BIF_Argv, bif_Argv}, {"argv", BIF_Argv, bif_Argv},
    {"Env", BIF_Env, bif_Env}, {"env", BIF_Env, bif_Env},
    {"Ok", BIF_Ok, bif_Ok},
    {"Err", BIF_Err, bif_Err},
    {"IsErr", BIF_IsErr, bif_IsErr},
    {"Unwrap", BIF_Unwrap, bif_Unwrap},
    {"Flt", BIF_Flt, bif_Flt}, {"filter", BIF_Flt, bif_Flt},
    {"Mp", BIF_Mp, bif_Mp}, {"map", BIF_Mp, bif_Mp},
    {"Chunk", BIF_Chunk, bif_Chunk}, {"chunk", BIF_Chunk, bif_Chunk},
    {"Clamp", BIF_Clamp, bif_Clamp}, {"clamp", BIF_Clamp, bif_Clamp},
    {"SrtK", BIF_SrtK, bif_SrtK}, {"sortBy", BIF_SrtK, bif_SrtK},
    {"Read", BIF_Read, bif_Read},
    {"Write", BIF_Write, bif_Write},
    {"Exist", BIF_Exist, bif_Exist},
    {"App", BIF_App, bif_App},
    {"Conf", BIF_Conf, bif_Conf},
    {"JsonP", BIF_JsonP, bif_JsonP},
    {"JsonS", BIF_JsonS, bif_JsonS},
    {"Now", BIF_Now, bif_Now},
    {"FmtTime", BIF_FmtTime, bif_FmtTime},
    {"Since", BIF_Since, bif_Since},
    {"Match", BIF_Match, bif_Match},
    {"Go", BIF_Go, bif_Go}, {"go", BIF_Go, bif_Go},
    {"Wait", BIF_Wait, bif_Wait}, {"wait", BIF_Wait, bif_Wait},
    {"Sleep", BIF_Sleep, bif_Sleep}, {"sleep", BIF_Sleep, bif_Sleep},
    {"Chan", BIF_Chan, bif_Chan},
    {"Put", BIF_Put, bif_Put},
    {"Take", BIF_Take, bif_Take},
    {"Par", BIF_Par, bif_Par},
    {NULL, 0, NULL}
};

static BifFn bif_fn(int32_t id) {
    for (int i = 0; BIFS[i].name; i++)
        if (BIFS[i].id == id) return BIFS[i].fn;
    return NULL;
}

static int bif_lookup(const char *name, Value *out) {
    for (int i = 0; BIFS[i].name; i++) {
        if (strcmp(BIFS[i].name, name) == 0) {
            out->t = VT_BIF;
            out->u.bif = BIFS[i].id;
            out->pad = 0;
            return 1;
        }
    }
    return 0;
}

/* ---- errors ---- */
static void ft_error(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(g_errmsg, sizeof(g_errmsg), fmt, ap);
    va_end(ap);
    if (g_guard && g_guard->active) {
        longjmp(g_guard->env, 1);
    }
    /* Match the Python VM CLI form `ft error: line:col: msg`.
       Innermost synced position wins; fall back to the current instruction's
       own position (mirrors FTError.locate(cur_line or lines[pc-1], ...)). */
    int line = g_err_line ? g_err_line : g_cur_ins_line;
    int col  = g_err_col  ? g_err_col  : g_cur_ins_col;
    if (line)
        fprintf(stderr, "ft error: %d:%d: %s\n", line, col, g_errmsg);
    else
        fprintf(stderr, "ft error: %s\n", g_errmsg);
    exit(1);
}

/* ---- equality (ft_eq) ---- */
static int ft_eq(Value a, Value b) {
    /* bool is type-strict */
    if (a.t == VT_BOL || b.t == VT_BOL)
        return a.t == VT_BOL && b.t == VT_BOL && a.u.b == b.u.b;
    if ((a.t == VT_INT || a.t == VT_FLT) && (b.t == VT_INT || b.t == VT_FLT)) {
        double x = (a.t == VT_INT) ? (double)a.u.i : a.u.d;
        double y = (b.t == VT_INT) ? (double)b.u.i : b.u.d;
        return x == y;
    }
    if (a.t == VT_NUL || b.t == VT_NUL)
        return a.t == VT_NUL && b.t == VT_NUL;
    if (a.t == VT_STR || b.t == VT_STR) {
        if (a.t != VT_STR || b.t != VT_STR) return 0;
        return a.u.s->n == b.u.s->n && memcmp(a.u.s->b, b.u.s->b, (size_t)a.u.s->n) == 0;
    }
    if (a.t == VT_LST || b.t == VT_LST) {
        if (a.t != VT_LST || b.t != VT_LST) return 0;
        if (a.u.l->n != b.u.l->n) return 0;
        for (int64_t i = 0; i < a.u.l->n; i++)
            if (!ft_eq(a.u.l->it[i], b.u.l->it[i])) return 0;
        return 1;
    }
    if (a.t == VT_MAP && b.t == VT_MAP) {
        if (a.u.m->n != b.u.m->n) return 0;
        for (int64_t i = 0; i < a.u.m->n; i++) {
            int64_t j = map_find(b.u.m, a.u.m->ks[i]);
            if (j < 0) return 0;
            if (!ft_eq(a.u.m->vs[i], b.u.m->vs[j])) return 0;
        }
        return 1;
    }
    if (a.t == VT_REC || b.t == VT_REC) {
        if (a.t != VT_REC || b.t != VT_REC) return 0;
        if (strcmp(a.u.r->type_name, b.u.r->type_name) != 0) return 0;
        if (a.u.r->n != b.u.r->n) return 0;
        /* field-wise by name */
        for (int64_t i = 0; i < a.u.r->n; i++) {
            const char *fn = a.u.r->fn[i];
            Value *av = &a.u.r->fv[i];
            Value *bv = NULL;
            for (int64_t j = 0; j < b.u.r->n; j++) {
                if (strcmp(b.u.r->fn[j], fn) == 0) { bv = &b.u.r->fv[j]; break; }
            }
            if (!bv || !ft_eq(*av, *bv)) return 0;
        }
        return 1;
    }
    if (a.t == VT_FUN && b.t == VT_FUN)
        return a.u.f == b.u.f;
    if (a.t == VT_TASK && b.t == VT_TASK)
        return a.u.task == b.u.task;
    if (a.t == VT_CHAN && b.t == VT_CHAN)
        return a.u.chan == b.u.chan;
    return 0;
}

/* ---- truthiness ---- */
static int ft_truthy(Value v) {
    switch (v.t) {
    case VT_NUL: return 0;
    case VT_BOL: return v.u.b != 0;
    case VT_INT: return v.u.i != 0;
    case VT_FLT: return v.u.d != 0.0;
    case VT_STR: return v.u.s->n != 0;
    case VT_LST: return v.u.l->n != 0;
    case VT_MAP: return v.u.m->n != 0;
    default: return 1;
    }
}

/* ---- to_str ---- */
static int64_t utf8_len(const char *s, int64_t n) {
    int64_t c = 0;
    for (int64_t i = 0; i < n; i++)
        if ((unsigned char)s[i] < 0x80 || ((unsigned char)s[i] & 0xC0) != 0x80)
            c++;
    return c;
}

static void sb_append(char **buf, int64_t *n, int64_t *cap, const char *s, int64_t sn) {
    if (*n + sn + 1 > *cap) {
        int64_t nc = (*cap) ? *cap : 32;
        while (nc < *n + sn + 1) nc *= 2;
        *buf = (char *)xrealloc(*buf, (size_t)nc);
        *cap = nc;
    }
    memcpy(*buf + *n, s, (size_t)sn);
    *n += sn;
    (*buf)[*n] = 0;
}

static void sb_append_cstr(char **buf, int64_t *n, int64_t *cap, const char *s) {
    sb_append(buf, n, cap, s, (int64_t)strlen(s));
}

static void sb_append_flt(char **buf, int64_t *n, int64_t *cap, double d) {
    char tmp[64];
    /* match Python str(): nan / inf / -inf (never reach the int cast below) */
    if (isnan(d)) { sb_append_cstr(buf, n, cap, "nan"); return; }
    if (isinf(d)) {
        sb_append_cstr(buf, n, cap, d > 0 ? "inf" : "-inf");
        return;
    }
    if (d == floor(d)) {
        /* integral float prints like str(int(v)) in Python */
        if (d >= -9007199254740992.0 && d <= 9007199254740992.0)
            snprintf(tmp, sizeof(tmp), "%lld", (long long)(int64_t)d);
        else
            snprintf(tmp, sizeof(tmp), "%.0f", d);
    } else {
        /* shortest representation that round-trips (Python repr) */
        for (int prec = 15; prec <= 17; prec++) {
            snprintf(tmp, sizeof(tmp), "%.*g", prec, d);
            if (strtod(tmp, NULL) == d) break;
        }
    }
    sb_append_cstr(buf, n, cap, tmp);
}

static void to_str_rec(Value x, char **buf, int64_t *n, int64_t *cap);

static void to_str_rec(Value x, char **buf, int64_t *n, int64_t *cap) {
    char tmp[32];
    switch (x.t) {
    case VT_NUL:
        sb_append_cstr(buf, n, cap, "null");
        break;
    case VT_BOL:
        sb_append_cstr(buf, n, cap, x.u.b ? "true" : "false");
        break;
    case VT_INT:
        snprintf(tmp, sizeof(tmp), "%lld", (long long)x.u.i);
        sb_append_cstr(buf, n, cap, tmp);
        break;
    case VT_FLT:
        sb_append_flt(buf, n, cap, x.u.d);
        break;
    case VT_STR:
        sb_append(buf, n, cap, x.u.s->b, x.u.s->n);
        break;
    case VT_LST: {
        sb_append_cstr(buf, n, cap, "[");
        for (int64_t i = 0; i < x.u.l->n; i++) {
            if (i) sb_append_cstr(buf, n, cap, ",");
            to_str_rec(x.u.l->it[i], buf, n, cap);
        }
        sb_append_cstr(buf, n, cap, "]");
        break;
    }
    case VT_MAP: {
        sb_append_cstr(buf, n, cap, "{");
        for (int64_t i = 0; i < x.u.m->n; i++) {
            if (i) sb_append_cstr(buf, n, cap, ",");
            to_str_rec(x.u.m->ks[i], buf, n, cap);
            sb_append_cstr(buf, n, cap, ":");
            to_str_rec(x.u.m->vs[i], buf, n, cap);
        }
        sb_append_cstr(buf, n, cap, "}");
        break;
    }
    case VT_REC: {
        sb_append_cstr(buf, n, cap, x.u.r->type_name);
        sb_append_cstr(buf, n, cap, "{");
        for (int64_t i = 0; i < x.u.r->n; i++) {
            if (i) sb_append_cstr(buf, n, cap, ",");
            sb_append_cstr(buf, n, cap, x.u.r->fn[i]);
            sb_append_cstr(buf, n, cap, ":");
            to_str_rec(x.u.r->fv[i], buf, n, cap);
        }
        sb_append_cstr(buf, n, cap, "}");
        break;
    }
    case VT_FUN:
        sb_append_cstr(buf, n, cap, "<fn>");
        break;
    case VT_BIF:
        sb_append_cstr(buf, n, cap, "<builtin>");
        break;
    case VT_TASK:
        sb_append_cstr(buf, n, cap, "<task>");
        break;
    case VT_CHAN:
        sb_append_cstr(buf, n, cap, "<chan>");
        break;
    default:
        sb_append_cstr(buf, n, cap, "?");
    }
}

static char *ft_to_str(Value x, int64_t *out_len) {
    char *buf = NULL;
    int64_t n = 0, cap = 0;
    to_str_rec(x, &buf, &n, &cap);
    if (!buf) {
        buf = (char *)xmalloc(1);
        buf[0] = 0;
        n = 0;
    }
    if (out_len) *out_len = n;
    return buf;
}

/* ---- numeric helpers (Python semantics) ---- */
static double as_num(Value v, const char *what) {
    if (v.t == VT_INT) return (double)v.u.i;
    if (v.t == VT_FLT) return v.u.d;
    ft_error("not a number: %s", what);
    return 0;
}

static int64_t as_int(Value v) {
    if (v.t == VT_INT) return v.u.i;
    if (v.t == VT_FLT) return (int64_t)v.u.d;
    ft_error("not a number");
    return 0;
}

/* list/str sequence index: int or bool only (VM: float index is
   "not indexable"; bool follows Python list[True]==list[1]). */
static int seq_index(Value ix, int64_t *out) {
    if (ix.t == VT_INT) { *out = ix.u.i; return 1; }
    if (ix.t == VT_BOL) { *out = ix.u.b ? 1 : 0; return 1; }
    return 0;
}

/* Rg argument coercion: int / bool / finite float (trunc) / integer string
   (VM int(); JS FT_range cv; C try_int_trunc). Returns 0 on failure. */
static int rg_to_int(Value v, int64_t *out) {
    if (v.t == VT_INT) { *out = v.u.i; return 1; }
    if (v.t == VT_BOL) { *out = v.u.b ? 1 : 0; return 1; }
    if (v.t == VT_FLT) {
        double f = v.u.d;
        if (!(f >= -9.22e18 && f < 9.22e18)) return 0;
        *out = (int64_t)f;
        return 1;
    }
    if (v.t == VT_STR) {
        const char *p = (const char *)v.u.s->b;
        int64_t n = v.u.s->n;
        int64_t i = 0, sign = 1, val = 0, digits = 0;
        while (i < n && (p[i] == ' ' || p[i] == '\t' || p[i] == '\n' || p[i] == '\r')) i++;
        if (i < n && (p[i] == '+' || p[i] == '-')) { sign = (p[i] == '-') ? -1 : 1; i++; }
        while (i < n && p[i] >= '0' && p[i] <= '9') {
            val = val * 10 + (p[i] - '0');
            i++; digits++;
        }
        while (i < n && (p[i] == ' ' || p[i] == '\t' || p[i] == '\n' || p[i] == '\r')) i++;
        if (!digits || i != n) return 0;
        *out = sign * val;
        return 1;
    }
    return 0;
}

/* Python floor-div for ints */
static int64_t floordiv_i(int64_t a, int64_t b) {
    if (b == 0) ft_error("div0");
    /* C99 truncates toward zero; Python floors */
    int64_t q = a / b;
    if ((a % b != 0) && ((a < 0) != (b < 0))) q--;
    return q;
}

/* Python modulo for ints (sign of divisor) */
static int64_t mod_i(int64_t a, int64_t b) {
    if (b == 0) ft_error("mod0");
    int64_t r = a % b;
    if (r != 0 && ((r < 0) != (b < 0))) r += b;
    return r;
}

static double floordiv_d(double a, double b) {
    if (b == 0.0) ft_error("div0");
    return floor(a / b);
}

static double mod_d(double a, double b) {
    if (b == 0.0) ft_error("mod0");
    double r = fmod(a, b);
    if (r != 0.0 && ((r < 0.0) != (b < 0.0))) r += b;
    return r;
}

static int cmp_values(Value a, Value b, int *ok) {
    *ok = 1;
    /* numbers */
    if ((a.t == VT_INT || a.t == VT_FLT || a.t == VT_BOL) &&
        (b.t == VT_INT || b.t == VT_FLT || b.t == VT_BOL)) {
        /* bools compare as 0/1 for ordering (Python) */
        double x = (a.t == VT_INT) ? (double)a.u.i : (a.t == VT_FLT) ? a.u.d : (double)a.u.b;
        double y = (b.t == VT_INT) ? (double)b.u.i : (b.t == VT_FLT) ? b.u.d : (double)b.u.b;
        if (x < y) return -1;
        if (x > y) return 1;
        return 0;
    }
    if (a.t == VT_STR && b.t == VT_STR) {
        int64_t n = a.u.s->n < b.u.s->n ? a.u.s->n : b.u.s->n;
        int c = memcmp(a.u.s->b, b.u.s->b, (size_t)n);
        if (c) return c < 0 ? -1 : 1;
        if (a.u.s->n < b.u.s->n) return -1;
        if (a.u.s->n > b.u.s->n) return 1;
        return 0;
    }
    if (a.t == VT_LST && b.t == VT_LST) {
        /* lexicographic, mirroring Python list < : equality first so equal
           map/record/null elements don't die; first unequal pair orders */
        int64_t n = a.u.l->n < b.u.l->n ? a.u.l->n : b.u.l->n;
        for (int64_t i = 0; i < n; i++) {
            Value xi = a.u.l->it[i], yi = b.u.l->it[i];
            if (ft_eq(xi, yi)) continue;
            int ok2 = 1;
            int c = cmp_values(xi, yi, &ok2);
            /* cross-type numerics (1 vs true, 1 vs 1.0) order equal here
               while ft_eq says unequal — Python == treats them equal */
            if (!ok2) { *ok = 0; return 0; }
            if (c) return c;
        }
        if (a.u.l->n < b.u.l->n) return -1;
        if (a.u.l->n > b.u.l->n) return 1;
        return 0;
    }
    *ok = 0;
    return 0;
}

/* ---- stack ---- */
static void push(Value v) {
    if (g_sp >= STACK_MAX) ft_error("stack overflow");
    g_stack[g_sp++] = v;
}

static Value pop(void) {
    if (g_sp <= 0) ft_error("stack underflow");
    return g_stack[--g_sp];
}

static Value peek(void) {
    if (g_sp <= 0) ft_error("stack underflow");
    return g_stack[g_sp - 1];
}

/* ---- index / field ---- */
static Value index_get(Value obj, Value ix) {
    if (obj.t == VT_MAP) {
        int64_t i = map_find(obj.u.m, ix);
        if (i < 0) ft_error("index get: key not found");
        return obj.u.m->vs[i];
    }
    if (obj.t == VT_LST) {
        int64_t i;
        if (!seq_index(ix, &i)) ft_error("index get: not indexable");
        if (i < 0) i += obj.u.l->n;
        if (i < 0 || i >= obj.u.l->n) ft_error("index get: out of range");
        return obj.u.l->it[i];
    }
    if (obj.t == VT_STR) {
        int64_t i;
        if (!seq_index(ix, &i)) ft_error("index get: not indexable");
        int64_t clen = utf8_len(obj.u.s->b, obj.u.s->n);
        if (i < 0) i += clen;
        if (i < 0 || i >= clen) ft_error("index get: out of range");
        int64_t ci = 0;
        for (int64_t p = 0; p < obj.u.s->n; ) {
            unsigned char c0 = (unsigned char)obj.u.s->b[p];
            int64_t adv = 1;
            if (c0 < 0x80) adv = 1;
            else if ((c0 & 0xE0) == 0xC0) adv = 2;
            else if ((c0 & 0xF0) == 0xE0) adv = 3;
            else if ((c0 & 0xF8) == 0xF0) adv = 4;
            if (ci == i) return make_str(obj.u.s->b + p, adv);
            p += adv;
            ci++;
        }
        ft_error("index get: out of range");
    }
    ft_error("index get: not indexable");
    return make_null();
}

static void index_set(Value obj, Value ix, Value val) {
    if (obj.t == VT_MAP) {
        map_set(obj.u.m, ix, val);
        return;
    }
    if (obj.t == VT_LST) {
        int64_t i;
        if (!seq_index(ix, &i)) ft_error("index set: not assignable");
        if (i < 0) i += obj.u.l->n;
        if (i < 0 || i >= obj.u.l->n) ft_error("index set: out of range");
        obj.u.l->it[i] = val;
        return;
    }
    ft_error("index set: not assignable");
}

static Value field_get(Value obj, const char *name) {
    if (obj.t == VT_REC) {
        for (int64_t i = 0; i < obj.u.r->n; i++) {
            if (strcmp(obj.u.r->fn[i], name) == 0) return obj.u.r->fv[i];
        }
        ft_error("no field %s", name);
    }
    if (obj.t == VT_MAP) {
        Value k = make_str_cstr(name);
        int64_t i = map_find(obj.u.m, k);
        return i < 0 ? make_null() : obj.u.m->vs[i];
    }
    ft_error("field on non-record");
    return make_null();
}

/* ---- binop / unop ---- */
static Value binop(int32_t code, Value a, Value b) {
    /* fast path: both pure ints */
    if (a.t == VT_INT && b.t == VT_INT) {
        int64_t x = a.u.i, y = b.u.i;
        switch (code) {
        case B_ADD: return make_int(x + y);
        case B_SUB: return make_int(x - y);
        case B_MUL: return make_int(x * y);
        case B_DIV: return make_int(floordiv_i(x, y));
        case B_MOD: return make_int(mod_i(x, y));
        case B_EQ:  return make_bool(x == y);
        case B_NE:  return make_bool(x != y);
        case B_LT:  return make_bool(x < y);
        case B_GT:  return make_bool(x > y);
        case B_LE:  return make_bool(x <= y);
        case B_GE:  return make_bool(x >= y);
        default: break;
        }
    }
    switch (code) {
    case B_ADD:
        if (a.t == VT_STR || b.t == VT_STR) {
            int64_t la, lb;
            char *sa = ft_to_str(a, &la);
            char *sb = ft_to_str(b, &lb);
            Value r = make_str(NULL, la + lb);
            memcpy(r.u.s->b, sa, (size_t)la);
            memcpy(r.u.s->b + la, sb, (size_t)lb);
            free(sa); free(sb);
            return r;
        }
        if (a.t == VT_LST && b.t == VT_LST) {
            Value r = make_list(a.u.l->n + b.u.l->n);
            for (int64_t i = 0; i < a.u.l->n; i++) list_push(r.u.l, a.u.l->it[i]);
            for (int64_t i = 0; i < b.u.l->n; i++) list_push(r.u.l, b.u.l->it[i]);
            return r;
        }
        if (a.t == VT_INT && b.t == VT_INT) return make_int(a.u.i + b.u.i);
        return make_flt(as_num(a, "+") + as_num(b, "+"));
    case B_SUB:
        if (a.t == VT_INT && b.t == VT_INT) return make_int(a.u.i - b.u.i);
        return make_flt(as_num(a, "-") - as_num(b, "-"));
    case B_MUL:
        if (a.t == VT_INT && b.t == VT_INT) return make_int(a.u.i * b.u.i);
        return make_flt(as_num(a, "*") * as_num(b, "*"));
    case B_DIV: {
        if (a.t == VT_INT && b.t == VT_INT) return make_int(floordiv_i(a.u.i, b.u.i));
        /* bools and mixed: true division (bools rejected by as_num) */
        if (a.t == VT_BOL || b.t == VT_BOL) ft_error("not a number");
        double y = as_num(b, "/");
        if (y == 0.0) ft_error("div0");
        return make_flt(as_num(a, "/") / y);
    }
    case B_MOD: {
        if (a.t == VT_INT && b.t == VT_INT) return make_int(mod_i(a.u.i, b.u.i));
        if (a.t == VT_BOL || b.t == VT_BOL) ft_error("not a number");
        if (a.t == VT_INT && b.t == VT_INT) return make_int(mod_i(a.u.i, b.u.i));
        if ((a.t == VT_INT || a.t == VT_FLT) && (b.t == VT_INT || b.t == VT_FLT)) {
            double x = (a.t == VT_INT) ? (double)a.u.i : a.u.d;
            double y = (b.t == VT_INT) ? (double)b.u.i : b.u.d;
            return make_flt(mod_d(x, y));
        }
        ft_error("not a number");
        break;
    }
    case B_EQ: return make_bool(ft_eq(a, b));
    case B_NE: return make_bool(!ft_eq(a, b));
    case B_LT: case B_GT: case B_LE: case B_GE: {
        int ok = 0;
        int c = cmp_values(a, b, &ok);
        if (!ok) ft_error("cannot compare");
        if (code == B_LT) return make_bool(c < 0);
        if (code == B_GT) return make_bool(c > 0);
        if (code == B_LE) return make_bool(c <= 0);
        return make_bool(c >= 0);
    }
    /* deciding-operand semantics (VM/Python and/or); unreachable from the
       current compiler (jump-lowered) but kept aligned as a safety net */
    case B_AND: return ft_truthy(a) ? b : a;
    case B_OR:  return ft_truthy(a) ? a : b;
    case B_IN: {
        if (b.t == VT_STR) {
            int64_t la;
            char *sa = ft_to_str(a, &la);
            int found = 0;
            if (la <= b.u.s->n) {
                for (int64_t i = 0; i + la <= b.u.s->n; i++) {
                    if (memcmp(b.u.s->b + i, sa, (size_t)la) == 0) { found = 1; break; }
                }
            }
            free(sa);
            return make_bool(found);
        }
        if (b.t == VT_LST) {
            for (int64_t i = 0; i < b.u.l->n; i++)
                if (ft_eq(a, b.u.l->it[i])) return make_bool(1);
            return make_bool(0);
        }
        if (b.t == VT_MAP) {
            for (int64_t i = 0; i < b.u.m->n; i++)
                if (ft_eq(a, b.u.m->ks[i])) return make_bool(1);
            return make_bool(0);
        }
        ft_error("in: right operand not a list/string/map");
        break;
    }
    default:
        ft_error("bad op");
    }
    return make_null();
}

static Value unop(int32_t code, Value a) {
    if (code == U_NEG) {
        if (a.t == VT_INT) return make_int(-a.u.i);
        return make_flt(-as_num(a, "-"));
    }
    if (code == U_NOT) return make_bool(!ft_truthy(a));
    ft_error("bad unop");
    return make_null();
}

/* ---- calls ---- */
static Value call_value(Value fn, Value *args, int32_t argc) {
    if (fn.t == VT_FUN) {
        const Proto *p = &g_mod->protos[fn.u.f->proto_idx];
        if (argc != p->nparams)
            ft_error("%s expects %d args, got %d", p->name, (int)p->nparams, (int)argc);
        if (g_depth >= MAX_DEPTH)
            ft_error("recursion limit: %d", MAX_DEPTH);
        Frame *parent = fn.u.f->closure ? fn.u.f->closure : g_globals;
        Frame *nf = frame_acquire(parent);
        for (int32_t i = 0; i < argc; i++)
            frame_define(nf, p->params[i], args[i]);
        g_depth++;
        Value r = exec_proto(p, nf);
        g_depth--;
        frame_release(nf);
        return r;
    }
    if (fn.t == VT_BIF) {
        BifFn f = bif_fn(fn.u.bif);
        if (!f) ft_error("bad builtin");
        return f(args, argc);
    }
    ft_error("not callable");
    return make_null();
}

/* ---- iterator state (per-call, stack of iterators) ---- */
typedef struct {
    Value  *items;   /* materialized sequence */
    int64_t n, i;
} Iter;

#define ITER_MAX 64
static FT_TLS Iter g_iters[ITER_MAX];
static FT_TLS int  g_iter_sp;

static void iter_new(Value it) {
    if (g_iter_sp >= ITER_MAX) ft_error("too many nested iterators");
    Iter *I = &g_iters[g_iter_sp];
    if (it.t == VT_LST) {
        I->n = it.u.l->n;
        I->items = (Value *)xmalloc(sizeof(Value) * (size_t)(I->n ? I->n : 1));
        for (int64_t i = 0; i < I->n; i++) I->items[i] = it.u.l->it[i];
    } else if (it.t == VT_MAP) {
        I->n = it.u.m->n;
        I->items = (Value *)xmalloc(sizeof(Value) * (size_t)(I->n ? I->n : 1));
        for (int64_t i = 0; i < I->n; i++) {
            Value pair = make_list(2);
            list_push(pair.u.l, it.u.m->ks[i]);
            list_push(pair.u.l, it.u.m->vs[i]);
            I->items[i] = pair;
        }
    } else if (it.t == VT_STR) {
        /* iterate characters (UTF-8 code points) */
        int64_t nch = utf8_len(it.u.s->b, it.u.s->n);
        I->n = nch;
        I->items = (Value *)xmalloc(sizeof(Value) * (size_t)(nch ? nch : 1));
        int64_t ci = 0;
        for (int64_t p = 0; p < it.u.s->n; ) {
            unsigned char c0 = (unsigned char)it.u.s->b[p];
            int64_t adv = 1;
            if (c0 < 0x80) adv = 1;
            else if ((c0 & 0xE0) == 0xC0) adv = 2;
            else if ((c0 & 0xF0) == 0xE0) adv = 3;
            else if ((c0 & 0xF8) == 0xF0) adv = 4;
            I->items[ci++] = make_str(it.u.s->b + p, adv);
            p += adv;
        }
    } else {
        ft_error("not iterable");
    }
    I->i = 0;
    g_iter_sp++;
}

/* ---- execute ---- */
static Value exec_proto(const Proto *p, Frame *frame) {
    const Ins *code = p->code;
    int32_t ncode = p->ncode;
    int32_t pc = 0;
    Value result = make_null();

    while (pc < ncode) {
        const Ins *ins = &code[pc++];
        /* Track source positions for error reporting. Pure stack loads
           (LOAD_CONST/LOAD_NAME/POP/DUP) do not advance the synced position,
           mirroring ft/vm.py so line:col matches the Python VM exactly. */
        {
            int32_t ix = pc - 1;
            int ln = (p->lines && ix < ncode) ? p->lines[ix] : 0;
            int cl = (p->cols  && ix < ncode) ? p->cols[ix]  : 0;
            g_cur_ins_line = ln;
            g_cur_ins_col  = cl;
            if (ins->op != OP_LOAD_CONST && ins->op != OP_LOAD_NAME
                && ins->op != OP_POP && ins->op != OP_DUP) {
                g_err_line = ln;
                g_err_col  = cl;
            }
        }
        switch (ins->op) {
        case OP_LOAD_CONST: {
            const Const *c = &p->consts[ins->a0];
            Value v;
            switch (c->k) {
            case C_NUL: v = make_null(); break;
            case C_BOL: v = make_bool((int)c->i); break;
            case C_INT: v = make_int(c->i); break;
            case C_FLT: v = make_flt(c->d); break;
            case C_STR: v = make_str(c->s, (int64_t)strlen(c->s)); break;
            default: v = make_null(); break;
            }
            push(v);
            break;
        }
        case OP_LOAD_NAME: {
            const char *nm = p->names[ins->a0];
            Value v;
            if (frame_get(frame, nm, &v)) {
                push(v);
            } else if (bif_lookup(nm, &v)) {
                push(v);
            } else {
                /* named protos pre-bound in globals */
                ft_error("undefined name '%s'", nm);
            }
            break;
        }
        case OP_STORE_NAME:
            frame_define(frame, p->names[ins->a0], pop());
            break;
        case OP_LOAD_INDEX: {
            Value ix = pop();
            Value obj = pop();
            push(index_get(obj, ix));
            break;
        }
        case OP_STORE_INDEX: {
            /* stack: value, idx1..idxn; a0 = name_idx, a1 = n */
            int32_t cnt = ins->a1;
            Value idxs[16];
            if (cnt > 16) ft_error("too many indices");
            for (int32_t i = cnt - 1; i >= 0; i--) idxs[i] = pop();
            Value val = pop();
            const char *nm = p->names[ins->a0];
            Value obj;
            if (!frame_get(frame, nm, &obj))
                ft_error("undefined name '%s'", nm);
            for (int32_t i = 0; i < cnt - 1; i++)
                obj = index_get(obj, idxs[i]);
            index_set(obj, idxs[cnt - 1], val);
            break;
        }
        case OP_LOAD_FIELD: {
            Value obj = pop();
            push(field_get(obj, p->names[ins->a0]));
            break;
        }
        case OP_BINOP: {
            Value b = pop();
            Value a = pop();
            push(binop(ins->a0, a, b));
            break;
        }
        case OP_UNOP: {
            Value a = pop();
            push(unop(ins->a0, a));
            break;
        }
        case OP_CALL: {
            int32_t argc = ins->a0;
            Value args[32];
            if (argc > 32) ft_error("too many args");
            for (int32_t i = argc - 1; i >= 0; i--) args[i] = pop();
            Value fn = pop();
            push(call_value(fn, args, argc));
            break;
        }
        case OP_MAKE_LIST: {
            int32_t n = ins->a0;
            Value r = make_list(n);
            /* items are on stack in source order */
            for (int32_t i = 0; i < n; i++)
                r.u.l->it[i] = g_stack[g_sp - n + i];
            r.u.l->n = n;
            g_sp -= n;
            push(r);
            break;
        }
        case OP_MAKE_MAP: {
            int32_t n = ins->a0;
            Value m = make_map();
            /* stack: k0,v0,k1,v1,...,kn-1,vn-1 (source order) */
            for (int32_t i = 0; i < n; i++) {
                Value k = g_stack[g_sp - 2 * n + 2 * i];
                Value v = g_stack[g_sp - 2 * n + 2 * i + 1];
                map_set(m.u.m, k, v);
            }
            g_sp -= 2 * n;
            push(m);
            break;
        }
        case OP_MAKE_REC: {
            int32_t n = ins->a1;
            int32_t koff = ins->a2;
            Value r;
            FtRec *rec = (FtRec *)xmalloc(sizeof(FtRec));
            rec->type_name = p->names[ins->a0];
            rec->n = n;
            rec->fn = (const char **)xmalloc(sizeof(char *) * (size_t)(n ? n : 1));
            rec->fv = (Value *)xmalloc(sizeof(Value) * (size_t)(n ? n : 1));
            for (int32_t i = 0; i < n; i++) {
                rec->fn[i] = g_mod->rec_keys[koff + i];
                rec->fv[i] = g_stack[g_sp - n + i];
            }
            g_sp -= n;
            r.t = VT_REC;
            r.u.r = rec;
            r.pad = 0;
            push(r);
            break;
        }
        case OP_MAKE_LAMBDA:
        case OP_BUILD_FN: {
            FtFun *f = (FtFun *)xmalloc(sizeof(FtFun));
            f->proto_idx = ins->a0;
            f->closure = frame;
            frame->pinned = 1; /* closure keeps this frame alive: never pool */
            Value v;
            v.t = VT_FUN;
            v.u.f = f;
            v.pad = 0;
            push(v);
            break;
        }
        case OP_JUMP:
            pc = ins->a0;
            break;
        case OP_JUMP_IF_FALSE:
            if (!ft_truthy(pop())) pc = ins->a0;
            break;
        case OP_JUMP_IF_TRUE:
            if (ft_truthy(pop())) pc = ins->a0;
            break;
        case OP_RETURN: {
            result = pop();
            /* drop any open iterators owned by this frame? they are per-C-call.
               Python nests iters per exec_proto. We use a global stack — clean up
               any iters opened in this call by saving g_iter_sp. */
            return result;
        }
        case OP_POP:
            pop();
            break;
        case OP_DUP:
            push(peek());
            break;
        case OP_ITER_NEW:
            iter_new(pop());
            break;
        case OP_ITER_NEXT: {
            Iter *I = &g_iters[g_iter_sp - 1];
            if (I->i >= I->n) {
                free(I->items);
                g_iter_sp--;
                pc = ins->a0;
            } else {
                push(I->items[I->i++]);
            }
            break;
        }
        case OP_ITER_POP: {
            if (g_iter_sp > 0) {
                free(g_iters[g_iter_sp - 1].items);
                g_iter_sp--;
            }
            break;
        }
        default:
            ft_error("bad opcode %d", ins->op);
        }
    }
    if (g_sp > 0) result = pop();
    return result;
}

/* ---- builtins ---- */
static Value bif_O(Value *a, int32_t n) {
    if (n == 0) {
        print_lock();
        printf("\n");
        print_unlock();
    } else {
        int64_t len;
        char *s = ft_to_str(a[0], &len);
        print_lock();
        fwrite(s, 1, (size_t)len, stdout);
        fputc('\n', stdout);
        print_unlock();
        free(s);
    }
    return make_null();
}

static Value bif_Z(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_STR) return make_int(utf8_len(a[0].u.s->b, a[0].u.s->n));
    if (a[0].t == VT_LST) return make_int(a[0].u.l->n);
    if (a[0].t == VT_MAP) return make_int(a[0].u.m->n);
    ft_error("len: not a sequence");
    return make_null();
}

static Value bif_P(Value *a, int32_t n) {
    (void)n;
    if (a[0].t != VT_LST) ft_error("push: not a list");
    list_push(a[0].u.l, a[1]);
    return a[0];
}

static Value bif_G(Value *a, int32_t n) {
    Value dflt = (n >= 3) ? a[2] : make_null();
    if (a[0].t == VT_MAP) {
        int64_t i = map_find(a[0].u.m, a[1]);
        return i < 0 ? dflt : a[0].u.m->vs[i];
    }
    if (a[0].t == VT_LST) {
        if (a[1].t != VT_INT && a[1].t != VT_FLT) return dflt;
        int64_t i = as_int(a[1]);
        if (i < 0) i += a[0].u.l->n;
        if (i < 0 || i >= a[0].u.l->n) return dflt;
        return a[0].u.l->it[i];
    }
    return dflt;
}

static Value bif_S(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_MAP) { map_set(a[0].u.m, a[1], a[2]); return a[0]; }
    if (a[0].t == VT_LST) {
        int64_t i = as_int(a[1]);
        if (i < 0) i += a[0].u.l->n;
        if (i < 0 || i >= a[0].u.l->n) ft_error("set: out of range");
        a[0].u.l->it[i] = a[2];
        return a[0];
    }
    ft_error("set: not assignable");
    return make_null();
}

static Value bif_C(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_STR || a[1].t == VT_STR) {
        int64_t la, lb;
        char *sa = ft_to_str(a[0], &la);
        char *sb = ft_to_str(a[1], &lb);
        Value r = make_str(NULL, la + lb);
        memcpy(r.u.s->b, sa, (size_t)la);
        memcpy(r.u.s->b + la, sb, (size_t)lb);
        free(sa); free(sb);
        return r;
    }
    if (a[0].t == VT_LST && a[1].t == VT_LST) {
        Value r = make_list(a[0].u.l->n + a[1].u.l->n);
        for (int64_t i = 0; i < a[0].u.l->n; i++) list_push(r.u.l, a[0].u.l->it[i]);
        for (int64_t i = 0; i < a[1].u.l->n; i++) list_push(r.u.l, a[1].u.l->it[i]);
        return r;
    }
    ft_error("C: cannot concat");
    return make_null();
}

static Value bif_Rg(Value *a, int32_t n) {
    int64_t lo, hi;
    if (n == 1) { lo = 0; if (!rg_to_int(a[0], &hi)) ft_error("bad arguments for Rg"); }
    else {
        if (!rg_to_int(a[0], &lo) || !rg_to_int(a[1], &hi))
            ft_error("bad arguments for Rg");
    }
    Value r = make_list(hi > lo ? hi - lo : 0);
    for (int64_t i = lo; i < hi; i++) list_push(r.u.l, make_int(i));
    return r;
}

static Value bif_Sp(Value *a, int32_t n) {
    int64_t slen;
    char *s = ft_to_str(a[0], &slen);
    const char *sep = " ";
    int64_t seplen = 1;
    char *sepbuf = NULL;
    if (n >= 2) {
        sepbuf = ft_to_str(a[1], &seplen);
        sep = sepbuf;
    }
    Value r = make_list(4);
    if (seplen == 0) {
        /* split into chars */
        int64_t ci = 0;
        for (int64_t p = 0; p < slen; ) {
            unsigned char c0 = (unsigned char)s[p];
            int64_t adv = 1;
            if (c0 < 0x80) adv = 1;
            else if ((c0 & 0xE0) == 0xC0) adv = 2;
            else if ((c0 & 0xF0) == 0xE0) adv = 3;
            else if ((c0 & 0xF8) == 0xF0) adv = 4;
            list_push(r.u.l, make_str(s + p, adv));
            p += adv;
            ci++;
        }
    } else {
        int64_t start = 0;
        for (int64_t i = 0; i + seplen <= slen; ) {
            if (memcmp(s + i, sep, (size_t)seplen) == 0) {
                list_push(r.u.l, make_str(s + start, i - start));
                i += seplen;
                start = i;
            } else {
                i++;
            }
        }
        list_push(r.u.l, make_str(s + start, slen - start));
    }
    free(s);
    if (sepbuf) free(sepbuf);
    return r;
}

static Value bif_J(Value *a, int32_t n) {
    int64_t seplen = 0;
    char *sep = (n >= 2) ? ft_to_str(a[1], &seplen) : (char *)xmalloc(1);
    if (n < 2) { sep[0] = 0; seplen = 0; }
    if (a[0].t != VT_LST) ft_error("J: not a list");
    char *buf = NULL; int64_t ln = 0, cap = 0;
    for (int64_t i = 0; i < a[0].u.l->n; i++) {
        if (i) sb_append(&buf, &ln, &cap, sep, seplen);
        int64_t pl;
        char *ps = ft_to_str(a[0].u.l->it[i], &pl);
        sb_append(&buf, &ln, &cap, ps, pl);
        free(ps);
    }
    Value r = make_str(buf ? buf : "", ln);
    free(buf);
    free(sep);
    return r;
}

static Value bif_K(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_MAP) {
        Value r = make_list(a[0].u.m->n);
        for (int64_t i = 0; i < a[0].u.m->n; i++) list_push(r.u.l, a[0].u.m->ks[i]);
        return r;
    }
    ft_error("K: not a map");
    return make_null();
}

static Value bif_Vls(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_MAP) {
        Value r = make_list(a[0].u.m->n);
        for (int64_t i = 0; i < a[0].u.m->n; i++) list_push(r.u.l, a[0].u.m->vs[i]);
        return r;
    }
    ft_error("Vls: not a map");
    return make_null();
}

static Value bif_H(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_MAP) return make_bool(map_find(a[0].u.m, a[1]) >= 0);
    if (a[0].t == VT_LST) {
        for (int64_t i = 0; i < a[0].u.l->n; i++)
            if (ft_eq(a[1], a[0].u.l->it[i])) return make_bool(1);
        return make_bool(0);
    }
    if (a[0].t == VT_STR) {
        int64_t la;
        char *sa = ft_to_str(a[1], &la);
        int found = 0;
        if (la <= a[0].u.s->n) {
            for (int64_t i = 0; i + la <= a[0].u.s->n; i++)
                if (memcmp(a[0].u.s->b + i, sa, (size_t)la) == 0) { found = 1; break; }
        }
        free(sa);
        return make_bool(found);
    }
    return make_bool(0);
}

static Value bif_D(Value *a, int32_t n) {
    (void)n;
    if (a[0].t != VT_MAP) ft_error("D: not a map");
    int64_t i = map_find(a[0].u.m, a[1]);
    if (i >= 0) {
        for (int64_t j = i; j < a[0].u.m->n - 1; j++) {
            a[0].u.m->ks[j] = a[0].u.m->ks[j + 1];
            a[0].u.m->vs[j] = a[0].u.m->vs[j + 1];
        }
        a[0].u.m->n--;
    }
    return a[0];
}

static Value bif_Y(Value *a, int32_t n) {
    (void)n;
    switch (a[0].t) {
    case VT_BOL: return make_str_cstr("b");
    case VT_INT: return make_str_cstr("n");
    case VT_FLT: return make_str_cstr("f");
    case VT_STR: return make_str_cstr("s");
    case VT_LST: return make_str_cstr("l");
    case VT_MAP: return make_str_cstr("m");
    case VT_REC: return make_str_cstr(a[0].u.r->type_name);
    case VT_FUN: case VT_BIF: return make_str_cstr("F");
    case VT_TASK: return make_str_cstr("t");
    case VT_CHAN: return make_str_cstr("c");
    default: return make_str_cstr("u");
    }
}

static Value bif_Iv(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_BOL) return make_int(a[0].u.b);
    if (a[0].t == VT_INT) return make_int(a[0].u.i);
    if (a[0].t == VT_FLT) return make_int((int64_t)a[0].u.d);
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    /* trim */
    char *p = s;
    while (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') p++;
    char *end = p + strlen(p);
    while (end > p && (end[-1] == ' ' || end[-1] == '\t' || end[-1] == '\n' || end[-1] == '\r')) end--;
    char buf[128];
    int64_t bl = (int64_t)(end - p);
    if (bl > 120) bl = 120;
    memcpy(buf, p, (size_t)bl);
    buf[bl] = 0;
    free(s);
    char *e = NULL;
    long long v = strtoll(buf, &e, 10);
    if (e && *e == 0) return make_int((int64_t)v);
    if (buf[0] == '0' && (buf[1] == 'x' || buf[1] == 'X')) {
        v = strtoll(buf + 2, &e, 16);
        if (e && *e == 0) return make_int((int64_t)v);
    }
    double d = strtod(buf, &e);
    if (e && *e == 0) return make_int((int64_t)d);
    ft_error("Iv: cannot convert to int");
    return make_null();
}

static Value bif_Fv(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_BOL) return make_flt((double)a[0].u.b);
    if (a[0].t == VT_INT) return make_flt((double)a[0].u.i);
    if (a[0].t == VT_FLT) return make_flt(a[0].u.d);
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    char *e = NULL;
    double d = strtod(s, &e);
    while (e && (*e == ' ' || *e == '\t' || *e == '\n' || *e == '\r')) e++;
    if (!e || *e != 0) {
        free(s);
        ft_error("Fv: cannot convert to float");
    }
    free(s);
    return make_flt(d);
}

static Value bif_Sv(Value *a, int32_t n) {
    (void)n;
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    Value r = make_str(s, len);
    free(s);
    return r;
}

static Value bif_Bv(Value *a, int32_t n) {
    (void)n;
    return make_bool(ft_truthy(a[0]));
}

static Value bif_Sm(Value *a, int32_t n) {
    (void)n;
    if (a[0].t != VT_LST) ft_error("Sm: not a list");
    int all_int = 1;
    int64_t isum = 0;
    double dsum = 0;
    for (int64_t i = 0; i < a[0].u.l->n; i++) {
        Value x = a[0].u.l->it[i];
        if (x.t == VT_INT) { isum += x.u.i; dsum += (double)x.u.i; }
        else if (x.t == VT_FLT) { all_int = 0; dsum += x.u.d; }
        else ft_error("Sm: not a number");
    }
    return all_int ? make_int(isum) : make_flt(dsum);
}

static Value minmax(Value *args, int32_t n, int is_max) {
    Value *items = args;
    int32_t cnt = n;
    Value tmp;
    if (n == 1 && args[0].t == VT_LST) {
        if (args[0].u.l->n == 0) ft_error("empty sequence");
        items = args[0].u.l->it;
        cnt = (int32_t)args[0].u.l->n;
    } else if (n == 1) {
        ft_error("empty sequence");
    }
    if (cnt == 0) ft_error("empty sequence");
    tmp = items[0];
    for (int32_t i = 1; i < cnt; i++) {
        int ok;
        int c = cmp_values(items[i], tmp, &ok);
        if (!ok) ft_error("elements not comparable");
        if (is_max ? c > 0 : c < 0) tmp = items[i];
    }
    return tmp;
}

static Value bif_Mn(Value *a, int32_t n) { return minmax(a, n, 0); }
static Value bif_Mx(Value *a, int32_t n) { return minmax(a, n, 1); }

static Value bif_Ab(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_INT) return make_int(a[0].u.i < 0 ? -a[0].u.i : a[0].u.i);
    double d = as_num(a[0], "Ab");
    return make_flt(d < 0 ? -d : d);
}

static Value bif_Rv(Value *a, int32_t n) {
    (void)n;
    if (a[0].t != VT_LST) ft_error("Rv: not a list");
    Value r = make_list(a[0].u.l->n);
    for (int64_t i = a[0].u.l->n - 1; i >= 0; i--) list_push(r.u.l, a[0].u.l->it[i]);
    return r;
}

static Value bif_Cn(Value *a, int32_t n) { return bif_H(a, n); }

static Value bif_Fd(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_LST) {
        for (int64_t i = 0; i < a[0].u.l->n; i++)
            if (ft_eq(a[1], a[0].u.l->it[i])) return make_int(i);
        return make_int(-1);
    }
    if (a[0].t == VT_STR) {
        int64_t la;
        char *sa = ft_to_str(a[1], &la);
        int64_t found = -1;
        if (la <= a[0].u.s->n) {
            for (int64_t i = 0; i + la <= a[0].u.s->n; i++)
                if (memcmp(a[0].u.s->b + i, sa, (size_t)la) == 0) { found = utf8_len(a[0].u.s->b, i); break; }
        }
        free(sa);
        return make_int(found);
    }
    if (a[0].t == VT_MAP) {
        int64_t i = 0;
        for (; i < a[0].u.m->n; i++)
            if (ft_eq(a[1], a[0].u.m->ks[i])) return make_int(i);
        return make_int(-1);
    }
    return make_int(-1);
}

static Value bif_Sl(Value *a, int32_t n) {
    int64_t len;
    char *s = NULL;
    int64_t lo = as_int(a[1]);
    int64_t hi = (n >= 3) ? as_int(a[2]) : -1;
    if (a[0].t == VT_LST) {
        int64_t n0 = a[0].u.l->n;
        int64_t l = lo < 0 ? lo + n0 : lo;
        int64_t h = (n < 3 || hi < 0) ? (n < 3 ? n0 : hi + n0) : hi;
        if (l < 0) l = 0;
        if (h > n0) h = n0;
        if (l > h) l = h;
        Value r = make_list(h - l);
        for (int64_t i = l; i < h; i++) list_push(r.u.l, a[0].u.l->it[i]);
        return r;
    }
    if (a[0].t == VT_STR) {
        /* operate on chars */
        int64_t n0 = utf8_len(a[0].u.s->b, a[0].u.s->n);
        int64_t l = lo < 0 ? lo + n0 : lo;
        int64_t h = (n < 3) ? n0 : (hi < 0 ? hi + n0 : hi);
        if (l < 0) l = 0;
        if (h > n0) h = n0;
        if (l > h) l = h;
        /* find byte offsets */
        int64_t ci = 0, bstart = -1, bend = a[0].u.s->n;
        for (int64_t p = 0; p < a[0].u.s->n; ) {
            unsigned char c0 = (unsigned char)a[0].u.s->b[p];
            int64_t adv = 1;
            if (c0 < 0x80) adv = 1;
            else if ((c0 & 0xE0) == 0xC0) adv = 2;
            else if ((c0 & 0xF0) == 0xE0) adv = 3;
            else if ((c0 & 0xF8) == 0xF0) adv = 4;
            if (ci == l) bstart = p;
            if (ci == h) { bend = p; break; }
            p += adv;
            ci++;
        }
        if (bstart < 0) bstart = a[0].u.s->n;
        return make_str(a[0].u.s->b + bstart, bend - bstart);
    }
    (void)s; (void)len;
    ft_error("Sl: not a sequence");
    return make_null();
}

static Value bif_Od(Value *a, int32_t n) {
    (void)n;
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    if (len <= 0) { free(s); ft_error("Od: empty string"); }
    /* first code point */
    unsigned char c0 = (unsigned char)s[0];
    long cp;
    if (c0 < 0x80) cp = c0;
    else if ((c0 & 0xE0) == 0xC0) cp = ((c0 & 0x1F) << 6) | (s[1] & 0x3F);
    else if ((c0 & 0xF0) == 0xE0) cp = ((c0 & 0x0F) << 12) | ((s[1] & 0x3F) << 6) | (s[2] & 0x3F);
    else cp = ((c0 & 0x07) << 18) | ((s[1] & 0x3F) << 12) | ((s[2] & 0x3F) << 6) | (s[3] & 0x3F);
    free(s);
    return make_int(cp);
}

static Value bif_Ch(Value *a, int32_t n) {
    (void)n;
    int64_t cp = as_int(a[0]);
    char buf[8];
    int len;
    if (cp < 0x80) { buf[0] = (char)cp; len = 1; }
    else if (cp < 0x800) {
        buf[0] = (char)(0xC0 | (cp >> 6));
        buf[1] = (char)(0x80 | (cp & 0x3F));
        len = 2;
    } else if (cp < 0x10000) {
        buf[0] = (char)(0xE0 | (cp >> 12));
        buf[1] = (char)(0x80 | ((cp >> 6) & 0x3F));
        buf[2] = (char)(0x80 | (cp & 0x3F));
        len = 3;
    } else {
        buf[0] = (char)(0xF0 | (cp >> 18));
        buf[1] = (char)(0x80 | ((cp >> 12) & 0x3F));
        buf[2] = (char)(0x80 | ((cp >> 6) & 0x3F));
        buf[3] = (char)(0x80 | (cp & 0x3F));
        len = 4;
    }
    return make_str(buf, len);
}

/* stable merge sort (ascending via cmp_deep; Python sorted) */
static void val_msort(Value *a, Value *tmp, int64_t n, const char *what) {
    int64_t m, i, j, k;
    if (n < 2) return;
    m = n / 2;
    val_msort(a, tmp, m, what);
    val_msort(a + m, tmp + m, n - m, what);
    i = 0; j = m; k = 0;
    while (i < m && j < n) {
        int ok = 1;
        int c = cmp_deep(a[j], a[i], &ok);
        if (!ok) ft_error("%s: elements not comparable", what);
        if (c < 0) tmp[k++] = a[j++];
        else tmp[k++] = a[i++];  /* stable: equal keeps left (earlier) first */
    }
    while (i < m) tmp[k++] = a[i++];
    while (j < n) tmp[k++] = a[j++];
    memcpy(a, tmp, sizeof(Value) * (size_t)n);
}

static Value bif_Srt(Value *a, int32_t n) {
    (void)n;
    Value seq = seq_copy(a[0], "Srt");
    int64_t m = seq.u.l->n;
    Value *tmp = (Value *)xmalloc(sizeof(Value) * (size_t)(m ? m : 1));
    val_msort(seq.u.l->it, tmp, m, "Srt");
    free(tmp);
    return seq;
}

static Value bif_Uniq(Value *a, int32_t n) {
    (void)n;
    Value seq = seq_copy(a[0], "Uniq");
    Value r = make_list(seq.u.l->n);
    for (int64_t i = 0; i < seq.u.l->n; i++) {
        int seen = 0;
        for (int64_t j = 0; j < r.u.l->n; j++)
            if (ft_eq(seq.u.l->it[i], r.u.l->it[j])) { seen = 1; break; }
        if (!seen) list_push(r.u.l, seq.u.l->it[i]);
    }
    return r;
}

static void flatten_into(Value x, FtLst *out) {
    if (x.t == VT_LST) {
        for (int64_t i = 0; i < x.u.l->n; i++) flatten_into(x.u.l->it[i], out);
    } else {
        list_push(out, x);
    }
}

static Value bif_Flatten(Value *a, int32_t n) {
    (void)n;
    Value r = make_list(8);
    flatten_into(a[0], r.u.l);
    return r;
}

static Value bif_Enum(Value *a, int32_t n) {
    (void)n;
    Value r = make_list(4);
    if (a[0].t == VT_LST) {
        for (int64_t i = 0; i < a[0].u.l->n; i++) {
            Value pair = make_list(2);
            list_push(pair.u.l, make_int(i));
            list_push(pair.u.l, a[0].u.l->it[i]);
            list_push(r.u.l, pair);
        }
    } else if (a[0].t == VT_MAP) {
        for (int64_t i = 0; i < a[0].u.m->n; i++) {
            Value pair = make_list(2);
            list_push(pair.u.l, make_int(i));
            Value kv = make_list(2);
            list_push(kv.u.l, a[0].u.m->ks[i]);
            list_push(kv.u.l, a[0].u.m->vs[i]);
            list_push(pair.u.l, kv);
            list_push(r.u.l, pair);
        }
    } else if (a[0].t == VT_STR) {
        Value tmp = make_str(a[0].u.s->b, a[0].u.s->n);
        Value args[1]; args[0] = tmp;
        /* reuse char iteration */
        int64_t ci = 0;
        for (int64_t p = 0; p < a[0].u.s->n; ) {
            unsigned char c0 = (unsigned char)a[0].u.s->b[p];
            int64_t adv = 1;
            if (c0 < 0x80) adv = 1;
            else if ((c0 & 0xE0) == 0xC0) adv = 2;
            else if ((c0 & 0xF0) == 0xE0) adv = 3;
            else if ((c0 & 0xF8) == 0xF0) adv = 4;
            Value pair = make_list(2);
            list_push(pair.u.l, make_int(ci++));
            list_push(pair.u.l, make_str(a[0].u.s->b + p, adv));
            list_push(r.u.l, pair);
            p += adv;
        }
    } else ft_error("Enum: not a sequence");
    return r;
}

static Value bif_Zip(Value *a, int32_t n) {
    (void)n;
    Value xs = seq_copy(a[0], "Zip");
    Value ys = seq_copy(a[1], "Zip");
    int64_t m = xs.u.l->n < ys.u.l->n ? xs.u.l->n : ys.u.l->n;
    Value r = make_list(m);
    for (int64_t i = 0; i < m; i++) {
        Value pair = make_list(2);
        list_push(pair.u.l, xs.u.l->it[i]);
        list_push(pair.u.l, ys.u.l->it[i]);
        list_push(r.u.l, pair);
    }
    return r;
}

static Value bif_Starts(Value *a, int32_t n) {
    (void)n;
    int64_t la, lb;
    char *sa = ft_to_str(a[0], &la);
    char *sb = ft_to_str(a[1], &lb);
    int ok = lb <= la && memcmp(sa, sb, (size_t)lb) == 0;
    free(sa); free(sb);
    return make_bool(ok);
}

static Value bif_Ends(Value *a, int32_t n) {
    (void)n;
    int64_t la, lb;
    char *sa = ft_to_str(a[0], &la);
    char *sb = ft_to_str(a[1], &lb);
    int ok = lb <= la && memcmp(sa + (la - lb), sb, (size_t)lb) == 0;
    free(sa); free(sb);
    return make_bool(ok);
}

static Value bif_Trim(Value *a, int32_t n) {
    (void)n;
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    char *p = s, *e = s + len;
    while (p < e && (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r' || *p == '\f' || *p == '\v')) p++;
    while (e > p && (e[-1] == ' ' || e[-1] == '\t' || e[-1] == '\n' || e[-1] == '\r' || e[-1] == '\f' || e[-1] == '\v')) e--;
    Value r = make_str(p, e - p);
    free(s);
    return r;
}

static Value bif_Upr(Value *a, int32_t n) {
    (void)n;
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    for (int64_t i = 0; i < len; i++)
        if (s[i] >= 'a' && s[i] <= 'z') s[i] = (char)(s[i] - 32);
    Value r = make_str(s, len);
    free(s);
    return r;
}

static Value bif_Lwr(Value *a, int32_t n) {
    (void)n;
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    for (int64_t i = 0; i < len; i++)
        if (s[i] >= 'A' && s[i] <= 'Z') s[i] = (char)(s[i] + 32);
    Value r = make_str(s, len);
    free(s);
    return r;
}

static Value bif_Rep(Value *a, int32_t n) {
    (void)n;
    int64_t ls, la, lb;
    char *s = ft_to_str(a[0], &ls);
    char *from = ft_to_str(a[1], &la);
    char *to = ft_to_str(a[2], &lb);
    if (la == 0) {
        Value r = make_str(s, ls);
        free(s); free(from); free(to);
        return r;
    }
    char *buf = NULL; int64_t ln = 0, cap = 0;
    for (int64_t i = 0; i < ls; ) {
        if (i + la <= ls && memcmp(s + i, from, (size_t)la) == 0) {
            sb_append(&buf, &ln, &cap, to, lb);
            i += la;
        } else {
            sb_append(&buf, &ln, &cap, s + i, 1);
            i++;
        }
    }
    Value r = make_str(buf ? buf : "", ln);
    free(buf); free(s); free(from); free(to);
    return r;
}

static Value bif_Fmt(Value *a, int32_t n) {
    /* Fmt(template, ...args) — {} auto, {n} 1-indexed, {{ }} escapes */
    int64_t slen;
    char *s = ft_to_str(a[0], &slen);
    char *buf = NULL; int64_t ln = 0, cap = 0;
    int auto_i = 0;
    int32_t nargs = n - 1;
    Value *args = a + 1;
    for (int64_t i = 0; i < slen; ) {
        char ch = s[i];
        if (ch == '{') {
            if (i + 1 < slen && s[i + 1] == '{') {
                sb_append(&buf, &ln, &cap, "{", 1);
                i += 2;
                continue;
            }
            int64_t j = i + 1;
            while (j < slen && s[j] != '}') j++;
            if (j >= slen) { free(s); free(buf); ft_error("Fmt: unmatched '{'"); }
            char spec[32];
            int64_t speclen = j - (i + 1);
            if (speclen > 30) { free(s); free(buf); ft_error("Fmt: bad placeholder"); }
            memcpy(spec, s + i + 1, (size_t)speclen);
            spec[speclen] = 0;
            int32_t idx;
            if (speclen == 0) {
                idx = auto_i++;
            } else {
                int ok = 1;
                for (int64_t k = 0; k < speclen; k++)
                    if (spec[k] < '0' || spec[k] > '9') ok = 0;
                if (!ok || spec[0] == '0') { free(s); free(buf); ft_error("Fmt: bad placeholder"); }
                int k = atoi(spec);
                if (k < 1) { free(s); free(buf); ft_error("Fmt: index must be >= 1"); }
                idx = k - 1;
                if (auto_i < k) auto_i = k;
            }
            if (idx >= nargs) { free(s); free(buf); ft_error("Fmt: not enough arguments"); }
            int64_t pl;
            char *ps = ft_to_str(args[idx], &pl);
            sb_append(&buf, &ln, &cap, ps, pl);
            free(ps);
            i = j + 1;
            continue;
        }
        if (ch == '}') {
            if (i + 1 < slen && s[i + 1] == '}') {
                sb_append(&buf, &ln, &cap, "}", 1);
                i += 2;
                continue;
            }
            free(s); free(buf);
            ft_error("Fmt: unmatched '}'");
        }
        sb_append(&buf, &ln, &cap, &ch, 1);
        i++;
    }
    Value r = make_str(buf ? buf : "", ln);
    free(buf); free(s);
    return r;
}

static Value bif_Guard(Value *a, int32_t n) {
    (void)n;
    GuardCtx ctx;
    ctx.active = 1;
    ctx.saved_sp = g_sp;
    ctx.saved_depth = g_depth;
    GuardCtx *prev = g_guard;
    g_guard = &ctx;
    if (setjmp(ctx.env) == 0) {
        Value r = call_value(a[0], NULL, 0);
        g_guard = prev;
        return r;
    } else {
        g_sp = ctx.saved_sp;
        g_depth = ctx.saved_depth;
        g_guard = prev;
        return a[1];
    }
}

static Value bif_Or(Value *a, int32_t n) {
    (void)n;
    return a[0].t == VT_NUL ? a[1] : a[0];
}

static Value bif_Exit(Value *a, int32_t n) {
    int code = n >= 1 ? (int)as_int(a[0]) : 0;
    exit(code);
}

static int ft_log_rank(const char *s) {
    if (strcmp(s, "debug") == 0) return 0;
    if (strcmp(s, "info") == 0) return 1;
    if (strcmp(s, "warn") == 0) return 2;
    if (strcmp(s, "error") == 0) return 3;
    if (strcmp(s, "off") == 0) return 4;
    return -1;
}

static Value bif_Log(Value *a, int32_t n) {
    int64_t len;
    char *lv = ft_to_str(a[0], &len);
    char lbuf[32];
    int i, r, thr;
    for (i = 0; lv[i] && i < 31; i++) {
        char c = lv[i];
        lbuf[i] = (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c;
    }
    lbuf[i] = 0;
    free(lv);
    r = ft_log_rank(lbuf);
    if (r < 0 || r > 3) {
        char t[128];
        snprintf(t, sizeof(t), "Log: unknown level %s (want debug|info|warn|error)", lbuf);
        ft_error("%s", t);
    }
    const char *env = getenv("FT_LOG_LEVEL");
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
        int64_t mlen;
        char *ms = ft_to_str(n >= 2 ? a[1] : make_null(), &mlen);
        fprintf(stderr, "[%s] %s\n", lbuf, ms);
        free(ms);
    }
    return make_null();
}

static Value bif_Assert(Value *a, int32_t n) {
    if (ft_truthy(a[0])) return make_null();
    if (n >= 2) {
        int64_t len;
        char *s = ft_to_str(a[1], &len);
        char msg[256];
        snprintf(msg, sizeof(msg), "assert failed: %s", s);
        free(s);
        ft_error("%s", msg);
    } else {
        ft_error("assert failed: assert failed");
    }
    return make_null();
}

static Value bif_Floor(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_INT) return make_int(a[0].u.i);
    return make_int((int64_t)floor(as_num(a[0], "Floor")));
}

static Value bif_Ceil(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_INT) return make_int(a[0].u.i);
    return make_int((int64_t)ceil(as_num(a[0], "Ceil")));
}

static Value bif_Round(Value *a, int32_t n) {
    (void)n;
    double v = as_num(a[0], "Round");
    double r = floor(fabs(v) + 0.5);
    return make_int((int64_t)(v < 0 ? -r : r));
}

static Value bif_Pow(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_INT && a[1].t == VT_INT && a[1].u.i >= 0) {
        int64_t r = 1, base = a[0].u.i, e = a[1].u.i;
        while (e > 0) {
            if (e & 1) r *= base;
            base *= base;
            e >>= 1;
        }
        return make_int(r);
    }
    double x = as_num(a[0], "Pow"), y = as_num(a[1], "Pow");
    if (x < 0 && y != (double)(int64_t)y) ft_error("Pow: negative base with non-integer exponent");
    return make_flt(pow(x, y));
}

static Value bif_Sqrt(Value *a, int32_t n) {
    (void)n;
    double v = as_num(a[0], "Sqrt");
    if (v < 0) ft_error("Sqrt: negative input");
    return make_flt(sqrt(v));
}

static Value bif_Lines(Value *a, int32_t n) {
    (void)n;
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    Value r = make_list(4);
    if (len == 0) { free(s); return r; }
    int64_t start = 0;
    for (int64_t i = 0; i <= len; i++) {
        if (i == len || s[i] == '\n') {
            int64_t ln = i - start;
            if (ln > 0 && s[start + ln - 1] == '\r') ln--;
            /* VM: pop the final segment when empty AFTER the \r strip
               (covers both trailing \n and a lone trailing \r segment) */
            if (i == len && ln == 0) break;
            list_push(r.u.l, make_str(s + start, ln));
            start = i + 1;
        }
    }
    free(s);
    return r;
}

/* Head(s, n): first n lines joined by \n (no trailing newline) */
static Value bif_Head(Value *a, int32_t n) {
    (void)n;
    int64_t len, k;
    char *s = ft_to_str(a[0], &len);
    k = as_int(a[1]);
    if (k <= 0 || len == 0) { free(s); return make_str("", 0); }
    char *buf = NULL; int64_t ln = 0, cap = 0;
    int64_t start = 0, taken = 0;
    for (int64_t i = 0; i <= len && taken < k; i++) {
        if (i == len || s[i] == '\n') {
            int64_t seg = i - start;
            if (seg > 0 && s[start + seg - 1] == '\r') seg--;
            if (i == len && seg == 0) break;
            if (taken) sb_append(&buf, &ln, &cap, "\n", 1);
            sb_append(&buf, &ln, &cap, s + start, seg);
            taken++;
            start = i + 1;
        }
    }
    Value r = make_str(buf ? buf : "", ln);
    free(buf);
    free(s);
    return r;
}

/* Wc(s): count maximal runs of non-ASCII-whitespace bytes */
static Value bif_Wc(Value *a, int32_t n) {
    (void)n;
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    int64_t count = 0; int inw = 0;
    for (int64_t i = 0; i < len; i++) {
        char ch = s[i];
        int ws = (ch == ' ' || (ch >= 9 && ch <= 13));
        if (ws) inw = 0;
        else if (!inw) { inw = 1; count++; }
    }
    free(s);
    return make_int(count);
}

static Value bif_Pad(Value *a, int32_t n) {
    (void)n;
    int64_t len;
    char *s = ft_to_str(a[0], &len);
    int64_t w = as_int(a[1]);
    if (w <= len) {
        Value r = make_str(s, len);
        free(s);
        return r;
    }
    Value r = make_str(NULL, w);
    int64_t padn = w - len;
    memset(r.u.s->b, ' ', (size_t)padn);
    memcpy(r.u.s->b + padn, s, (size_t)len);
    free(s);
    return r;
}

static Value bif_Argv(Value *a, int32_t n) {
    (void)a; (void)n;
    Value r = make_list(g_argc > 1 ? g_argc - 1 : 0);
    for (int i = 1; i < g_argc; i++)
        list_push(r.u.l, make_str_cstr(g_argv[i]));
    return r;
}

static Value bif_Env(Value *a, int32_t n) {
    (void)n;
    int64_t len;
    char *k = ft_to_str(a[0], &len);
    const char *v = getenv(k);
    Value r = v ? make_str_cstr(v) : make_null();
    free(k);
    return r;
}

static Value make_record(const char *type, int nfields, const char **names, Value *vals) {
    Value v;
    FtRec *rec = (FtRec *)xmalloc(sizeof(FtRec));
    rec->type_name = type;
    rec->n = nfields;
    rec->fn = (const char **)xmalloc(sizeof(char *) * (size_t)(nfields ? nfields : 1));
    rec->fv = (Value *)xmalloc(sizeof(Value) * (size_t)(nfields ? nfields : 1));
    for (int i = 0; i < nfields; i++) { rec->fn[i] = names[i]; rec->fv[i] = vals[i]; }
    v.t = VT_REC;
    v.u.r = rec;
    v.pad = 0;
    return v;
}

static Value bif_Ok(Value *a, int32_t n) {
    (void)n;
    const char *nm[] = {"v"};
    Value vs[1] = { n >= 1 ? a[0] : make_null() };
    return make_record("Ok", 1, nm, vs);
}

static Value bif_Err(Value *a, int32_t n) {
    (void)n;
    const char *nm[] = {"e"};
    Value vs[1] = { n >= 1 ? a[0] : make_null() };
    return make_record("Err", 1, nm, vs);
}

static Value bif_IsErr(Value *a, int32_t n) {
    (void)n;
    return make_bool(a[0].t == VT_REC && strcmp(a[0].u.r->type_name, "Err") == 0);
}

static Value bif_Unwrap(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_REC && strcmp(a[0].u.r->type_name, "Ok") == 0) {
        for (int64_t i = 0; i < a[0].u.r->n; i++)
            if (strcmp(a[0].u.r->fn[i], "v") == 0) return a[0].u.r->fv[i];
        return make_null();
    }
    if (a[0].t == VT_REC && strcmp(a[0].u.r->type_name, "Err") == 0) {
        ft_error("Unwrap: Err");
    }
    ft_error("Unwrap: not a Result");
    return make_null();
}

static Value bif_Flt(Value *a, int32_t n) {
    (void)n;
    Value seq = seq_copy(a[0], "Flt");
    Value r = make_list(4);
    for (int64_t i = 0; i < seq.u.l->n; i++) {
        Value arg = seq.u.l->it[i];
        Value keep = call_value(a[1], &arg, 1);
        if (ft_truthy(keep)) list_push(r.u.l, arg);
    }
    return r;
}

static Value bif_Mp(Value *a, int32_t n) {
    (void)n;
    Value seq = seq_copy(a[0], "Mp");
    Value r = make_list(4);
    for (int64_t i = 0; i < seq.u.l->n; i++) {
        Value arg = seq.u.l->it[i];
        list_push(r.u.l, call_value(a[1], &arg, 1));
    }
    return r;
}

static Value bif_Chunk(Value *a, int32_t n) {
    (void)n;
    int64_t k = as_int(a[1]);
    if (k <= 0) ft_error("Chunk: size must be > 0");
    int is_str = (a[0].t == VT_STR);
    Value items = seq_copy(a[0], "Chunk");
    int64_t m = items.u.l->n;
    Value r = make_list(m / k + 1);
    for (int64_t i = 0; i < m; i += k) {
        int64_t j, en = i + k < m ? i + k : m;
        if (is_str) {
            /* chunk chars back into strings (matches ft/builtins._chunk) */
            char *buf = NULL;
            int64_t ln = 0, cap = 0;
            for (j = i; j < en; j++) {
                FtStr *s = items.u.l->it[j].u.s;
                sb_append(&buf, &ln, &cap, s->b, s->n);
            }
            list_push(r.u.l, make_str(buf ? buf : "", ln));
            free(buf);
        } else {
            Value piece = make_list(en - i);
            for (j = i; j < en; j++) list_push(piece.u.l, items.u.l->it[j]);
            list_push(r.u.l, piece);
        }
    }
    return r;
}

static Value bif_Clamp(Value *a, int32_t n) {
    (void)n;
    double v = as_num(a[0], "Clamp"), lo = as_num(a[1], "Clamp"), hi = as_num(a[2], "Clamp");
    if (lo > hi) ft_error("Clamp: lo > hi");
    if (v < lo) return a[1];
    if (v > hi) return a[2];
    return a[0];
}

/* ---- stdlib v3: SrtK / files / json / time / glob ---- */
static double wall_time(void) {
#if defined(_WIN32)
    FILETIME ft;
    ULARGE_INTEGER u;
    GetSystemTimeAsFileTime(&ft);
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    return (double)u.QuadPart / 1e7 - 11644473600.0;
#else
    return (double)time(NULL);
#endif
}

/* materialize list→copy, str→chars, map→[[k,v],…] (matches ft/builtins._seq) */
static Value seq_copy(Value x, const char *what) {
    if (x.t == VT_LST) {
        Value r = make_list(x.u.l->n);
        for (int64_t i = 0; i < x.u.l->n; i++) list_push(r.u.l, x.u.l->it[i]);
        return r;
    }
    if (x.t == VT_MAP) {
        Value r = make_list(x.u.m->n);
        for (int64_t i = 0; i < x.u.m->n; i++) {
            Value pair = make_list(2);
            list_push(pair.u.l, x.u.m->ks[i]);
            list_push(pair.u.l, x.u.m->vs[i]);
            list_push(r.u.l, pair);
        }
        return r;
    }
    if (x.t == VT_STR) {
        Value r = make_list(4);
        for (int64_t p = 0; p < x.u.s->n; ) {
            unsigned char c0 = (unsigned char)x.u.s->b[p];
            int64_t adv = 1;
            if (c0 < 0x80) adv = 1;
            else if ((c0 & 0xE0) == 0xC0) adv = 2;
            else if ((c0 & 0xF0) == 0xE0) adv = 3;
            else if ((c0 & 0xF8) == 0xF0) adv = 4;
            list_push(r.u.l, make_str(x.u.s->b + p, adv));
            p += adv;
        }
        return r;
    }
    ft_error("%s: not a sequence", what);
    return make_null();
}

/* deep compare for sort keys: numbers/bools, strings, lists (Python ordering) */
static int cmp_deep(Value a, Value b, int *ok) {
    if ((a.t == VT_INT || a.t == VT_FLT || a.t == VT_BOL) &&
        (b.t == VT_INT || b.t == VT_FLT || b.t == VT_BOL))
        return cmp_values(a, b, ok);
    if (a.t == VT_STR && b.t == VT_STR)
        return cmp_values(a, b, ok);
    if (a.t == VT_LST && b.t == VT_LST) {
        int64_t n = a.u.l->n < b.u.l->n ? a.u.l->n : b.u.l->n;
        for (int64_t i = 0; i < n; i++) {
            int c = cmp_deep(a.u.l->it[i], b.u.l->it[i], ok);
            if (!*ok || c) return c;
        }
        if (a.u.l->n < b.u.l->n) return -1;
        if (a.u.l->n > b.u.l->n) return 1;
        return 0;
    }
    if (a.t == VT_NUL && b.t == VT_NUL) { *ok = 1; return 0; }
    *ok = 0;
    return 0;
}

typedef struct { Value k, v; } KVPair;

/* stable merge sort on keys */
static void kv_msort(KVPair *a, KVPair *tmp, int64_t n) {
    if (n < 2) return;
    int64_t m = n / 2;
    kv_msort(a, tmp, m);
    kv_msort(a + m, tmp, n - m);
    int64_t i = 0, j = m, t = 0;
    while (i < m && j < n) {
        int ok = 1;
        int c = cmp_deep(a[i].k, a[j].k, &ok);
        if (!ok) ft_error("SrtK: keys not comparable");
        if (c <= 0) tmp[t++] = a[i++];
        else tmp[t++] = a[j++];
    }
    while (i < m) tmp[t++] = a[i++];
    while (j < n) tmp[t++] = a[j++];
    memcpy(a, tmp, sizeof(KVPair) * (size_t)n);
}

static Value bif_SrtK(Value *a, int32_t n) {
    (void)n;
    Value seq = seq_copy(a[0], "SrtK");
    int64_t m = seq.u.l->n;
    KVPair *kv = (KVPair *)xmalloc(sizeof(KVPair) * (size_t)(m ? m : 1));
    KVPair *tmp = (KVPair *)xmalloc(sizeof(KVPair) * (size_t)(m ? m : 1));
    for (int64_t i = 0; i < m; i++) {
        kv[i].v = seq.u.l->it[i];
        kv[i].k = call_value(a[1], &kv[i].v, 1);
    }
    kv_msort(kv, tmp, m);
    Value r = make_list(m);
    for (int64_t i = 0; i < m; i++) list_push(r.u.l, kv[i].v);
    free(kv);
    free(tmp);
    return r;
}

static Value bif_Read(Value *a, int32_t n) {
    (void)n;
    char *p = ft_to_str(a[0], NULL);
    FILE *f = fopen(p, "rb");
    free(p);
    if (!f) return make_null();
    char *buf = NULL;
    int64_t ln = 0, cap = 0;
    char chunk[4096];
    size_t got;
    while ((got = fread(chunk, 1, sizeof chunk, f)) > 0)
        sb_append(&buf, &ln, &cap, chunk, (int64_t)got);
    fclose(f);
    Value r = make_str(buf ? buf : "", ln);
    free(buf);
    return r;
}

static Value bif_Write(Value *a, int32_t n) {
    (void)n;
    char *p = ft_to_str(a[0], NULL);
    int64_t slen;
    char *s = ft_to_str(a[1], &slen);
    FILE *f = fopen(p, "wb");
    int ok = 0;
    if (f) {
        ok = (slen == 0) || (fwrite(s, 1, (size_t)slen, f) == (size_t)slen);
        if (fclose(f) != 0) ok = 0;
    }
    free(p);
    free(s);
    return make_bool(ok);
}

static Value bif_App(Value *a, int32_t n) {
    (void)n;
    char *p = ft_to_str(a[0], NULL);
    int64_t slen;
    char *s = ft_to_str(a[1], &slen);
    FILE *f = fopen(p, "ab");
    int ok = 0;
    if (f) {
        ok = (slen == 0) || (fwrite(s, 1, (size_t)slen, f) == (size_t)slen);
        if (fclose(f) != 0) ok = 0;
    }
    free(p);
    free(s);
    return make_bool(ok);
}

static Value bif_Exist(Value *a, int32_t n) {
    (void)n;
    char *p = ft_to_str(a[0], NULL);
    struct stat st;
    int ok = (stat(p, &st) == 0);
    free(p);
    return make_bool(ok);
}

/* Conf(path): simple key=value config -> map<str,str> (VM parity).
   Missing file -> null; BOM stripped; split on \n; trim space/tab/CR;
   skip blank + full-line `#`; first `=` splits; dup keys last wins;
   bad line/empty key -> ft_error with 1-based line number (Guard-catchable). */
static int conf_ws(char c) { return c == ' ' || c == '\t' || c == '\r'; }
static Value bif_Conf(Value *a, int32_t n) {
    (void)n;
    char *p = ft_to_str(a[0], NULL);
    FILE *f = fopen(p, "rb");
    free(p);
    if (!f) return make_null();
    char *buf = NULL;
    int64_t ln = 0, cap = 0;
    char chunk[4096];
    size_t got;
    while ((got = fread(chunk, 1, sizeof chunk, f)) > 0)
        sb_append(&buf, &ln, &cap, chunk, (int64_t)got);
    fclose(f);
    int64_t off = 0;
    if (ln >= 3 && (unsigned char)buf[0] == 0xEF &&
        (unsigned char)buf[1] == 0xBB && (unsigned char)buf[2] == 0xBF)
        off = 3;
    Value m = make_map();
    int64_t line = 1, i = off;
    while (i < ln) {
        int64_t j = i, a0, b0, eq = -1, k;
        while (j < ln && buf[j] != '\n') j++;
        a0 = i; b0 = j;
        while (a0 < b0 && conf_ws(buf[a0])) a0++;
        while (b0 > a0 && conf_ws(buf[b0 - 1])) b0--;
        if (a0 < b0 && buf[a0] != '#') {
            for (k = a0; k < b0; k++) if (buf[k] == '=') { eq = k; break; }
            if (eq < 0) {
                free(buf);
                ft_error("Conf: line %lld: expected key=value", (long long)line);
                return make_null();
            }
            {
                int64_t ks = a0, ke = eq, vs, ve;
                while (ks < ke && conf_ws(buf[ks])) ks++;
                while (ke > ks && conf_ws(buf[ke - 1])) ke--;
                if (ks == ke) {
                    free(buf);
                    ft_error("Conf: line %lld: empty key", (long long)line);
                    return make_null();
                }
                vs = eq + 1; ve = b0;
                while (vs < ve && conf_ws(buf[vs])) vs++;
                while (ve > vs && conf_ws(buf[ve - 1])) ve--;
                Value kk = make_str(buf + ks, ke - ks);
                Value vv = make_str(buf + vs, ve - vs);
                map_set(m.u.m, kk, vv);
            }
        }
        i = j + 1;
        line++;
    }
    free(buf);
    return m;
}

/* ---- JSON serialize (subset; dict keys sorted by str form) ---- */
static void json_quote(const char *s, int64_t n, char **buf, int64_t *ln, int64_t *cap) {
    sb_append(buf, ln, cap, "\"", 1);
    for (int64_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)s[i];
        char tmp[8];
        switch (c) {
        case '"':  sb_append(buf, ln, cap, "\\\"", 2); break;
        case '\\': sb_append(buf, ln, cap, "\\\\", 2); break;
        case '\b': sb_append(buf, ln, cap, "\\b", 2); break;
        case '\f': sb_append(buf, ln, cap, "\\f", 2); break;
        case '\n': sb_append(buf, ln, cap, "\\n", 2); break;
        case '\r': sb_append(buf, ln, cap, "\\r", 2); break;
        case '\t': sb_append(buf, ln, cap, "\\t", 2); break;
        default:
            if (c < 0x20) {
                snprintf(tmp, sizeof(tmp), "\\u%04x", (unsigned)c);
                sb_append_cstr(buf, ln, cap, tmp);
            } else {
                sb_append(buf, ln, cap, s + i, 1);
            }
        }
    }
    sb_append(buf, ln, cap, "\"", 1);
}

static void json_flt(double d, char **buf, int64_t *ln, int64_t *cap) {
    char tmp[64];
    if (!isfinite(d)) ft_error("JsonS: non-finite number");
    if (d == floor(d)) {
        /* integral float prints like str(int(v)) in Python */
        if (d >= -9007199254740992.0 && d <= 9007199254740992.0)
            snprintf(tmp, sizeof(tmp), "%lld", (long long)d);
        else
            snprintf(tmp, sizeof(tmp), "%.0f", d);
    } else {
        /* shortest representation that round-trips (Python repr) */
        for (int prec = 15; prec <= 17; prec++) {
            snprintf(tmp, sizeof(tmp), "%.*g", prec, d);
            if (strtod(tmp, NULL) == d) break;
        }
    }
    sb_append_cstr(buf, ln, cap, tmp);
}

static void json_s_rec(Value v, char **buf, int64_t *ln, int64_t *cap);

typedef struct { char *ks; int64_t kn; Value val; } JsonMapKV;

static void json_s_rec(Value v, char **buf, int64_t *ln, int64_t *cap) {
    char tmp[32];
    switch (v.t) {
    case VT_NUL:
        sb_append_cstr(buf, ln, cap, "null");
        break;
    case VT_BOL:
        sb_append_cstr(buf, ln, cap, v.u.b ? "true" : "false");
        break;
    case VT_INT:
        snprintf(tmp, sizeof(tmp), "%lld", (long long)v.u.i);
        sb_append_cstr(buf, ln, cap, tmp);
        break;
    case VT_FLT:
        json_flt(v.u.d, buf, ln, cap);
        break;
    case VT_STR:
        json_quote(v.u.s->b, v.u.s->n, buf, ln, cap);
        break;
    case VT_LST: {
        sb_append_cstr(buf, ln, cap, "[");
        for (int64_t i = 0; i < v.u.l->n; i++) {
            if (i) sb_append_cstr(buf, ln, cap, ",");
            json_s_rec(v.u.l->it[i], buf, ln, cap);
        }
        sb_append_cstr(buf, ln, cap, "]");
        break;
    }
    case VT_MAP: {
        int64_t m = v.u.m->n;
        JsonMapKV *items = (JsonMapKV *)xmalloc(sizeof(JsonMapKV) * (size_t)(m ? m : 1));
        for (int64_t i = 0; i < m; i++) {
            items[i].ks = ft_to_str(v.u.m->ks[i], &items[i].kn);
            items[i].val = v.u.m->vs[i];
        }
        /* insertion sort by key string form (stable, like Python sorted) */
        for (int64_t i = 1; i < m; i++) {
            JsonMapKV key = items[i];
            int64_t j = i - 1;
            while (j >= 0) {
                int64_t n = items[j].kn < key.kn ? items[j].kn : key.kn;
                int c = memcmp(items[j].ks, key.ks, (size_t)n);
                if (c == 0) c = items[j].kn < key.kn ? -1 : (items[j].kn > key.kn ? 1 : 0);
                if (c <= 0) break;
                items[j + 1] = items[j];
                j--;
            }
            items[j + 1] = key;
        }
        sb_append_cstr(buf, ln, cap, "{");
        for (int64_t i = 0; i < m; i++) {
            if (i) sb_append_cstr(buf, ln, cap, ",");
            json_quote(items[i].ks, items[i].kn, buf, ln, cap);
            sb_append_cstr(buf, ln, cap, ":");
            json_s_rec(items[i].val, buf, ln, cap);
        }
        sb_append_cstr(buf, ln, cap, "}");
        for (int64_t i = 0; i < m; i++) free(items[i].ks);
        free(items);
        break;
    }
    default:
        ft_error("JsonS: unsupported type");
    }
}

static Value bif_JsonS(Value *a, int32_t n) {
    (void)n;
    char *buf = NULL;
    int64_t ln = 0, cap = 0;
    json_s_rec(a[0], &buf, &ln, &cap);
    Value r = make_str(buf ? buf : "", ln);
    free(buf);
    return r;
}

/* ---- JSON parse (subset: objects/arrays/strings/numbers/bool/null) ---- */
typedef struct { const char *s; int64_t i, n; } JPar;

static void jp_err(void) { ft_error("JsonP: invalid JSON"); }

static void jp_ws(JPar *p) {
    while (p->i < p->n && (p->s[p->i] == ' ' || p->s[p->i] == '\t' ||
                           p->s[p->i] == '\n' || p->s[p->i] == '\r'))
        p->i++;
}

static Value jp_val(JPar *p);

static int jp_hex4(JPar *p, unsigned *out) {
    unsigned v = 0;
    for (int k = 0; k < 4; k++) {
        if (p->i >= p->n) return 0;
        char c = p->s[p->i++];
        v <<= 4;
        if (c >= '0' && c <= '9') v |= (unsigned)(c - '0');
        else if (c >= 'a' && c <= 'f') v |= (unsigned)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') v |= (unsigned)(c - 'A' + 10);
        else return 0;
    }
    *out = v;
    return 1;
}

static void utf8_enc(unsigned cp, char **buf, int64_t *ln, int64_t *cap) {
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
    sb_append(buf, ln, cap, b, k);
}

static Value jp_str(JPar *p) {
    if (p->i >= p->n || p->s[p->i] != '"') jp_err();
    p->i++;
    char *buf = NULL;
    int64_t ln = 0, cap = 0;
    while (p->i < p->n) {
        unsigned char c = (unsigned char)p->s[p->i];
        if (c == '"') {
            p->i++;
            Value r = make_str(buf ? buf : "", ln);
            free(buf);
            return r;
        }
        if (c == '\\') {
            p->i++;
            if (p->i >= p->n) { free(buf); jp_err(); }
            char e = p->s[p->i++];
            switch (e) {
            case '"':  sb_append(&buf, &ln, &cap, "\"", 1); break;
            case '\\': sb_append(&buf, &ln, &cap, "\\", 1); break;
            case '/':  sb_append(&buf, &ln, &cap, "/", 1); break;
            case 'b':  sb_append(&buf, &ln, &cap, "\b", 1); break;
            case 'f':  sb_append(&buf, &ln, &cap, "\f", 1); break;
            case 'n':  sb_append(&buf, &ln, &cap, "\n", 1); break;
            case 'r':  sb_append(&buf, &ln, &cap, "\r", 1); break;
            case 't':  sb_append(&buf, &ln, &cap, "\t", 1); break;
            case 'u': {
                unsigned cp;
                if (!jp_hex4(p, &cp)) { free(buf); jp_err(); }
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (p->i + 1 < p->n && p->s[p->i] == '\\' && p->s[p->i + 1] == 'u') {
                        unsigned lo;
                        p->i += 2;
                        if (!jp_hex4(p, &lo)) { free(buf); jp_err(); }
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
                utf8_enc(cp, &buf, &ln, &cap);
                break;
            }
            default:
                free(buf);
                jp_err();
            }
            continue;
        }
        if (c < 0x20) { free(buf); jp_err(); }
        sb_append(&buf, &ln, &cap, p->s + p->i, 1);
        p->i++;
    }
    free(buf);
    jp_err();
    return make_null();
}

static Value jp_num(JPar *p) {
    int64_t start = p->i;
    int isflt = 0;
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
    int64_t len = p->i - start;
    char tmp[64];
    if (len >= (int64_t)sizeof(tmp)) jp_err();
    memcpy(tmp, p->s + start, (size_t)len);
    tmp[len] = 0;
    if (!isflt) {
        errno = 0;
        long long iv = strtoll(tmp, NULL, 10);
        if (errno == 0) return make_int((int64_t)iv);
    }
    return make_flt(strtod(tmp, NULL));
}

static Value jp_val(JPar *p) {
    jp_ws(p);
    if (p->i >= p->n) jp_err();
    char c = p->s[p->i];
    if (c == '{') {
        p->i++;
        Value m = make_map();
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
            map_set(m.u.m, k, v);
            jp_ws(p);
            if (p->i < p->n && p->s[p->i] == ',') { p->i++; continue; }
            if (p->i < p->n && p->s[p->i] == '}') { p->i++; return m; }
            jp_err();
        }
    }
    if (c == '[') {
        p->i++;
        Value arr = make_list(4);
        jp_ws(p);
        if (p->i < p->n && p->s[p->i] == ']') { p->i++; return arr; }
        for (;;) {
            list_push(arr.u.l, jp_val(p));
            jp_ws(p);
            if (p->i < p->n && p->s[p->i] == ',') { p->i++; continue; }
            if (p->i < p->n && p->s[p->i] == ']') { p->i++; return arr; }
            jp_err();
        }
    }
    if (c == '"') return jp_str(p);
    /* Python json.loads extensions: NaN / Infinity / -Infinity (exact case).
       -Infinity must be checked before the leading-'-' number path. */
    if (p->i + 9 <= p->n && memcmp(p->s + p->i, "-Infinity", 9) == 0) {
        p->i += 9;
        return make_flt(-INFINITY);
    }
    if (c == '-' || (c >= '0' && c <= '9')) return jp_num(p);
    if (p->i + 4 <= p->n && memcmp(p->s + p->i, "true", 4) == 0) {
        p->i += 4;
        return make_bool(1);
    }
    if (p->i + 5 <= p->n && memcmp(p->s + p->i, "false", 5) == 0) {
        p->i += 5;
        return make_bool(0);
    }
    if (p->i + 4 <= p->n && memcmp(p->s + p->i, "null", 4) == 0) {
        p->i += 4;
        return make_null();
    }
    if (p->i + 3 <= p->n && memcmp(p->s + p->i, "NaN", 3) == 0) {
        p->i += 3;
        return make_flt(NAN);
    }
    if (p->i + 8 <= p->n && memcmp(p->s + p->i, "Infinity", 8) == 0) {
        p->i += 8;
        return make_flt(INFINITY);
    }
    jp_err();
    return make_null();
}

static Value bif_JsonP(Value *a, int32_t n) {
    (void)n;
    int64_t slen;
    char *s = ft_to_str(a[0], &slen);
    JPar p;
    Value v;
    p.s = s;
    p.i = 0;
    p.n = slen;
    v = jp_val(&p);
    jp_ws(&p);
    if (p.i != p.n) {
        free(s);
        jp_err();
    }
    free(s);
    return v;
}

/* ---- time / glob ---- */
static Value bif_Now(Value *a, int32_t n) {
    (void)a;
    (void)n;
    return make_int((int64_t)wall_time());
}

static Value bif_FmtTime(Value *a, int32_t n) {
    (void)n;
    double t = as_num(a[0], "FmtTime");
    time_t tt = (time_t)t;
    struct tm *tms = gmtime(&tt);
    char out[64];
    if (!tms) ft_error("FmtTime: bad time");
    if (strftime(out, sizeof(out), "%Y-%m-%dT%H:%M:%SZ", tms) == 0)
        ft_error("FmtTime: bad time");
    return make_str_cstr(out);
}

static Value bif_Since(Value *a, int32_t n) {
    (void)n;
    double t = as_num(a[0], "Since");
    return make_flt(wall_time() - t);
}

static int64_t *utf8_cps(const char *s, int64_t n, int64_t *out_n) {
    int64_t nch = utf8_len(s, n);
    int64_t *cps = (int64_t *)xmalloc(sizeof(int64_t) * (size_t)(nch ? nch : 1));
    int64_t ci = 0;
    for (int64_t p = 0; p < n; ) {
        unsigned char c0 = (unsigned char)s[p];
        int64_t adv = 1;
        long cp = c0;
        if (c0 < 0x80) adv = 1;
        else if ((c0 & 0xE0) == 0xC0) {
            adv = 2;
            cp = ((c0 & 0x1F) << 6) | (s[p + 1] & 0x3F);
        } else if ((c0 & 0xF0) == 0xE0) {
            adv = 3;
            cp = ((c0 & 0x0F) << 12) | ((s[p + 1] & 0x3F) << 6) | (s[p + 2] & 0x3F);
        } else if ((c0 & 0xF8) == 0xF0) {
            adv = 4;
            cp = ((c0 & 0x07) << 18) | ((s[p + 1] & 0x3F) << 12) |
                 ((s[p + 2] & 0x3F) << 6) | (s[p + 3] & 0x3F);
        }
        cps[ci++] = cp;
        p += adv;
    }
    *out_n = ci;
    return cps;
}

static Value bif_Match(Value *a, int32_t n) {
    (void)n;
    int64_t sl, pl, ns, np;
    char *s = ft_to_str(a[0], &sl);
    char *pat = ft_to_str(a[1], &pl);
    int64_t *S = utf8_cps(s, sl, &ns);
    int64_t *P = utf8_cps(pat, pl, &np);
    int64_t i = 0, j = 0, star = -1, mark = 0;
    int matched = 1;
    free(s);
    free(pat);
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
    return make_bool(matched);
}

/* ---- concurrency: Go / Wait / Sleep / Chan / Put / Take / Par ----
   Real OS threads (Win32 / pthreads). Interpreter stack is thread-local;
   heap values are shared without locks (matches Python VM contract). */

struct FtTask {
    FtMutex  mu;
    FtCond   cv;
    int      done;
    Value    result;
    int      has_err;
    char     errmsg[512];
    int      err_line, err_col;
    FtThread th;
    int      joined;
    Value    fn;
    Value   *args;
    int32_t  argc;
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
static FtTask **g_tasks;
static int g_ntasks, g_task_cap;
static FtMutex g_tasks_mu;

static void task_register(FtTask *t) {
    ft_mutex_lock(&g_tasks_mu);
    if (g_ntasks >= g_task_cap) {
        g_task_cap = g_task_cap ? g_task_cap * 2 : 8;
        g_tasks = (FtTask **)xrealloc(g_tasks, sizeof(FtTask *) * (size_t)g_task_cap);
    }
    g_tasks[g_ntasks++] = t;
    ft_mutex_unlock(&g_tasks_mu);
}

static void task_wait_done(FtTask *t) {
    ft_mutex_lock(&t->mu);
    while (!t->done) ft_cond_wait(&t->cv, &t->mu);
    ft_mutex_unlock(&t->mu);
    if (!t->joined) {
        ft_thread_join(t->th);
        t->joined = 1;
    }
}

static void join_pending_tasks(void) {
    ft_mutex_lock(&g_tasks_mu);
    int n = g_ntasks;
    FtTask **ts = g_tasks;
    ft_mutex_unlock(&g_tasks_mu);
    for (int i = 0; i < n; i++) {
        FtTask *t = ts[i];
        if (!t) continue;
        task_wait_done(t);
    }
}

static void ft_task_main(void *arg) {
    FtTask *t = (FtTask *)arg;
    GuardCtx ctx;
    ctx.active = 1;
    ctx.saved_sp = 0;
    ctx.saved_depth = 0;
    GuardCtx *prev = g_guard;
    g_guard = &ctx;
    if (setjmp(ctx.env) == 0) {
        t->result = call_value(t->fn, t->args, t->argc);
        t->has_err = 0;
    } else {
        t->has_err = 1;
        memcpy(t->errmsg, g_errmsg, sizeof(t->errmsg));
        t->errmsg[sizeof(t->errmsg) - 1] = 0;
        t->err_line = g_err_line ? g_err_line : g_cur_ins_line;
        t->err_col  = g_err_col  ? g_err_col  : g_cur_ins_col;
    }
    g_guard = prev;
    ft_mutex_lock(&t->mu);
    t->done = 1;
    ft_cond_broadcast(&t->cv);
    ft_mutex_unlock(&t->mu);
}

static int is_callable(Value v) {
    return v.t == VT_FUN || v.t == VT_BIF;
}

static Value make_task(Value fn, Value *args, int32_t argc) {
    FtTask *t = (FtTask *)xmalloc(sizeof(FtTask));
    memset(t, 0, sizeof(*t));
    ft_mutex_init(&t->mu);
    ft_cond_init(&t->cv);
    t->fn = fn;
    t->argc = argc;
    t->args = NULL;
    if (argc > 0) {
        t->args = (Value *)xmalloc(sizeof(Value) * (size_t)argc);
        for (int32_t i = 0; i < argc; i++) t->args[i] = args[i];
    }
    task_register(t);
    if (!ft_thread_spawn(&t->th, t)) {
        /* spawn failed: run inline so Wait still yields a value */
        ft_task_main(t);
        t->joined = 1; /* no OS thread to join */
    }
    Value v;
    v.t = VT_TASK; v.u.task = t; v.pad = 0;
    return v;
}

static Value wait_one(Value x) {
    if (x.t != VT_TASK)
        ft_error("Wait: expected a Task from Go(...)");
    FtTask *t = x.u.task;
    task_wait_done(t);
    if (t->has_err) {
        /* surface the original error site (matches Python re-raise) */
        g_err_line = t->err_line;
        g_err_col = t->err_col;
        ft_error("%s", t->errmsg);
    }
    return t->result;
}

static Value bif_Go(Value *a, int32_t n) {
    if (n < 1) ft_error("Go: first argument must be a function");
    if (!is_callable(a[0]))
        ft_error("Go: first argument must be a function");
    return make_task(a[0], n > 1 ? a + 1 : NULL, n - 1);
}

static Value bif_Wait(Value *a, int32_t n) {
    (void)n;
    if (a[0].t == VT_LST) {
        int64_t k = a[0].u.l->n;
        Value out = make_list(k);
        for (int64_t i = 0; i < k; i++)
            list_push(out.u.l, wait_one(a[0].u.l->it[i]));
        return out;
    }
    return wait_one(a[0]);
}

static Value bif_Sleep(Value *a, int32_t n) {
    (void)n;
    int64_t ms = as_int(a[0]);
    ft_sleep_ms(ms);
    return make_null();
}

static Value bif_Chan(Value *a, int32_t n) {
    (void)a; (void)n;
    FtChan *c = (FtChan *)xmalloc(sizeof(FtChan));
    memset(c, 0, sizeof(*c));
    ft_mutex_init(&c->mu);
    ft_cond_init(&c->cv);
    Value v;
    v.t = VT_CHAN; v.u.chan = c; v.pad = 0;
    return v;
}

static Value bif_Put(Value *a, int32_t n) {
    (void)n;
    if (a[0].t != VT_CHAN)
        ft_error("Put: first argument must be a Chan");
    FtChan *c = a[0].u.chan;
    FtChanNode *node = (FtChanNode *)xmalloc(sizeof(FtChanNode));
    node->v = a[1];
    node->next = NULL;
    ft_mutex_lock(&c->mu);
    if (c->tail) c->tail->next = node;
    else c->head = node;
    c->tail = node;
    ft_cond_signal(&c->cv);
    ft_mutex_unlock(&c->mu);
    return a[1];
}

static Value bif_Take(Value *a, int32_t n) {
    (void)n;
    if (a[0].t != VT_CHAN)
        ft_error("Take: first argument must be a Chan");
    FtChan *c = a[0].u.chan;
    ft_mutex_lock(&c->mu);
    while (!c->head) ft_cond_wait(&c->cv, &c->mu);
    FtChanNode *node = c->head;
    c->head = node->next;
    if (!c->head) c->tail = NULL;
    ft_mutex_unlock(&c->mu);
    Value v = node->v;
    free(node);
    return v;
}

static Value bif_Par(Value *a, int32_t n) {
    (void)n;
    if (!is_callable(a[1]))
        ft_error("Par: second argument must be a function");
    Value seq = seq_copy(a[0], "Par");
    int64_t k = 0;
    if (seq.t == VT_LST) k = seq.u.l->n;
    Value tasks = make_list(k);
    for (int64_t i = 0; i < k; i++) {
        Value arg = seq.u.l->it[i];
        list_push(tasks.u.l, make_task(a[1], &arg, 1));
    }
    Value out = make_list(k);
    for (int64_t i = 0; i < k; i++)
        list_push(out.u.l, wait_one(tasks.u.l->it[i]));
    return out;
}

/* ---- module binding / main ---- */
static void bind_named_functions(void) {
    for (int32_t i = 0; i < g_mod->nprotos; i++) {
        const Proto *p = &g_mod->protos[i];
        if (p->name && p->name[0] != '<') {
            FtFun *f = (FtFun *)xmalloc(sizeof(FtFun));
            f->proto_idx = i;
            f->closure = g_globals;
            Value v;
            v.t = VT_FUN;
            v.u.f = f;
            v.pad = 0;
            frame_define(g_globals, p->name, v);
        }
    }
}

int ftvm_main(const ModuleDef *mod, int argc, char **argv) {
    g_mod = mod;
    g_argc = argc;
    g_argv = argv;
    g_sp = 0;
    g_depth = 0;
    g_iter_sp = 0;
    ft_mutex_init(&g_tasks_mu);
    ft_mutex_init(&g_print_mu);
    g_globals = frame_new(NULL);
    bind_named_functions();

    /* find last proto named "main" */
    int32_t main_idx = -1;
    for (int32_t i = 0; i < mod->nprotos; i++) {
        if (mod->protos[i].name && strcmp(mod->protos[i].name, "main") == 0)
            main_idx = i;
    }
    if (main_idx < 0) {
        fprintf(stderr, "ft error: no main()\n");
        return 1;
    }
    Frame *mf = frame_new(g_globals);
    const Proto *mp = &mod->protos[main_idx];
    for (int32_t i = 0; i < mp->nparams; i++)
        frame_define(mf, mp->params[i], make_null());
    g_depth = 1;
    exec_proto(mp, mf);
    /* join-all on exit: fire-and-forget Go() tasks finish before process end */
    join_pending_tasks();
    return 0;
}
