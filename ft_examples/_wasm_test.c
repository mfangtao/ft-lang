/* FT freestanding wasm32 */
__attribute__((import_module("env"), import_name("print")))
void ft_print(int x);
__attribute__((export_name("f_fib")))
int f_fib(int n) {
  return ((n < 2) ? n : (f_fib((n - 1)) + f_fib((n - 2))));
}

__attribute__((export_name("f_main")))
int f_main(void) {
  (void)((ft_print(f_fib(10)), 0));
  return f_fib(20);
}

__attribute__((export_name("ft_run_main")))
int ft_run_main(void) { return (int)f_main(); }
