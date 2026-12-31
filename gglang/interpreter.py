"""Tree-walking evaluator for GGLang."""

from __future__ import annotations

import functools
import random
import sys
from typing import Any, Dict, List, Optional, TextIO

from . import ast as A
from .builtins import (
    _to_number, bind_builtin_method, call_builtin_method, install_builtins,
    method_entry_for,
)
from .errors import GGExit, GGRuntimeError
from .flavor import ZERO_DIVISION_MESSAGE, ZERO_MODULO_MESSAGE
from .runtime import (
    BuiltinFunction, BuiltinMethod, Cell, Environment, ExceptionClass,
    GGExceptionValue, RangeValue, Ref, RefSlot, Symbol, _UNSET, check_arg_count,
    exception_type_matches, format_float, gg_equal, gg_inspect, gg_to_s,
    gg_type_name, is_int, is_number, matches_type, normalize_type_name, truthy,
)


# ---------------------------------------------------------------------------
# Control-flow signals (not catchable by rescue)
# ---------------------------------------------------------------------------

class ReturnSignal(Exception):
    def __init__(self, value: Any):
        self.value = value


class BreakSignal(Exception):
    def __init__(self, value: Any):
        self.value = value


class NextSignal(Exception):
    def __init__(self, value: Any):
        self.value = value


# ---------------------------------------------------------------------------
# Callable and object model
# ---------------------------------------------------------------------------

class GGFunction:
    gg_type_name = "function"
    gg_is_callable = True

    def __init__(self, decl: A.FuncDecl, closure: Environment,
                 owner_class: Optional["GGClass"] = None):
        self.decl = decl
        self.closure = closure
        self.owner_class = owner_class
        self.name = decl.name

    @property
    def params(self) -> List[A.Param]:
        return self.decl.params

    @property
    def min_arity(self) -> int:
        return sum(1 for p in self.params if p.default is None)

    @property
    def max_arity(self) -> int:
        return len(self.params)

    def bind(self, instance: "GGInstance") -> "BoundMethod":
        return BoundMethod(self, instance)

    def call(self, interp: "Interpreter", args: List[Any],
             line: Optional[int] = None) -> Any:
        return self.invoke(interp, args, line, instance=None)

    def invoke(self, interp: "Interpreter", args: List[Any],
               line: Optional[int] = None,
               instance: Optional["GGInstance"] = None) -> Any:
        n = len(args)
        if n < self.min_arity or n > self.max_arity:
            if self.min_arity == self.max_arity:
                expected = str(self.min_arity)
            else:
                expected = f"{self.min_arity}..{self.max_arity}"
            raise interp.error(
                "ArgumentError",
                f"'{self.name}' expects {expected} argument(s), got {n}", line=line)

        call_env = Environment(enclosing=self.closure)
        # Return metadata is always frame-local. Method frame metadata is only
        # set on bound method calls, so nested functions lexically close over
        # the enclosing method's `self` (like Ruby blocks); top-level functions
        # do not see any `self`.
        call_env.current_ref_args = list(args)
        call_env.return_type = self.decl.return_type
        if instance is not None:
            call_env.is_method_frame = True
            call_env.self_instance = instance
            call_env.method_owner = self.owner_class
            call_env.method_name = self.name
            call_env.define("self", instance, constant=True)
            call_env.define("this", instance, constant=True)

        frame = f"{self.name} (called at line {line})" if line else self.name
        interp.frames.append(frame)
        interp.function_depth += 1
        interp.loop_stack.append(0)
        try:
            for i, param in enumerate(self.params):
                if param.is_ref:
                    if i >= n:
                        raise interp.error(
                            "ArgumentError",
                            f"missing reference argument '{param.name}' for '{self.name}'",
                            line=line)
                    arg = args[i]
                    if not isinstance(arg, Ref):
                        raise interp.error(
                            "TypeError",
                            f"argument '{param.name}' of '{self.name}' expects a "
                            f"reference (&value), got '{gg_type_name(arg)}'", line=line)
                    is_mut = getattr(param, "is_mut", False)
                    if is_mut and not arg.mutable:
                        raise interp.error(
                            "TypeError",
                            f"argument '{param.name}' of '{self.name}' expects a "
                            f"mutable reference (&mut ...), but got an immutable "
                            f"reference to '{arg.description}'", line=line)
                    if param.type is not None:
                        actual = arg.get()
                        if not matches_type(actual, param.type):
                            raise interp.error(
                                "TypeError",
                                f"reference argument '{param.name}' of '{self.name}' "
                                f"points to value of type '{gg_type_name(actual)}', "
                                f"expected '{param.type}'",
                                line=line)
                    call_env.define_slot(
                        param.name,
                        RefSlot(arg, param.type, param.name, is_mut=is_mut))
                    continue

                if i < n:
                    value = args[i]
                elif param.default is not None:
                    value = interp.eval_in(call_env, param.default)
                else:
                    raise interp.error(
                        "ArgumentError",
                        f"missing argument '{param.name}' for '{self.name}'",
                        line=line)

                if param.type is not None and not matches_type(value, param.type):
                    raise interp.error(
                        "TypeError",
                        f"argument '{param.name}' of '{self.name}' expects "
                        f"'{param.type}', got '{gg_type_name(value)}'", line=line)
                call_env.define(param.name, value, param.type, constant=False)

            try:
                result = interp.execute_block(self.decl.body, call_env)
            except ReturnSignal as ret:
                result = ret.value

            rt = self.decl.return_type
            if rt is None:
                return result
            if normalize_type_name(rt) == "void":
                return None
            if not matches_type(result, rt):
                raise interp.error(
                    "TypeError",
                    f"function '{self.name}' should return '{rt}', got "
                    f"'{gg_type_name(result)}'", line=line)
            return result
        finally:
            interp.loop_stack.pop()
            interp.function_depth -= 1
            interp.frames.pop()


class BoundMethod:
    gg_type_name = "function"
    gg_is_callable = True

    def __init__(self, func: GGFunction, instance: "GGInstance"):
        self.func = func
        self.instance = instance
        self.name = func.name

    def call(self, interp: "Interpreter", args: List[Any],
             line: Optional[int] = None) -> Any:
        return self.func.invoke(interp, args, line, instance=self.instance)


class GGClass:
    gg_type_name = "class"
    gg_is_class = True

    def __init__(self, name: str, superclass: Optional["GGClass"],
                 env: Environment):
        self.name = name
        self.superclass = superclass
        self.env = env
        self.methods: Dict[str, GGFunction] = {}

    def find_method(self, name: str) -> Optional[GGFunction]:
        if name in self.methods:
            return self.methods[name]
        if self.superclass is not None:
            return self.superclass.find_method(name)
        return None

    def is_subclass_of(self, name: str) -> bool:
        cls: Optional[GGClass] = self
        while cls is not None:
            if cls.name == name:
                return True
            cls = cls.superclass
        return False

    def instantiate(self, interp: "Interpreter", args: List[Any],
                    line: Optional[int] = None) -> "GGInstance":
        instance = GGInstance(self)
        init = self.find_method("initialize")
        if init is not None:
            bound = BoundMethod(init, instance)
            bound.call(interp, args, line)
        elif args:
            raise interp.error(
                "ArgumentError",
                f"{self.name}.new expects 0 argument(s), got {len(args)}", line=line)
        return instance


class GGInstance:
    def __init__(self, klass: GGClass):
        self.klass = klass
        self.fields: Dict[str, Cell] = {}

    @property
    def gg_type_name(self) -> str:
        return self.klass.name

    def gg_is_a(self, name: str) -> bool:
        return self.klass.is_subclass_of(name)

    def gg_default_to_s(self) -> str:
        return f"#<{self.klass.name}>"

    def __repr__(self) -> str:
        return f"#<{self.klass.name}>"


def _type_assignable(actual: str, expected: str) -> bool:
    """Could a reference currently holding `actual` match `expected`?"""
    actual = normalize_type_name(actual)
    expected = normalize_type_name(expected)
    if expected == "any" or actual == expected:
        return True
    if expected == "number" and actual in ("int", "float"):
        return True
    if expected == "float" and actual == "int":
        # int references cannot be used as float refs safely, so stay strict.
        return False
    # User classes: fall back to a value check cannot be done without an
    # instance; allow and let the RefSlot perform runtime checks.
    if expected not in ("int", "float", "str", "bool", "nil", "list", "dict",
                        "symbol", "range", "ref", "exception", "function", "class"):
        return True
    return False


# ---------------------------------------------------------------------------
# Interpreter
# ---------------------------------------------------------------------------

class Interpreter:
    def __init__(self, debug: bool = False, argv: Optional[List[str]] = None,
                 stdout: Optional[TextIO] = None, stdin: Optional[TextIO] = None,
                 filename: Optional[str] = None, flavor: bool = True,
                 seed: Optional[int] = None,
                 step_limit: Optional[int] = None):
        self.debug = debug
        self.stdout = stdout if stdout is not None else sys.stdout
        self.stdin = stdin if stdin is not None else sys.stdin
        self.filename = filename
        self.flavor = flavor
        # All random language features (`maybe`, dice, coinflip, pick,
        # shuffle, fortune) draw from this RNG so `--seed` can make programs
        # reproducible. Quests also use it for stable runs.
        self.rng = random.Random(seed)
        self.step_limit = step_limit
        self.steps = 0

        self.root_env = Environment()
        self.root_env.is_builtin_root = True
        install_builtins(self.root_env)
        self.global_env = Environment(enclosing=self.root_env)
        self.global_env.define("ARGV", list(argv or []), constant=True)
        self.environment = self.global_env

        self.frames: List[str] = []
        self.function_depth = 0
        self.loop_stack: List[int] = [0]
        self.exception_stack: List[GGExceptionValue] = []

    # -- output & errors ---------------------------------------------------

    def write(self, text: str) -> None:
        self.stdout.write(text)

    def error(self, type_name: str, message: str, node: Optional[A.Node] = None,
              line: Optional[int] = None) -> GGRuntimeError:
        if line is None and node is not None:
            line = getattr(node, "line", None) or None
        stack = list(reversed(self.frames))
        return GGRuntimeError(type_name, message, line, stack)

    # -- environment helpers ----------------------------------------------

    def _frame_attr(self, name: str) -> Any:
        env: Optional[Environment] = self.environment
        while env is not None:
            if name in env.__dict__:
                return env.__dict__[name]
            env = env.enclosing
        return None

    def eval_in(self, env: Environment, node: A.Node) -> Any:
        old = self.environment
        self.environment = env
        try:
            return self.execute(node)
        finally:
            self.environment = old

    def execute_block(self, stmts: List[A.Node], env: Optional[Environment] = None) -> Any:
        if env is None:
            env = self.environment
        old = self.environment
        self.environment = env
        try:
            result: Any = None
            for stmt in stmts:
                result = self.execute(stmt)
            return result
        finally:
            self.environment = old

    def current_self(self, line: Optional[int]) -> GGInstance:
        instance = self._frame_attr("self_instance")
        if not isinstance(instance, GGInstance):
            raise self.error("RuntimeError",
                             "'self' is only available inside a method", line=line)
        return instance

    # -- program execution -------------------------------------------------

    def run(self, program: A.Program) -> int:
        self.execute_block(program.statements, self.global_env)
        exit_code = 0
        slot = self.global_env.find("main")
        if slot is not None:
            main = slot.get(self)
            if getattr(main, "gg_is_callable", False):
                if isinstance(main, (GGFunction, BoundMethod)):
                    func = main.func if isinstance(main, BoundMethod) else main
                    if func.min_arity == 0:
                        result = self.call_value(main, [], program.line or None)
                    elif func.min_arity == 1 and func.max_arity == 1:
                        argv = self.global_env.get("ARGV")
                        result = self.call_value(main, [argv], program.line or None)
                    else:
                        result = self.call_value(main, [], program.line or None)
                else:
                    result = self.call_value(main, [], program.line or None)
                if is_int(result):
                    exit_code = result
        return exit_code

    def execute(self, node: Optional[A.Node]) -> Any:
        if node is None:
            return None
        if self.step_limit is not None:
            self.steps += 1
            if self.steps > self.step_limit:
                line = getattr(node, "line", None) or None
                raise GGRuntimeError(
                    "RuntimeError",
                    "execution step limit exceeded (possible infinite loop)",
                    line, list(reversed(self.frames)))
        method = getattr(self, "visit_" + type(node).__name__.lower(), None)
        if method is None:
            raise GGRuntimeError("InternalError",
                                 f"no evaluator for {type(node).__name__}")
        if self.debug:
            print(f"[debug] {type(node).__name__} at line {getattr(node, 'line', '?')}",
                  file=sys.stderr)
        return method(node)

    # -- literals & variables ---------------------------------------------

    def visit_program(self, node: A.Program) -> Any:
        return self.execute_block(node.statements, self.global_env)

    def visit_intlit(self, node: A.IntLit) -> int:
        return node.value

    def visit_floatlit(self, node: A.FloatLit) -> float:
        return node.value

    def visit_stringlit(self, node: A.StringLit) -> str:
        return node.value

    def visit_interpolatedstring(self, node: A.InterpolatedString) -> str:
        return "".join(self.to_s(self.execute(part), node.line) for part in node.parts)

    def visit_symbollit(self, node: A.SymbolLit) -> Symbol:
        return Symbol(node.name)

    def visit_boollit(self, node: A.BoolLit) -> bool:
        return node.value

    def visit_maybelit(self, node: A.MaybeLit) -> bool:
        return self.rng.getrandbits(1) == 1

    def visit_nillit(self, node: A.NilLit) -> None:
        return None

    def visit_arraylit(self, node: A.ArrayLit) -> list:
        return [self.execute(e) for e in node.elements]

    def visit_dictlit(self, node: A.DictLit) -> dict:
        out: dict = {}
        for key_node, value_node in node.pairs:
            key = self.execute(key_node)
            value = self.execute(value_node)
            try:
                hash(key)
            except TypeError:
                raise self.error(
                    "TypeError", f"unhashable type '{gg_type_name(key)}'", node)
            out[key] = value
        return out

    def visit_var(self, node: A.Var) -> Any:
        return self._lookup_var(node, auto_call=True)

    def _lookup_var(self, node: A.Var, auto_call: bool = True) -> Any:
        instance = self._frame_attr("self_instance")
        # Inside a method, the method's own frame (and nested closures over it)
        # shadows methods on self, which in turn shadow outer scopes such as
        # top-level functions and builtins.
        env: Optional[Environment] = self.environment
        while env is not None:
            if node.name in env.slots:
                return env.slots[node.name].get(self, node.line)
            if getattr(env, "is_method_frame", False):
                break
            env = env.enclosing
        if isinstance(instance, GGInstance):
            method = instance.klass.find_method(node.name)
            if method is not None:
                bound = BoundMethod(method, instance)
                if auto_call and method.min_arity == 0:
                    return self.call_value(bound, [], node.line)
                return bound
        slot = self.environment.find(node.name)
        if slot is None and node.name[:1].isupper():
            # Class constants are also visible from methods of the class and
            # its subclasses.
            owner = self._frame_attr("method_owner")
            while isinstance(owner, GGClass):
                slot = owner.env.slots.get(node.name)
                if slot is not None:
                    break
                owner = owner.superclass
        if slot is not None:
            return slot.get(self, node.line)
        raise self.error("NameError", f"undefined variable '{node.name}'", node)

    def visit_ivar(self, node: A.IVar) -> Any:
        instance = self.current_self(node.line)
        slot = instance.fields.get(node.name)
        if slot is None:
            raise self.error(
                "NameError", f"undefined instance variable '@{node.name}'", node)
        return slot.get(self, node.line)

    def visit_selfexpr(self, node: A.SelfExpr) -> GGInstance:
        return self.current_self(node.line)

    def visit_superexpr(self, node: A.SuperExpr) -> Any:
        instance = self._frame_attr("self_instance")
        owner = self._frame_attr("method_owner")
        name = self._frame_attr("method_name")
        if not isinstance(instance, GGInstance) or owner is None or name is None:
            raise self.error("RuntimeError",
                             "'super' is only available inside a method", node)
        superclass = owner.superclass
        if superclass is None:
            raise self.error(
                "NoMethodError",
                f"class {owner.name} has no superclass for 'super'", node)
        method = superclass.find_method(name)
        if method is None:
            raise self.error(
                "NoMethodError",
                f"no superclass method '{name}' for {owner.name}", node)
        if node.args is None:
            args = list(self._frame_attr("current_ref_args") or [])
        else:
            args = [self.execute(a) for a in node.args]
        return self.call_value(BoundMethod(method, instance), args, node.line)

    # -- strings, coercion, conversion ------------------------------------

    def to_s(self, value: Any, line: Optional[int] = None) -> str:
        if isinstance(value, GGInstance):
            method = value.klass.find_method("to_s")
            if method is not None:
                result = BoundMethod(method, value).call(self, [], line)
                if isinstance(result, str):
                    return result
                return gg_to_s(result)
        return gg_to_s(value)

    # -- declarations ------------------------------------------------------

    def _check_decl_type(self, type_name: str, line: Optional[int],
                         what: str = "variable") -> None:
        if normalize_type_name(type_name) == "void":
            raise self.error("TypeError",
                             f"{what} cannot be declared with type 'void'", line=line)

    def _validate_function_types(self, decl: A.FuncDecl, line: Optional[int]) -> None:
        for p in decl.params:
            if p.type is not None:
                self._check_decl_type(p.type, line, f"parameter '{p.name}'")

    def visit_funcdecl(self, node: A.FuncDecl) -> None:
        self._validate_function_types(node, node.line)
        func = GGFunction(node, self.environment)
        self.environment.define(node.name, func)

    def visit_classdecl(self, node: A.ClassDecl) -> None:
        superclass = None
        if node.superclass is not None:
            sup = self.environment.get(node.superclass, node.line)
            if not isinstance(sup, GGClass):
                raise self.error(
                    "TypeError",
                    f"superclass must be a class, got '{gg_type_name(sup)}'", node)
            superclass = sup

        class_env = Environment(enclosing=self.environment)
        # Isolate frame metadata so class bodies never inherit an outer method.
        class_env.self_instance = None
        class_env.method_owner = None
        class_env.method_name = None
        class_env.current_ref_args = None
        class_env.return_type = None

        klass = GGClass(node.name, superclass, class_env)
        class_env.define(node.name, klass, constant=True)

        old = self.environment
        self.environment = class_env
        try:
            for stmt in node.body:
                if isinstance(stmt, A.FuncDecl):
                    self._validate_function_types(stmt, stmt.line)
                    klass.methods[stmt.name] = GGFunction(
                        stmt, class_env, owner_class=klass)
                else:
                    self.execute(stmt)
        finally:
            self.environment = old

        self.environment.define(node.name, klass, constant=True)

    def _declare_binding(self, name: str, is_instance: bool, has_value: bool,
                         value: Any, type_name: Optional[str], node: A.Node,
                         line: Optional[int],
                         force_constant: bool = False) -> Any:
        """Create or update a local/instance binding for a declaration.

        Uppercase names (and `force_constant`) create immutable bindings.
        Re-declaring an existing non-constant variable in the same scope
        updates it, keeping its type lock and rejecting conflicting types.
        """
        label = ("@" if is_instance else "") + name
        constant = force_constant or bool(name[:1].isupper())
        if is_instance:
            slots = self.current_self(line).fields
        else:
            slots = self.environment.slots
        existing = slots.get(name)

        if constant:
            if existing is not None:
                raise self.error(
                    "ConstError", f"constant '{label}' is already defined",
                    node, line)
            if not has_value:
                raise self.error(
                    "ConstError",
                    f"constant '{label}' must be initialized with a value",
                    node, line)
            slots[name] = Cell(value, type_name, True, name)
            return value

        if existing is None:
            slots[name] = Cell(value if has_value else _UNSET, type_name,
                               False, name)
            return value if has_value else None

        if getattr(existing, "constant", False):
            raise self.error("ConstError",
                             f"cannot reassign constant '{label}'", node, line)
        if not has_value:
            raise self.error(
                "TypeError",
                f"'{label}' is already declared; give it a value or assign to it",
                node, line)
        if type_name is not None:
            old_type = getattr(existing, "type_name", None)
            if old_type is not None and \
                    normalize_type_name(old_type) != normalize_type_name(type_name):
                raise self.error(
                    "TypeError",
                    f"cannot redeclare '{label}' with type '{type_name}' "
                    f"(already '{old_type}')", node, line)
        result = existing.set(self, value, line)
        if type_name is not None and getattr(existing, "type_name", None) is None \
                and isinstance(existing, (Cell, RefSlot)):
            existing.type_name = type_name
        return result

    def _target_label(self, node: A.Node) -> str:
        if isinstance(node, (A.TypedDecl, A.InferredDecl, A.ConstDecl)):
            return ("@" if node.is_instance else "") + node.name
        return "?"

    def visit_typeddecl(self, node: A.TypedDecl) -> Any:
        self._check_decl_type(node.var_type, node.line)
        value: Any = None
        has_value = node.value is not None
        if has_value:
            value = self.execute(node.value)
            if not matches_type(value, node.var_type):
                raise self.error(
                    "TypeError",
                    f"cannot assign value of type '{gg_type_name(value)}' to "
                    f"'{self._target_label(node)}' of type '{node.var_type}'", node)
        return self._declare_binding(node.name, node.is_instance, has_value,
                                     value, node.var_type, node, node.line)

    def visit_inferreddecl(self, node: A.InferredDecl) -> Any:
        value = self.execute(node.value)
        inferred = gg_type_name(value)
        return self._declare_binding(node.name, node.is_instance, True, value,
                                     inferred, node, node.line)

    def visit_constdecl(self, node: A.ConstDecl) -> Any:
        value = self.execute(node.value)
        if node.var_type is not None:
            self._check_decl_type(node.var_type, node.line)
            if not matches_type(value, node.var_type):
                raise self.error(
                    "TypeError",
                    f"cannot assign value of type '{gg_type_name(value)}' to "
                    f"constant '{self._target_label(node)}' of type "
                    f"'{node.var_type}'", node)
        return self._declare_binding(node.name, node.is_instance, True, value,
                                     node.var_type, node, node.line,
                                     force_constant=True)

    # -- assignment --------------------------------------------------------

    def _get_instance_var_slot(self, name: str, line: Optional[int],
                              create: bool = False) -> Cell:
        instance = self.current_self(line)
        slot = instance.fields.get(name)
        if slot is None:
            if not create:
                raise self.error("NameError",
                                 f"undefined instance variable '@{name}'", line=line)
            slot = Cell(_UNSET, None, False, name)
            instance.fields[name] = slot
        return slot

    def visit_assign(self, node: A.Assign) -> Any:
        op = node.op
        if op in ("&&=", "||="):
            try:
                current = self.get_lvalue(node.target)
            except GGRuntimeError as exc:
                if exc.type_name == "NameError":
                    current = None
                    if op == "&&=" and isinstance(node.target, A.Var) and \
                            exc.message.startswith("undefined variable"):
                        self.environment.define(node.target.name, None)
                        return None
                else:
                    raise
            if op == "&&=":
                if not truthy(current):
                    return current
                value = self.execute(node.value)
                return self.set_lvalue(node.target, value, node.line)
            if truthy(current):
                return current
            value = self.execute(node.value)
            return self.set_lvalue(node.target, value, node.line)

        if op == "=":
            value = self.execute(node.value)
            return self.set_lvalue(node.target, value, node.line)

        current = self.get_lvalue(node.target)
        rhs = self.execute(node.value)
        value = self.apply_op(op[:-1], current, rhs, node)
        return self.set_lvalue(node.target, value, node.line)

    def get_lvalue(self, target: A.Node) -> Any:
        if isinstance(target, A.Var):
            slot = self.environment.find(target.name)
            if slot is None:
                raise self.error("NameError",
                                 f"undefined variable '{target.name}'", target)
            return slot.get(self, target.line)
        if isinstance(target, A.IVar):
            slot = self._get_instance_var_slot(target.name, target.line)
            return slot.get(self, target.line)
        if isinstance(target, A.PropertyAccess):
            receiver = self.execute(target.receiver)
            return self.get_property(receiver, target.name, target.line)
        if isinstance(target, A.Index):
            receiver = self.execute(target.receiver)
            index = self.execute(target.index)
            return self.index_get(receiver, index, target.line, target)
        raise self.error("TypeError", "invalid assignment target", target)

    def set_lvalue(self, target: A.Node, value: Any, line: Optional[int]) -> Any:
        if isinstance(target, A.Var):
            return self.environment.assign(target.name, value, self, line)
        if isinstance(target, A.IVar):
            instance = self.current_self(line)
            slot = instance.fields.get(target.name)
            if slot is None:
                # First plain assignment creates the field; uppercase names
                # become immutable automatically (same rule as locals).
                constant = bool(target.name[:1].isupper())
                instance.fields[target.name] = Cell(value, None, constant,
                                                    target.name)
                return value
            return slot.set(self, value, line)
        if isinstance(target, A.PropertyAccess):
            receiver = self.execute(target.receiver)
            return self.set_property(receiver, target.name, value, line)
        if isinstance(target, A.Index):
            receiver = self.execute(target.receiver)
            index = self.execute(target.index)
            self.index_set(receiver, index, value, line, target)
            return value
        raise self.error("TypeError", "invalid assignment target", line=line)

    # -- references --------------------------------------------------------

    def make_ref(self, target: A.Node, line: Optional[int] = None,
                 mutable: bool = False) -> Ref:
        line = line if line is not None else getattr(target, "line", None)
        if isinstance(target, A.Var):
            slot = self.environment.find(target.name)
            if slot is None:
                raise self.error("NameError",
                                 f"cannot reference undefined variable '{target.name}'",
                                 line=line)
            if isinstance(slot, RefSlot) and mutable and not slot.is_mut:
                raise self.error(
                    "ConstError",
                    f"cannot take a mutable reference to immutable reference "
                    f"parameter '{target.name}'", line=line)
            if getattr(slot, "constant", False) and mutable:
                raise self.error(
                    "ConstError",
                    f"cannot take a mutable reference to constant '{target.name}'",
                    line=line)
            if isinstance(slot, Cell) and not slot.initialized:
                raise self.error("NameError",
                                 f"cannot reference uninitialized variable '{target.name}'",
                                 line=line)
            return Ref(
                getter=lambda: slot.get(self, line),
                setter=lambda v: slot.set(self, v, line),
                type_name=getattr(slot, "type_name", None),
                constant=getattr(slot, "constant", False),
                description=target.name,
                mutable=mutable,
            )
        if isinstance(target, A.IVar):
            instance = self.current_self(line)
            slot = instance.fields.get(target.name)
            if slot is None:
                raise self.error(
                    "NameError",
                    f"cannot reference undefined instance variable '@{target.name}'",
                    line=line)
            if slot.constant and mutable:
                raise self.error(
                    "ConstError",
                    f"cannot take a mutable reference to constant '@{target.name}'",
                    line=line)
            return Ref(
                getter=lambda: slot.get(self, line),
                setter=lambda v: slot.set(self, v, line),
                type_name=slot.type_name,
                constant=slot.constant,
                description="@" + target.name,
                mutable=mutable,
            )
        if isinstance(target, A.Index):
            receiver = self.execute(target.receiver)
            index = self.execute(target.index)
            # Validate the target exists / is indexable now.
            self.index_get(receiver, index, line, target)
            if isinstance(receiver, str) and mutable:
                raise self.error("TypeError",
                                 "cannot take a mutable reference into an immutable str",
                                 line=line)
            return Ref(
                getter=lambda: self.index_get(receiver, index, line, target),
                setter=lambda v: self.index_set(receiver, index, v, line, target),
                type_name=None,
                constant=False,
                description="index",
                mutable=mutable,
            )
        if isinstance(target, A.PropertyAccess):
            receiver = self.execute(target.receiver)
            if isinstance(receiver, GGInstance):
                slot = receiver.fields.get(target.name)
                if slot is not None:
                    if slot.constant and mutable:
                        raise self.error(
                            "ConstError",
                            f"cannot take a mutable reference to constant "
                            f"'{receiver.klass.name}.{target.name}'", line=line)
                    return Ref(
                        getter=lambda: slot.get(self, line),
                        setter=lambda v: slot.set(self, v, line),
                        type_name=slot.type_name,
                        constant=slot.constant,
                        description=f".{target.name}",
                        mutable=mutable,
                    )
                return Ref(
                    getter=lambda: self.get_property(receiver, target.name, line),
                    setter=lambda v: self.set_property(receiver, target.name, v, line),
                    type_name=None,
                    constant=False,
                    description=f".{target.name}",
                    mutable=mutable,
                )
            raise self.error("TypeError",
                             f"cannot take a reference to property of "
                             f"'{gg_type_name(receiver)}'", line=line)
        raise self.error("TypeError", "invalid reference target", line=line)

    def visit_refexpr(self, node: A.RefExpr) -> Ref:
        return self.make_ref(node.target, node.line)

    # -- control flow ------------------------------------------------------

    def visit_exprstmt(self, node: A.ExprStmt) -> Any:
        return self.execute(node.expr)

    def visit_ifstmt(self, node: A.IfStmt) -> Any:
        if truthy(self.execute(node.condition)):
            return self.execute_block(node.then_body)
        for cond, body in node.elifs:
            if truthy(self.execute(cond)):
                return self.execute_block(body)
        if node.else_body is not None:
            return self.execute_block(node.else_body)
        return None

    def visit_whilestmt(self, node: A.WhileStmt) -> Any:
        result: Any = None
        while True:
            cond = truthy(self.execute(node.condition))
            if node.until:
                cond = not cond
            if not cond:
                break
            self.loop_stack[-1] += 1
            try:
                try:
                    self.execute_block(node.body)
                except NextSignal:
                    pass
                except BreakSignal as br:
                    return br.value
            finally:
                self.loop_stack[-1] -= 1
        return result

    def iterate(self, value: Any, line: Optional[int]) -> List[Any]:
        if isinstance(value, list):
            return list(value)
        if isinstance(value, RangeValue):
            return list(value)
        if isinstance(value, str):
            return list(value)
        if isinstance(value, dict):
            return list(value.keys())
        raise self.error("TypeError",
                         f"'{gg_type_name(value)}' is not iterable", line=line)

    def visit_forstmt(self, node: A.ForStmt) -> Any:
        iterable = self.iterate(self.execute(node.iterable), node.line)
        result: Any = None
        for item in iterable:
            loop_env = Environment(enclosing=self.environment)
            loop_env.define(node.variable, item)
            self.loop_stack[-1] += 1
            try:
                try:
                    self.execute_block(node.body, loop_env)
                except NextSignal:
                    continue
                except BreakSignal as br:
                    return br.value
            finally:
                self.loop_stack[-1] -= 1
        return result

    def visit_beginstmt(self, node: A.BeginStmt) -> Any:
        result: Any = None
        try:
            try:
                result = self.execute_block(node.body)
            except GGRuntimeError as err:
                clause = None
                for candidate in node.rescues:
                    if candidate.types is None or any(
                            exception_type_matches(err.type_name, t)
                            for t in candidate.types):
                        clause = candidate
                        break
                if clause is None:
                    raise
                exc_value = GGExceptionValue(err.type_name, err.message, err.line)
                rescue_env = Environment(enclosing=self.environment)
                if clause.variable is not None:
                    rescue_env.define(clause.variable, exc_value)
                self.exception_stack.append(exc_value)
                try:
                    result = self.execute_block(clause.body, rescue_env)
                finally:
                    self.exception_stack.pop()
            else:
                if node.else_body is not None:
                    result = self.execute_block(node.else_body)
        finally:
            if node.ensure_body is not None:
                self.execute_block(node.ensure_body)
        return result

    def visit_casestmt(self, node: A.CaseStmt) -> Any:
        subject: Any = None
        has_subject = node.subject is not None
        if has_subject:
            subject = self.execute(node.subject)
        for values, body in node.whens:
            for value_node in values:
                value = self.execute(value_node)
                if has_subject:
                    if isinstance(value, RangeValue) and value.contains(subject):
                        matched = True
                    else:
                        matched = gg_equal(subject, value)
                else:
                    matched = truthy(value)
                if matched:
                    return self.execute_block(body)
        if node.else_body is not None:
            return self.execute_block(node.else_body)
        return None

    def visit_returnstmt(self, node: A.ReturnStmt) -> Any:
        if self.function_depth == 0:
            raise self.error("RuntimeError", "'return' outside of a function", node)
        rt = self._frame_attr("return_type")
        if rt is not None and normalize_type_name(rt) == "void" and node.value is not None:
            raise self.error(
                "TypeError", "cannot return a value from a void function", node)
        value = self.execute(node.value) if node.value is not None else None
        raise ReturnSignal(value)

    def visit_breakstmt(self, node: A.BreakStmt) -> Any:
        if self.loop_stack[-1] == 0:
            raise self.error("RuntimeError", "'break' outside of a loop", node)
        value = self.execute(node.value) if node.value is not None else None
        raise BreakSignal(value)

    def visit_nextstmt(self, node: A.NextStmt) -> Any:
        if self.loop_stack[-1] == 0:
            raise self.error("RuntimeError", "'next' outside of a loop", node)
        value = self.execute(node.value) if node.value is not None else None
        raise NextSignal(value)

    def visit_raisestmt(self, node: A.RaiseStmt) -> Any:
        args = [self.execute(a) for a in node.args]
        if len(args) == 0:
            if not self.exception_stack:
                raise self.error("RuntimeError", "no exception to re-raise", node)
            exc = self.exception_stack[-1]
            raise GGRuntimeError(exc.type_name, exc.message, node.line,
                                 list(reversed(self.frames)))
        if len(args) == 1:
            arg = args[0]
            if isinstance(arg, GGExceptionValue):
                raise GGRuntimeError(arg.type_name, arg.message, node.line,
                                     list(reversed(self.frames)))
            raise GGRuntimeError("RuntimeError", self.to_s(arg, node.line), node.line,
                                 list(reversed(self.frames)))
        if len(args) == 2:
            type_arg, message_arg = args
            if isinstance(type_arg, Symbol):
                type_name = type_arg.name
            elif isinstance(type_arg, str):
                type_name = type_arg
            elif isinstance(type_arg, (GGClass, ExceptionClass)):
                type_name = type_arg.name
            elif isinstance(type_arg, GGExceptionValue):
                type_name = type_arg.type_name
            else:
                raise self.error(
                    "TypeError",
                    "exception type must be a string, symbol, or class name", node)
            message = (message_arg.message if isinstance(message_arg, GGExceptionValue)
                       else self.to_s(message_arg, node.line))
            raise GGRuntimeError(type_name, message, node.line,
                                 list(reversed(self.frames)))
        raise self.error("ArgumentError",
                         f"raise expects 0, 1, or 2 arguments, got {len(args)}", node)

    # -- operators ---------------------------------------------------------

    def visit_unary(self, node: A.Unary) -> Any:
        if node.op == "&":
            return self.make_ref(node.operand, node.line,
                                 mutable=getattr(node, "mutable", False))
        value = self.execute(node.operand)
        if node.op in ("!", "not"):
            return not truthy(value)
        if node.op == "-":
            if not is_number(value):
                raise self.error(
                    "TypeError",
                    f"unary '-' expects a number, got '{gg_type_name(value)}'", node)
            return -value
        if node.op == "+":
            if not is_number(value):
                raise self.error(
                    "TypeError",
                    f"unary '+' expects a number, got '{gg_type_name(value)}'", node)
            return +value
        raise self.error("InternalError", f"unknown unary operator '{node.op}'", node)

    def visit_binary(self, node: A.Binary) -> Any:
        if node.op in ("&&", "and"):
            left = self.execute(node.left)
            if not truthy(left):
                return left
            return self.execute(node.right)
        if node.op in ("||", "or"):
            left = self.execute(node.left)
            if truthy(left):
                return left
            return self.execute(node.right)
        left = self.execute(node.left)
        right = self.execute(node.right)
        return self.apply_op(node.op, left, right, node)

    def compare_values(self, a: Any, b: Any, line: Optional[int]) -> int:
        if is_number(a) and is_number(b):
            return -1 if a < b else (1 if a > b else 0)
        if isinstance(a, str) and isinstance(b, str):
            return -1 if a < b else (1 if a > b else 0)
        if isinstance(a, Symbol) and isinstance(b, Symbol):
            return -1 if a.name < b.name else (1 if a.name > b.name else 0)
        raise self.error(
            "TypeError",
            f"cannot compare '{gg_type_name(a)}' with '{gg_type_name(b)}'", line=line)

    @staticmethod
    def _is_zero_literal(expr: Optional[A.Node]) -> bool:
        """True for a literal zero divisor such as `0`, `0.0`, or `-0`."""
        if isinstance(expr, (A.IntLit, A.FloatLit)):
            return expr.value == 0
        if isinstance(expr, A.Unary) and expr.op in ("+", "-"):
            return Interpreter._is_zero_literal(expr.operand)
        return False

    @staticmethod
    def _is_explicit_zero_divisor(node: Optional[A.Node]) -> bool:
        """Whether the source explicitly wrote a literal zero divisor.

        Dynamic zeroes (e.g. `x = 0; 1 / x` or `1 / (2 - 2)`) deliberately do
        not count: those are usually real bugs and keep the clear message.
        """
        expr: Optional[A.Node] = None
        if isinstance(node, A.Binary):
            expr = node.right
        elif isinstance(node, A.Assign):
            expr = node.value
        return Interpreter._is_zero_literal(expr)

    def apply_op(self, op: str, left: Any, right: Any,
                 node: Optional[A.Node] = None) -> Any:
        line = getattr(node, "line", None) if node is not None else None

        def fail(msg: str, type_name: str = "TypeError"):
            raise self.error(type_name, msg, node, line)

        if op == "==":
            return gg_equal(left, right)
        if op == "!=":
            return not gg_equal(left, right)

        if op in ("<", ">", "<=", ">="):
            cmp = self.compare_values(left, right, line)
            if op == "<":
                return cmp < 0
            if op == ">":
                return cmp > 0
            if op == "<=":
                return cmp <= 0
            return cmp >= 0

        if op == "+":
            if is_number(left) and is_number(right):
                return left + right
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if isinstance(left, list) and isinstance(right, list):
                return left + right
            fail(f"unsupported operand types for +: '{gg_type_name(left)}' and "
                 f"'{gg_type_name(right)}'")

        if op == "-":
            if is_number(left) and is_number(right):
                return left - right
            fail(f"unsupported operand types for -: '{gg_type_name(left)}' and "
                 f"'{gg_type_name(right)}'")

        if op == "*":
            if is_number(left) and is_number(right):
                return left * right
            if isinstance(left, str) and is_int(right):
                if right < 0:
                    fail("negative repeat count", "ValueError")
                return left * right
            if isinstance(left, list) and is_int(right):
                if right < 0:
                    fail("negative repeat count", "ValueError")
                return left * right
            if is_int(left) and isinstance(right, (str, list)):
                if left < 0:
                    fail("negative repeat count", "ValueError")
                return right * left
            fail(f"unsupported operand types for *: '{gg_type_name(left)}' and "
                 f"'{gg_type_name(right)}'")

        if op == "/":
            if is_number(left) and is_number(right):
                if right == 0:
                    if self.flavor and self._is_explicit_zero_divisor(node):
                        fail(ZERO_DIVISION_MESSAGE, "ZeroDivisionError")
                    fail("division by zero", "ZeroDivisionError")
                if is_int(left) and is_int(right):
                    return left // right
                return left / right
            fail(f"unsupported operand types for /: '{gg_type_name(left)}' and "
                 f"'{gg_type_name(right)}'")

        if op == "%":
            if is_number(left) and is_number(right):
                if right == 0:
                    if self.flavor and self._is_explicit_zero_divisor(node):
                        fail(ZERO_MODULO_MESSAGE, "ZeroDivisionError")
                    fail("division by zero", "ZeroDivisionError")
                return left % right
            fail(f"unsupported operand types for %: '{gg_type_name(left)}' and "
                 f"'{gg_type_name(right)}'")

        if op == "**":
            if is_number(left) and is_number(right):
                if left == 0 and right < 0:
                    fail("0 cannot be raised to a negative power", "ZeroDivisionError")
                try:
                    return left ** right
                except OverflowError:
                    fail("exponent too large", "OverflowError")
            fail(f"unsupported operand types for **: '{gg_type_name(left)}' and "
                 f"'{gg_type_name(right)}'")

        fail(f"unknown operator '{op}'", "InternalError")

    def visit_ternary(self, node: A.Ternary) -> Any:
        if truthy(self.execute(node.condition)):
            return self.execute(node.then_expr)
        return self.execute(node.else_expr)

    def visit_rangeexpr(self, node: A.RangeExpr) -> RangeValue:
        start = self.execute(node.start)
        end = self.execute(node.end)
        if not is_int(start) or not is_int(end):
            raise self.error(
                "TypeError",
                f"range bounds must be int, got '{gg_type_name(start)}' and "
                f"'{gg_type_name(end)}'", node)
        return RangeValue(start, end, node.exclusive)

    # -- indexing & slicing ------------------------------------------------

    def _slice_with_range(self, seq: Any, rng: RangeValue,
                          line: Optional[int]) -> Any:
        n = len(seq)
        start = rng.start
        end = rng.end
        if start < 0:
            start += n
        if rng.exclusive:
            stop = end
            if stop < 0:
                stop += n
        else:
            stop = end
            if stop < 0:
                stop += n + 1
            else:
                stop += 1
        start = max(0, min(n, start))
        stop = max(0, min(n, stop))
        if stop < start:
            stop = start
        return seq[start:stop]

    def index_get(self, receiver: Any, index: Any, line: Optional[int],
                  node: Optional[A.Node] = None) -> Any:
        if isinstance(receiver, list):
            if is_int(index):
                n = len(receiver)
                idx = index + n if index < 0 else index
                if idx < 0 or idx >= n:
                    raise self.error(
                        "IndexError",
                        f"list index {index} out of range (length {n})", node, line)
                return receiver[idx]
            if isinstance(index, RangeValue):
                return self._slice_with_range(receiver, index, line)
            raise self.error(
                "TypeError",
                f"list index must be int or range, got '{gg_type_name(index)}'",
                node, line)
        if isinstance(receiver, str):
            if is_int(index):
                n = len(receiver)
                idx = index + n if index < 0 else index
                if idx < 0 or idx >= n:
                    raise self.error(
                        "IndexError",
                        f"string index {index} out of range (length {n})", node, line)
                return receiver[idx]
            if isinstance(index, RangeValue):
                return self._slice_with_range(receiver, index, line)
            raise self.error(
                "TypeError",
                f"string index must be int or range, got '{gg_type_name(index)}'",
                node, line)
        if isinstance(receiver, dict):
            try:
                return receiver[index]
            except KeyError:
                raise self.error(
                    "KeyError", f"key not found: {gg_inspect(index)}", node, line)
            except TypeError:
                raise self.error(
                    "TypeError", f"unhashable key type '{gg_type_name(index)}'",
                    node, line)
        raise self.error(
            "TypeError",
            f"'{gg_type_name(receiver)}' does not support indexing", node, line)

    def index_set(self, receiver: Any, index: Any, value: Any,
                  line: Optional[int], node: Optional[A.Node] = None) -> None:
        if isinstance(receiver, list):
            if not is_int(index):
                raise self.error(
                    "TypeError",
                    f"list index must be int, got '{gg_type_name(index)}'", node, line)
            n = len(receiver)
            idx = index + n if index < 0 else index
            if idx < 0 or idx >= n:
                raise self.error(
                    "IndexError",
                    f"list index {index} out of range (length {n})", node, line)
            receiver[idx] = value
            return
        if isinstance(receiver, dict):
            try:
                hash(index)
            except TypeError:
                raise self.error(
                    "TypeError", f"unhashable key type '{gg_type_name(index)}'",
                    node, line)
            receiver[index] = value
            return
        if isinstance(receiver, str):
            raise self.error("TypeError", "str values are immutable", node, line)
        raise self.error(
            "TypeError",
            f"'{gg_type_name(receiver)}' does not support index assignment", node, line)

    def visit_index(self, node: A.Index) -> Any:
        receiver = self.execute(node.receiver)
        index = self.execute(node.index)
        return self.index_get(receiver, index, node.line, node)

    def slice_value(self, seq: Any, args: List[Any], name: str,
                    line: Optional[int]) -> Any:
        if len(args) == 1:
            arg = args[0]
            if isinstance(arg, RangeValue):
                return self._slice_with_range(seq, arg, line)
            if is_int(arg):
                return self.index_get(seq, arg, line)
            raise self.error("TypeError",
                             f"slice expects an int or range, got '{gg_type_name(arg)}'",
                             line=line)
        if len(args) == 2:
            start, length = args
            if not is_int(start) or not is_int(length):
                raise self.error("TypeError", "slice expects integer arguments",
                                 line=line)
            if length < 0:
                raise self.error("ValueError", "slice length cannot be negative",
                                 line=line)
            n = len(seq)
            if start < 0:
                start += n
            start = max(0, min(n, start))
            return seq[start:start + length]
        raise self.error("ArgumentError", "slice expects 1 or 2 arguments", line=line)

    def sort_values(self, values: List[Any], key_fn: Any,
                    line: Optional[int]) -> List[Any]:
        if key_fn is not None:
            keyed = [(self.call_value(key_fn, [v], line), i, v)
                     for i, v in enumerate(values)]
            def cmp(a, b):
                c = self.compare_values(a[0], b[0], line)
                if c != 0:
                    return c
                return -1 if a[1] < b[1] else (1 if a[1] > b[1] else 0)
            keyed.sort(key=functools.cmp_to_key(cmp))
            return [v for _, _, v in keyed]
        decorated = [(v, i) for i, v in enumerate(values)]
        def cmp2(a, b):
            c = self.compare_values(a[0], b[0], line)
            if c != 0:
                return c
            return -1 if a[1] < b[1] else (1 if a[1] > b[1] else 0)
        decorated.sort(key=functools.cmp_to_key(cmp2))
        return [v for v, _ in decorated]

    # -- properties & method calls ----------------------------------------

    def _check_method_access(self, method: GGFunction, receiver: Any,
                             name: str, line: Optional[int]) -> None:
        """Enforce class-method visibility.

        Private methods may only be called from inside a method on the same
        object (implicitly, or with `self`/`this`). External calls and calls
        on another object raise NoMethodError.
        """
        if getattr(method.decl, "visibility", "public") != "private":
            return
        caller_instance = self._frame_attr("self_instance")
        if not isinstance(receiver, GGInstance) or receiver is not caller_instance:
            label = receiver.klass.name if isinstance(receiver, GGInstance) \
                else gg_type_name(receiver)
            raise self.error(
                "NoMethodError",
                f"private method '{name}' called for {label}", line=line)

    def get_property(self, receiver: Any, name: str,
                     line: Optional[int] = None) -> Any:
        if isinstance(receiver, GGInstance):
            slot = receiver.fields.get(name)
            if slot is not None:
                return slot.get(self, line)
            method = receiver.klass.find_method(name)
            if method is not None:
                self._check_method_access(method, receiver, name, line)
                bound = BoundMethod(method, receiver)
                if method.min_arity == 0:
                    return self.call_value(bound, [], line)
                return bound
            entry = method_entry_for(receiver, name)
            if entry is not None:
                bound = bind_builtin_method(receiver, name)
                if entry[0] == 0:
                    return self.call_value(bound, [], line)
                return bound
            raise self.error(
                "NoMethodError",
                f"undefined method or property '{name}' for {receiver.klass.name}",
                line=line)
        if isinstance(receiver, GGClass):
            cls: Optional[GGClass] = receiver
            while cls is not None:
                slot = cls.env.slots.get(name)
                if slot is not None:
                    return slot.get(self, line)
                cls = cls.superclass
            if name == "new":
                return receiver.instantiate(self, [], line)
            if name == "name":
                return receiver.name
            if name == "superclass":
                return receiver.superclass
            raise self.error(
                "NameError",
                f"undefined class constant or method '{name}' on {receiver.name}",
                line=line)
        if isinstance(receiver, Ref):
            if name == "value":
                return receiver.get()
            if name in ("mutable?", "is_mutable?"):
                return receiver.mutable
            if name in ("immutable?", "is_immutable?"):
                return not receiver.mutable
            entry = method_entry_for(receiver, name)
            if entry is not None:
                bound = bind_builtin_method(receiver, name)
                if entry[0] == 0:
                    return self.call_value(bound, [], line)
                return bound
            raise self.error("NoMethodError",
                             f"undefined property '{name}' for ref", line=line)
        if isinstance(receiver, GGExceptionValue):
            if name == "message":
                return receiver.message
            if name == "type":
                return receiver.type_name
            if name == "line":
                return receiver.line
        if isinstance(receiver, (GGFunction, BoundMethod, BuiltinFunction,
                                 BuiltinMethod, ExceptionClass)):
            if name == "name":
                return getattr(receiver, "name", "<anonymous>")
            if name == "call":
                return receiver
        entry = method_entry_for(receiver, name)
        if entry is not None:
            bound = bind_builtin_method(receiver, name)
            if entry[0] == 0:
                return self.call_value(bound, [], line)
            return bound
        raise self.error(
            "NoMethodError",
            f"undefined method or property '{name}' for type "
            f"'{gg_type_name(receiver)}'", line=line)

    def set_property(self, receiver: Any, name: str, value: Any,
                     line: Optional[int] = None) -> Any:
        if isinstance(receiver, GGInstance):
            slot = receiver.fields.get(name)
            if slot is None:
                slot = Cell(value, None, False, name)
                receiver.fields[name] = slot
                return value
            return slot.set(self, value, line)
        if isinstance(receiver, GGClass):
            slot = receiver.env.slots.get(name)
            if slot is None:
                raise self.error(
                    "NameError",
                    f"undefined class constant '{name}' on {receiver.name}",
                    line=line)
            return slot.set(self, value, line)
        if isinstance(receiver, Ref):
            if name == "value":
                receiver.set(value, line)
                return value
            raise self.error(
                "NoMethodError", f"undefined property '{name}' for ref", line=line)
        if isinstance(receiver, GGExceptionValue):
            raise self.error(
                "TypeError", f"exception attribute '{name}' is read-only", line=line)
        raise self.error(
            "TypeError",
            f"cannot set property '{name}' on value of type "
            f"'{gg_type_name(receiver)}'", line=line)

    def visit_propertyaccess(self, node: A.PropertyAccess) -> Any:
        receiver = self.execute(node.receiver)
        return self.get_property(receiver, node.name, node.line)

    def call_value(self, callee: Any, args: List[Any],
                   line: Optional[int] = None) -> Any:
        if isinstance(callee, BoundMethod):
            # Re-check at call time so a private bound method cannot leak out
            # of its defining method and be invoked from outside.
            self._check_method_access(callee.func, callee.instance,
                                      callee.name, line)
            return callee.call(self, args, line)
        if isinstance(callee, (GGFunction, ExceptionClass)):
            return callee.call(self, args, line)
        if isinstance(callee, (BuiltinFunction, BuiltinMethod)):
            try:
                return callee.call(self, args, line)
            except (GGRuntimeError, GGExit):
                raise
            except Exception as exc:
                type_name = "TypeError" if isinstance(exc, TypeError) else \
                    "IndexError" if isinstance(exc, IndexError) else \
                    "ValueError" if isinstance(exc, ValueError) else \
                    "ZeroDivisionError" if isinstance(exc, ZeroDivisionError) else \
                    "KeyError" if isinstance(exc, KeyError) else \
                    "IOError" if isinstance(exc, OSError) else "RuntimeError"
                raise self.error(type_name, str(exc), line=line)
        if isinstance(callee, GGClass):
            return callee.instantiate(self, args, line)
        raise self.error(
            "TypeError", f"'{gg_type_name(callee)}' is not callable", line=line)

    def _callable_params(self, callee: Any) -> Optional[List[A.Param]]:
        if isinstance(callee, BoundMethod):
            return callee.func.decl.params
        if isinstance(callee, GGFunction):
            return callee.decl.params
        if isinstance(callee, GGClass):
            init = callee.find_method("initialize")
            return init.decl.params if init is not None else []
        return None

    def _method_params_for_coercion(self, receiver: Any, name: str,
                                    line: Optional[int]) -> Optional[List[A.Param]]:
        if isinstance(receiver, GGInstance):
            method = receiver.klass.find_method(name)
            if method is not None:
                return method.decl.params
            slot = receiver.fields.get(name)
            if slot is not None:
                return self._callable_params(slot.get(self, line))
            return None
        if isinstance(receiver, GGClass):
            if name == "new":
                init = receiver.find_method("initialize")
                return init.decl.params if init is not None else []
            return None
        return None

    def _bind_builtin_call(self, receiver: Any, name: str) -> BuiltinMethod:
        entry = method_entry_for(receiver, name)
        if entry is None:
            raise self.error(
                "NoMethodError",
                f"undefined method '{name}' for type '{gg_type_name(receiver)}'",
                line=None)
        bound = bind_builtin_method(receiver, name)
        assert bound is not None
        return bound

    def dispatch_method(self, receiver: Any, name: str, args: List[Any],
                        line: Optional[int] = None) -> Any:
        if isinstance(receiver, GGInstance):
            method = receiver.klass.find_method(name)
            if method is not None:
                self._check_method_access(method, receiver, name, line)
                return self.call_value(BoundMethod(method, receiver), args, line)
            slot = receiver.fields.get(name)
            if slot is not None:
                value = slot.get(self, line)
                if getattr(value, "gg_is_callable", False):
                    return self.call_value(value, args, line)
                raise self.error(
                    "NoMethodError",
                    f"'{name}' is not a method (it is a field of type "
                    f"'{gg_type_name(value)}')", line=line)
            if method_entry_for(receiver, name) is not None:
                return call_builtin_method(self, receiver, name, args, line)
            raise self.error(
                "NoMethodError",
                f"undefined method '{name}' for {receiver.klass.name}", line=line)
        if isinstance(receiver, GGClass):
            if name == "new":
                return receiver.instantiate(self, args, line)
            raise self.error(
                "NoMethodError",
                f"undefined class method '{name}' for {receiver.name}", line=line)
        if isinstance(receiver, Ref):
            if name == "get":
                check_arg_count(self, "get", args, 0, 0, line)
                return receiver.get()
            if name == "set":
                check_arg_count(self, "set", args, 1, 1, line)
                receiver.set(args[0], line)
                return args[0]
            if name in ("mutable?", "is_mutable?"):
                check_arg_count(self, name, args, 0, 0, line)
                return receiver.mutable
            if name in ("immutable?", "is_immutable?"):
                check_arg_count(self, name, args, 0, 0, line)
                return not receiver.mutable
            if method_entry_for(receiver, name) is not None:
                return call_builtin_method(self, receiver, name, args, line)
            raise self.error("NoMethodError",
                             f"undefined method '{name}' for ref", line=line)
        if isinstance(receiver, ExceptionClass):
            if name == "new":
                return self.call_value(receiver, args, line)
            return call_builtin_method(self, receiver, name, args, line)
        if isinstance(receiver, (GGFunction, BoundMethod, BuiltinFunction,
                                 BuiltinMethod)):
            if name == "call":
                return self.call_value(receiver, args, line)
            return call_builtin_method(self, receiver, name, args, line)
        if isinstance(receiver, GGExceptionValue):
            if name in ("message", "type", "line") and not args:
                return self.get_property(receiver, name, line)
            return call_builtin_method(self, receiver, name, args, line)
        return call_builtin_method(self, receiver, name, args, line)

    def visit_methodcall(self, node: A.MethodCall) -> Any:
        receiver = self.execute(node.receiver)
        args = [self.execute(a) for a in node.args]
        return self.dispatch_method(receiver, node.name, args, node.line)

    def visit_call(self, node: A.Call) -> Any:
        if isinstance(node.callee, A.Var):
            # Explicit `speak()` must not first auto-call a zero-arg bare
            # method name; resolve it to the callable itself.
            callee = self._lookup_var(node.callee, auto_call=False)
        else:
            callee = self.execute(node.callee)
        args = [self.execute(a) for a in node.args]
        return self.call_value(callee, args, node.line)

    # -- pipes & modifiers -------------------------------------------------

    def visit_pipe(self, node: A.Pipe) -> Any:
        value = self.execute(node.left)
        if node.op == "->>":
            return self._run_tap_step(value, node.step, node.line)
        return self._run_pipe_step(value, node.step, node.op, node.line)

    def visit_universe(self, node: A.Universe) -> List[Any]:
        value = self.execute(node.left)
        results: List[Any] = []
        for _key, branch in node.branches.pairs:
            branch_env = Environment(enclosing=self.environment)
            branch_env.define("_", value)
            if isinstance(branch, A.Universe):
                # Nested universes merge all of their leaf branches into the
                # enclosing universe's result list.
                results.extend(self.eval_in(branch_env, branch))
            else:
                results.append(self.eval_in(branch_env, branch))
        return results

    def _run_tap_step(self, value: Any, step: A.PipeStep,
                      line: Optional[int]) -> Any:
        """Execute a `->>` step for side effects, keeping the belt value."""
        if step.condition is not None:
            cond_env = Environment(enclosing=self.environment)
            cond_env.define("_", value)
            if not truthy(self.eval_in(cond_env, step.condition)):
                return value
        repeat = 1 if step.repeat is None else step.repeat
        for _ in range(repeat):
            self._eval_pipe_expr(value, step.expr, "-->", line)
        return value

    def _run_pipe_step(self, value: Any, step: A.PipeStep, op: str,
                       line: Optional[int]) -> Any:
        current = value
        if step.condition is not None:
            cond_env = Environment(enclosing=self.environment)
            cond_env.define("_", current)
            if not truthy(self.eval_in(cond_env, step.condition)):
                return current
        repeat = 1 if step.repeat is None else step.repeat
        for _ in range(repeat):
            current = self._eval_pipe_expr(current, step.expr, op, line)
        return current

    def _find_placeholder(self, args: List[A.Node]) -> Optional[int]:
        for i, arg in enumerate(args):
            if isinstance(arg, A.Var) and arg.name == "_":
                return i
        return None

    def _eval_pipe_expr(self, input_value: Any, expr: A.Node, op: str,
                        line: Optional[int]) -> Any:
        if op == "~~>" and isinstance(expr, (A.Call, A.MethodCall)):
            index = self._find_placeholder(expr.args)
            if index is not None:
                if isinstance(expr, A.Call):
                    callee = self.execute(expr.callee)
                    params = self._callable_params(callee)
                else:
                    receiver = self.execute(expr.receiver)
                    params = self._method_params_for_coercion(receiver, expr.name, line)
                    callee = None

                coerced = input_value
                if params is not None and index < len(params):
                    target = params[index].type
                    if target is not None and normalize_type_name(target) != "any":
                        coerced = self.coerce(input_value, target, line)

                pipe_env = Environment(enclosing=self.environment)
                pipe_env.define("_", coerced)
                args = [self.eval_in(pipe_env, a) for a in expr.args]
                if isinstance(expr, A.Call):
                    return self.call_value(callee, args, line)
                return self.dispatch_method(receiver, expr.name, args, line)

        pipe_env = Environment(enclosing=self.environment)
        pipe_env.define("_", input_value)
        value = self.eval_in(pipe_env, expr)
        if isinstance(expr, (A.Var, A.PropertyAccess, A.Index)) and \
                getattr(value, "gg_is_callable", False):
            arg = input_value
            if op == "~~>":
                params = self._callable_params(value)
                if params and params[0].type is not None and \
                        normalize_type_name(params[0].type) != "any":
                    arg = self.coerce(input_value, params[0].type, line)
            return self.call_value(value, [arg], line)
        return value

    def coerce(self, value: Any, target_type: str, line: Optional[int]) -> Any:
        if matches_type(value, target_type):
            return value
        tn = normalize_type_name(target_type)
        if tn == "any":
            return value
        if tn == "int":
            return _to_number(self, value, "int", line)
        if tn == "float":
            return _to_number(self, value, "float", line)
        if tn == "str":
            return self.to_s(value, line)
        if tn == "bool":
            return truthy(value)
        if tn == "symbol":
            if isinstance(value, str):
                return Symbol(value)
            raise self.error(
                "CoercionError",
                f"cannot coerce value of type '{gg_type_name(value)}' to 'symbol'",
                line=line)
        if tn == "list":
            if isinstance(value, (str, RangeValue)):
                return list(value)
            raise self.error(
                "CoercionError",
                f"cannot coerce value of type '{gg_type_name(value)}' to 'list'",
                line=line)
        if tn == "dict":
            if isinstance(value, list):
                out: dict = {}
                for item in value:
                    if not isinstance(item, list) or len(item) != 2:
                        raise self.error(
                            "CoercionError",
                            "cannot coerce list to dict: expected [key, value] pairs",
                            line=line)
                    out[item[0]] = item[1]
                return out
            raise self.error(
                "CoercionError",
                f"cannot coerce value of type '{gg_type_name(value)}' to 'dict'",
                line=line)
        if tn == "nil":
            raise self.error(
                "CoercionError",
                f"cannot coerce value of type '{gg_type_name(value)}' to 'nil'",
                line=line)
        if tn == "range":
            if isinstance(value, list) and len(value) == 2 and \
                    is_int(value[0]) and is_int(value[1]):
                return RangeValue(value[0], value[1], False)
            raise self.error(
                "CoercionError",
                f"cannot coerce value of type '{gg_type_name(value)}' to 'range'",
                line=line)
        # User-defined class: construct with Class.new(value).
        klass = self.environment.find(target_type)
        if klass is not None:
            klass_value = klass.get(self, line)
            if isinstance(klass_value, GGClass):
                try:
                    return klass_value.instantiate(self, [value], line)
                except GGRuntimeError as exc:
                    raise self.error(
                        "CoercionError",
                        f"cannot coerce value of type '{gg_type_name(value)}' to "
                        f"'{target_type}': {exc.message}", line=line)
        raise self.error(
            "CoercionError",
            f"cannot coerce value of type '{gg_type_name(value)}' to '{target_type}'",
            line=line)

    def visit_assignpipe(self, node: A.AssignPipe) -> Any:
        value = self.execute(node.value)
        if node.var_type is not None:
            self._check_decl_type(node.var_type, node.line)
            if not matches_type(value, node.var_type):
                raise self.error(
                    "TypeError",
                    f"cannot assign value of type '{gg_type_name(value)}' to "
                    f"'{node.name}' of type '{node.var_type}'", node)
        want_const = bool(node.name[:1].isupper())
        if want_const:
            label = ("@" if node.is_instance else "") + node.name
            if node.is_instance:
                existing = self.current_self(node.line).fields.get(node.name)
            else:
                existing = self.environment.slots.get(node.name)
                visible = self.environment.find(node.name)
                if visible is not None and getattr(visible, "constant", False):
                    existing = visible
            if existing is not None:
                raise self.error("ConstError",
                                 f"cannot reassign constant '{label}'", node)
            return self._declare_binding(node.name, node.is_instance, True,
                                         value, node.var_type, node, node.line,
                                         force_constant=True)
        # Lowercase targets update an existing local/field (keeping its type
        # lock) or introduce a new binding.
        return self._declare_binding(node.name, node.is_instance, True, value,
                                     node.var_type, node, node.line)


def run_source(source: str, argv: Optional[List[str]] = None,
               stdout: Optional[TextIO] = None, stdin: Optional[TextIO] = None,
               debug: bool = False, filename: Optional[str] = None,
               flavor: bool = True, seed: Optional[int] = None,
               step_limit: Optional[int] = None) -> int:
    from .parser import parse
    program = parse(source)
    interp = Interpreter(debug=debug, argv=argv, stdout=stdout, stdin=stdin,
                         filename=filename, flavor=flavor, seed=seed,
                         step_limit=step_limit)
    return interp.run(program)
