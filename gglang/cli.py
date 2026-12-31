"""Command-line interface for GGLang."""

from __future__ import annotations

import sys
from typing import List, Optional, Tuple

from . import __version__
from .errors import (
    GGError, GGExit, GGRuntimeError, GGSyntaxError, IncompleteInputError,
)
from .flavor import flavor_enabled_from_env
from .interpreter import Interpreter
from .lexer import Lexer, tokenize
from .parser import Parser, parse
from .runtime import gg_inspect

USAGE = """\
GGLang {version} - a small, dependency-free, Ruby-inspired language

Usage:
  gglang <file.gg> [args...]     Run a GGLang program
  gglang -e <code> [args...]     Run source given on the command line
  gglang repl                    Start an interactive session
  gglang --check <file.gg>       Check syntax without running
  gglang --tokens <file.gg>      Print the token stream
  gglang --ast <file.gg>         Print the parsed syntax tree
  gglang quest [id] [file.gg]    Learn GGLang with interactive mini quests

Options:
  -e, --eval CODE     Evaluate CODE
  -c, --check         Syntax-check the program
      --tokens        Print lexer tokens
      --ast           Print the AST
      --debug         Trace execution to stderr
      --no-flavor     Disable playful error messages and notes
      --seed N        Seed random builtins and `maybe`
  -v, --version       Show version
  -h, --help          Show this help

When a script is run, arguments after its filename are available in ARGV.
""".format(version=__version__)


class _Options:
    def __init__(self) -> None:
        self.mode: Optional[str] = None      # eval, repl, file
        self.code: Optional[str] = None
        self.target: Optional[str] = None
        self.script_args: List[str] = []
        self.check = False
        self.tokens = False
        self.ast = False
        self.debug = False
        self.flavor: Optional[bool] = None
        self.seed: Optional[int] = None


def _parse_args(argv: List[str]) -> Tuple[Optional[_Options], Optional[int]]:
    opts = _Options()
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg in ("-h", "--help"):
            sys.stdout.write(USAGE)
            return None, 0
        if arg in ("-v", "--version"):
            sys.stdout.write(f"GGLang {__version__}\n")
            return None, 0
        if arg == "--debug":
            opts.debug = True
            i += 1
            continue
        if arg == "--no-flavor":
            opts.flavor = False
            i += 1
            continue
        if arg == "--seed" or arg.startswith("--seed="):
            if arg.startswith("--seed="):
                raw = arg.split("=", 1)[1]
            else:
                if i + 1 >= len(argv):
                    sys.stderr.write("gglang: option --seed requires an argument\n")
                    return None, 2
                raw = argv[i + 1]
                i += 1
            try:
                opts.seed = int(raw)
            except ValueError:
                sys.stderr.write("gglang: --seed expects an integer\n")
                return None, 2
            i += 1
            continue
        if arg in ("-c", "--check"):
            opts.check = True
            i += 1
            continue
        if arg == "--tokens":
            opts.tokens = True
            i += 1
            continue
        if arg == "--ast":
            opts.ast = True
            i += 1
            continue
        if arg in ("-e", "--eval"):
            if i + 1 >= len(argv):
                sys.stderr.write("gglang: option -e requires an argument\n")
                return None, 2
            opts.mode = "eval"
            opts.code = argv[i + 1]
            opts.script_args = argv[i + 2:]
            return opts, None
        if arg == "--":
            i += 1
            if i < len(argv) and opts.target is None:
                opts.target = argv[i]
                opts.script_args = argv[i + 1:]
            elif i < len(argv):
                opts.script_args = argv[i:]
            break
        if arg.startswith("-") and arg != "-":
            sys.stderr.write(f"gglang: unknown option '{arg}'\n")
            sys.stderr.write("Try 'gglang --help'.\n")
            return None, 2
        # First non-option: script path (or repl).
        opts.target = arg
        opts.script_args = argv[i + 1:]
        break
    return opts, None


def _read_source(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _load(opts: _Options) -> Tuple[str, str]:
    """Return (source, display_name)."""
    if opts.mode == "eval":
        return opts.code or "", "<eval>"
    assert opts.target is not None
    if opts.target == "-":
        return sys.stdin.read(), "<stdin>"
    return _read_source(opts.target), opts.target


def _use_flavor(opts: _Options) -> bool:
    if opts.flavor is not None:
        return opts.flavor
    return flavor_enabled_from_env()


def _run_repl(debug: bool = False, flavor: bool = True,
              seed: Optional[int] = None) -> int:
    interp = Interpreter(debug=debug, flavor=flavor, seed=seed)
    interactive = sys.stdin.isatty()
    if interactive:
        sys.stdout.write(f"GGLang {__version__} interactive session\n")
        sys.stdout.write("Type 'exit' or press Ctrl-D to quit.\n")
    buffer: List[str] = []

    def prompt() -> str:
        return "gg> " if not buffer else "..> "

    while True:
        try:
            if interactive:
                line = input(prompt())
            else:
                line = sys.stdin.readline()
                if line == "":
                    break
                line = line.rstrip("\n")
        except EOFError:
            if interactive:
                sys.stdout.write("\n")
            break
        except KeyboardInterrupt:
            if interactive:
                sys.stdout.write("\n")
            buffer.clear()
            continue

        stripped = line.strip()
        if not buffer and stripped in ("exit", "quit"):
            break
        if not buffer and not stripped:
            continue
        buffer.append(line)
        source = "\n".join(buffer)
        try:
            program = parse(source)
        except IncompleteInputError:
            continue
        except GGSyntaxError as exc:
            sys.stdout.write(exc.format(flavor=flavor) + "\n")
            buffer.clear()
            continue

        buffer.clear()
        try:
            value = interp.execute_block(program.statements, interp.global_env)
            if value is not None:
                sys.stdout.write(f"=> {gg_inspect(value)}\n")
        except GGExit as exc:
            return exc.code
        except GGRuntimeError as exc:
            sys.stdout.write(exc.format(flavor=flavor) + "\n")
        except KeyboardInterrupt:
            sys.stdout.write("\nInterrupted\n")
        except Exception as exc:  # pragma: no cover - internal safety net
            sys.stdout.write(f"internal error: {type(exc).__name__}: {exc}\n")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "quest":
        from .quests import quest_main
        return quest_main(argv[1:])
    opts, early = _parse_args(argv)
    if early is not None:
        return early
    assert opts is not None
    use_flavor = _use_flavor(opts)

    if opts.target == "quest" and opts.mode is None and not opts.check \
            and not opts.tokens and not opts.ast:
        from .quests import quest_main
        return quest_main(opts.script_args)

    if opts.target == "repl" and opts.mode is None and not opts.check \
            and not opts.tokens and not opts.ast:
        return _run_repl(debug=opts.debug, flavor=use_flavor,
                         seed=opts.seed)

    if opts.mode is None and opts.target is None:
        # No arguments: start the REPL when interactive, otherwise show usage.
        if sys.stdin.isatty():
            return _run_repl(debug=opts.debug, flavor=use_flavor,
                             seed=opts.seed)
        sys.stdout.write(USAGE)
        return 0

    try:
        source, name = _load(opts)
    except OSError as exc:
        sys.stderr.write(f"gglang: cannot read '{opts.target}': {exc.strerror or exc}\n")
        return 2

    # Debugging views -----------------------------------------------------
    if opts.tokens:
        try:
            toks = tokenize(source)
        except GGError as exc:
            sys.stderr.write(_format_error(exc, name, use_flavor) + "\n")
            return 1
        for tok in toks:
            sys.stdout.write(f"{tok.line:>4}:{tok.col:<3} {tok.kind:<8} {tok.value!r}\n")
        return 0

    if opts.ast:
        try:
            lexer = Lexer(source)
            program = Parser(lexer.tokenize(), lexer.source).parse_program()
        except GGError as exc:
            sys.stderr.write(_format_error(exc, name, use_flavor) + "\n")
            return 1
        sys.stdout.write(repr(program) + "\n")
        return 0

    # Parse ---------------------------------------------------------------
    try:
        program = parse(source)
    except GGError as exc:
        sys.stderr.write(_format_error(exc, name, use_flavor) + "\n")
        return 1

    if opts.check:
        sys.stdout.write(f"{name}: syntax OK\n")
        return 0

    # Execute -------------------------------------------------------------
    interp = Interpreter(debug=opts.debug, argv=opts.script_args,
                         filename=name, flavor=use_flavor, seed=opts.seed)
    try:
        return interp.run(program)
    except GGExit as exc:
        return exc.code
    except GGRuntimeError as exc:
        sys.stderr.write(_format_error(exc, name, use_flavor) + "\n")
        return 1
    except KeyboardInterrupt:
        sys.stderr.write("gglang: interrupted\n")
        return 130
    except RecursionError:
        sys.stderr.write("gglang: RuntimeError: maximum recursion depth exceeded\n")
        return 1


def _format_error(exc: GGError, name: str, flavor: bool = False) -> str:
    filename = name if name != "<eval>" else None
    if isinstance(exc, GGSyntaxError):
        return exc.format(filename, flavor=flavor)
    if isinstance(exc, GGRuntimeError):
        return exc.format(filename, flavor=flavor)
    return str(exc)


if __name__ == "__main__":
    sys.exit(main())
