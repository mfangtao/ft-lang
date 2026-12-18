const fs = require("fs");
const path = require("path");

const wasmPath = process.argv[2] || "ft_examples/wasm_fib.wasm";
const bytes = fs.readFileSync(wasmPath);

const imports = {
  env: {
    print: (x) => {
      console.log(x);
    },
    print_str: (ptr, len) => {
      const mem = new Uint8Array(instance.exports.memory.buffer);
      const s = new TextDecoder().decode(mem.subarray(ptr, ptr + len));
      console.log(s);
    },
  },
};

let instance = null;
WebAssembly.instantiate(bytes, imports).then((r) => {
  instance = r.instance;
  const e = r.instance.exports;
  if (e.ft_run_main) {
    e.ft_run_main();
  }
}).catch((e) => {
  console.error("wasm fail", e);
  process.exit(1);
});
