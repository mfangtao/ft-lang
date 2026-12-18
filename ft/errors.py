"""Unified FT errors: every error carries line:col when known."""
from __future__ import annotations

from typing import Optional


class FTError(Exception):
    """Runtime / toolchain error. `line`/`col` are 1-based source positions."""

    def __init__(self, message: str, line: Optional[int] = None,
                 col: Optional[int] = None, file: Optional[str] = None) -> None:
        self.message = message
        self.line = line or None
        self.col = col or None
        self.file = file
        super().__init__(message)

    def locate(self, line: Optional[int], col: Optional[int]) -> "FTError":
        """Attach a position if none is set yet (innermost frame wins)."""
        if self.line is None and line:
            self.line = line
            self.col = col or 0
        return self

    def format(self, file: Optional[str] = None) -> str:
        """`file:line:col: message`, degrading gracefully when unknown."""
        f = file if file is not None else self.file
        if self.line:
            loc = f"{self.line}:{self.col or 0}"
            return f"{f}:{loc}: {self.message}" if f else f"{loc}: {self.message}"
        return f"{f}: {self.message}" if f else self.message

    def __str__(self) -> str:
        return self.format()


class FTLexError(FTError):
    pass


class FTParseError(FTError):
    pass
