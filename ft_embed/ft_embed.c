/* ft_embed.c — embed the FT VM (CPython hosts ft.api).
 *
 * Lifecycle:  ft_embed_open → ft_embed_eval* → ft_embed_close
 * FFI:        ft_embed_register(name, fn) makes ccall(name, ...) work in FT.
 */
#include "ft_embed.h"

#include <Python.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FT_EMBED_ABI "1"

struct FT_Embed {
    int ready;
    PyObject* run_fn;      /* ft.api.run */
    PyObject* register_fn; /* ft.builtins.register_ccall */
};

/* ---- host ccall table ------------------------------------------------ */

typedef struct {
    FT_CCallFn fn;
    char name[128];
} HostEntry;

#define HOST_MAX 64
static HostEntry g_host[HOST_MAX];
static int g_host_n = 0;

static HostEntry* host_find(const char* name) {
    int i;
    for (i = 0; i < g_host_n; i++) {
        if (strcmp(g_host[i].name, name) == 0) return &g_host[i];
    }
    return NULL;
}

static const char* py_to_text(PyObject* o, char* scratch, size_t n) {
    if (!o || o == Py_None) {
        snprintf(scratch, n, "null");
        return scratch;
    }
    if (PyBool_Check(o)) {
        snprintf(scratch, n, "%s", (o == Py_True) ? "true" : "false");
        return scratch;
    }
    if (PyLong_Check(o)) {
        snprintf(scratch, n, "%lld", (long long)PyLong_AsLongLong(o));
        return scratch;
    }
    if (PyFloat_Check(o)) {
        snprintf(scratch, n, "%.17g", PyFloat_AsDouble(o));
        return scratch;
    }
    if (PyUnicode_Check(o)) {
        /* JSON-ish string */
        const char* u = PyUnicode_AsUTF8(o);
        snprintf(scratch, n, "\"%s\"", u ? u : "");
        return scratch;
    }
    {
        PyObject* s = PyObject_Str(o);
        const char* u = s ? PyUnicode_AsUTF8(s) : NULL;
        snprintf(scratch, n, "%s", u ? u : "null");
        Py_XDECREF(s);
    }
    return scratch;
}

/* Python callable: _ft_host_<name>(*args) → C FT_CCallFn */
static PyObject* host_call(PyObject* self, PyObject* args) {
    const char* name;
    HostEntry* ent;
    char args_json[1024];
    char out[1024];
    size_t pos = 0;
    Py_ssize_t i, n;

    name = PyCapsule_GetPointer(self, "ft_embed.host");
    if (!name) {
        PyErr_SetString(PyExc_RuntimeError, "ft_embed: bad host capsule");
        return NULL;
    }
    ent = host_find(name);
    if (!ent) {
        PyErr_SetString(PyExc_LookupError, "ccall: host function not registered");
        return NULL;
    }
    n = args ? PyTuple_Size(args) : 0;
    pos += (size_t)snprintf(args_json + pos, sizeof args_json - pos, "[");
    for (i = 0; i < n; i++) {
        PyObject* it = PyTuple_GetItem(args, i);
        char scratch[256];
        const char* s = py_to_text(it, scratch, sizeof scratch);
        if (i > 0)
            pos += (size_t)snprintf(args_json + pos, sizeof args_json - pos, ",");
        pos += (size_t)snprintf(args_json + pos, sizeof args_json - pos, "%s", s);
    }
    snprintf(args_json + pos, sizeof args_json - pos, "]");
    out[0] = 0;
    if (ent->fn(args_json, out, (int)sizeof out) != 0) {
        PyErr_SetString(PyExc_RuntimeError, out[0] ? out : "ccall host failed");
        return NULL;
    }
    /* Host writes a Python/JSON literal into out; evaluate it. */
    return PyRun_String(out[0] ? out : "None", Py_eval_input,
                        PyEval_GetGlobals(), PyEval_GetGlobals());
}

static PyMethodDef host_methods[] = {
    {"ft_host_call", host_call, METH_VARARGS, "FT ccall host trampoline"},
    {NULL, NULL, 0, NULL}
};

/* ---- helpers --------------------------------------------------------- */

static void copy_out(char* dst, int cap, const char* src) {
    if (!dst || cap <= 0) return;
    snprintf(dst, (size_t)cap, "%s", src ? src : "");
}

static void py_err_to(char* out, int out_cap, const char* prefix) {
    PyObject *t, *v, *tb;
    const char* msg = "unknown Python error";
    char buf[640];
    PyErr_Fetch(&t, &v, &tb);
    if (v) {
        PyObject* s = PyObject_Str(v);
        if (s) {
            const char* m = PyUnicode_AsUTF8(s);
            if (m) msg = m;
            Py_DECREF(s);
        }
    }
    snprintf(buf, sizeof buf, "%s: %s", prefix ? prefix : "ft_embed", msg);
    copy_out(out, out_cap, buf);
    if (!out || out_cap <= 0) fprintf(stderr, "%s\n", buf);
    Py_XDECREF(t);
    Py_XDECREF(v);
    Py_XDECREF(tb);
}

static PyObject* import_ft_api(const char* root) {
    if (root && root[0]) {
        PyObject* sys = PyImport_ImportModule("sys");
        if (sys) {
            PyObject* path = PyObject_GetAttrString(sys, "path");
            PyObject* r = PyUnicode_FromString(root);
            if (path && r) PyList_Insert(path, 0, r);
            Py_XDECREF(r);
            Py_XDECREF(path);
            Py_DECREF(sys);
        }
    }
    return PyImport_ImportModule("ft.api");
}

/* ---- open / close ---------------------------------------------------- */

const char* ft_embed_version(void) {
    return "ft_embed/" FT_EMBED_ABI;
}

FT_Embed* ft_embed_open(const char* ft_package_root) {
    FT_Embed* e;
    PyObject* api;
    PyObject* bm;
    const char* root = ft_package_root;

    if (!root || !root[0]) root = getenv("FT_EMBED_ROOT");
    if (!root || !root[0]) root = ".";

    if (!Py_IsInitialized()) Py_Initialize();

    e = (FT_Embed*)calloc(1, sizeof *e);
    if (!e) return NULL;

    api = import_ft_api(root);
    if (!api) {
        char msg[512];
        py_err_to(msg, sizeof msg, "ft_embed_open: cannot import ft.api "
                  "(pass ft_package_root or set FT_EMBED_ROOT)");
        fprintf(stderr, "%s\n", msg);
        free(e);
        return NULL;
    }
    e->run_fn = PyObject_GetAttrString(api, "run");
    Py_DECREF(api);
    if (!e->run_fn) {
        fprintf(stderr, "ft_embed_open: ft.api.run missing\n");
        ft_embed_close(e);
        return NULL;
    }

    bm = PyImport_ImportModule("ft.builtins");
    if (bm) {
        e->register_fn = PyObject_GetAttrString(bm, "register_ccall");
        Py_DECREF(bm);
    }

    e->ready = 1;
    return e;
}

void ft_embed_close(FT_Embed* e) {
    if (!e) return;
    Py_XDECREF(e->run_fn);
    Py_XDECREF(e->register_fn);
    free(e);
    /* Do not Py_Finalize(): a host may share the interpreter. */
}

/* ---- eval ------------------------------------------------------------ */

static int run_source(FT_Embed* e, const char* source, int result_only,
                      char* out, int out_cap) {
    PyObject* globals;
    PyObject* cap;
    PyObject* drv;
    const char* kResult = "__ft_result_only";

    if (!e || !e->ready) {
        copy_out(out, out_cap, "ft_embed: not initialized");
        return 1;
    }

    globals = PyDict_New();
    if (!globals) {
        copy_out(out, out_cap, "ft_embed: oom");
        return 1;
    }
    PyDict_SetItemString(globals, "__builtins__", PyEval_GetBuiltins());
    PyDict_SetItemString(globals, "__ft_run", e->run_fn);
    {
        PyObject* srcobj = PyUnicode_FromString(source ? source : "");
        if (!srcobj) {
            Py_DECREF(globals);
            copy_out(out, out_cap, "ft_embed: bad source");
            return 1;
        }
        PyDict_SetItemString(globals, "__ft_src", srcobj);
        Py_DECREF(srcobj);
    }
    PyDict_SetItemString(globals, kResult, result_only ? Py_True : Py_False);

    drv = PyRun_String(
        "import io, contextlib\n"
        "__ft_buf = io.StringIO()\n"
        "__ft_ret = None\n"
        "__ft_err = None\n"
        "try:\n"
        "    with contextlib.redirect_stdout(__ft_buf):\n"
        "        __ft_ret = __ft_run(__ft_src, '.', None)\n"
        "except Exception as __e:\n"
        "    __ft_err = __e\n"
        "if __ft_err is not None:\n"
        "    __ft_out = 'error: ' + str(__ft_err)\n"
        "else:\n"
        "    __ft_s = __ft_buf.getvalue()\n"
        "    if __ft_result_only:\n"
        "        __ft_out = 'null' if __ft_ret is None else str(__ft_ret)\n"
        "    else:\n"
        "        __ft_r = '' if __ft_ret is None else str(__ft_ret)\n"
        "        __ft_out = (__ft_s + __ft_r) if __ft_r else (__ft_s or 'null')\n",
        Py_file_input, globals, globals);
    if (!drv) {
        py_err_to(out, out_cap, "ft_embed: eval");
        Py_DECREF(globals);
        return 1;
    }
    Py_DECREF(drv);

    cap = PyDict_GetItemString(globals, "__ft_out");
    if (cap && PyUnicode_Check(cap)) {
        copy_out(out, out_cap, PyUnicode_AsUTF8(cap));
    } else {
        copy_out(out, out_cap, "ft_embed: no result");
        Py_DECREF(globals);
        return 1;
    }
    Py_DECREF(globals);
    return (out && out_cap > 7 && strncmp(out, "error: ", 7) == 0) ? 1 : 0;
}

int ft_embed_eval(FT_Embed* e, const char* source, char* out, int out_cap) {
    return run_source(e, source, 0, out, out_cap);
}

int ft_embed_eval_result(FT_Embed* e, const char* source, char* out, int out_cap) {
    return run_source(e, source, 1, out, out_cap);
}

int ft_embed_eval_expr(FT_Embed* e, const char* expr, char* out, int out_cap) {
    char buf[4096];
    if (!expr) {
        copy_out(out, out_cap, "ft_embed: null expr");
        return 1;
    }
    snprintf(buf, sizeof buf, "F main() = %s\n", expr);
    return ft_embed_eval_result(e, buf, out, out_cap);
}

/* ---- ccall registration ---------------------------------------------- */

int ft_embed_register(FT_Embed* e, const char* name, FT_CCallFn fn) {
    HostEntry* ent;
    PyObject* capsule;
    PyObject* pyfn;
    PyObject* args;
    PyObject* r;

    if (!e || !e->ready || !name || !fn) return 1;
    ent = host_find(name);
    if (!ent) {
        if (g_host_n >= HOST_MAX) return 1;
        ent = &g_host[g_host_n++];
        snprintf(ent->name, sizeof ent->name, "%s", name);
    }
    ent->fn = fn;

    if (!e->register_fn) return 0; /* ccall will error at call time */

    capsule = PyCapsule_New(ent->name, "ft_embed.host", NULL);
    if (!capsule) return 1;
    pyfn = PyCFunction_NewEx(&host_methods[0], capsule, NULL);
    Py_DECREF(capsule);
    if (!pyfn) return 1;

    args = Py_BuildValue("(sO)", name, pyfn);
    Py_DECREF(pyfn);
    if (!args) return 1;
    r = PyObject_CallObject(e->register_fn, args);
    Py_DECREF(args);
    if (!r) {
        py_err_to(NULL, 0, "ft_embed_register");
        return 1;
    }
    Py_DECREF(r);
    return 0;
}
