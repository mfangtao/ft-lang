/* ft_embed.h — C host API for embedding the FT language VM.
 *
 * Minimal lifecycle:
 *   FT_Embed* e = ft_embed_open(NULL);
 *   char buf[256];
 *   ft_embed_eval(e, "F main(){O(\"hi\") return 40+2}", buf, sizeof buf);
 *   // buf == "hi\n42"  (O() prints + main's return value)
 *   ft_embed_close(e);
 *
 * Compile (MSVC, after vcvars64):
 *   cl /nologo /O2 /utf-8 /std:c11 ^
 *      /I"%PYTHONHOME%\Include" embed_demo.c ft_embed.c ^
 *      /Fe:embed_demo.exe /link /LIBPATH:"%PYTHONHOME%\libs" python311.lib
 *
 * See ft_docs/FFI.md for the full matrix (embed / ccall / compiled-link).
 */
#ifndef FT_EMBED_H
#define FT_EMBED_H

#ifdef __cplusplus
extern "C" {
#endif

typedef struct FT_Embed FT_Embed;

/* Host function invoked from FT as ccall(name, args...).
   args_json is a JSON array of the argument values; write the result as JSON
   into out (NUL-terminated). Return 0 on success. */
typedef int (*FT_CCallFn)(const char* args_json, char* out, int out_cap);

/* Initialize the embedded FT VM.
   ft_package_root: directory that contains the `ft` package (repo root),
   or NULL to use FT_EMBED_ROOT / PYTHONPATH / current dir heuristics.
   Returns NULL on failure (message on stderr). */
FT_Embed* ft_embed_open(const char* ft_package_root);

/* Run an FT source string that defines main(). Captures O() prints and the
   return value of main into `out` as text. Returns 0 on success; on error
   returns non-zero and writes the message into `out`. */
int ft_embed_eval(FT_Embed* e, const char* source, char* out, int out_cap);

/* Like ft_embed_eval but returns only main()'s return value (no O capture). */
int ft_embed_eval_result(FT_Embed* e, const char* source, char* out, int out_cap);

/* Evaluate a single expression by wrapping: F main() = <expr>. */
int ft_embed_eval_expr(FT_Embed* e, const char* expr, char* out, int out_cap);

/* Register a host C function for ccall(name, ...) inside this VM. */
int ft_embed_register(FT_Embed* e, const char* name, FT_CCallFn fn);

/* Shut down the VM and free the handle. Safe on NULL. */
void ft_embed_close(FT_Embed* e);

/* Version string of the embed ABI (not the language version). */
const char* ft_embed_version(void);

#ifdef __cplusplus
}
#endif

#endif /* FT_EMBED_H */
