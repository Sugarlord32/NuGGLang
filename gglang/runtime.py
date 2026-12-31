"""Runtime values and environments for GGLang."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from .errors import GGRuntimeError


# ---------------------------------------------------------------------------
# Simple value types
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Symbol:
    name: str

    def __str__(self) -> str:
        return self.name

    def __repr__(self) -> str:
        return ":" + self.name


class RangeValue:
    def __init__(self, start: int, end: int, exclusive: bool = False):
        self.start = start
        self.end = end
        self.exclusive = exclusive

    def _stop(self) -> int:
        return self.end if self.exclusive else self.end + 1

    def __iter__(self):
        step = 1 if self.end >= self.start else -1
        stop = self.end if self.exclusive else self.end + step
        return iter(range(self.start, stop, step))

    def to_list(self) -> List[int]:
        return list(self)

    def length(self) -> int:
        return len(list(self))

    def contains(self, value: Any) -> bool:
        if not is_int(value):
            return False
        return value in self

    def __eq__(self, other: object) -> bool:
        return (isinstance(other, RangeValue) and self.start == other.start
                and self.end == other.end and self.exclusive == other.exclusive)

    def __hash__(self) -> int:
        return hash((self.start, self.end, self.exclusive))

    def __repr__(self) -> str:
        dots = "..." if self.exclusive else ".."
        return f"{self.start}{dots}{self.end}"


def exception_type_matches(actual: str, expected: str) -> bool:
    """Does an exception named `actual` match a rescue/is_a? type `expected`?"""
    if expected in ("Exception", "exception", "StandardError", "standard_error"):
        return True
    if expected == actual:
        return True
    if expected == "TypeError" and actual == "CoercionError":
        return True
    if expected == "IndexError" and actual == "KeyError":
        return True
    return False


@dataclass
class GGExceptionValue:
    """A first-class exception object, bound by `rescue e`."""
    type_name: str
    message: str
    line: Optional[int] = None

    def __str__(self) -> str:
        return self.message

    def gg_is_a(self, name: str) -> bool:
        return exception_type_matches(self.type_name, name)


class ExceptionClass:
    """Built-in exception name, usable as `raise ValueError, "msg"`."""

    gg_type_name = "class"
    gg_is_class = True
    gg_is_callable = True

    def __init__(self, name: str):
        self.name = name

    def call(self, interp, args, line=None):
        if len(args) > 1:
            raise interp.error(
                "ArgumentError",
                f"{self.name} expects at most 1 argument, got {len(args)}",
                line=line)
        message = interp.to_s(args[0], line) if args else self.name
        return GGExceptionValue(self.name, message, line)

    def __repr__(self) -> str:
        return f"<exception class {self.name}>"


class Ref:
    """A first-class reference to an lvalue.

    References are immutable by default, like Rust's `&T`: they can be read
    through `.value` / `.get()` but not written. `&mut x` creates a mutable
    reference that may be assigned through with `.value =` / `.set()` or by
    binding it to a `&mut Type` parameter.
    """

    def __init__(self, getter: Callable[[], Any], setter: Callable[[Any], None],
                 type_name: Optional[str] = None, constant: bool = False,
                 description: str = "value", mutable: bool = False):
        self._getter = getter
        self._setter = setter
        self.type_name = type_name
        self.constant = constant
        self.description = description
        self.mutable = mutable

    def get(self) -> Any:
        return self._getter()

    def set(self, value: Any, line: Optional[int] = None) -> None:
        if not self.mutable:
            if self.constant:
                raise GGRuntimeError(
                    "ConstError",
                    f"cannot modify constant through reference to {self.description}",
                    line)
            raise GGRuntimeError(
                "ConstError",
                f"cannot modify immutable reference to {self.description}; "
                f"create it with '&mut' for write access", line)
        if self.constant:
            raise GGRuntimeError(
                "ConstError",
                f"cannot modify constant through reference to {self.description}",
                line)
        self._setter(value)

    @property
    def gg_type_name(self) -> str:
        return "ref"

    def __repr__(self) -> str:
        return f"&{'mut ' if self.mutable else ''}{self.description}"


class BuiltinFunction:
    """A native function callable from GGLang code."""

    gg_type_name = "function"
    gg_is_callable = True

    def __init__(self, name: str, fn: Callable[["Any", List[Any], Optional[int]], Any]):
        self.name = name
        self.fn = fn

    def call(self, interp, args: List[Any], line: Optional[int] = None) -> Any:
        return self.fn(interp, args, line)

    def __repr__(self) -> str:
        return f"<builtin function {self.name}>"


class BuiltinMethod:
    """A native bound method, e.g. `[1, 2].push`."""

    gg_type_name = "function"
    gg_is_callable = True

    def __init__(self, receiver: Any, name: str,
                 fn: Callable[["Any", Any, List[Any], Optional[int]], Any]):
        self.receiver = receiver
        self.name = name
        self.fn = fn

    def call(self, interp, args: List[Any], line: Optional[int] = None) -> Any:
        return self.fn(interp, self.receiver, args, line)

    def __repr__(self) -> str:
        return f"<builtin method {self.name}>"


# ---------------------------------------------------------------------------
# Type helpers
# ---------------------------------------------------------------------------

def is_bool(v: Any) -> bool:
    return isinstance(v, bool)


def is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def is_number(v: Any) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool))


TYPE_ALIASES = {
    "integer": "int",
    "string": "str",
    "boolean": "bool",
    "array": "list",
    "hash": "dict",
    "map": "dict",
    "symbol": "symbol",
    "range": "range",
    "ref": "ref",
    "exception": "exception",
    "function": "function",
    "class": "class",
}

BUILTIN_TYPE_NAMES = {
    "int", "float", "str", "bool", "nil", "list", "dict", "symbol",
    "range", "ref", "exception", "function", "class", "any", "void",
    "number",
    *TYPE_ALIASES.keys(),
}


def gg_type_name(v: Any) -> str:
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "str"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "dict"
    if isinstance(v, Symbol):
        return "symbol"
    if isinstance(v, RangeValue):
        return "range"
    if isinstance(v, Ref):
        return "ref"
    if isinstance(v, GGExceptionValue):
        return "exception"
    hook = getattr(v, "gg_type_name", None)
    if hook is not None:
        return hook() if callable(hook) else hook
    return type(v).__name__


def normalize_type_name(type_name: str) -> str:
    return TYPE_ALIASES.get(type_name, type_name)


def matches_type(v: Any, type_name: Optional[str]) -> bool:
    if type_name is None:
        return True
    tn = normalize_type_name(type_name)
    if tn == "any":
        return True
    if tn == "void":
        return v is None
    if tn == "int":
        return is_int(v)
    if tn == "number":
        return is_number(v)
    if tn == "float":
        return isinstance(v, float)
    if tn == "str":
        return isinstance(v, str)
    if tn == "bool":
        return isinstance(v, bool)
    if tn == "nil":
        return v is None
    if tn == "list":
        return isinstance(v, list)
    if tn == "dict":
        return isinstance(v, dict)
    if tn == "symbol":
        return isinstance(v, Symbol)
    if tn == "range":
        return isinstance(v, RangeValue)
    if tn == "ref":
        return isinstance(v, Ref)
    if tn == "exception":
        return isinstance(v, GGExceptionValue)
    if tn == "function":
        return bool(getattr(v, "gg_is_callable", False))
    if tn == "class":
        return bool(getattr(v, "gg_is_class", False))
    # Otherwise: user-defined class name.
    is_a = getattr(v, "gg_is_a", None)
    if callable(is_a):
        return bool(is_a(tn))
    return False


def truthy(v: Any) -> bool:
    """Ruby-style truthiness: only nil and false are falsey."""
    return not (v is None or v is False)


def check_arg_count(interp, name: str, args: List[Any], min_args: int,
                    max_args: Optional[int], line: Optional[int]) -> None:
    n = len(args)
    if n < min_args or (max_args is not None and n > max_args):
        if max_args is None:
            expected = f"at least {min_args}"
        elif min_args == max_args:
            expected = str(min_args)
        else:
            expected = f"{min_args}..{max_args}"
        raise interp.error(
            "ArgumentError",
            f"'{name}' expects {expected} argument(s), got {n}", line=line)


# ---------------------------------------------------------------------------
# Formatting & equality
# ---------------------------------------------------------------------------

def gg_to_s(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return v
    if isinstance(v, Symbol):
        return v.name
    if isinstance(v, RangeValue):
        return repr(v)
    if isinstance(v, (int, float)):
        return format_float(v) if isinstance(v, float) else str(v)
    if isinstance(v, list):
        return "[" + ", ".join(gg_inspect(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(
            f"{gg_inspect(k)} => {gg_inspect(val)}" for k, val in v.items()
        ) + "}"
    if isinstance(v, GGExceptionValue):
        return v.message
    if isinstance(v, Ref):
        return repr(v)
    default = getattr(v, "gg_default_to_s", None)
    if callable(default):
        return default()
    return str(v)


def gg_inspect(v: Any) -> str:
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        escaped = (v.replace("\\", "\\\\").replace('"', '\\"')
                   .replace("\n", "\\n").replace("\t", "\\t")
                   .replace("\r", "\\r"))
        return f'"{escaped}"'
    if isinstance(v, Symbol):
        return ":" + v.name
    if isinstance(v, list):
        return "[" + ", ".join(gg_inspect(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(
            f"{gg_inspect(k)} => {gg_inspect(val)}" for k, val in v.items()
        ) + "}"
    if isinstance(v, GGExceptionValue):
        return f"{v.type_name}: {v.message}"
    return gg_to_s(v)


def format_float(x: float) -> str:
    if x != x:
        return "nan"
    if x == float("inf"):
        return "inf"
    if x == float("-inf"):
        return "-inf"
    return repr(x)


def gg_equal(a: Any, b: Any) -> bool:
    if a is b:
        return True
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if is_number(a) and is_number(b):
        return a == b
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, Symbol) and isinstance(b, Symbol):
        return a.name == b.name
    if isinstance(a, RangeValue) and isinstance(b, RangeValue):
        return a == b
    if isinstance(a, GGExceptionValue) and isinstance(b, GGExceptionValue):
        return a.type_name == b.type_name and a.message == b.message
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(gg_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        if len(a) != len(b):
            return False
        remaining = list(b.items())
        for ka, va in a.items():
            found = False
            for idx, (kb, vb) in enumerate(remaining):
                if gg_equal(ka, kb) and gg_equal(va, vb):
                    remaining.pop(idx)
                    found = True
                    break
            if not found:
                return False
        return True
    # Functions, classes, instances, refs: identity (already checked above).
    return False


# ---------------------------------------------------------------------------
# Slots and environments
# ---------------------------------------------------------------------------

_UNSET = object()


class Cell:
    """A variable slot holding a value with optional type lock and constness."""

    def __init__(self, value: Any = _UNSET, type_name: Optional[str] = None,
                 constant: bool = False, name: str = ""):
        self.value = value
        self.type_name = type_name
        self.constant = constant
        self.name = name

    @property
    def initialized(self) -> bool:
        return self.value is not _UNSET

    def get(self, interp=None, line: Optional[int] = None) -> Any:
        if self.value is _UNSET:
            raise GGRuntimeError(
                "NameError",
                f"variable '{self.name}' was declared but never assigned a value",
                line)
        return self.value

    def set(self, interp, value: Any, line: Optional[int] = None) -> Any:
        if self.constant:
            raise GGRuntimeError(
                "ConstError", f"cannot reassign constant '{self.name}'", line)
        if self.type_name is not None and not matches_type(value, self.type_name):
            raise GGRuntimeError(
                "TypeError",
                f"cannot assign value of type '{gg_type_name(value)}' to "
                f"'{self.name}' of type '{self.type_name}'", line)
        self.value = value
        return value


class RefSlot:
    """A parameter slot that aliases a Ref."""

    def __init__(self, ref: Ref, param_type: Optional[str], name: str,
                 is_mut: bool = False):
        self.ref = ref
        self.type_name = param_type
        self.name = name
        self.is_mut = is_mut
        self.constant = False

    def get(self, interp=None, line: Optional[int] = None) -> Any:
        value = self.ref.get()
        if self.type_name is not None and not matches_type(value, self.type_name):
            raise GGRuntimeError(
                "TypeError",
                f"reference '{self.name}' points to value of type "
                f"'{gg_type_name(value)}' but expected '{self.type_name}'", line)
        return value

    def set(self, interp, value: Any, line: Optional[int] = None) -> Any:
        if not self.is_mut:
            raise GGRuntimeError(
                "ConstError",
                f"cannot assign to immutable reference parameter '{self.name}'; "
                f"declare it with '&mut' for write access", line)
        if self.ref.constant:
            raise GGRuntimeError(
                "ConstError",
                f"cannot modify constant through reference '{self.name}'", line)
        if self.type_name is not None and not matches_type(value, self.type_name):
            raise GGRuntimeError(
                "TypeError",
                f"cannot assign value of type '{gg_type_name(value)}' to "
                f"'{self.name}' of type '{self.type_name}'", line)
        self.ref.set(value, line)
        return value


class Environment:
    def __init__(self, enclosing: Optional["Environment"] = None):
        self.slots: Dict[str, Any] = {}
        self.enclosing = enclosing

    def define(self, name: str, value: Any = _UNSET,
                type_name: Optional[str] = None, constant: bool = False) -> Cell:
        cell = Cell(value, type_name, constant, name)
        self.slots[name] = cell
        return cell

    def define_slot(self, name: str, slot: Any) -> None:
        self.slots[name] = slot

    def find(self, name: str):
        env: Optional[Environment] = self
        while env is not None:
            if name in env.slots:
                return env.slots[name]
            env = env.enclosing
        return None

    def get(self, name: str, line: Optional[int] = None) -> Any:
        slot = self.find(name)
        if slot is None:
            raise GGRuntimeError("NameError", f"undefined variable '{name}'", line)
        return slot.get(None, line)

    def assign(self, name: str, value: Any, interp, line: Optional[int] = None) -> Any:
        # Built-in names live in a separate root scope and can be shadowed by
        # ordinary variables (`p = 5` defines a local, it does not clobber the
        # built-in `p` function for other scopes).
        env: Optional[Environment] = self
        while env is not None:
            if name in env.slots:
                if getattr(env, "is_builtin_root", False) and \
                        not getattr(self, "is_builtin_root", False):
                    break
                return env.slots[name].set(interp, value, line)
            env = env.enclosing
        constant = bool(name[:1].isupper())
        cell = self.define(name, value, None, constant)
        return cell.value
