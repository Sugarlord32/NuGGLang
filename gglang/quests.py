"""Built-in teaching quests for GGLang.

Quests are small, runnable lessons. Each one has a prompt, starter code,
progressive hints, a reference solution, and a set of GGLang `assert` tests.
Learners can work interactively (`gglang quest <id>`) or edit a file and check
it (`gglang quest <id> file.gg`).

Passing a quest's tests with a creative shortcut can also unlock a cheeky
"cheese" achievement.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
import io
import os
import sys
import textwrap
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, TextIO, Tuple

from . import ast as A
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
    cheese_rule: Optional[str] = None
    cheese_title: Optional[str] = None
    cheese_text: Optional[str] = None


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
              # TODO: return x doubled
            end

            def add_one(x)
              # TODO: return x plus one
            end

            def pipeline(x)
              # TODO: send x through double, then add_one, using belts
            end
        """),
        hints=(
            "A belt hands the value on its left to the step on its right. Keep that picture in mind before writing anything.",
            "Start with `double` and `add_one`: each body only needs a single expression, because the last expression is returned automatically.",
            "For `pipeline`, start with `x` and put a belt step after it. Each step should be the next function's name.",
            "The chain you're aiming for has two `-->` operators in a row: first `double`, then `add_one`. If `pipeline(5)` gives 11, you're done.",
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
        cheese_rule="belt-basics",
        cheese_title="No Belt Required",
        cheese_text="Passed Belt Basics without actually using a belt. Bold.",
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
              # TODO: append "seen" to log as a side effect, keep x, then double it
            end

            def keep(value)
              # TODO: store value in a variable named kept, then return it
            end
        """),
        hints=(
            "Both belts keep a value moving: `->>` keeps the value on its left, while `-:>` stores that value in a name. Think about which one is for side effects.",
            "The tap step should run the append on `log`, but the value you continue with is still `x`. Try putting that append call to the right of `->>`.",
            "After the tap, `x` is still waiting to be doubled. Chain the double step next with `-->`.",
            "For `keep`, use the assignment belt to put `value` into `kept`, then make `kept` the last expression of the function.",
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
            assert result == 12, "record_and_double(6, log) should return 12, got #{result.inspect}"
            assert log == ["seen"], "record_and_double should append one 'seen', got #{log.inspect}"

            result = record_and_double(0, log)
            assert result == 0, "record_and_double(0, log) should return 0, got #{result.inspect}"
            assert log == ["seen", "seen"], "the tap should append even when x is 0, got #{log.inspect}"

            got = keep(99)
            assert got == 99, "keep(99) should return 99, got #{got.inspect}"
        """),
        cheese_rule="tap-and-assign",
        cheese_title="Hands-On Bypass",
        cheese_text="Passed Tap & Assign without using both belts. The belts feel disrespected.",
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
              # TODO: return the sum of the two ints
            end

            def coerce_add(text)
              # TODO: coerce incoming text while calling add(_, 7)
            end
        """),
        hints=(
            "`add` is a normal sum function. The interesting part is `coerce_add`: it receives text, but `add` only wants ints.",
            "The `~~>` belt is the bridge. Put the incoming `text` on its left, and a call to `add` on its right.",
            "Inside that call, `_` stands for the value after coercion. Keep 7 as the second argument.",
            "Check the failure path too: bad text should make `~~>` raise `CoercionError` before `add` runs.",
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
            assert got == 42, "coerce_add('35') should return 42, got #{got.inspect}"

            got = coerce_add("8")
            assert got == 15, "coerce_add('8') should return 15, got #{got.inspect}"

            got = coerce_add(10)
            assert got == 17, "coerce_add(10) should return 17, got #{got.inspect}"

            begin
              coerce_add("not a number")
              assert false, "coerce_add('not a number') should raise CoercionError"
            rescue CoercionError
              # Expected: the ~~> belt refuses impossible conversions.
            end
        """),
        cheese_rule="coercion-belt",
        cheese_title="Manual Transmission",
        cheese_text="Passed Coercion Belt without using ~~>. The type checker is side-eyeing you.",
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
              # TODO: read the value through the reference
            end

            def bump(r: &mut int)
              # TODO: update the shared value through the mutable reference
            end

            def bump_twice(value)
              # TODO: borrow value mutably for two bumps, then return value
            end
        """),
        hints=(
            "A reference parameter works like a window into the caller's variable: reading `r` sees the caller's value, and writing to `r` changes it. Start with `read`.",
            "`read` just needs `r` as its last expression. For `bump`, use a compound update on `r` instead of making a new local.",
            "Inside `bump_twice`, create a mutable borrow of `value` when you pass it to `bump`. Do that twice, then return the updated variable.",
            "The immutable `&int` parameter can't be written through. Passing an immutable `&v` into `&mut int` should raise `TypeError` without changing `v`.",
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
            assert v == 6, "bump(&mut v) should change v from 5 to 6, got #{v.inspect}"

            got = bump_twice(10)
            assert got == 12, "bump_twice(10) should return 12, got #{got.inspect}"

            begin
              bump(&v)
              assert false, "passing an immutable &v to &mut int should raise TypeError"
            rescue TypeError
              # Expected: mutable parameters require a mutable reference.
            end
            assert v == 6, "the failed call should not have changed v, got #{v.inspect}"
        """),
        cheese_rule="references",
        cheese_title="Pointer Pirate",
        cheese_text="Passed Reference Rules without declaring the reference parameter types. Sneaky.",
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
              # TODO: divide safely; return nil if the divisor is zero
            end

            def checked_divide(a, b)
              # TODO: divide, but turn a zero divisor into the requested error
            end
        """),
        hints=(
            "The risky part is the division, so put it inside `begin ... end` and decide what each `rescue` should do.",
            "A `begin` or `rescue` body returns its last expression automatically. In `safe_divide`, the rescue path just needs to produce `nil`.",
            "`checked_divide` uses the same structure, but its rescue path raises a new `ValueError` with the requested message.",
            "When no error happens, both functions should return the division result. Keep the normal path and the rescue path separate.",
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
        cheese_rule="exceptions",
        cheese_title="No Safety Net",
        cheese_text="Passed Safe Landing without a begin/rescue in sight. Living dangerously.",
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
                # TODO: remember start in an instance variable
              end

              def add(amount)
                # TODO: update the count and return self for chaining
              end

              def value()
                # TODO: return the current count
              end

              private def secret()
                # TODO: compute the private helper from the count
              end

              def reveal_secret()
                # TODO: call the private helper on this instance
              end
            end
        """),
        hints=(
            "Everything in this class revolves around one instance variable. Start by deciding what `initialize` stores and which methods read or change it.",
            "`value` is the simplest read. `add` changes the stored count, and the prompt says chaining should work, so think about what object it must return.",
            "`secret` is a private helper that computes something from the instance variable. `reveal_secret` should call that helper on the same instance.",
            "Keep the `private def` on `secret` and call it without an explicit receiver inside the class. Outside calls should still hit `NoMethodError`.",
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
        cheese_rule="classes",
        cheese_title="Open Door Policy",
        cheese_text="Passed Class Act without a private method. Privacy is a social construct.",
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
              # TODO: branch on x with two outcomes using a universe
            end

            def branch_total(x)
              # TODO: merge the two outcomes and reduce them to their sum
            end
        """),
        hints=(
            "A universe is one expression: before `--<` is the incoming value, each branch sees it as `_`, and `>--` turns the branch results into a list.",
            "Start with `x` and the universe delimiters, then give each branch a clear label. Branch results are collected in the order you write them.",
            "Inside the branches you don't repeat `x`; use `_` for the incoming value. One branch doubles it, the other adds one.",
            "For the total, reuse the same universe shape but put `sum` right after `>--`. A step there runs on the merged list.",
        ),
        solution=_code("""
            def branches(x)
              x --< {double: _ * 2, plus_one: _ + 1} >--
            end

            def branch_total(x)
              x --< {double: _ * 2, plus_one: _ + 1} >-- sum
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
        cheese_rule="universes",
        cheese_title="Timeline Denier",
        cheese_text="Passed Split the Timeline without opening a single universe. Suspicious.",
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
              # TODO: return a random bool literal
            end

            def one_of(items)
              # TODO: pick one item from items
            end

            def mixed(items)
              # TODO: return a shuffled copy of items
            end

            def wisdom()
              # TODO: return a random fortune
            end

            def please_work()
              # TODO: call pray, then finish with true
            end
        """),
        hints=(
            "Every wrapper is a one-liner. The prompt lists seven playful tools; match each wrapper name to the tool that does that job.",
            "The random ones should stay random: `lucky_six`, `flip`, and `mood` just return whatever the matching built-in or literal produces.",
            "For the list helpers, pay attention to empty input and whether the original list is changed. `mixed` should hand back a new shuffled list, not rearrange `items`.",
            "`wisdom` wants the fortune built-in's string. `please_work` should call `pray()` and then make `true` its last expression so that's what gets returned.",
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
        cheese_rule="fun-and-maybe",
        cheese_title="Suspiciously Deterministic",
        cheese_text="Passed Chaos Carnival with some very non-chaotic answers. We're onto you.",
    ),
    Quest(
        id="closure-counter",
        title="Closure Counter",
        difficulty="extra hard",
        concepts=("closures", "nested functions", "returning functions"),
        summary="Build a function factory that hands out independent counters.",
        prompt=_code("""
            A function can define and return another function. The inner function
            remembers variables from the outer call, so each outer call gets its
            own little bundle of state.

            Define:
              make_counter(start)
                -> returns a function that takes no arguments
                -> each call adds 1 to that counter's remembered value and returns it

              make_adder(amount)
                -> returns a function that takes one argument x and returns x + amount

            Each counter or adder must be independent: two made from the same
            factory should not share state.
        """),
        starter=_code("""
            def make_counter(start)
              # TODO: keep count, define an inner tick, and return tick itself
            end

            def make_adder(amount)
              # TODO: return an inner function that adds amount to its argument
            end
        """),
        hints=(
            "Think of the factory as building a little function and handing it back. The inner function can see variables from the factory call.",
            "In `make_counter`, keep a local count. Define a tiny zero-argument function inside the factory that updates that count and returns it.",
            "At the end of each factory, return the inner function itself, not the result of calling it. The inner `make_adder` function needs one parameter and can use `amount` from outside.",
            "Closures capture variables, not just values. If two counters are separate calls, their `count` variables should live separate lives.",
        ),
        solution=_code("""
            def make_counter(start)
              count = start
              def tick()
                count += 1
                count
              end
              tick
            end

            def make_adder(amount)
              def add(x)
                x + amount
              end
              add
            end
        """),
        tests=_code("""
            c1 = make_counter(0)
            c2 = make_counter(10)
            assert c1() == 1, "first call to c1 should return 1"
            assert c1() == 2, "second call to c1 should return 2"
            assert c2() == 11, "first call to c2 should return 11"
            assert c1() == 3, "third call to c1 should return 3"
            assert c2() == 12, "second call to c2 should return 12"

            add5 = make_adder(5)
            add_neg = make_adder(-2)
            assert type(add5) == "function", "make_adder should return a function"
            assert add5(10) == 15, "add5(10) should return 15"
            assert add_neg(10) == 8, "add_neg(10) should return 8"
            assert add5(0) == 5, "add5(0) should return 5"
            assert [1, 2, 3].map(add5) == [6, 7, 8], "add5 should work with map"
        """),
        cheese_rule="closure-counter",
        cheese_title="Lone Wolf Functions",
        cheese_text="Passed Closure Counter without nesting a function. Where's the closure?",
    ),
    Quest(
        id="flatten-thyself",
        title="Flatten Thyself",
        difficulty="extra hard",
        concepts=("recursion", "nested lists", "is_a?"),
        summary="Write a recursive function that flattens arbitrarily nested lists.",
        prompt=_code("""
            Lists can contain other lists, to any depth. Define:

              flatten(items)
                -> returns a new flat list containing every non-list value in order
                -> empty nested lists contribute nothing
                -> leave the original list untouched

            Example: flatten([1, [2, [3, 4]], [], 5]) == [1, 2, 3, 4, 5]
        """),
        starter=_code("""
            def flatten(items)
              # TODO: build a result list; recurse when an item is a list
            end
        """),
        hints=(
            "You don't need to know the nesting depth in advance. Think about what `flatten` should do with one item at a time.",
            "Use an empty result list and loop over `items`. An item is either a nested list or a normal value — `is_a?` can tell you which.",
            "When an item is a list, you already have a function that knows how to flatten a list: call it on that item and copy the results into your output.",
            "When an item isn't a list, keep it as-is. Return the result list at the end, and don't append to the original `items`.",
        ),
        solution=_code("""
            def flatten(items)
              result = []
              for item in items
                if item.is_a?("list")
                  for nested in flatten(item)
                    append(result, nested)
                  end
                else
                  append(result, item)
                end
              end
              result
            end
        """),
        tests=_code("""
            assert flatten([1, 2, 3]) == [1, 2, 3], "flat input should stay flat"
            assert flatten([1, [2, [3, 4]], [], 5]) == [1, 2, 3, 4, 5], "nested lists should flatten in order"
            assert flatten([]) == [], "empty list should flatten to empty"
            assert flatten([[], [[]], [[[7]]]]) == [7], "deeply nested lists should flatten"

            original = [1, [2, [3]]]
            copy = flatten(original)
            assert copy == [1, 2, 3], "flatten should return [1, 2, 3]"
            assert original == [1, [2, [3]]], "flatten must not modify the original"
            assert flatten(["a", ["b", ["c"]], "d"]) == ["a", "b", "c", "d"], "strings should stay intact"
        """),
        cheese_rule="flatten-thyself",
        cheese_title="Iterative Instinct",
        cheese_text="Passed Flatten Thyself without calling yourself. Recursion is optional, apparently.",
    ),
    Quest(
        id="stack-machine",
        title="Stack Attack",
        difficulty="super expert",
        concepts=("classes", "private helpers", "exceptions", "chaining"),
        summary="Build a tiny stack machine with safe arithmetic and a private helper.",
        prompt=_code("""
            Build class Machine with:
              initialize()      -> starts with an empty internal stack
              push(value)       -> pushes value and returns self (for chaining)
              pop()             -> removes and returns the top value; raises
                                   ValueError, "stack underflow" if empty
              add()             -> pops right then left, pushes left + right,
                                   returns self; raises ValueError, "need two values"
                                   if fewer than two values are on the stack
              mul()             -> same idea with multiplication
              value()           -> returns the top value without popping
              size()            -> returns how many values are on the stack

            Keep the stack in an instance variable and use a private helper for the
            "are there two values?" check. `add` and `mul` should leave the stack
            unchanged when there aren't enough values.

            Example:
              m = Machine.new()
              m.push(2).push(3).add().push(4).mul().value  # 20
        """),
        starter=_code("""
            class Machine
              def initialize()
                # TODO: give each machine its own empty stack list
              end

              def push(value)
                # TODO: add value to the stack and return self
              end

              def pop()
                # TODO: guard an empty stack, then remove and return the top
              end

              def add()
                # TODO: guard, pop both sides, push the sum, and return self
              end

              def mul()
                # TODO: guard, pop both sides, push the product, and return self
              end

              def value()
                # TODO: return the top without removing it
              end

              def size()
                # TODO: return how many values are on the stack
              end

              private def require_two()
                # TODO: raise the requested error if fewer than two values exist
              end
            end
        """),
        hints=(
            "The whole machine is one list stored in an instance variable. `initialize` should give each new machine its own empty list.",
            "`push` should add to the list and return `self` for chaining. `value` and `size` are simple reads of the list's end and length.",
            "`pop` needs a guard first: if the stack is empty, raise the requested `ValueError`; otherwise remove and return the last item.",
            "Put the two-item guard in the private `require_two` helper. Both `add` and `mul` should call it before touching any values so a failed operation leaves the stack alone.",
            "In `add` and `mul`, pop the right side first, then the left. Push the result and return `self` so another call can be chained.",
        ),
        solution=_code("""
            class Machine
              def initialize()
                @stack = []
              end

              def push(value)
                append(@stack, value)
                self
              end

              def pop()
                if @stack.empty?
                  raise ValueError, "stack underflow"
                end
                @stack.pop
              end

              def add()
                require_two()
                right = pop()
                left = pop()
                push(left + right)
              end

              def mul()
                require_two()
                right = pop()
                left = pop()
                push(left * right)
              end

              def value()
                @stack.last
              end

              def size()
                @stack.length
              end

              private def require_two()
                if @stack.length < 2
                  raise ValueError, "need two values"
                end
              end
            end
        """),
        tests=_code("""
            m = Machine.new()
            assert m.size() == 0, "new machine should start empty"
            assert m.push(2).push(3).add().value() == 5, "2 + 3 should leave 5"
            assert m.size() == 1, "after adding 2 and 3 the stack should have one item"
            assert m.push(4).mul().value() == 20, "5 * 4 should leave 20"
            assert m.pop() == 20, "pop should return the top value"
            assert m.size() == 0, "stack should be empty after popping the last value"

            begin
              m.pop()
              assert false, "popping an empty stack should raise ValueError"
            rescue ValueError => e
              assert e.message == "stack underflow", "empty pop should say stack underflow, got #{e.message.inspect}"
            end

            m.push(9)
            begin
              m.add()
              assert false, "adding with one value should raise ValueError"
            rescue ValueError => e
              assert e.message == "need two values", "one-value add should say need two values, got #{e.message.inspect}"
            end
            assert m.size() == 1, "failed add should not change the stack"
            assert m.value() == 9, "failed add should keep the existing value"

            assert m.push(2).push(4).add().mul().value() == 54, "multiplying the remaining 9 by 2 + 4 should leave 54"
            assert m.pop() == 54, "pop should remove the computed value"
            assert m.size() == 0, "stack should be empty again"
        """),
        cheese_rule="stack-machine",
        cheese_title="Open Stack Policy",
        cheese_text="Passed Stack Attack without hiding a helper behind private. Bold architecture.",
    ),
    Quest(
        id="champions-road",
        title="Champion's Road",
        difficulty="champion",
        concepts=("belts", "references", "universes", "classes", "exceptions"),
        summary="The final gauntlet: combine coercions, mutable refs, universes, and a private class.",
        prompt=_code("""
            Final boss time. Build all four pieces:

            1. Typed coercion
               add_ints(a: int, b: int) -> returns a + b
               coerce_sum(text)         -> sends text through ~~> with add_ints(_, 10)
               so coerce_sum("5") == 15 and bad text raises CoercionError

            2. Mutable references
               boost(r: &mut int)       -> adds 5 through r
               boost_twice(value)       -> calls boost twice with &mut value,
                                           then returns value

            3. Parallel universes
               branch_score(x)          -> branches on x with outcomes x * 2 and
                                           x + 3, merges with >-- sum

            4. A private class
               class Vault
                 const LABEL = "vault"
                 initialize(code)       -> stores code in @code
                 private matches?(guess)-> returns whether guess == @code
                 unlock(guess)          -> returns LABEL if matches?(guess),
                                           otherwise raises ValueError, "locked"
               end
        """),
        starter=_code("""
            def add_ints(a: int, b: int)
              # TODO: return a + b
            end

            def coerce_sum(text)
              # TODO: coerce text while calling add_ints(_, 10)
            end

            def boost(r: &mut int)
              # TODO: add 5 through the mutable reference
            end

            def boost_twice(value)
              # TODO: borrow value mutably twice, then return it
            end

            def branch_score(x)
              # TODO: branch into x * 2 and x + 3, then sum the results
            end

            class Vault
              const LABEL = "vault"

              def initialize(code)
                # TODO: store code in an instance variable
              end

              private def matches?(guess)
                # TODO: compare guess with the stored code
              end

              def unlock(guess)
                # TODO: return LABEL on a match, otherwise raise the requested error
              end
            end
        """),
        hints=(
            "Take it one piece at a time. Each section is a remix of a quest you've already seen, with less scaffolding around it.",
            "For `coerce_sum`, the incoming `text` goes on the left of `~~>`, and `_` belongs inside the `add_ints(_, 10)` call on the right.",
            "In `boost`, updating `r` writes through the reference. In `boost_twice`, pass a mutable borrow of the local `value` each time, then return `value`.",
            "`branch_score` is one universe expression with two labelled branches that use `_`, closed with `>-- sum`.",
            "For `Vault`, let `matches?` stay private and call it from `unlock` without an outside receiver. Use `LABEL` when the guess is right and raise `ValueError` with the requested message when it's wrong.",
            "Double-check the edge cases: bad text in `coerce_sum`, an immutable ref passed to `boost`, and calling `matches?` from outside the vault.",
        ),
        solution=_code("""
            def add_ints(a: int, b: int)
              a + b
            end

            def coerce_sum(text)
              text ~~> add_ints(_, 10)
            end

            def boost(r: &mut int)
              r += 5
            end

            def boost_twice(value)
              boost(&mut value)
              boost(&mut value)
              value
            end

            def branch_score(x)
              x --< {double: _ * 2, plus_three: _ + 3} >-- sum
            end

            class Vault
              const LABEL = "vault"

              def initialize(code)
                @code = code
              end

              private def matches?(guess)
                guess == @code
              end

              def unlock(guess)
                if matches?(guess)
                  LABEL
                else
                  raise ValueError, "locked"
                end
              end
            end
        """),
        tests=_code("""
            assert add_ints(2, 3) == 5, "add_ints(2, 3) should return 5"
            assert coerce_sum("5") == 15, "coerce_sum('5') should return 15"
            assert coerce_sum(7) == 17, "coerce_sum(7) should return 17"
            begin
              coerce_sum("oops")
              assert false, "coerce_sum('oops') should raise CoercionError"
            rescue CoercionError
              # Expected.
            end

            v = 3
            boost(&mut v)
            assert v == 8, "boost(&mut v) should add 5 to v"
            assert boost_twice(1) == 11, "boost_twice(1) should return 11"
            begin
              boost(&v)
              assert false, "boost should require a mutable reference"
            rescue TypeError
              # Expected.
            end
            assert v == 8, "the failed boost call should not change v"

            assert branch_score(4) == 15, "branch_score(4) should return 15"
            assert branch_score(10) == 33, "branch_score(10) should return 33"
            assert branch_score(-2) == -3, "branch_score(-2) should return -3"

            vault = Vault.new("deploy")
            assert Vault.LABEL == "vault", "Vault.LABEL should be vault"
            assert vault.unlock("deploy") == "vault", "the right code should unlock the vault"
            begin
              vault.unlock("nope")
              assert false, "a wrong guess should raise ValueError"
            rescue ValueError => e
              assert e.message == "locked", "wrong guess should say locked, got #{e.message.inspect}"
            end
            begin
              vault.matches?("deploy")
              assert false, "matches? should be private"
            rescue NoMethodError
              # Expected.
            end
        """),
        cheese_rule="champions-road",
        cheese_title="Shortcut Sovereign",
        cheese_text="Passed Champion's Road while skipping at least one sacred technique. A win is a win.",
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


# ---------------------------------------------------------------------------
# AST feature scan + cheeky achievements
# ---------------------------------------------------------------------------

def _ast_features(program: A.Program) -> Set[str]:
    """Collect lightweight feature tags from a parsed quest submission."""
    features: Set[str] = set()
    func_stack: List[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, (list, tuple)):
            for item in value:
                walk(item)
            return
        if not isinstance(value, (A.Node, A.Param)):
            return

        if isinstance(value, A.Pipe):
            features.add(f"pipe:{value.op}")
        elif isinstance(value, A.Universe):
            features.add("universe")
        elif isinstance(value, A.AssignPipe):
            features.add("assign-pipe")
        elif isinstance(value, A.BeginStmt):
            features.add("begin")
        elif isinstance(value, A.MaybeLit):
            features.add("maybe")
        elif isinstance(value, A.ClassDecl):
            features.add("class")
        elif isinstance(value, A.ConstDecl):
            features.add("const")
        elif isinstance(value, A.RaiseStmt):
            features.add("raise")
        elif isinstance(value, A.Unary):
            if value.op == "&":
                features.add("ref-mut" if value.mutable else "ref-imm")
        elif isinstance(value, A.RefExpr):
            features.add("ref-expr")
        elif isinstance(value, A.Call):
            if isinstance(value.callee, A.Var):
                features.add(f"call:{value.callee.name}")
                if func_stack and value.callee.name == func_stack[-1]:
                    features.add("recursive-call")
            elif isinstance(value.callee, A.MethodCall):
                features.add(f"method:{value.callee.name}")
        elif isinstance(value, A.MethodCall):
            features.add(f"method:{value.name}")

        if isinstance(value, A.FuncDecl):
            if value.visibility == "private":
                features.add("private-method")
            if func_stack:
                features.add("nested-func")
            for param in value.params:
                if param.type is not None and param.type != "any":
                    features.add("typed-param")
                if param.is_ref:
                    features.add("ref-param")
                    if param.is_mut:
                        features.add("mut-ref-param")
                if param.default is not None:
                    walk(param.default)
            func_stack.append(value.name)
            walk(value.body)
            func_stack.pop()
            return

        if is_dataclass(value):
            for info in fields(value):
                if info.name == "line":
                    continue
                attr = getattr(value, info.name)
                if isinstance(attr, (A.Node, A.Param, list, tuple)):
                    walk(attr)

    walk(program)
    return features


_CHEESE_RULES: Dict[str, Callable[[Set[str]], bool]] = {
    "belt-basics": lambda f: "pipe:-->" not in f,
    "tap-and-assign": lambda f: "pipe:->>" not in f or "assign-pipe" not in f,
    "coercion-belt": lambda f: "pipe:~~>" not in f,
    "references": lambda f: (
        "ref-param" not in f or "mut-ref-param" not in f
    ),
    "exceptions": lambda f: "begin" not in f,
    "classes": lambda f: "private-method" not in f,
    "universes": lambda f: "universe" not in f,
    "fun-and-maybe": lambda f: not {
        "maybe", "call:dice", "call:coinflip", "call:pick",
        "call:shuffle", "call:fortune", "call:pray",
    }.issubset(f),
    "closure-counter": lambda f: "nested-func" not in f,
    "flatten-thyself": lambda f: "recursive-call" not in f,
    "stack-machine": lambda f: "private-method" not in f,
    "champions-road": lambda f: not {
        "pipe:~~>", "mut-ref-param", "ref-mut", "universe",
        "private-method",
    }.issubset(f),
}


def _cheese_achievement(
        quest: Quest, features: Set[str]) -> Optional[Tuple[str, str]]:
    if not quest.cheese_rule:
        return None
    rule = _CHEESE_RULES.get(quest.cheese_rule)
    if rule is None or not rule(features):
        return None
    title = quest.cheese_title or "Certified Cheese"
    text = quest.cheese_text or "Passed the checks in a creative way."
    return title, text


def _completion_text(quest: Quest,
                     features: Optional[Set[str]] = None) -> str:
    lines = [f"Quest complete: {quest.title}!", "All checks passed. Nice work."]
    achievement = _cheese_achievement(quest, features or set())
    if achievement is not None:
        title, text = achievement
        lines.append("")
        lines.append(f"Achievement unlocked: {title}")
        lines.append(text)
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

    out.write(_completion_text(quest, _ast_features(program)))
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
    features: Set[str] = set()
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
                    stdout.write(_completion_text(quest, features))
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
        except GGExit as exc:
            return exc.code
        except GGRuntimeError as exc:
            stdout.write(exc.format(flavor=False) + "\n")
        except KeyboardInterrupt:
            stdout.write("\nInterrupted\n")
        except RecursionError:
            stdout.write("RuntimeError: maximum recursion depth exceeded "
                         "(possible infinite loop)\n")
        else:
            features.update(_ast_features(program))
            if value is not None:
                stdout.write(f"=> {gg_inspect(value)}\n")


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
    "_ast_features",
]
