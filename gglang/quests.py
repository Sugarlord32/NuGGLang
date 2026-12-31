"""Built-in teaching quests for GGLang.

Quests are small, runnable lessons. Each one has a prompt, starter code,
progressive hints, a reference solution, and a set of GGLang `assert` tests.
Learners can work interactively (`gglang quest <id>`) or edit a file and check
it (`gglang quest <id> file.gg`).
"""

from __future__ import annotations

import io
import os
import sys
import textwrap
from dataclasses import dataclass
from typing import List, Optional, Sequence, TextIO, Tuple

from .errors import (
    GGExit, GGRuntimeError, GGSyntaxError, IncompleteInputError,
)
from .interpreter import Interpreter
from .parser import parse
from .runtime import gg_inspect


QUEST_SEED = 2026
QUEST_STEP_LIMIT = 250_000


def _code(text: str) -> str:
    return textwrap.dedent(text).strip("\n") + "\n"


@dataclass(frozen=True)
class Quest:
    id: str
    title: str
    difficulty: str
    concepts: Tuple[str, ...]
    summary: str
    prompt: str
    starter: str
    hints: Tuple[str, ...]
    solution: str
    tests: str


QUESTS: List[Quest] = [
    Quest(
        id="belt-basics",
        title="Belt Basics",
        difficulty="basics",
        concepts=("def", "-->", "implicit returns"),
        summary="Build two tiny functions and chain them with the --> belt.",
        prompt=_code("""
            GGLang's belt operator `-->` passes the value on the left into the
            step on the right. Functions return their last expression.

            Define:
              double(x)   -> returns x * 2
              add_one(x)  -> returns x + 1
              pipeline(x) -> sends x through double, then add_one, using -->
        """),
        starter=_code("""
            def double(x)
              # TODO: return x * 2
            end

            def add_one(x)
              # TODO: return x + 1
            end

            def pipeline(x)
              # TODO: chain x --> double --> add_one
            end
        """),
        hints=(
            "A function returns its last expression, so `x * 2` is enough.",
            "The belt chain is `x --> double --> add_one`.",
            "Try `pipeline(5)` in the quest prompt; it should become 11.",
        ),
        solution=_code("""
            def double(x)
              x * 2
            end

            def add_one(x)
              x + 1
            end

            def pipeline(x)
              x --> double --> add_one
            end
        """),
        tests=_code("""
            got = double(4)
            assert got == 8, "double(4) should be 8, got #{got.inspect}"

            got = add_one(4)
            assert got == 5, "add_one(4) should be 5, got #{got.inspect}"

            got = pipeline(5)
            assert got == 11, "pipeline(5) should be 11, got #{got.inspect}"

            got = pipeline(-2)
            assert got == -3, "pipeline(-2) should be -3, got #{got.inspect}"
        """),
    ),
    Quest(
        id="tap-and-assign",
        title="Tap & Assign",
        difficulty="basics",
        concepts=("->>", "-:>", "side effects"),
        summary="Use the tap belt for side effects and the assign belt to store a value.",
        prompt=_code("""
            `->>` is the tap belt: it runs a step for its side effects, throws
            away that step's result, and keeps the incoming value.
            `-:>` is the assign belt: `value -:> name` stores `value` in `name`.

            Define:
              record_and_double(x, log)
                - add "seen" to `log` (append(log, "seen")) using a tap belt
                - keep x through the tap, then double it with double(x)
                - return the doubled value

              keep(value)
                - store value in a local variable named `kept` using -:>
                - return `kept`
        """),
        starter=_code("""
            def double(x)
              x * 2
            end

            def record_and_double(x, log)
              # TODO: tap append(log, "seen"), then belt into double
            end

            def keep(value)
              # TODO: use -:> to assign value to `kept`, then return kept
            end
        """),
        hints=(
            "The tap step is `x ->> append(log, \"seen\")`. The value x survives.",
            "Chain the double after the tap: `x ->> append(log, \"seen\") --> double`.",
            "Assignment belt syntax is `value -:> kept`; after that, `kept` holds the value.",
        ),
        solution=_code("""
            def double(x)
              x * 2
            end

            def record_and_double(x, log)
              x ->> append(log, "seen") --> double
            end

            def keep(value)
              value -:> kept
              kept
            end
        """),
        tests=_code("""
            log = []
            result = record_and_double(6, log)
            assert result == 12, "record_and_double(6, log) should return 12, got #{result}"
            assert log == ["seen"], "record_and_double should append one 'seen', got #{log.inspect}"

            result = record_and_double(0, log)
            assert result == 0, "record_and_double(0, log) should return 0, got #{result}"
            assert log == ["seen", "seen"], "the tap should append even when x is 0, got #{log.inspect}"

            got = keep(99)
            assert got == 99, "keep(99) should return 99, got #{got.inspect}"
        """),
    ),
    Quest(
        id="coercion-belt",
        title="Coercion Belt",
        difficulty="basics",
        concepts=("typed parameters", "~~>", "_ placeholder"),
        summary="Let ~~> turn text into the int a typed function expects.",
        prompt=_code("""
            A typed parameter makes GGLang check argument types. The coercion
            belt `~~>` asks GGLang to convert the incoming value to the target
            parameter's declared type before the call.

            Define:
              add(a: int, b: int) -> returns a + b
              coerce_add(text)    -> uses `text ~~> add(_, 7)`

            So coerce_add("35") should coerce "35" to 35 and return 42.
        """),
        starter=_code("""
            def add(a: int, b: int)
              # TODO: return the sum
            end

            def coerce_add(text)
              # TODO: use the ~~> belt with add(_, 7)
            end
        """),
        hints=(
            "`add(a: int, b: int)` only accepts ints; `a + b` is the body.",
            "In `text ~~> add(_, 7)`, `_` is the incoming belt value after coercion.",
            "With text = \"35\", ~~> coerces it to int 35, then add(35, 7) runs.",
        ),
        solution=_code("""
            def add(a: int, b: int)
              a + b
            end

            def coerce_add(text)
              text ~~> add(_, 7)
            end
        """),
        tests=_code("""
            got = add(2, 3)
            assert got == 5, "add(2, 3) should return 5, got #{got.inspect}"

            got = coerce_add("35")
            assert got == 42, "coerce_add(\\"35\\") should return 42, got #{got.inspect}"

            got = coerce_add("8")
            assert got == 15, "coerce_add(\\"8\\") should return 15, got #{got.inspect}"

            got = coerce_add(10)
            assert got == 17, "coerce_add(10) should return 17, got #{got.inspect}"

            begin
              coerce_add("not a number")
              assert false, "coerce_add(\\"not a number\\") should raise CoercionError"
            rescue CoercionError
              # Expected: the ~~> belt refuses impossible conversions.
            end
        """),
    ),
    Quest(
        id="references",
        title="Reference Rules",
        difficulty="medium",
        concepts=("&", "&mut", "reference parameters"),
        summary="Read through an immutable reference and write through a mutable one.",
        prompt=_code("""
            References are immutable by default, like Rust's &T:
              &x     a read-only reference
              &mut x a mutable reference that may write through to x

            Parameter types follow the same rule:
              r: &int     read-only reference
              r: &mut int mutable reference

            Define:
              read(r: &int)       -> returns the value behind the reference
              bump(r: &mut int)   -> adds 1 to the value behind the reference
              bump_twice(value)   -> bumps `value` twice using &mut value,
                                     then returns value
        """),
        starter=_code("""
            def read(r: &int)
              # TODO: return the referenced int
            end

            def bump(r: &mut int)
              # TODO: add 1 through the mutable reference
            end

            def bump_twice(value)
              # TODO: call bump twice with &mut value, then return value
            end
        """),
        hints=(
            "Inside a reference parameter, using `r` reads or writes the caller's value.",
            "`bump` can simply do `r += 1`.",
            "To forward a mutable reference parameter use `&mut r`; for a local variable use `bump(&mut value)`.",
        ),
        solution=_code("""
            def read(r: &int)
              r
            end

            def bump(r: &mut int)
              r += 1
            end

            def bump_twice(value)
              bump(&mut value)
              bump(&mut value)
              value
            end
        """),
        tests=_code("""
            v = 12
            got = read(&v)
            assert got == 12, "read(&v) should return 12, got #{got.inspect}"

            v = 5
            bump(&mut v)
            assert v == 6, "bump(&mut v) should change v from 5 to 6, got #{v}"

            got = bump_twice(10)
            assert got == 12, "bump_twice(10) should return 12, got #{got.inspect}"

            begin
              bump(&v)
              assert false, "passing an immutable &v to &mut int should raise TypeError"
            rescue TypeError
              # Expected: mutable parameters require a mutable reference.
            end
            assert v == 6, "the failed call should not have changed v, got #{v}"
        """),
    ),
    Quest(
        id="exceptions",
        title="Safe Landing",
        difficulty="medium",
        concepts=("begin", "rescue", "raise"),
        summary="Catch a division error, return nil, and re-raise a friendlier error.",
        prompt=_code("""
            `begin ... rescue ... end` catches exceptions. `nil` means "no value".

            Define:
              safe_divide(a, b)
                - returns a / b
                - if ZeroDivisionError happens, returns nil

              checked_divide(a, b)
                - returns a / b
                - if ZeroDivisionError happens, raises
                  `ValueError, "cannot divide by zero"`

            Remember: integer division rounds down, so 7 / 2 is 3.
        """),
        starter=_code("""
            def safe_divide(a, b)
              # TODO: begin/rescue ZeroDivisionError and return nil on failure
            end

            def checked_divide(a, b)
              # TODO: begin/rescue ZeroDivisionError and raise ValueError
            end
        """),
        hints=(
            "The whole `begin ... rescue ZeroDivisionError ... end` can be the function's last expression.",
            "In `safe_divide`, put `nil` in the rescue body.",
            "In `checked_divide`, use `raise ValueError, \"cannot divide by zero\"`.",
        ),
        solution=_code("""
            def safe_divide(a, b)
              begin
                a / b
              rescue ZeroDivisionError
                nil
              end
            end

            def checked_divide(a, b)
              begin
                a / b
              rescue ZeroDivisionError
                raise ValueError, "cannot divide by zero"
              end
            end
        """),
        tests=_code("""
            got = safe_divide(10, 2)
            assert got == 5, "safe_divide(10, 2) should return 5, got #{got.inspect}"

            got = safe_divide(7, 2)
            assert got == 3, "safe_divide(7, 2) should return 3 (integer division), got #{got.inspect}"

            got = safe_divide(10, 0)
            assert got == nil, "safe_divide(10, 0) should return nil, got #{got.inspect}"

            got = checked_divide(9, 3)
            assert got == 3, "checked_divide(9, 3) should return 3, got #{got.inspect}"

            begin
              checked_divide(10, 0)
              assert false, "checked_divide(10, 0) should raise ValueError"
            rescue ValueError => e
              assert e.message == "cannot divide by zero", "checked_divide should raise ValueError with message 'cannot divide by zero', got #{e.message.inspect}"
            end
        """),
    ),
    Quest(
        id="classes",
        title="Class Act",
        difficulty="medium",
        concepts=("class", "@ivars", "private methods"),
        summary="Build a Counter class with a private helper and a public wrapper.",
        prompt=_code("""
            `@name` creates an instance variable. Methods are public by default;
            `private def name()` makes just that method private. Private methods
            can be called from other methods on the same instance, but calling
            them from outside raises NoMethodError.

            Define class Counter:
              initialize(start)  -> stores start in @count
              add(amount)        -> adds amount to @count and returns self
              value()            -> returns @count
              private secret()   -> returns @count * 10
              reveal_secret()    -> calls secret() and returns its result

            `self` lets you chain calls: c.add(4).add(1).value
        """),
        starter=_code("""
            class Counter
              def initialize(start)
                # TODO: store start in @count
              end

              def add(amount)
                # TODO: add to @count and return self
              end

              def value()
                # TODO: return @count
              end

              private def secret()
                # TODO: return @count * 10
              end

              def reveal_secret()
                # TODO: call secret()
              end
            end
        """),
        hints=(
            "Instance variables are read and written as `@count`.",
            "`@count += amount` updates the counter; `self` is the return value for chaining.",
            "A method on the same instance can call `secret()` directly; outside callers cannot.",
        ),
        solution=_code("""
            class Counter
              def initialize(start)
                @count = start
              end

              def add(amount)
                @count += amount
                self
              end

              def value()
                @count
              end

              private def secret()
                @count * 10
              end

              def reveal_secret()
                secret()
              end
            end
        """),
        tests=_code("""
            c = Counter.new(3)
            got = c.value
            assert got == 3, "Counter.new(3).value should be 3, got #{got.inspect}"

            got = c.add(4).add(1).value
            assert got == 8, "chained add(4).add(1).value should be 8, got #{got.inspect}"

            got = c.reveal_secret()
            assert got == 80, "reveal_secret() should call secret() and return 80, got #{got.inspect}"

            begin
              c.secret()
              assert false, "calling private method secret() from outside should raise NoMethodError"
            rescue NoMethodError => e
              assert e.type == "NoMethodError", "expected NoMethodError, got #{e.type}"
            end
        """),
    ),
    Quest(
        id="universes",
        title="Split the Timeline",
        difficulty="medium",
        concepts=("--<", ">--", "_", "sum"),
        summary="Evaluate two branches on the same value and merge the timelines.",
        prompt=_code("""
            A parallel universe evaluates several branches on the same incoming
            value. Inside a branch, `_` is that incoming value. `>--` merges
            all branch results into a list. A step written after `>--` runs on
            the merged list, so `>-- sum` adds the results.

            Define:
              branches(x)     -> returns [x * 2, x + 1] with `--< ... >--`
              branch_total(x) -> returns the sum of those two outcomes,
                                 using `>-- sum`

            For x = 5: branches(5) is [10, 6], and branch_total(5) is 16.
        """),
        starter=_code("""
            def branches(x)
              # TODO: x --< {double: _ * 2, plus: _ + 1} >--
            end

            def branch_total(x)
              # TODO: same universe, merged with >-- sum
            end
        """),
        hints=(
            "The shape is `x --< {double: _ * 2, plus: _ + 1} >--`.",
            "Do not forget the closing `>--`; an unmerged branch raises TimelineCasualtyError.",
            "For the total, put `sum` right after `>--`: `... >-- sum`.",
        ),
        solution=_code("""
            def branches(x)
              x --< {double: _ * 2, plus: _ + 1} >--
            end

            def branch_total(x)
              x --< {double: _ * 2, plus: _ + 1} >-- sum
            end
        """),
        tests=_code("""
            got = branches(5)
            assert got == [10, 6], "branches(5) should return [10, 6], got #{got.inspect}"

            got = branches(-3)
            assert got == [-6, -2], "branches(-3) should return [-6, -2], got #{got.inspect}"

            got = branch_total(5)
            assert got == 16, "branch_total(5) should return 16, got #{got.inspect}"

            got = branch_total(10)
            assert got == 31, "branch_total(10) should return 31, got #{got.inspect}"
        """),
    ),
    Quest(
        id="fun-and-maybe",
        title="Chaos Carnival",
        difficulty="fun",
        concepts=("maybe", "pray", "dice", "coinflip", "pick", "shuffle", "fortune"),
        summary="Play with GGLang's random and playful built-ins.",
        prompt=_code("""
            GGLang has a playful side:
              maybe           a bool that is true or false, 50/50
              pray()          does nothing, successfully; your own `pray()` can shadow it
              dice(sides)     a random integer from 1..sides (dice() is a d6)
              coinflip()      true or false, 50/50
              pick(items)     a random item from a list, str, or range (nil if empty)
              shuffle(items)  a new shuffled list; the original is untouched
              fortune()       a random developer fortune

            Define these tiny wrappers:
              lucky_six()        -> dice(6)
              flip()             -> coinflip()
              mood()             -> maybe
              one_of(items)      -> pick(items)
              mixed(items)       -> shuffle(items)
              wisdom()           -> fortune()
              please_work()      -> calls pray(), then returns true
        """),
        starter=_code("""
            def lucky_six()
              # TODO: roll a six-sided die
            end

            def flip()
              # TODO: flip a coin
            end

            def mood()
              # TODO: return a maybe
            end

            def one_of(items)
              # TODO: pick one item
            end

            def mixed(items)
              # TODO: shuffle into a new list
            end

            def wisdom()
              # TODO: return a fortune
            end

            def please_work()
              # TODO: call pray(), then return true
            end
        """),
        hints=(
            "Most of these are one-liners: `dice(6)`, `coinflip()`, `maybe`.",
            "`pick(items)` returns nil for an empty list, which is perfect for one_of.",
            "In `please_work`, call `pray()` first, then make `true` the last expression.",
        ),
        solution=_code("""
            def lucky_six()
              dice(6)
            end

            def flip()
              coinflip()
            end

            def mood()
              maybe
            end

            def one_of(items)
              pick(items)
            end

            def mixed(items)
              shuffle(items)
            end

            def wisdom()
              fortune()
            end

            def please_work()
              pray()
              true
            end
        """),
        tests=_code("""
            for i in 1..100
              r = lucky_six()
              assert r >= 1 && r <= 6, "lucky_six() should be between 1 and 6, got #{r.inspect}"
            end

            for i in 1..50
              f = flip()
              assert f == true || f == false, "flip() should return a bool, got #{f.inspect}"
              m = mood()
              assert m == true || m == false, "mood() should return a bool, got #{m.inspect}"
            end

            items = ["a", "b", "c"]
            picked = one_of(items)
            assert ["a", "b", "c"].include?(picked), "one_of should return one of a, b, c, got #{picked.inspect}"
            assert one_of([]) == nil, "one_of([]) should return nil, got #{one_of([]).inspect}"

            original = [1, 2, 3, 4]
            shuffled = mixed(original)
            assert shuffled.length == 4, "mixed should return a list of length 4, got #{shuffled.inspect}"
            assert shuffled.sort == [1, 2, 3, 4], "mixed should contain 1, 2, 3, 4, got #{shuffled.inspect}"
            assert original == [1, 2, 3, 4], "mixed must not change the original list, got #{original.inspect}"

            w = wisdom()
            assert type(w) == "str" && len(w) > 0, "wisdom() should return a non-empty str, got #{w.inspect}"

            got = please_work()
            assert got == true, "please_work() should return true, got #{got.inspect}"
        """),
    ),
]

_QUESTS_BY_ID = {quest.id: quest for quest in QUESTS}


def get_quest(quest_id: str) -> Optional[Quest]:
    return _QUESTS_BY_ID.get(quest_id)


def quest_number(quest: Quest) -> int:
    return QUESTS.index(quest) + 1


def _next_quest(quest: Quest) -> Optional[Quest]:
    index = QUESTS.index(quest)
    if index + 1 < len(QUESTS):
        return QUESTS[index + 1]
    return None


def _write_block(out: TextIO, text: str) -> None:
    for line in text.rstrip("\n").splitlines():
        out.write(line + "\n")


def write_quest_list(out: TextIO) -> None:
    out.write("GGLang Quests - learn GGLang by doing\n\n")
    for index, quest in enumerate(QUESTS, 1):
        out.write(
            f"  {index:>2}. {quest.id:<16} {quest.title:<20} [{quest.difficulty}]\n"
        )
        out.write(f"      {quest.summary}\n")
    out.write("\n")
    out.write("Commands:\n")
    out.write("  gglang quest <id>               Start an interactive quest\n")
    out.write("  gglang quest <id> <file.gg>     Check a saved solution\n")
    out.write("  gglang quest <id> --hint        Show the prompt and hints\n")
    out.write("  gglang quest <id> --solution    Show the reference solution\n")
    out.write("  gglang quest <id> --start [f]   Write a starter file (default <id>.gg)\n")
    out.write("  gglang quest <id> --starter     Print starter code to stdout\n")


def write_quest_header(quest: Quest, out: TextIO, *, show_starter: bool = True) -> None:
    out.write(f"Quest {quest_number(quest)}/{len(QUESTS)}: {quest.title}  [{quest.id}]\n")
    out.write(f"Concepts: {', '.join(quest.concepts)}\n")
    out.write(f"Difficulty: {quest.difficulty}\n\n")
    out.write(quest.prompt)
    out.write("\n")
    if show_starter:
        out.write("Starter code:\n")
        out.write("-" * 60 + "\n")
        out.write(quest.starter)
        out.write("-" * 60 + "\n\n")


def write_hints(quest: Quest, out: TextIO) -> None:
    out.write("Hints:\n")
    for index, hint in enumerate(quest.hints, 1):
        out.write(f"  {index}. {hint}\n")


def write_solution(quest: Quest, out: TextIO) -> None:
    out.write(f"Reference solution for {quest.title}:\n")
    out.write("-" * 60 + "\n")
    out.write(quest.solution)
    out.write("-" * 60 + "\n")


def _completion_text(quest: Quest) -> str:
    lines = [f"Quest complete: {quest.title}!", "All checks passed. Nice work."]
    nxt = _next_quest(quest)
    if nxt is not None:
        lines.append("")
        lines.append(f"Next up: {nxt.title}")
        lines.append(f"  gglang quest {nxt.id}")
    else:
        lines.append("")
        lines.append("You finished every quest! Go make something weird and fun.")
    return "\n".join(lines) + "\n"


def _failure_text(exc: GGRuntimeError) -> str:
    message = exc.message
    return f"Not quite: {exc.type_name}: {message}\n"


def _run_tests(quest: Quest, interp: Interpreter) -> Optional[GGRuntimeError]:
    try:
        tests = parse(quest.tests)
    except GGSyntaxError as exc:  # pragma: no cover - authoring guard
        return GGRuntimeError("InternalError", f"broken quest tests: {exc.message}")
    interp.steps = 0
    try:
        interp.execute_block(tests.statements, interp.global_env)
    except GGExit as exc:
        return GGRuntimeError(
            "RuntimeError", f"quest tests called exit({exc.code})")
    except GGRuntimeError as exc:
        return exc
    except RecursionError:
        return GGRuntimeError(
            "RuntimeError", "maximum recursion depth exceeded (possible infinite loop)")
    return None


def _new_quest_interpreter(stdout: TextIO, stdin: TextIO) -> Interpreter:
    return Interpreter(
        stdout=stdout,
        stdin=stdin,
        filename="<quest>",
        flavor=False,
        seed=QUEST_SEED,
        step_limit=QUEST_STEP_LIMIT,
    )


def check_file(quest: Quest, path: str, out: TextIO, err: TextIO) -> int:
    """Check a saved solution file against a quest's tests."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            source = fh.read()
    except OSError as exc:
        err.write(f"gglang quest: cannot read '{path}': {exc.strerror or exc}\n")
        return 2

    try:
        program = parse(source)
    except GGSyntaxError as exc:
        out.write("Quest not complete: syntax error.\n")
        out.write(exc.format(path, flavor=False) + "\n")
        return 1

    interp = _new_quest_interpreter(io.StringIO(), io.StringIO())
    try:
        interp.run(program)
    except GGExit as exc:
        out.write(
            f"Quest not complete: your solution called exit({exc.code}) "
            "before the checks could run.\n")
        return 1
    except GGRuntimeError as exc:
        out.write("Quest not complete: your code raised an error.\n")
        out.write(exc.format(path, flavor=False) + "\n")
        return 1
    except RecursionError:
        out.write("Quest not complete: maximum recursion depth exceeded "
                  "(possible infinite loop).\n")
        return 1

    failure = _run_tests(quest, interp)
    if failure is not None:
        out.write(_failure_text(failure))
        out.write(f"Run `gglang quest {quest.id} --hint` for a nudge.\n")
        return 1

    out.write(_completion_text(quest))
    return 0


def run_quest_interactive(quest: Quest, stdin: Optional[TextIO] = None,
                          stdout: Optional[TextIO] = None,
                          interactive: Optional[bool] = None) -> int:
    """Run an interactive quest session using a REPL-like prompt."""
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    if interactive is None:
        interactive = bool(getattr(stdin, "isatty", lambda: False)())

    write_quest_header(quest, stdout)
    stdout.write("Commands: :check  :hint  :solution  :exit\n")
    stdout.write("Type GGLang code directly; definitions stay loaded for the quest.\n\n")

    interp = _new_quest_interpreter(stdout, stdin)
    buffer: List[str] = []
    hint_index = 0

    while True:
        try:
            if interactive:
                stdout.write("quest> " if not buffer else "....> ")
                stdout.flush()
            line = stdin.readline()
            if line == "":
                if interactive:
                    stdout.write("\n")
                return 0
            line = line.rstrip("\n")
        except KeyboardInterrupt:
            if interactive:
                stdout.write("\n")
            buffer.clear()
            continue

        stripped = line.strip()
        if not buffer:
            if stripped in (":exit", ":quit", "exit", "quit"):
                return 0
            if stripped == ":check":
                failure = _run_tests(quest, interp)
                if failure is None:
                    stdout.write(_completion_text(quest))
                    return 0
                stdout.write(_failure_text(failure))
                stdout.write("Fix your code and type :check again, or use :hint.\n")
                continue
            if stripped == ":hint":
                if hint_index < len(quest.hints):
                    stdout.write(f"Hint {hint_index + 1}: {quest.hints[hint_index]}\n")
                    hint_index += 1
                else:
                    stdout.write("No more hints. Try :solution or :check.\n")
                continue
            if stripped == ":solution":
                write_solution(quest, stdout)
                stdout.write("Type :check when you are ready, or :exit to leave.\n")
                continue
            if stripped.startswith(":"):
                stdout.write(f"Unknown quest command '{stripped}'. "
                             "Use :check, :hint, :solution, or :exit.\n")
                continue
            if not stripped:
                continue

        buffer.append(line)
        source = "\n".join(buffer)
        try:
            program = parse(source)
        except IncompleteInputError:
            continue
        except GGSyntaxError as exc:
            stdout.write(exc.format(flavor=False) + "\n")
            buffer.clear()
            continue

        buffer.clear()
        interp.steps = 0
        try:
            value = interp.execute_block(program.statements, interp.global_env)
            if value is not None:
                stdout.write(f"=> {gg_inspect(value)}\n")
        except GGExit as exc:
            return exc.code
        except GGRuntimeError as exc:
            stdout.write(exc.format(flavor=False) + "\n")
        except KeyboardInterrupt:
            stdout.write("\nInterrupted\n")
        except RecursionError:
            stdout.write("RuntimeError: maximum recursion depth exceeded "
                         "(possible infinite loop)\n")


def _quest_usage() -> str:
    return textwrap.dedent("""\
        Usage:
          gglang quest                        List all quests
          gglang quest <id>                   Start an interactive quest
          gglang quest <id> <file.gg>         Check a saved solution file
          gglang quest <id> --hint            Show prompt and hints
          gglang quest <id> --solution        Show the reference solution
          gglang quest <id> --starter         Print starter code
          gglang quest <id> --start [file]    Write starter code to a file
                                             (default: <id>.gg; --force overwrites)

        In an interactive quest:
          :check      run the quest tests
          :hint       reveal the next hint
          :solution   show the reference solution
          :exit       leave the quest
    """)


def quest_main(args: Sequence[str], stdin: Optional[TextIO] = None,
               stdout: Optional[TextIO] = None,
               stderr: Optional[TextIO] = None) -> int:
    args = list(args)
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    stderr = stderr if stderr is not None else sys.stderr

    if not args or args[0] == "--list":
        write_quest_list(stdout)
        return 0
    if args[0] in ("-h", "--help"):
        stdout.write(_quest_usage())
        return 0
    if args[0].startswith("-"):
        stderr.write(f"gglang quest: unknown option '{args[0]}'\n")
        stderr.write("Try 'gglang quest --help'.\n")
        return 2

    quest_id = args.pop(0)
    quest = get_quest(quest_id)
    if quest is None:
        stderr.write(f"gglang quest: unknown quest '{quest_id}'\n")
        stderr.write("Run 'gglang quest' to list available quests.\n")
        return 2

    mode: Optional[str] = None       # hint, solution, starter, start
    file_arg: Optional[str] = None
    start_dest: Optional[str] = None
    force = False
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("--hint", "--solution", "--starter"):
            if mode is not None and mode != arg[2:]:
                stderr.write("gglang quest: choose only one of --hint, "
                             "--solution, --starter, or --start\n")
                return 2
            mode = arg[2:]
        elif arg == "--start":
            if mode is not None and mode != "start":
                stderr.write("gglang quest: choose only one of --hint, "
                             "--solution, --starter, or --start\n")
                return 2
            mode = "start"
            if i + 1 < len(args) and not args[i + 1].startswith("-"):
                start_dest = args[i + 1]
                i += 1
        elif arg == "--force":
            force = True
        elif arg in ("-h", "--help"):
            stdout.write(_quest_usage())
            return 0
        elif arg.startswith("-"):
            stderr.write(f"gglang quest: unknown option '{arg}'\n")
            return 2
        else:
            if file_arg is not None:
                stderr.write(f"gglang quest: unexpected extra argument '{arg}'\n")
                return 2
            file_arg = arg
        i += 1

    if mode == "hint":
        write_quest_header(quest, stdout)
        write_hints(quest, stdout)
        return 0
    if mode == "solution":
        write_solution(quest, stdout)
        return 0
    if mode == "starter":
        stdout.write(quest.starter)
        return 0
    if mode == "start":
        dest = start_dest or file_arg or f"{quest.id}.gg"
        if os.path.exists(dest) and not force:
            stderr.write(f"gglang quest: '{dest}' already exists "
                         "(use --force to overwrite)\n")
            return 1
        try:
            with open(dest, "w", encoding="utf-8") as fh:
                fh.write(quest.starter)
        except OSError as exc:
            stderr.write(f"gglang quest: cannot write '{dest}': "
                         f"{exc.strerror or exc}\n")
            return 2
        stdout.write(f"Started quest '{quest.id}' in {dest}\n")
        stdout.write(f"Check it with: gglang quest {quest.id} {dest}\n")
        return 0

    if file_arg is not None:
        return check_file(quest, file_arg, stdout, stderr)
    return run_quest_interactive(quest, stdin=stdin, stdout=stdout)


__all__ = [
    "Quest", "QUESTS", "get_quest", "quest_number", "write_quest_list",
    "write_quest_header", "write_hints", "write_solution", "check_file",
    "run_quest_interactive", "quest_main", "QUEST_SEED", "QUEST_STEP_LIMIT",
]
