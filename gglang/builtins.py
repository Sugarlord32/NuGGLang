"""Built-in functions and methods for GGLang."""

from __future__ import annotations

import math
from typing import Any, Callable, Dict, List, Optional, Tuple

from .errors import GGExit, GGRuntimeError
from .runtime import (
    BuiltinFunction, BuiltinMethod, ExceptionClass, GGExceptionValue, RangeValue,
    Ref, Symbol, check_arg_count, gg_equal, gg_inspect, gg_to_s, gg_type_name,
    is_int, is_number, matches_type, normalize_type_name, truthy,
)

EXCEPTION_NAMES = [
    "Exception", "RuntimeError", "ValueError", "TypeError", "NameError",
    "ConstError", "IndexError", "KeyError", "ZeroDivisionError",
    "AssertionError", "ArgumentError", "CoercionError", "NoMethodError",
    "IOError", "AttributeError", "TimelineCasualtyError",
]

MethodEntry = Tuple[int, Optional[int], Callable[[Any, Any, List[Any], Optional[int]], Any]]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _err(interp, type_name: str, message: str, line):
    raise interp.error(type_name, message, line=line)


def _expect_list(interp, value, name: str, line) -> list:
    if not isinstance(value, list):
        _err(interp, "TypeError",
             f"{name}() expects a list, got '{gg_type_name(value)}'", line)
    return value


def _expect_dict(interp, value, name: str, line) -> dict:
    if not isinstance(value, dict):
        _err(interp, "TypeError",
             f"{name}() expects a dict, got '{gg_type_name(value)}'", line)
    return value


def _expect_str(interp, value, name: str, line) -> str:
    if not isinstance(value, str):
        _err(interp, "TypeError",
             f"{name}() expects a str, got '{gg_type_name(value)}'", line)
    return value


def _expect_callable(interp, value, name: str, line):
    if not getattr(value, "gg_is_callable", False):
        _err(interp, "TypeError",
             f"{name}() expects a function, got '{gg_type_name(value)}'", line)
    return value


def _expect_index(interp, value, name: str, line) -> int:
    if not is_int(value):
        _err(interp, "TypeError",
             f"{name}() expects an integer index, got '{gg_type_name(value)}'", line)
    return value


def _to_number(interp, value, target: str, line):
    """Conversion helper used by int()/float() and the coercion pipe."""
    try:
        if target == "int":
            if isinstance(value, bool):
                return 1 if value else 0
            if isinstance(value, int):
                return value
            if isinstance(value, float):
                if math.isnan(value) or math.isinf(value):
                    raise ValueError
                return int(value)
            if isinstance(value, str):
                return int(value.strip(), 0) if value.strip().lower().startswith(("0x", "0b", "0o")) else int(value.strip())
        elif target == "float":
            if isinstance(value, bool):
                return 1.0 if value else 0.0
            if isinstance(value, (int, float)):
                return float(value)
            if isinstance(value, str):
                return float(value.strip())
    except (ValueError, TypeError):
        pass
    _err(interp, "CoercionError",
         f"cannot coerce value of type '{gg_type_name(value)}' to '{target}'", line)


# ---------------------------------------------------------------------------
# Global built-in functions
# ---------------------------------------------------------------------------

def _fn_print(interp, args, line):
    text = " ".join(interp.to_s(a, line) for a in args)
    interp.write(text + "\n")
    return None


def _fn_puts(interp, args, line):
    if not args:
        interp.write("\n")
        return None
    for a in args:
        if isinstance(a, list):
            for item in a:
                interp.write(interp.to_s(item, line) + "\n")
        else:
            interp.write(interp.to_s(a, line) + "\n")
    return None


def _fn_p(interp, args, line):
    for a in args:
        interp.write(gg_inspect(a) + "\n")
    if len(args) == 1:
        return args[0]
    return list(args)


def _fn_input(interp, args, line):
    check_arg_count(interp, "input", args, 0, 1, line)
    if args:
        interp.write(interp.to_s(args[0], line))
    text = interp.stdin.readline()
    if text == "":
        return None
    return text.rstrip("\r\n")


def _fn_len(interp, args, line):
    check_arg_count(interp, "len", args, 1, 1, line)
    value = args[0]
    if isinstance(value, (str, list, dict)):
        return len(value)
    if isinstance(value, RangeValue):
        return value.length()
    _err(interp, "TypeError",
         f"len() does not support value of type '{gg_type_name(value)}'", line)


def _fn_type(interp, args, line):
    check_arg_count(interp, "type", args, 1, 1, line)
    return gg_type_name(args[0])


def _fn_assert(interp, args, line):
    check_arg_count(interp, "assert", args, 1, 2, line)
    if not truthy(args[0]):
        message = "assertion failed"
        if len(args) == 2:
            message = interp.to_s(args[1], line)
        _err(interp, "AssertionError", message, line)
    return None


def _fn_int(interp, args, line):
    check_arg_count(interp, "int", args, 1, 2, line)
    value = args[0]
    if len(args) == 2:
        base = _expect_index(interp, args[1], "int", line)
        if not isinstance(value, str):
            _err(interp, "TypeError", "int() with a base expects a str", line)
        try:
            return int(value.strip(), base)
        except ValueError:
            _err(interp, "ValueError",
                 f"invalid literal for int() with base {base}: {value!r}", line)
    return _to_number(interp, value, "int", line)


def _fn_float(interp, args, line):
    check_arg_count(interp, "float", args, 1, 1, line)
    return _to_number(interp, args[0], "float", line)


def _fn_str(interp, args, line):
    check_arg_count(interp, "str", args, 1, 1, line)
    return interp.to_s(args[0], line)


def _fn_to_str(interp, args, line):
    check_arg_count(interp, "to_str", args, 1, 1, line)
    return interp.to_s(args[0], line)


def _fn_to_s(interp, args, line):
    check_arg_count(interp, "to_s", args, 1, 1, line)
    return interp.to_s(args[0], line)


def _fn_bool(interp, args, line):
    check_arg_count(interp, "bool", args, 1, 1, line)
    return truthy(args[0])


def _fn_append(interp, args, line):
    check_arg_count(interp, "append", args, 2, 2, line)
    lst = _expect_list(interp, args[0], "append", line)
    lst.append(args[1])
    return lst


def _fn_pop(interp, args, line):
    check_arg_count(interp, "pop", args, 1, 2, line)
    lst = _expect_list(interp, args[0], "pop", line)
    index = _expect_index(interp, args[1], "pop", line) if len(args) == 2 else -1
    try:
        return lst.pop(index)
    except IndexError:
        _err(interp, "IndexError", "pop from empty list" if not lst
             else f"pop index out of range", line)


def _fn_remove(interp, args, line):
    check_arg_count(interp, "remove", args, 2, 2, line)
    lst = _expect_list(interp, args[0], "remove", line)
    for i, item in enumerate(lst):
        if gg_equal(item, args[1]):
            return lst.pop(i)
    _err(interp, "ValueError",
         f"value {gg_inspect(args[1])} not found in list", line)


def _fn_abs(interp, args, line):
    check_arg_count(interp, "abs", args, 1, 1, line)
    if not is_number(args[0]):
        _err(interp, "TypeError",
             f"abs() expects a number, got '{gg_type_name(args[0])}'", line)
    return abs(args[0])


def _fn_min(interp, args, line):
    check_arg_count(interp, "min", args, 1, None, line)
    values = args[0] if len(args) == 1 and isinstance(args[0], (list, RangeValue)) else list(args)
    values = list(values)
    if not values:
        _err(interp, "ValueError", "min() of empty sequence", line)
    best = values[0]
    for v in values[1:]:
        if interp.compare_values(v, best, line) < 0:
            best = v
    return best


def _fn_max(interp, args, line):
    check_arg_count(interp, "max", args, 1, None, line)
    values = args[0] if len(args) == 1 and isinstance(args[0], (list, RangeValue)) else list(args)
    values = list(values)
    if not values:
        _err(interp, "ValueError", "max() of empty sequence", line)
    best = values[0]
    for v in values[1:]:
        if interp.compare_values(v, best, line) > 0:
            best = v
    return best


def _fn_sum(interp, args, line):
    check_arg_count(interp, "sum", args, 1, None, line)
    if len(args) > 1:
        # Variadic form: sum(a, b, c) adds its arguments directly. This lets
        # `sum(_, 3)` work naturally inside belt branches while `>-- sum`
        # still reduces a merged list with the one-argument form.
        total: Any = args[0]
        for value in args[1:]:
            total = interp.apply_op("+", total, value, line)
        return total
    values = args[0]
    if not isinstance(values, (list, RangeValue)):
        _err(interp, "TypeError",
             f"sum() expects a list or range, got '{gg_type_name(values)}'", line)
    total = 0
    for v in values:
        total = interp.apply_op("+", total, v, line)
    return total


def _fn_sorted(interp, args, line):
    check_arg_count(interp, "sorted", args, 1, 2, line)
    if not isinstance(args[0], (list, RangeValue)):
        _err(interp, "TypeError",
             f"sorted() expects a list or range, got '{gg_type_name(args[0])}'", line)
    key_fn = args[1] if len(args) == 2 else None
    if key_fn is not None:
        _expect_callable(interp, key_fn, "sorted", line)
    return interp.sort_values(list(args[0]), key_fn, line)


def _fn_range(interp, args, line):
    check_arg_count(interp, "range", args, 1, 3, line)
    for a in args:
        _expect_index(interp, a, "range", line)
    if len(args) == 1:
        return list(range(args[0]))
    if len(args) == 2:
        return list(range(args[0], args[1]))
    if args[2] == 0:
        _err(interp, "ValueError", "range() step cannot be zero", line)
    return list(range(args[0], args[1], args[2]))


def _fn_read_file(interp, args, line):
    check_arg_count(interp, "read_file", args, 1, 1, line)
    path = _expect_str(interp, args[0], "read_file", line)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except OSError as exc:
        _err(interp, "IOError", f"cannot read '{path}': {exc.strerror or exc}", line)


def _fn_write_file(interp, args, line):
    check_arg_count(interp, "write_file", args, 2, 2, line)
    path = _expect_str(interp, args[0], "write_file", line)
    content = _expect_str(interp, args[1], "write_file", line)
    try:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
    except OSError as exc:
        _err(interp, "IOError", f"cannot write '{path}': {exc.strerror or exc}", line)
    return None


def _fn_exit(interp, args, line):
    check_arg_count(interp, "exit", args, 0, 1, line)
    code = 0
    if args:
        if not is_int(args[0]):
            _err(interp, "TypeError", "exit() expects an integer status code", line)
        code = args[0]
    raise GGExit(code)


def _fn_symbol(interp, args, line):
    check_arg_count(interp, "symbol", args, 1, 1, line)
    if isinstance(args[0], Symbol):
        return args[0]
    if not isinstance(args[0], str):
        _err(interp, "TypeError", "symbol() expects a str or symbol", line)
    return Symbol(args[0])


# -- Fun built-ins ----------------------------------------------------------

FORTUNES: List[str] = [
    "Today is a great day to add one more belt.",
    "Your next bug is already afraid of you.",
    "A parallel universe is rooting for you.",
    "The timeline where this works is closer than it looks.",
    "An unexpected nil will teach you something.",
    "You will write a function that works on the first try. Eventually.",
    "Beware of off-by-one errors. Especially the second one.",
    "Your code will compile. Running it is another matter.",
    "A wild maybe will land in your favor.",
    "The rubber duck believes in you.",
    "Someone will read your code and smile. Or scream. Either counts.",
    "You are one refactor away from greatness.",
    "A semicolon is not a personality. But it helps.",
    "Fortune favors the well-tested.",
    "Keep calm and add another test.",
    "The best error message is the one you never need.",
    "Your future self says thanks for the comments.",
    "To understand recursion, you must first understand recursion.",
]


def _fn_dice(interp, args, line):
    check_arg_count(interp, "dice", args, 0, 1, line)
    sides = 6
    if args:
        sides = args[0]
        if not is_int(sides):
            _err(interp, "TypeError",
                 f"dice() expects an integer number of sides, got "
                 f"'{gg_type_name(sides)}'", line)
        if sides < 1:
            _err(interp, "ValueError", "dice() needs at least 1 side", line)
    return interp.rng.randint(1, sides)


def _fn_coinflip(interp, args, line):
    check_arg_count(interp, "coinflip", args, 0, 0, line)
    return interp.rng.getrandbits(1) == 1


def _fn_pick(interp, args, line):
    check_arg_count(interp, "pick", args, 1, 1, line)
    value = args[0]
    if isinstance(value, list):
        if not value:
            return None
        return value[interp.rng.randrange(len(value))]
    if isinstance(value, str):
        if not value:
            return None
        return value[interp.rng.randrange(len(value))]
    if isinstance(value, RangeValue):
        items = list(value)
        if not items:
            return None
        return items[interp.rng.randrange(len(items))]
    _err(interp, "TypeError",
         f"pick() expects a list, str, or range, got '{gg_type_name(value)}'",
         line)


def _fn_shuffle(interp, args, line):
    check_arg_count(interp, "shuffle", args, 1, 1, line)
    value = args[0]
    if isinstance(value, list):
        items = list(value)
    elif isinstance(value, RangeValue):
        items = list(value)
    else:
        _err(interp, "TypeError",
             f"shuffle() expects a list or range, got '{gg_type_name(value)}'",
             line)
    interp.rng.shuffle(items)
    return items


def _fn_fortune(interp, args, line):
    check_arg_count(interp, "fortune", args, 0, 0, line)
    return interp.rng.choice(FORTUNES)


def _fn_pray(interp, args, line):
    check_arg_count(interp, "pray", args, 0, 0, line)
    # Does absolutely nothing, successfully. User-defined `pray` shadows this
    # builtin because top-level definitions live in front of the builtin root.
    return None


BUILTIN_FUNCTIONS: Dict[str, Callable[[Any, List[Any], Optional[int]], Any]] = {
    "print": _fn_print,
    "puts": _fn_puts,
    "p": _fn_p,
    "input": _fn_input,
    "len": _fn_len,
    "type": _fn_type,
    "assert": _fn_assert,
    "int": _fn_int,
    "float": _fn_float,
    "str": _fn_str,
    "to_str": _fn_to_str,
    "to_s": _fn_to_s,
    "bool": _fn_bool,
    "append": _fn_append,
    "pop": _fn_pop,
    "remove": _fn_remove,
    "abs": _fn_abs,
    "min": _fn_min,
    "max": _fn_max,
    "sum": _fn_sum,
    "sorted": _fn_sorted,
    "range": _fn_range,
    "read_file": _fn_read_file,
    "write_file": _fn_write_file,
    "exit": _fn_exit,
    "symbol": _fn_symbol,
    "dice": _fn_dice,
    "coinflip": _fn_coinflip,
    "pick": _fn_pick,
    "shuffle": _fn_shuffle,
    "fortune": _fn_fortune,
    "pray": _fn_pray,
}


def install_builtins(root_env) -> None:
    for name, fn in BUILTIN_FUNCTIONS.items():
        root_env.define(name, BuiltinFunction(name, fn), constant=True)
    for name in EXCEPTION_NAMES:
        root_env.define(name, ExceptionClass(name), constant=True)


# ---------------------------------------------------------------------------
# Built-in methods
# ---------------------------------------------------------------------------

def _m_to_s(interp, recv, args, line):
    return interp.to_s(recv, line)


def _m_inspect(interp, recv, args, line):
    return gg_inspect(recv)


def _m_nil_p(interp, recv, args, line):
    return recv is None


def _m_type(interp, recv, args, line):
    return gg_type_name(recv)


def _m_is_a_p(interp, recv, args, line):
    name = args[0]
    if isinstance(name, Symbol):
        name = name.name
    if not isinstance(name, str):
        _err(interp, "TypeError", "is_a?() expects a type name", line)
    return matches_type(recv, name)


def _m_to_int(interp, recv, args, line):
    if not is_number(recv):
        _err(interp, "TypeError", "to_int() expects a number", line)
    return int(recv)


def _m_to_float(interp, recv, args, line):
    return float(recv)


GENERIC_METHODS: Dict[str, MethodEntry] = {
    "to_s": (0, 0, _m_to_s),
    "to_str": (0, 0, _m_to_s),
    "inspect": (0, 0, _m_inspect),
    "nil?": (0, 0, _m_nil_p),
    "type": (0, 0, _m_type),
    "is_a?": (1, 1, _m_is_a_p),
}

NUMBER_METHODS: Dict[str, MethodEntry] = {
    "abs": (0, 0, lambda interp, r, a, l: abs(r)),
    "to_int": (0, 0, _m_to_int),
    "to_i": (0, 0, _m_to_int),
    "to_float": (0, 0, _m_to_float),
    "to_f": (0, 0, _m_to_float),
    "even?": (0, 0, lambda interp, r, a, l: bool(is_int(r) and r % 2 == 0)),
    "odd?": (0, 0, lambda interp, r, a, l: bool(is_int(r) and r % 2 != 0)),
    "round": (0, 0, lambda interp, r, a, l: round(r)),
    "floor": (0, 0, lambda interp, r, a, l: math.floor(r)),
    "ceil": (0, 0, lambda interp, r, a, l: math.ceil(r)),
    "sqrt": (0, 0, lambda interp, r, a, l: _number_sqrt(interp, r, l)),
}


def _number_sqrt(interp, r, line):
    if r < 0:
        _err(interp, "ValueError", "sqrt of negative number", line)
    return math.sqrt(r)


# -- String methods ---------------------------------------------------------

def _str_split(interp, recv, args, line):
    if not args or args[0] is None:
        return recv.split()
    sep = _expect_str(interp, args[0], "split", line)
    if sep == "":
        _err(interp, "ValueError", "empty separator", line)
    return recv.split(sep)


def _str_include(interp, recv, args, line):
    return _expect_str(interp, args[0], "include?", line) in recv


def _str_index(interp, recv, args, line):
    sub = _expect_str(interp, args[0], "index", line)
    idx = recv.find(sub)
    return None if idx < 0 else idx


def _str_replace(interp, recv, args, line):
    old = _expect_str(interp, args[0], "replace", line)
    new = _expect_str(interp, args[1], "replace", line)
    return recv.replace(old, new)


def _str_repeat(interp, recv, args, line):
    n = _expect_index(interp, args[0], "repeat", line)
    if n < 0:
        _err(interp, "ValueError", "repeat count cannot be negative", line)
    return recv * n


def _str_slice(interp, recv, args, line):
    return interp.slice_value(recv, args, "slice", line)


def _str_to_int(interp, recv, args, line):
    try:
        s = recv.strip()
        if s.lower().startswith(("0x", "0b", "0o")):
            return int(s, 0)
        return int(s)
    except ValueError:
        _err(interp, "ValueError", f"invalid literal for int(): {recv!r}", line)


def _str_to_float(interp, recv, args, line):
    try:
        return float(recv.strip())
    except ValueError:
        _err(interp, "ValueError", f"invalid literal for float(): {recv!r}", line)


def _str_ord(interp, recv, args, line):
    if len(recv) != 1:
        _err(interp, "ValueError", "ord() expects a one-character string", line)
    return ord(recv)


STRING_METHODS: Dict[str, MethodEntry] = {
    "length": (0, 0, lambda i, r, a, l: len(r)),
    "size": (0, 0, lambda i, r, a, l: len(r)),
    "empty?": (0, 0, lambda i, r, a, l: len(r) == 0),
    "upper": (0, 0, lambda i, r, a, l: r.upper()),
    "upcase": (0, 0, lambda i, r, a, l: r.upper()),
    "lower": (0, 0, lambda i, r, a, l: r.lower()),
    "downcase": (0, 0, lambda i, r, a, l: r.lower()),
    "capitalize": (0, 0, lambda i, r, a, l: r.capitalize()),
    "strip": (0, 0, lambda i, r, a, l: r.strip()),
    "trim": (0, 0, lambda i, r, a, l: r.strip()),
    "lstrip": (0, 0, lambda i, r, a, l: r.lstrip()),
    "rstrip": (0, 0, lambda i, r, a, l: r.rstrip()),
    "chars": (0, 0, lambda i, r, a, l: list(r)),
    "reverse": (0, 0, lambda i, r, a, l: r[::-1]),
    "split": (0, 1, _str_split),
    "include?": (1, 1, _str_include),
    "startswith": (1, 1, lambda i, r, a, l: r.startswith(_expect_str(i, a[0], "startswith", l))),
    "start_with?": (1, 1, lambda i, r, a, l: r.startswith(_expect_str(i, a[0], "start_with?", l))),
    "endswith": (1, 1, lambda i, r, a, l: r.endswith(_expect_str(i, a[0], "endswith", l))),
    "end_with?": (1, 1, lambda i, r, a, l: r.endswith(_expect_str(i, a[0], "end_with?", l))),
    "index": (1, 1, _str_index),
    "replace": (2, 2, _str_replace),
    "repeat": (1, 1, _str_repeat),
    "slice": (1, 2, _str_slice),
    "to_int": (0, 0, _str_to_int),
    "to_i": (0, 0, _str_to_int),
    "to_float": (0, 0, _str_to_float),
    "to_f": (0, 0, _str_to_float),
    "to_sym": (0, 0, lambda i, r, a, l: Symbol(r)),
    "ord": (0, 0, _str_ord),
}


# -- List methods -----------------------------------------------------------

def _list_pop(interp, recv, args, line):
    index = _expect_index(interp, args[0], "pop", line) if args else -1
    if not recv:
        _err(interp, "IndexError", "pop from empty list", line)
    try:
        return recv.pop(index)
    except IndexError:
        _err(interp, "IndexError", f"pop index {index} out of range", line)


def _list_shift(interp, recv, args, line):
    if not recv:
        return None
    return recv.pop(0)


def _list_unshift(interp, recv, args, line):
    recv[0:0] = list(args)
    return recv


def _list_insert(interp, recv, args, line):
    index = _expect_index(interp, args[0], "insert", line)
    recv.insert(index, args[1])
    return recv


def _list_remove(interp, recv, args, line):
    for i, item in enumerate(recv):
        if gg_equal(item, args[0]):
            return recv.pop(i)
    _err(interp, "ValueError", f"value {gg_inspect(args[0])} not found in list", line)


def _list_delete_at(interp, recv, args, line):
    index = _expect_index(interp, args[0], "delete_at", line)
    try:
        return recv.pop(index)
    except IndexError:
        _err(interp, "IndexError", f"index {index} out of range", line)


def _list_index(interp, recv, args, line):
    for i, item in enumerate(recv):
        if gg_equal(item, args[0]):
            return i
    return None


def _list_sort(interp, recv, args, line):
    key_fn = args[0] if args else None
    if key_fn is not None:
        _expect_callable(interp, key_fn, "sort", line)
    return interp.sort_values(list(recv), key_fn, line)


def _list_sort_bang(interp, recv, args, line):
    key_fn = args[0] if args else None
    if key_fn is not None:
        _expect_callable(interp, key_fn, "sort!", line)
    recv[:] = interp.sort_values(list(recv), key_fn, line)
    return recv


def _list_join(interp, recv, args, line):
    sep = _expect_str(interp, args[0], "join", line) if args else ""
    return sep.join(interp.to_s(x, line) for x in recv)


def _list_map(interp, recv, args, line):
    fn = _expect_callable(interp, args[0], "map", line)
    return [interp.call_value(fn, [x], line) for x in list(recv)]


def _list_filter(interp, recv, args, line):
    fn = _expect_callable(interp, args[0], "filter", line)
    return [x for x in list(recv) if truthy(interp.call_value(fn, [x], line))]


def _list_reject(interp, recv, args, line):
    fn = _expect_callable(interp, args[0], "reject", line)
    return [x for x in list(recv) if not truthy(interp.call_value(fn, [x], line))]


def _list_reduce(interp, recv, args, line):
    if len(args) == 2:
        acc = args[0]
        fn = _expect_callable(interp, args[1], "reduce", line)
        items = list(recv)
    else:
        fn = _expect_callable(interp, args[0], "reduce", line)
        items = list(recv)
        if not items:
            return None
        acc = items[0]
        items = items[1:]
    for item in items:
        acc = interp.call_value(fn, [acc, item], line)
    return acc


def _list_each(interp, recv, args, line):
    fn = _expect_callable(interp, args[0], "each", line)
    for x in list(recv):
        interp.call_value(fn, [x], line)
    return recv


def _list_any(interp, recv, args, line):
    if args:
        fn = _expect_callable(interp, args[0], "any?", line)
        return any(truthy(interp.call_value(fn, [x], line)) for x in recv)
    return any(truthy(x) for x in recv)


def _list_all(interp, recv, args, line):
    if args:
        fn = _expect_callable(interp, args[0], "all?", line)
        return all(truthy(interp.call_value(fn, [x], line)) for x in recv)
    return all(truthy(x) for x in recv)


def _list_sum(interp, recv, args, line):
    total: Any = 0
    for x in recv:
        total = interp.apply_op("+", total, x, line)
    return total


def _list_slice(interp, recv, args, line):
    return interp.slice_value(recv, args, "slice", line)


def _list_min(interp, recv, args, line):
    if not recv:
        _err(interp, "ValueError", "min() of empty list", line)
    best = recv[0]
    for x in recv[1:]:
        if interp.compare_values(x, best, line) < 0:
            best = x
    return best


def _list_max(interp, recv, args, line):
    if not recv:
        _err(interp, "ValueError", "max() of empty list", line)
    best = recv[0]
    for x in recv[1:]:
        if interp.compare_values(x, best, line) > 0:
            best = x
    return best


LIST_METHODS: Dict[str, MethodEntry] = {
    "length": (0, 0, lambda i, r, a, l: len(r)),
    "size": (0, 0, lambda i, r, a, l: len(r)),
    "empty?": (0, 0, lambda i, r, a, l: len(r) == 0),
    "push": (1, None, lambda i, r, a, l: (r.extend(a), r)[1]),
    "append": (1, None, lambda i, r, a, l: (r.extend(a), r)[1]),
    "pop": (0, 1, _list_pop),
    "shift": (0, 0, _list_shift),
    "unshift": (1, None, _list_unshift),
    "insert": (2, 2, _list_insert),
    "remove": (1, 1, _list_remove),
    "delete_at": (1, 1, _list_delete_at),
    "include?": (1, 1, lambda i, r, a, l: any(gg_equal(x, a[0]) for x in r)),
    "index": (1, 1, _list_index),
    "reverse": (0, 0, lambda i, r, a, l: list(reversed(r))),
    "reverse!": (0, 0, lambda i, r, a, l: (r.reverse(), r)[1]),
    "sort": (0, 1, _list_sort),
    "sort!": (0, 1, _list_sort_bang),
    "join": (0, 1, _list_join),
    "first": (0, 0, lambda i, r, a, l: r[0] if r else None),
    "last": (0, 0, lambda i, r, a, l: r[-1] if r else None),
    "clear": (0, 0, lambda i, r, a, l: (r.clear(), r)[1]),
    "map": (1, 1, _list_map),
    "collect": (1, 1, _list_map),
    "filter": (1, 1, _list_filter),
    "select": (1, 1, _list_filter),
    "reject": (1, 1, _list_reject),
    "reduce": (1, 2, _list_reduce),
    "inject": (1, 2, _list_reduce),
    "each": (1, 1, _list_each),
    "any?": (0, 1, _list_any),
    "all?": (0, 1, _list_all),
    "count": (0, 1, lambda i, r, a, l: len(r) if not a else sum(1 for x in r if gg_equal(x, a[0]))),
    "sum": (0, 0, _list_sum),
    "concat": (1, 1, lambda i, r, a, l: (r.extend(_expect_list(i, a[0], "concat", l)), r)[1]),
    "dup": (0, 0, lambda i, r, a, l: list(r)),
    "copy": (0, 0, lambda i, r, a, l: list(r)),
    "min": (0, 0, _list_min),
    "max": (0, 0, _list_max),
    "slice": (1, 2, _list_slice),
}


# -- Dict methods -----------------------------------------------------------

def _dict_delete(interp, recv, args, line):
    key = args[0]
    try:
        if key in recv:
            return recv.pop(key)
    except TypeError:
        _err(interp, "TypeError", f"unhashable key type '{gg_type_name(key)}'", line)
    return None


def _dict_get(interp, recv, args, line):
    try:
        return recv.get(args[0], args[1] if len(args) > 1 else None)
    except TypeError:
        _err(interp, "TypeError", f"unhashable key type '{gg_type_name(args[0])}'", line)


def _dict_merge(interp, recv, args, line):
    other = _expect_dict(interp, args[0], "merge", line)
    out = dict(recv)
    out.update(other)
    return out


def _dict_update(interp, recv, args, line):
    other = _expect_dict(interp, args[0], "update", line)
    recv.update(other)
    return recv


def _dict_each(interp, recv, args, line):
    fn = _expect_callable(interp, args[0], "each", line)
    for k, v in list(recv.items()):
        interp.call_value(fn, [k, v], line)
    return recv


DICT_METHODS: Dict[str, MethodEntry] = {
    "length": (0, 0, lambda i, r, a, l: len(r)),
    "size": (0, 0, lambda i, r, a, l: len(r)),
    "empty?": (0, 0, lambda i, r, a, l: len(r) == 0),
    "keys": (0, 0, lambda i, r, a, l: list(r.keys())),
    "values": (0, 0, lambda i, r, a, l: list(r.values())),
    "items": (0, 0, lambda i, r, a, l: [[k, v] for k, v in r.items()]),
    "include?": (1, 1, lambda i, r, a, l: a[0] in r),
    "has_key?": (1, 1, lambda i, r, a, l: a[0] in r),
    "key?": (1, 1, lambda i, r, a, l: a[0] in r),
    "get": (1, 2, _dict_get),
    "remove": (1, 1, _dict_delete),
    "delete": (1, 1, _dict_delete),
    "merge": (1, 1, _dict_merge),
    "update": (1, 1, _dict_update),
    "clear": (0, 0, lambda i, r, a, l: (r.clear(), r)[1]),
    "each": (1, 1, _dict_each),
}


# -- Range, Symbol, Exception methods ---------------------------------------

def _range_each(interp, recv, args, line):
    fn = _expect_callable(interp, args[0], "each", line)
    for x in list(recv):
        interp.call_value(fn, [x], line)
    return recv


def _range_delegate(name: str):
    entry = LIST_METHODS.get(name)
    if entry is None:
        raise KeyError(name)
    fn = entry[2]
    return lambda interp, recv, args, line: fn(interp, recv.to_list(), args, line)


RANGE_METHODS: Dict[str, MethodEntry] = {
    "first": (0, 0, lambda i, r, a, l: r.start),
    "last": (0, 0, lambda i, r, a, l: (list(r)[-1] if len(list(r)) else None)),
    "length": (0, 0, lambda i, r, a, l: r.length()),
    "size": (0, 0, lambda i, r, a, l: r.length()),
    "to_list": (0, 0, lambda i, r, a, l: r.to_list()),
    "to_a": (0, 0, lambda i, r, a, l: r.to_list()),
    "include?": (1, 1, lambda i, r, a, l: r.contains(a[0])),
    "each": (1, 1, _range_each),
    "map": (1, 1, _range_delegate("map")),
    "collect": (1, 1, _range_delegate("map")),
    "filter": (1, 1, _range_delegate("filter")),
    "select": (1, 1, _range_delegate("filter")),
    "reject": (1, 1, _range_delegate("reject")),
    "reduce": (1, 2, _range_delegate("reduce")),
    "inject": (1, 2, _range_delegate("reduce")),
    "any?": (0, 1, _range_delegate("any?")),
    "all?": (0, 1, _range_delegate("all?")),
    "sum": (0, 0, _range_delegate("sum")),
    "join": (0, 1, _range_delegate("join")),
    "min": (0, 0, _range_delegate("min")),
    "max": (0, 0, _range_delegate("max")),
    "sort": (0, 1, _range_delegate("sort")),
    "count": (0, 1, _range_delegate("count")),
}

SYMBOL_METHODS: Dict[str, MethodEntry] = {
    "name": (0, 0, lambda i, r, a, l: r.name),
    "to_sym": (0, 0, lambda i, r, a, l: r),
}

EXCEPTION_METHODS: Dict[str, MethodEntry] = {
    "message": (0, 0, lambda i, r, a, l: r.message),
    "type": (0, 0, lambda i, r, a, l: r.type_name),
    "line": (0, 0, lambda i, r, a, l: r.line),
}

NIL_METHODS: Dict[str, MethodEntry] = {}


def method_entry_for(receiver: Any, name: str) -> Optional[MethodEntry]:
    """Look up a built-in method descriptor for `receiver.name`."""
    table = None
    if isinstance(receiver, str):
        table = STRING_METHODS
    elif isinstance(receiver, list):
        table = LIST_METHODS
    elif isinstance(receiver, dict):
        table = DICT_METHODS
    elif isinstance(receiver, RangeValue):
        table = RANGE_METHODS
    elif isinstance(receiver, Symbol):
        table = SYMBOL_METHODS
    elif isinstance(receiver, GGExceptionValue):
        table = EXCEPTION_METHODS
    elif receiver is None:
        table = NIL_METHODS
    elif is_number(receiver):
        table = NUMBER_METHODS
    if table is not None and name in table:
        return table[name]
    return GENERIC_METHODS.get(name)


def bind_builtin_method(receiver: Any, name: str) -> Optional[BuiltinMethod]:
    entry = method_entry_for(receiver, name)
    if entry is None:
        return None
    _min_args, _max_args, fn = entry
    return BuiltinMethod(receiver, name, fn)


def call_builtin_method(interp, receiver: Any, name: str, args: List[Any],
                        line: Optional[int]) -> Any:
    entry = method_entry_for(receiver, name)
    if entry is None:
        _err(interp, "NoMethodError",
             f"undefined method '{name}' for type '{gg_type_name(receiver)}'", line)
    min_args, max_args, fn = entry
    check_arg_count(interp, name, args, min_args, max_args, line)
    try:
        return fn(interp, receiver, args, line)
    except (GGRuntimeError, GGExit):
        raise
    except Exception as exc:
        _err(interp, _python_error_type(exc), str(exc), line)


def _python_error_type(exc: Exception) -> str:
    if isinstance(exc, KeyError):
        return "KeyError"
    if isinstance(exc, IndexError):
        return "IndexError"
    if isinstance(exc, ValueError):
        return "ValueError"
    if isinstance(exc, ZeroDivisionError):
        return "ZeroDivisionError"
    if isinstance(exc, TypeError):
        return "TypeError"
    if isinstance(exc, OSError):
        return "IOError"
    return "RuntimeError"
