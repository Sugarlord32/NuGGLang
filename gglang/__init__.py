"""GGLang - a small, dependency-free, Ruby-inspired language."""

__version__ = "1.1.0"

from .errors import (
    GGError, GGRuntimeError, GGSyntaxError, IncompleteInputError,
    TimelineCasualtyError,
)
from .parser import parse
from .interpreter import Interpreter, run_source

__all__ = [
    "__version__", "GGError", "GGRuntimeError", "GGSyntaxError",
    "IncompleteInputError", "TimelineCasualtyError", "parse", "Interpreter",
    "run_source",
]
