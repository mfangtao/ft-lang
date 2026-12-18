const fs = require("fs");
const path = require("path");

const wasmPath = process.argv[2] || "ft_examples/wasm_fib.wasm";
const bytes = fs.readFileSync(wasmPath);
let prints = [];
const imports = {
  env: {
    print: (x) => {
      prints.push(x);
      console.log(x);
    },
  },
};
WebAssembly.instantiate(bytes, imports).then((r) => {
  const e = r.instance.exports;
  if (e.ft_run_main) {
    const v = e.ft_run_main();
    console.log("main_ret", v);
  }
  if (e.f_fib) {
    console.log("fib20", e.f_fib(20));
  }
}).catch((e) => {
  console.error("wasm fail", e);
  process.exit(1);
});
