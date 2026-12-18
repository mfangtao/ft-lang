"""FT language — abstract, token-efficient language for AI agents.

Pipeline: source → lexer → parser (AST) → compiler (bytecode) → stack VM.
"""
from .api import run, run_file, compile_source, disasm
from .version import __version__

__all__ = ["run", "run_file", "compile_source", "disasm", "__version__"]
