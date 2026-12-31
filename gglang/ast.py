"""AST node definitions for GGLang."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


@dataclass
class Node:
    line: int = field(default=0, kw_only=True, repr=False, compare=False)


# --------------------------------------------------------------------------
# Program & statements
# --------------------------------------------------------------------------

@dataclass
class Program(Node):
    statements: List[Node]


@dataclass
class Param:
    name: str
    type: Optional[str]          # None means untyped / any
    is_ref: bool = False
    is_mut: bool = False         # mutable reference parameter (`&mut Type`)
    default: Optional[Node] = None
    line: int = 0


@dataclass
class FuncDecl(Node):
    name: str
    params: List[Param]
    return_type: Optional[str]
    body: List[Node]
    visibility: str = "public"   # "public" or "private" (methods)


@dataclass
class ClassDecl(Node):
    name: str
    superclass: Optional[str]
    body: List[Node]


@dataclass
class IfStmt(Node):
    condition: Node
    then_body: List[Node]
    elifs: List[Tuple[Node, List[Node]]]
    else_body: Optional[List[Node]]


@dataclass
class WhileStmt(Node):
    condition: Node
    body: List[Node]
    until: bool = False


@dataclass
class ForStmt(Node):
    variable: str
    iterable: Node
    body: List[Node]


@dataclass
class RescueClause(Node):
    """A single `rescue [Types] [=> var]` clause of a begin block.

    `types is None` means catch-all. `variable is None` means the caught
    exception object is not bound to a name.
    """
    types: Optional[List[str]]
    variable: Optional[str]
    body: List[Node]


@dataclass
class BeginStmt(Node):
    body: List[Node]
    rescues: List[RescueClause]
    else_body: Optional[List[Node]]
    ensure_body: Optional[List[Node]]


@dataclass
class CaseStmt(Node):
    subject: Optional[Node]
    whens: List[Tuple[List[Node], List[Node]]]
    else_body: Optional[List[Node]]


@dataclass
class ReturnStmt(Node):
    value: Optional[Node]


@dataclass
class BreakStmt(Node):
    value: Optional[Node]


@dataclass
class NextStmt(Node):
    value: Optional[Node]


@dataclass
class RaiseStmt(Node):
    args: List[Node]


@dataclass
class TypedDecl(Node):
    """`name: Type = value` or `@name: Type = value` (value may be None)."""
    name: str
    var_type: str
    value: Optional[Node]
    is_instance: bool = False


@dataclass
class InferredDecl(Node):
    """`name := value` or `@name := value` - inferred, type-locked."""
    name: str
    value: Node
    is_instance: bool = False


@dataclass
class ConstDecl(Node):
    """`const NAME [: Type] = value` or `const @name [: Type] = value`."""
    name: str
    var_type: Optional[str]
    value: Node
    is_instance: bool = False


@dataclass
class Assign(Node):
    """Simple or compound assignment to an lvalue (Var, IVar, Property, Index)."""
    target: Node
    op: str                      # "=", "+=", "-=", "*=", "/=", "%=", "**=", "&&=", "||="
    value: Node


@dataclass
class ExprStmt(Node):
    expr: Node


# --------------------------------------------------------------------------
# Expressions
# --------------------------------------------------------------------------

@dataclass
class IntLit(Node):
    value: int


@dataclass
class FloatLit(Node):
    value: float


@dataclass
class StringLit(Node):
    value: str


@dataclass
class InterpolatedString(Node):
    parts: List[Node]


@dataclass
class SymbolLit(Node):
    name: str


@dataclass
class BoolLit(Node):
    value: bool


@dataclass
class MaybeLit(Node):
    """`maybe`: a bool decided by a 50/50 coin flip when evaluated."""
    pass


@dataclass
class NilLit(Node):
    pass


@dataclass
class ArrayLit(Node):
    elements: List[Node]


@dataclass
class DictLit(Node):
    pairs: List[Tuple[Node, Node]]


@dataclass
class Var(Node):
    name: str


@dataclass
class IVar(Node):
    name: str


@dataclass
class SelfExpr(Node):
    pass


@dataclass
class SuperExpr(Node):
    args: Optional[List[Node]]     # None -> bare `super`, forwards current args


@dataclass
class Unary(Node):
    op: str
    operand: Node
    mutable: bool = False        # `&mut x` vs immutable `&x`


@dataclass
class Binary(Node):
    left: Node
    op: str
    right: Node


@dataclass
class Ternary(Node):
    condition: Node
    then_expr: Node
    else_expr: Node


@dataclass
class Call(Node):
    callee: Node
    args: List[Node]


@dataclass
class MethodCall(Node):
    receiver: Node
    name: str
    args: List[Node]
    safe: bool = False             # reserved


@dataclass
class PropertyAccess(Node):
    receiver: Node
    name: str


@dataclass
class Index(Node):
    receiver: Node
    index: Node


@dataclass
class RangeExpr(Node):
    start: Node
    end: Node
    exclusive: bool = False


@dataclass
class RefExpr(Node):
    target: Node


@dataclass
class PipeStep(Node):
    expr: Node
    repeat: Optional[int] = None
    condition: Optional[Node] = None


@dataclass
class Pipe(Node):
    left: Node
    op: str                        # "-->", "->>", "~~>"
    step: PipeStep


@dataclass
class Universe(Node):
    """Parallel universes: evaluate several branches on the same belt value."""
    left: Node
    branches: "DictLit"


@dataclass
class AssignPipe(Node):
    value: Node
    name: str
    var_type: Optional[str]
    is_instance: bool = False
