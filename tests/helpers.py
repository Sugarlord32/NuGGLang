"""Shared helpers for the GGLang test suite (standard library only)."""

from __future__ import annotations

import io
from typing import List, Optional, Tuple

from gglang.errors import GGExit, GGRuntimeError, GGSyntaxError
from gglang.interpreter import Interpreter
from gglang.parser import parse


def run(source: str, argv: Optional[List[str]] = None,
        stdin: str = "", flavor: bool = True,
        seed: Optional[int] = None) -> Tuple[str, int]:
    """Run source, returning (stdout, exit_code).

    Runtime errors and syntax errors are allowed to propagate so tests can
    assert on their type and message. ``exit`` is converted into the returned
    exit code so it can be asserted without special handling.
    """
    out = io.StringIO()
    interp = Interpreter(argv=list(argv or []), stdout=out,
                         stdin=io.StringIO(stdin), filename="<test>",
                         flavor=flavor, seed=seed)
    program = parse(source)
    try:
        code = interp.run(program)
    except GGExit as exc:
        code = exc.code
    return out.getvalue(), code


def run_error(source: str, argv: Optional[List[str]] = None,
              stdin: str = "", flavor: bool = True,
              seed: Optional[int] = None) -> GGRuntimeError:
    """Run source and return the GGRuntimeError it raises."""
    out = io.StringIO()
    interp = Interpreter(argv=list(argv or []), stdout=out,
                         stdin=io.StringIO(stdin), filename="<test>",
                         flavor=flavor, seed=seed)
    program = parse(source)
    try:
        interp.run(program)
    except GGRuntimeError as exc:
        return exc
    raise AssertionError("expected a runtime error, but the program succeeded")


__all__ = ["run", "run_error", "GGExit", "GGRuntimeError", "GGSyntaxError"]
