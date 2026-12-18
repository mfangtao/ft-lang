"""Run all ft_docs/cookbook/*.ft against their `// expect:` lines. Reports pass count.

Files with `// expect:` blocks are compared line-by-line to captured stdout;
files without one just have to run cleanly (no error)."""
from __future__ import annotations

import io
import contextlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ft.api import run  # noqa: E402

COOKBOOK = ROOT / "ft_docs" / "cookbook"


def expected_of(src: str):
    out = []
    for line in src.splitlines():
        s = line.strip()
        if s.startswith("// expect:"):
            out.append(s[len("// expect:"):].strip())
    return out


def main() -> int:
    files = sorted(COOKBOOK.glob("*.ft"))
    if not files:
        print("no cookbook files found")
        return 1
    passed = 0
    for f in files:
        src = f.read_text(encoding="utf-8")
        exp = expected_of(src)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                run(src, base_dir=str(f.parent))
            if not exp:
                # no `// expect:` block: just require a clean run (exit 0, no error)
                passed += 1
                print(f"PASS {f.name} (run-only)")
                continue
            got = buf.getvalue().splitlines()
            if got == exp:
                passed += 1
                print(f"PASS {f.name}")
            else:
                print(f"FAIL {f.name}")
                for i in range(max(len(got), len(exp))):
                    g = got[i] if i < len(got) else "<missing>"
                    e = exp[i] if i < len(exp) else "<missing>"
                    if g != e:
                        print(f"  line {i+1}: got {g!r} want {e!r}")
        except Exception as e:
            print(f"FAIL {f.name}: {type(e).__name__}: {e}")
    print(f"\n{passed}/{len(files)} passed")
    return 0 if passed == len(files) else 1


if __name__ == "__main__":
    raise SystemExit(main())
