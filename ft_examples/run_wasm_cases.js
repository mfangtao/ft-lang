// Batch error-case runner for wasm_min parity tests.
// argv[2] = .wasm path, argv[3] = number of exported f_e{i} cases.
// Each case must trap (unreachable from ft_die); a trap does not poison
// the instance, so one module can host every error case.
// Prints:
//   ##results##
//   trap|ok   (one line per case)
const fs = require("fs");

const wasmPath = process.argv[2];
const n = parseInt(process.argv[3] || "0", 10);
if (!wasmPath || !Number.isInteger(n) || n <= 0) {
  console.error("usage: node run_wasm_cases.js FILE.wasm N");
  process.exit(2);
}
const bytes = fs.readFileSync(wasmPath);

// swallow program prints — error cases are judged by trap vs no-trap only
const imports = {
  env: {
    print: () => {},
    print_str: () => {},
  },
};

WebAssembly.instantiate(bytes, imports)
  .then((r) => {
    const out = [];
    for (let i = 0; i < n; i++) {
      const fn = r.instance.exports["f_e" + i];
      if (!fn) {
        out.push("missing");
        continue;
      }
      try {
        fn();
        out.push("ok");
      } catch (e) {
        out.push("trap");
      }
    }
    console.log("##results##");
    for (const x of out) console.log(x);
  })
  .catch((e) => {
    console.error("wasm fail", e);
    process.exit(1);
  });
