/* FT native bytecode VM — public types shared with generated program data. */
#ifndef FTVM_H
#define FTVM_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ---- value tags ---- */
enum {
    VT_NUL = 0,
    VT_BOL = 1,
    VT_INT = 2,
    VT_FLT = 3,
    VT_STR = 4,
    VT_LST = 5,
    VT_MAP = 6,
    VT_REC = 7,
    VT_FUN = 8,
    VT_BIF = 9,
    VT_TASK = 10,   /* Go(...) handle */
    VT_CHAN = 11    /* Chan() unbounded MPMC queue */
};

typedef struct FtStr  FtStr;
typedef struct FtLst  FtLst;
typedef struct FtMap  FtMap;
typedef struct FtRec  FtRec;
typedef struct FtFun  FtFun;
typedef struct FtTask FtTask;
typedef struct FtChan FtChan;
typedef struct Frame Frame;

typedef struct Value {
    int32_t t;
    int32_t pad;
    union {
        int64_t i;
        double  d;
        int32_t b;
        FtStr  *s;
        FtLst  *l;
        FtMap  *m;
        FtRec  *r;
        FtFun  *f;
        FtTask *task;
        FtChan *chan;
        int32_t bif;
    } u;
} Value;

struct FtStr {
    int64_t n;     /* byte length */
    char   *b;     /* nul-terminated UTF-8 */
};

struct FtLst {
    int64_t n, cap;
    Value  *it;
};

struct FtMap {
    int64_t n, cap;
    Value  *ks;
    Value  *vs;
};

struct FtRec {
    const char  *type_name;
    int64_t      n;
    const char **fn;   /* field names */
    Value       *fv;
};

struct FtFun {
    int32_t  proto_idx;
    Frame   *closure;  /* NULL → globals */
};

/* ---- bytecode module (generated) ---- */
enum {
    C_NUL = 0, C_BOL = 1, C_INT = 2, C_FLT = 3, C_STR = 4
};

typedef struct Const {
    int32_t     k;
    int64_t     i;
    double      d;
    const char *s;   /* UTF-8 for C_STR */
} Const;

typedef struct Ins {
    int16_t  op;
    int16_t  pad;
    int32_t  a0, a1, a2;
} Ins;

/* opcodes — keep in sync with ft/opcodes.py */
enum {
    OP_LOAD_CONST    = 1,
    OP_LOAD_NAME     = 2,
    OP_STORE_NAME    = 3,
    OP_LOAD_INDEX    = 4,
    OP_STORE_INDEX   = 5,
    OP_LOAD_FIELD    = 6,
    OP_BINOP         = 7,
    OP_UNOP          = 8,
    OP_CALL          = 9,
    OP_MAKE_LIST     = 10,
    OP_MAKE_MAP      = 11,
    OP_MAKE_REC      = 12,
    OP_MAKE_LAMBDA   = 13,
    OP_JUMP          = 14,
    OP_JUMP_IF_FALSE = 15,
    OP_JUMP_IF_TRUE  = 16,
    OP_RETURN        = 17,
    OP_POP           = 18,
    OP_DUP           = 19,
    OP_ITER_NEW      = 20,
    OP_ITER_NEXT     = 21,
    OP_ITER_POP      = 22,
    OP_BUILD_FN      = 23
};

/* binop codes (a0 of OP_BINOP) */
enum {
    B_ADD = 0, B_SUB, B_MUL, B_DIV, B_MOD,
    B_EQ, B_NE, B_LT, B_GT, B_LE, B_GE,
    B_AND, B_OR, B_IN
};

/* unop codes (a0 of OP_UNOP) */
enum { U_NEG = 0, U_NOT = 1 };

typedef struct Proto {
    const char  *name;
    int32_t      nparams;
    const char **params;
    int32_t      ncode;
    const Ins   *code;
    int32_t      nconsts;
    const Const *consts;
    int32_t      nnames;
    const char **names;
    /* per-instruction 1-based source positions (len == ncode; may be NULL) */
    const int32_t *lines;
    const int32_t *cols;
} Proto;

typedef struct RecDef {
    const char  *name;
    int32_t      nfields;
    const char **fields;
} RecDef;

typedef struct ModuleDef {
    int32_t       nprotos;
    const Proto  *protos;
    int32_t       nrecs;
    const RecDef *recs;
    /* flat table of MAKE_REC field-name pointers; a2 of MAKE_REC indexes here */
    int32_t       nrec_keys;
    const char  **rec_keys;
} ModuleDef;

/* Run the module's main() (or last proto named main). Returns process exit code. */
int ftvm_main(const ModuleDef *mod, int argc, char **argv);

#ifdef __cplusplus
}
#endif

#endif /* FTVM_H */
