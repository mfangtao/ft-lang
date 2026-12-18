/* embed_demo.c — minimal C host that embeds the FT VM.
 *
 * Build (vcvars64 + conda/anaconda Python):
 *   cl /nologo /O2 /utf-8 /std:c11 ^
 *      /I"%CONDA_PREFIX%\Include" ^
 *      embed_demo.c ft_embed.c ^
 *      /Fe:embed_demo.exe /link /LIBPATH:"%CONDA_PREFIX%\libs" python311.lib
 *
 * Run:  embed_demo.exe [ft_repo_root]
 */
#include "ft_embed.h"
#include <stdio.h>
#include <string.h>

static int host_double(const char* args_json, char* out, int out_cap) {
    /* args looks like [21]; parse the first integer (demo only). */
    int x = 0;
    const char* p = args_json ? args_json : "[]";
    while (*p && (*p < '0' || *p > '9') && *p != '-') p++;
    if (sscanf(p, "%d", &x) != 1) {
        snprintf(out, (size_t)out_cap, "host_double: bad args %s", args_json);
        return 1;
    }
    snprintf(out, (size_t)out_cap, "%d", x * 2);
    return 0;
}

int main(int argc, char** argv) {
    char buf[512];
    FT_Embed* e;
    int rc;
    const char* root = (argc > 1) ? argv[1] : NULL;

    e = ft_embed_open(root);
    if (!e) {
        fprintf(stderr, "embed_demo: ft_embed_open failed\n");
        return 1;
    }
    printf("embed %s\n", ft_embed_version());

    rc = ft_embed_eval(e, "F main(){O(\"hi\") return 40+2}", buf, sizeof buf);
    printf("eval      rc=%d out=%s\n", rc, buf);

    rc = ft_embed_eval_expr(e, "6*7", buf, sizeof buf);
    printf("expr      rc=%d out=%s\n", rc, buf);

    ft_embed_register(e, "host_double", host_double);
    rc = ft_embed_eval(e,
        "F main(){O(ccall(\"host_double\", 21)) return 0}",
        buf, sizeof buf);
    printf("ccall     rc=%d out=%s\n", rc, buf);

    ft_embed_close(e);
    return 0;
}
