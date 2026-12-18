from .interpreter import run_source
import sys


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python -m mint <file.mint>", file=sys.stderr)
        return 2
    path = sys.argv[1]
    with open(path, encoding="utf-8") as f:
        src = f.read()
    try:
        run_source(src)
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
