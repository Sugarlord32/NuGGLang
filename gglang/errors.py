"""Error types for GGLang."""

from __future__ import annotations

from typing import List, Optional

from .flavor import append_error_note


class GGError(Exception):
    """Base class for everything GGLang raises."""


class GGSyntaxError(GGError):
    """A lexing or parsing error, with source position."""

    def __init__(self, message: str, line: int = 1, col: int = 1,
                 source: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.line = line
        self.col = col
        self.source = source

    def format(self, filename: Optional[str] = None,
               flavor: bool = False) -> str:
        where = f"line {self.line}, column {self.col}"
        if filename:
            where = f"{filename}:{self.line}:{self.col}"
        out = f"syntax error at {where}: {self.message}"
        if self.source is not None:
            lines = self.source.splitlines()
            if 1 <= self.line <= len(lines):
                text = lines[self.line - 1]
                out += f"\n  {self.line:>4} | {text}"
                caret = " " * max(0, self.col - 1)
                out += f"\n       | {caret}^"
        if flavor:
            out = append_error_note(out)
        return out


class IncompleteInputError(GGSyntaxError):
    """Raised when the input ends in the middle of a construct.

    The REPL uses this to decide whether to read another line.
    """


class TimelineCasualtyError(GGSyntaxError):
    """Raised when a parallel-universe branch is never merged with `>--`."""

    def __init__(self, message: str = "orphaned non-merged branch",
                 line: int = 1, col: int = 1,
                 source: Optional[str] = None):
        super().__init__(message, line, col, source)

    def format(self, filename: Optional[str] = None,
               flavor: bool = False) -> str:
        out = super().format(filename, flavor=False)
        out = out.replace("syntax error", "TimelineCasualtyError", 1)
        return append_error_note(out) if flavor else out


class GGRuntimeError(GGError):
    """A catchable runtime error with a GGLang-visible type name."""

    def __init__(self, type_name: str, message: str, line: Optional[int] = None,
                 stack: Optional[List[str]] = None):
        super().__init__(message)
        self.type_name = type_name
        self.message = message
        self.line = line
        self.stack = list(stack or [])

    def format(self, filename: Optional[str] = None,
               flavor: bool = False) -> str:
        loc = ""
        if self.line is not None:
            loc = f" (line {self.line}" + (f" in {filename}" if filename else "") + ")"
        out = f"{self.type_name}: {self.message}{loc}"
        for frame in self.stack:
            out += f"\n    from {frame}"
        return append_error_note(out) if flavor else out


class GGExit(GGError):
    """Raised by the built-in exit() to stop the process cleanly."""

    def __init__(self, code: int = 0):
        super().__init__(str(code))
        self.code = code
