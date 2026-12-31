"""Recursive-descent parser for GGLang."""

from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from . import ast as A
from .errors import GGSyntaxError, IncompleteInputError, TimelineCasualtyError
from .lexer import InterpSource, Lexer, Token, tokenize


ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%=", "**=", "&&=", "||="}
TERM_EXPRESSION = {"NEWLINE", "EOF"}
_OPENERS = {"def": "def", "if": "if", "unless": "unless", "while": "while",
            "until": "until", "for": "for", "begin": "begin", "case": "case",
            "class": "class", "loop": "loop"}
# Only these command-call heads accept a tightly attached signed argument
# (`puts -1`); for everything else `x -1` remains subtraction.
_SIGN_COMMAND_HEADS = frozenset({"puts", "print", "p"})


class Parser:
    def __init__(self, tokens: Sequence[Token], source: str = ""):
        self.tokens = list(tokens)
        self.source = source
        self.i = 0

    # -- token helpers -----------------------------------------------------

    def peek(self, offset: int = 0) -> Token:
        j = self.i + offset
        if j >= len(self.tokens):
            return self.tokens[-1]
        return self.tokens[j]

    def advance(self) -> Token:
        tok = self.peek()
        if self.i < len(self.tokens) - 1:
            self.i += 1
        return tok

    def at(self, kind: str, value=None) -> bool:
        tok = self.peek()
        if tok.kind != kind:
            return False
        if value is None:
            return True
        return tok.value == value

    def at_keyword(self, *names: str) -> bool:
        tok = self.peek()
        return tok.kind == "KEYWORD" and tok.value in names

    def at_op(self, *ops: str) -> bool:
        tok = self.peek()
        return tok.kind == "OP" and tok.value in ops

    def match(self, kind: str, value=None) -> Optional[Token]:
        if self.at(kind, value):
            return self.advance()
        return None

    def match_keyword(self, *names: str) -> Optional[Token]:
        if self.at_keyword(*names):
            return self.advance()
        return None

    def match_op(self, *ops: str) -> Optional[Token]:
        if self.at_op(*ops):
            return self.advance()
        return None

    def error(self, message: str, tok: Optional[Token] = None,
              incomplete: bool = False):
        tok = tok or self.peek()
        cls = IncompleteInputError if (incomplete and tok.kind == "EOF") else GGSyntaxError
        raise cls(message, tok.line, tok.col, self.source if self.source else None)

    def describe(self, tok: Optional[Token] = None) -> str:
        tok = tok or self.peek()
        if tok.kind == "EOF":
            return "end of file"
        if tok.kind == "NEWLINE":
            return "newline"
        if tok.kind == "STRING":
            return "string literal"
        return repr(tok.value)

    def expect(self, kind: str, value=None, what: Optional[str] = None,
               incomplete: bool = True) -> Token:
        if self.at(kind, value):
            return self.advance()
        want = what or (repr(value) if value is not None else kind.lower())
        self.error(f"expected {want}, got {self.describe()}", incomplete=incomplete)
        raise AssertionError("unreachable")

    def expect_keyword(self, name: str, incomplete: bool = True) -> Token:
        return self.expect("KEYWORD", name, what=f"'{name}'", incomplete=incomplete)

    def expect_op(self, value: str, incomplete: bool = True) -> Token:
        return self.expect("OP", value, what=f"'{value}'", incomplete=incomplete)

    def expect_ident(self, what: str = "identifier", incomplete: bool = False) -> Token:
        return self.expect("IDENT", what=what, incomplete=incomplete)

    # -- separators --------------------------------------------------------

    def skip_seps(self) -> None:
        while self.at("NEWLINE") or (self.at("OP", ";")):
            self.advance()

    def skip_newlines(self) -> None:
        while self.at("NEWLINE"):
            self.advance()

    def require_separator_or(self, allowed_keywords: Sequence[str],
                             what: str) -> None:
        if self.at("NEWLINE") or self.at("OP", ";"):
            self.skip_seps()
            return
        if self.at_keyword(*allowed_keywords):
            return
        self.error(f"expected {what} or newline, got {self.describe()}", incomplete=True)

    # -- program & statement lists ----------------------------------------

    def parse_program(self) -> A.Program:
        stmts = self.parse_statements(stop_keywords=(), context=None)
        self.expect("EOF", what="end of file", incomplete=False)
        return A.Program(stmts, line=1)

    def parse_statements(self, stop_keywords: Tuple[str, ...],
                         context: Optional[str]) -> List[A.Node]:
        stmts: List[A.Node] = []
        self.skip_seps()
        while True:
            tok = self.peek()
            if tok.kind == "EOF":
                if stop_keywords:
                    wanted = "', '".join(stop_keywords)
                    self.error(f"expected '{wanted}' to close {context or 'block'}",
                               tok, incomplete=True)
                break
            if tok.kind == "KEYWORD" and tok.value in stop_keywords:
                break
            stmt = self.parse_statement()
            stmts.append(stmt)
            tok = self.peek()
            if tok.kind == "EOF":
                if stop_keywords:
                    wanted = "', '".join(stop_keywords)
                    self.error(f"expected '{wanted}' to close {context or 'block'}",
                               tok, incomplete=True)
                break
            if tok.kind == "NEWLINE" or (tok.kind == "OP" and tok.value == ";"):
                self.skip_seps()
                continue
            if tok.kind == "KEYWORD" and tok.value in stop_keywords:
                continue
            self.error(f"expected newline or ';' after statement, got {self.describe()}",
                       tok, incomplete=False)
        return stmts

    # -- statements --------------------------------------------------------

    def parse_statement(self) -> A.Node:
        tok = self.peek()

        if tok.kind == "KEYWORD":
            kw = tok.value
            if kw == "def":
                return self.parse_def()
            if kw == "class":
                return self.parse_class()
            if kw == "if":
                return self.parse_if(unless=False)
            if kw == "unless":
                return self.parse_if(unless=True)
            if kw in ("while", "until"):
                return self.parse_while(until=(kw == "until"))
            if kw == "loop":
                return self.parse_loop()
            if kw == "for":
                return self.parse_for()
            if kw == "begin":
                return self.parse_begin()
            if kw == "case":
                return self.parse_case()
            if kw == "return":
                return self.parse_return()
            if kw == "break":
                return self.parse_loop_control("break")
            if kw == "next":
                return self.parse_loop_control("next")
            if kw == "raise":
                return self.parse_raise()
            if kw == "const":
                return self.apply_postfix_modifiers(self.parse_const())

        stmt = self.parse_simple_statement()
        return self.apply_postfix_modifiers(stmt)

    def parse_simple_statement(self) -> A.Node:
        tok = self.peek()

        # Typed declaration: `name: Type [= value]` / `@name: Type [= value]`
        if tok.kind in ("IDENT", "IVAR") and self.peek(1).kind == "OP" \
                and self.peek(1).value == ":":
            target = self.advance()
            self.expect_op(":")
            type_name = self.parse_type_name()
            value = None
            if self.match_op("="):
                value = self.parse_expression_or_assignment()
            return A.TypedDecl(target.value, type_name, value,
                               is_instance=(target.kind == "IVAR"),
                               line=target.line)

        # Inferred declaration: `name := value`, `@name := value`
        if tok.kind in ("IDENT", "IVAR") and self.peek(1).kind == "OP" \
                and self.peek(1).value == ":=":
            target = self.advance()
            self.expect_op(":=")
            value = self.parse_expression_or_assignment()
            return A.InferredDecl(target.value, value,
                                  is_instance=(target.kind == "IVAR"),
                                  line=target.line)

        expr = self.parse_expression_or_assignment()
        if isinstance(expr, A.Assign):
            return expr
        return A.ExprStmt(expr, line=getattr(expr, "line", tok.line))

    def parse_expression_or_assignment(self) -> A.Node:
        """Parse an expression, including right-associative assignments."""
        return self.parse_expression()

    def apply_postfix_modifiers(self, stmt: A.Node) -> A.Node:
        while self.at_keyword("if", "unless", "while", "until"):
            kw = self.advance()
            cond = self.parse_expression()
            if kw.value == "unless":
                cond = A.Unary("not", cond, line=kw.line)
            if kw.value in ("if", "unless"):
                stmt = A.IfStmt(cond, [stmt], [], None, line=kw.line)
            else:
                stmt = A.WhileStmt(cond, [stmt], until=(kw.value == "until"),
                                   line=kw.line)
        return stmt

    def _parse_body(self, stop: Tuple[str, ...], context: str) -> List[A.Node]:
        return self.parse_statements(stop, context)

    def _after_condition(self, allow_do: bool = False,
                         allow_then: bool = False) -> None:
        consumed_keyword = False
        if allow_then and self.match_keyword("then"):
            consumed_keyword = True
        if allow_do and self.match_keyword("do"):
            consumed_keyword = True
        if consumed_keyword:
            self.skip_seps()
            return
        if self.at("NEWLINE") or self.at("OP", ";"):
            self.skip_seps()
            return
        what = "newline"
        if allow_then and allow_do:
            what = "'then', 'do', or newline"
        elif allow_then:
            what = "'then' or newline"
        elif allow_do:
            what = "'do' or newline"
        self.error(f"expected {what} after condition, got {self.describe()}",
                   incomplete=True)

    def parse_def(self, visibility: str = "public") -> A.FuncDecl:
        def_tok = self.expect_keyword("def")
        if self.at("KEYWORD"):
            self.error("expected method name after 'def'")
        name_tok = self.expect_ident("method name")
        params: List[A.Param] = []
        if self.match_op("("):
            if not self.at_op(")"):
                while True:
                    params.append(self.parse_param())
                    if self.match_op(","):
                        if self.at_op(")"):
                            break
                        continue
                    break
            self.expect_op(")")
        return_type = None
        if self.match_op("->"):
            return_type = self.parse_type_name()
        # Body begins after a separator (or immediately, e.g. `def f() end`).
        self.skip_seps()
        body = self._parse_body(("end",), f"def {name_tok.value}")
        self.expect_keyword("end")
        return A.FuncDecl(name_tok.value, params, return_type, body,
                          visibility=visibility, line=def_tok.line)

    def parse_param(self) -> A.Param:
        name_tok = self.expect_ident("parameter name", incomplete=True)
        ptype: Optional[str] = None
        is_ref = False
        is_mut = False
        default: Optional[A.Node] = None
        if self.match_op(":"):
            if self.match_op("&"):
                is_ref = True
                # Rust-style reference parameter mutability:
                #   r: &int      -> immutable reference
                #   r: &mut int  -> mutable reference
                if self.at("IDENT", "mut"):
                    self.advance()
                    is_mut = True
            ptype = self.parse_type_name()
        if self.match_op("="):
            if is_ref:
                self.error("reference parameters cannot have default values",
                           name_tok)
            default = self.parse_expression()
        return A.Param(name_tok.value, ptype, is_ref=is_ref, is_mut=is_mut,
                       default=default, line=name_tok.line)

    def parse_class(self) -> A.ClassDecl:
        cls_tok = self.expect_keyword("class")
        name_tok = self.expect_ident("class name", incomplete=True)
        superclass = None
        if self.match_op("<"):
            superclass = self.expect_ident("superclass name", incomplete=True).value
        self.skip_seps()
        body: List[A.Node] = []
        visibility = "public"
        while True:
            tok = self.peek()
            if tok.kind == "EOF":
                self.error(
                    f"expected 'end' to close class {name_tok.value}", tok,
                    incomplete=True)
            if tok.kind == "KEYWORD" and tok.value == "end":
                break
            if tok.kind == "IDENT" and tok.value in ("private", "public"):
                nxt = self.peek(1)
                if nxt.kind == "KEYWORD" and nxt.value == "def":
                    vis_tok = self.advance()
                    body.append(self.parse_def(visibility=vis_tok.value))
                elif nxt.kind in ("NEWLINE", "EOF") or \
                        (nxt.kind == "OP" and nxt.value == ";") or \
                        (nxt.kind == "KEYWORD" and nxt.value == "end"):
                    visibility = self.advance().value
                    if self.at("NEWLINE") or self.at_op(";"):
                        self.skip_seps()
                    continue
                else:
                    body.append(self.parse_statement())
            else:
                stmt = self.parse_statement()
                if isinstance(stmt, A.FuncDecl):
                    stmt.visibility = visibility
                body.append(stmt)

            tok = self.peek()
            if tok.kind == "EOF":
                self.error(
                    f"expected 'end' to close class {name_tok.value}", tok,
                    incomplete=True)
            if tok.kind == "NEWLINE" or (tok.kind == "OP" and tok.value == ";"):
                self.skip_seps()
                continue
            if tok.kind == "KEYWORD" and tok.value == "end":
                continue
            self.error(f"expected newline or ';' after statement, got {self.describe()}",
                       tok, incomplete=False)
        self.expect_keyword("end")
        return A.ClassDecl(name_tok.value, superclass, body, line=cls_tok.line)

    def parse_if(self, unless: bool) -> A.IfStmt:
        kw_tok = self.expect_keyword("unless" if unless else "if")
        cond = self.parse_expression()
        self._after_condition(allow_then=True)
        then_body = self._parse_body(("elsif", "else", "end") if not unless
                                     else ("else", "end"),
                                     "unless" if unless else "if")
        elifs: List[Tuple[A.Node, List[A.Node]]] = []
        if not unless:
            while self.match_keyword("elsif"):
                elif_cond = self.parse_expression()
                self._after_condition(allow_then=True)
                elif_body = self._parse_body(("elsif", "else", "end"), "elsif")
                elifs.append((elif_cond, elif_body))
        else_body = None
        if self.match_keyword("else"):
            self.skip_seps()
            else_body = self._parse_body(("end",), "else")
        self.expect_keyword("end")
        if unless:
            cond = A.Unary("not", cond, line=kw_tok.line)
        return A.IfStmt(cond, then_body, elifs, else_body, line=kw_tok.line)

    def parse_while(self, until: bool) -> A.WhileStmt:
        kw_tok = self.expect_keyword("until" if until else "while")
        cond = self.parse_expression()
        self._after_condition(allow_do=True)
        body = self._parse_body(("end",), "until" if until else "while")
        self.expect_keyword("end")
        return A.WhileStmt(cond, body, until=until, line=kw_tok.line)

    def parse_loop(self) -> A.WhileStmt:
        kw_tok = self.expect_keyword("loop")
        if self.match_keyword("do"):
            self.skip_seps()
        else:
            if self.at("NEWLINE") or self.at("OP", ";"):
                self.skip_seps()
            else:
                self.error("expected 'do' or newline after 'loop'")
        body = self._parse_body(("end",), "loop")
        self.expect_keyword("end")
        return A.WhileStmt(A.BoolLit(True, line=kw_tok.line), body,
                           until=False, line=kw_tok.line)

    def parse_for(self) -> A.ForStmt:
        kw_tok = self.expect_keyword("for")
        var_tok = self.expect_ident("loop variable", incomplete=True)
        self.expect_keyword("in")
        iterable = self.parse_expression()
        self._after_condition(allow_do=True)
        body = self._parse_body(("end",), "for")
        self.expect_keyword("end")
        return A.ForStmt(var_tok.value, iterable, body, line=kw_tok.line)

    def parse_begin(self) -> A.BeginStmt:
        kw_tok = self.expect_keyword("begin")
        self.skip_seps()
        body = self._parse_body(("rescue", "else", "ensure", "end"), "begin")
        rescues: List[A.RescueClause] = []
        while self.match_keyword("rescue"):
            clause_tok = self.tokens[self.i - 1]
            types, var_name = self._parse_rescue_header()
            self._after_condition()
            rescue_body = self._parse_body(("rescue", "else", "ensure", "end"),
                                           "rescue")
            rescues.append(A.RescueClause(types, var_name, rescue_body,
                                          line=clause_tok.line))
        else_body = None
        if self.match_keyword("else"):
            self.skip_seps()
            else_body = self._parse_body(("ensure", "end"), "else")
        ensure_body = None
        if self.match_keyword("ensure"):
            self.skip_seps()
            ensure_body = self._parse_body(("end",), "ensure")
        self.expect_keyword("end")
        return A.BeginStmt(body, rescues, else_body, ensure_body, line=kw_tok.line)

    def _parse_rescue_header(self) -> Tuple[Optional[List[str]], Optional[str]]:
        """Parse the optional `[Type, ...] [=> var]` after `rescue`.

        Forms:
          rescue                        catch-all, no binding
          rescue e                      catch-all, bind to e
          rescue => e                   catch-all, bind to e
          rescue ValueError             only ValueError, no binding
          rescue ValueError => e        only ValueError, bind to e
          rescue ValueError, TypeError => e
          rescue :value_error => e      symbol form for custom error names
        """
        tok = self.peek()
        if self.match_op("=>"):
            var = self.expect_ident("exception variable", incomplete=True)
            return None, var.value
        if tok.kind in ("SYMBOL", "STRING"):
            types = [self._parse_rescue_type()]
            while self.match_op(","):
                types.append(self._parse_rescue_type())
            var_name = None
            if self.match_op("=>"):
                var_name = self.expect_ident("exception variable",
                                             incomplete=True).value
            return types, var_name
        if tok.kind == "IDENT":
            first = self.advance()
            if self.match_op("=>"):
                var = self.expect_ident("exception variable", incomplete=True)
                return [first.value], var.value
            if self.match_op(","):
                types = [first.value]
                while True:
                    types.append(self._parse_rescue_type())
                    if not self.match_op(","):
                        break
                var_name = None
                if self.match_op("=>"):
                    var_name = self.expect_ident("exception variable",
                                                 incomplete=True).value
                return types, var_name
            if first.value[:1].isupper():
                return [first.value], None
            # Lowercase identifier alone keeps the original `rescue e` form.
            return None, first.value
        return None, None

    def _parse_rescue_type(self) -> str:
        tok = self.peek()
        if tok.kind in ("IDENT", "SYMBOL", "STRING"):
            self.advance()
            return tok.value
        self.error("expected exception type", tok, incomplete=True)
        raise AssertionError("unreachable")

    def parse_case(self) -> A.CaseStmt:
        kw_tok = self.expect_keyword("case")
        subject = None
        if not (self.at("NEWLINE") or self.at("OP", ";") or self.at_keyword("when")):
            subject = self.parse_expression()
        self._after_condition()
        whens: List[Tuple[List[A.Node], List[A.Node]]] = []
        while self.match_keyword("when"):
            values = [self.parse_expression()]
            while self.match_op(","):
                values.append(self.parse_expression())
            self._after_condition(allow_then=True)
            body = self._parse_body(("when", "else", "end"), "when")
            whens.append((values, body))
        else_body = None
        if self.match_keyword("else"):
            self.skip_seps()
            else_body = self._parse_body(("end",), "else")
        self.expect_keyword("end")
        return A.CaseStmt(subject, whens, else_body, line=kw_tok.line)

    def parse_return(self) -> A.ReturnStmt:
        kw_tok = self.expect_keyword("return")
        value = None
        if not self._at_expr_end(stop=("end", "else", "elsif", "rescue",
                                       "ensure", "when")):
            value = self.parse_expression()
        stmt = A.ReturnStmt(value, line=kw_tok.line)
        return self.apply_postfix_modifiers(stmt)  # type: ignore[return-value]

    def parse_loop_control(self, which: str) -> A.Node:
        kw_tok = self.expect_keyword(which)
        value = None
        if not self._at_expr_end(stop=("end", "else", "elsif", "rescue",
                                       "ensure", "when")):
            value = self.parse_expression()
        cls = A.BreakStmt if which == "break" else A.NextStmt
        stmt = cls(value, line=kw_tok.line)
        return self.apply_postfix_modifiers(stmt)

    def parse_raise(self) -> A.RaiseStmt:
        kw_tok = self.expect_keyword("raise")
        args: List[A.Node] = []
        if not self._at_expr_end(stop=("end", "else", "elsif", "rescue",
                                       "ensure", "when")):
            args.append(self.parse_expression())
            while self.match_op(","):
                args.append(self.parse_expression())
        stmt = A.RaiseStmt(args, line=kw_tok.line)
        return self.apply_postfix_modifiers(stmt)  # type: ignore[return-value]

    def parse_const(self) -> A.ConstDecl:
        kw_tok = self.expect_keyword("const")
        target_tok = self.peek()
        if target_tok.kind not in ("IDENT", "IVAR"):
            self.error("expected constant name after 'const'")
        self.advance()
        var_type = None
        if self.match_op(":"):
            var_type = self.parse_type_name()
            self.expect_op("=", incomplete=True)
        elif not (self.match_op("=") or self.match_op(":=")):
            self.expect_op("=", incomplete=True)
        value = self.parse_expression_or_assignment()
        decl = A.ConstDecl(target_tok.value, var_type, value,
                           is_instance=(target_tok.kind == "IVAR"),
                           line=kw_tok.line)
        return decl

    def _at_expr_end(self, stop: Sequence[str]) -> bool:
        tok = self.peek()
        if tok.kind in ("NEWLINE", "EOF"):
            return True
        if tok.kind == "OP" and tok.value == ";":
            return True
        if tok.kind == "KEYWORD":
            if tok.value in stop:
                return True
            if tok.value in ("if", "unless", "while", "until"):
                # `return if cond` / `break unless done` are postfix modifiers
                # when nothing else follows them as an expression start.
                return True
        return False

    # -- expressions -------------------------------------------------------

    def parse_expression(self) -> A.Node:
        expr = self.parse_ternary(pipe_enabled=True)
        if self.at_op(*ASSIGN_OPS):
            op_tok = self.advance()
            if not is_lvalue(expr):
                self.error(f"cannot assign to {type(expr).__name__.lower()}",
                           op_tok)
            value = self.parse_expression()
            return A.Assign(expr, op_tok.value, value, line=op_tok.line)
        return expr

    def parse_ternary(self, pipe_enabled: bool = True) -> A.Node:
        cond = self.parse_pipe(pipe_enabled)
        if self.match_op("?"):
            then_expr = self.parse_ternary(pipe_enabled)
            self.expect_op(":")
            else_expr = self.parse_ternary(pipe_enabled)
            return A.Ternary(cond, then_expr, else_expr,
                             line=getattr(cond, "line", 0))
        return cond

    def parse_pipe(self, enabled: bool = True) -> A.Node:
        if enabled and self.at_op("--<"):
            # Inside a pipe/universe a leading `--< { ... } >--` branches the
            # current belt value `_` without spelling it out.
            tok = self.peek()
            left = A.Var("_", line=tok.line)
        else:
            left = self.parse_or()
        if not enabled:
            return left
        while self.at_op("-->", "->>", "~~>", "-:>", "--<"):
            op_tok = self.advance()
            if op_tok.value == "--<":
                branches = self.parse_hash_literal()
                if not self.at_op(">--"):
                    bad = self.peek()
                    raise TimelineCasualtyError(
                        "orphaned non-merged branch: expected '>--' to merge "
                        "the parallel universes opened here",
                        bad.line, bad.col, self.source if self.source else None)
                close_tok = self.advance()
                left = A.Universe(left, branches, line=op_tok.line)
                # `>-- step` continues the belt directly without repeating a
                # `-->`; e.g. `5 --< {a: ..., b: ...} >-- sum`.
                if close_tok.line == self.peek().line and \
                        self._can_start_universe_step(self.peek()):
                    step = self.parse_pipe_step()
                    left = A.Pipe(left, "-->", step, line=close_tok.line)
            elif op_tok.value == "-:>":
                target = self.peek()
                if target.kind == "IVAR":
                    self.advance()
                    is_instance = True
                    name = target.value
                elif target.kind == "IDENT":
                    self.advance()
                    is_instance = False
                    name = target.value
                else:
                    self.error("expected variable name after '-:>'")
                var_type = None
                if self.match_op(":"):
                    var_type = self.parse_type_name()
                left = A.AssignPipe(left, name, var_type,
                                    is_instance=is_instance, line=op_tok.line)
            else:
                step = self.parse_pipe_step()
                left = A.Pipe(left, op_tok.value, step, line=op_tok.line)
        return left

    def _can_start_universe_step(self, tok: Token) -> bool:
        """Can `tok` begin the optional implicit belt step after `>--`?"""
        if tok.kind in ("INT", "FLOAT", "STRING", "SYMBOL", "IDENT", "IVAR"):
            return True
        if tok.kind == "KEYWORD" and tok.value in (
                "true", "false", "maybe", "nil", "self", "super", "not"):
            return True
        if tok.kind == "OP" and tok.value in ("(", "[", "{", "-", "+", "!", "&"):
            return True
        return False

    def parse_pipe_step(self) -> A.PipeStep:
        expr = self.parse_or()
        repeat: Optional[int] = None
        condition: Optional[A.Node] = None
        while True:
            if self.at_op("{") and self.peek(1).kind == "INT" \
                    and self.peek(2).kind == "OP" and self.peek(2).value == "}":
                self.advance()
                count = self.advance()
                self.advance()
                if count.value < 0:
                    self.error("repetition count cannot be negative", count)
                repeat = int(count.value)
            elif self.at_keyword("if"):
                self.advance()
                cond = self.parse_ternary(pipe_enabled=False)
                if condition is None:
                    condition = cond
                else:
                    condition = A.Binary(condition, "&&", cond,
                                         line=getattr(cond, "line", 0))
            else:
                break
        return A.PipeStep(expr, repeat, condition,
                          line=getattr(expr, "line", 0))

    def _binary(self, sub, ops: Sequence[str], keywords: Sequence[str] = ()):
        left = sub()
        while True:
            tok = self.peek()
            if (tok.kind == "OP" and tok.value in ops) or \
                    (tok.kind == "KEYWORD" and tok.value in keywords):
                self.advance()
                right = sub()
                left = A.Binary(left, tok.value, right, line=tok.line)
            else:
                return left

    def parse_or(self) -> A.Node:
        return self._binary(self.parse_and, ("||",), ("or",))

    def parse_and(self) -> A.Node:
        return self._binary(self.parse_not, ("&&",), ("and",))

    def parse_not(self) -> A.Node:
        if self.at_keyword("not"):
            tok = self.advance()
            return A.Unary("not", self.parse_not(), line=tok.line)
        return self.parse_equality()

    def parse_equality(self) -> A.Node:
        return self._binary(self.parse_comparison, ("==", "!="))

    def parse_comparison(self) -> A.Node:
        return self._binary(self.parse_range, ("<", ">", "<=", ">="))

    def parse_range(self) -> A.Node:
        left = self.parse_additive()
        if self.at_op("..", "..."):
            tok = self.advance()
            right = self.parse_additive()
            return A.RangeExpr(left, right, exclusive=(tok.value == "..."),
                               line=tok.line)
        return left

    def parse_additive(self) -> A.Node:
        return self._binary(self.parse_multiplicative, ("+", "-"))

    def parse_multiplicative(self) -> A.Node:
        return self._binary(self.parse_unary, ("*", "/", "%"))

    def parse_unary(self) -> A.Node:
        tok = self.peek()
        if tok.kind == "OP" and tok.value in ("-", "+", "!", "&"):
            self.advance()
            mutable = False
            if tok.value == "&" and self.at("IDENT", "mut"):
                nxt = self.peek(1)
                if nxt.kind in ("IDENT", "IVAR") or \
                        (nxt.kind == "KEYWORD" and nxt.value == "self") or \
                        (nxt.kind == "OP" and nxt.value == "("):
                    self.advance()  # consume contextual `mut`
                    mutable = True
            operand = self.parse_unary()
            if tok.value == "&":
                if not is_lvalue(operand):
                    self.error("can only take a reference to a variable, "
                               "instance variable, index, or property", tok)
            return A.Unary(tok.value, operand, mutable=mutable, line=tok.line)
        return self.parse_power()

    def parse_power(self) -> A.Node:
        left = self.parse_postfix()
        if self.at_op("**"):
            tok = self.advance()
            right = self.parse_unary()
            return A.Binary(left, "**", right, line=tok.line)
        return left

    def parse_postfix(self) -> A.Node:
        expr = self.parse_primary()
        chain_end: Optional[Token] = self.tokens[self.i - 1] if self.i > 0 else None
        while True:
            if self.at_op("("):
                # `puts (1 + 2) * 4` (gap before `(`) is a command call whose
                # argument is the whole following expression; `puts(1 + 2)`
                # (no gap) is an ordinary call with parenthesised arguments.
                if chain_end is not None and \
                        isinstance(expr, (A.Var, A.PropertyAccess)) and \
                        self._has_gap_after(chain_end):
                    break
                args = self.parse_call_args()
                line = getattr(expr, "line", self.peek().line)
                if isinstance(expr, A.PropertyAccess):
                    expr = A.MethodCall(expr.receiver, expr.name, args, line=line)
                else:
                    expr = A.Call(expr, args, line=line)
                chain_end = self.tokens[self.i - 1]
            elif self.at_op("."):
                dot = self.advance()
                if self.at("KEYWORD"):
                    self.error("expected method or property name after '.'")
                name_tok = self.expect_ident("method or property name")
                if self.at_op("("):
                    args = self.parse_call_args()
                    expr = A.MethodCall(expr, name_tok.value, args, line=dot.line)
                    chain_end = self.tokens[self.i - 1]
                else:
                    expr = A.PropertyAccess(expr, name_tok.value, line=dot.line)
                    chain_end = name_tok
            elif self.at_op("::"):
                colon = self.advance()
                name_tok = self.expect_ident("constant name")
                expr = A.PropertyAccess(expr, name_tok.value, line=colon.line)
                chain_end = name_tok
            elif self.at_op("["):
                # `a[0]` indexes; `puts [1, 2]` (with a gap) is a command call.
                if chain_end is not None and self._has_gap_after(chain_end):
                    break
                bracket = self.advance()
                index = self.parse_expression()
                self.expect_op("]", incomplete=True)
                expr = A.Index(expr, index, line=bracket.line)
                chain_end = self.tokens[self.i - 1]
            else:
                break

        # Ruby-style parenthesis-free command call: `puts "hello"`, `obj.foo 1`,
        # `puts x + 1`, `puts [1, 2]`. Only recognised when the argument is on
        # the same line and separated from the callee by whitespace.
        if isinstance(expr, (A.Var, A.PropertyAccess)) and chain_end is not None \
                and self._is_command_call_start(chain_end):
            args = [self.parse_expression()]
            while self.match_op(","):
                args.append(self.parse_expression())
            line = getattr(expr, "line", chain_end.line)
            if isinstance(expr, A.PropertyAccess):
                expr = A.MethodCall(expr.receiver, expr.name, args, line=line)
            else:
                expr = A.Call(expr, args, line=line)
        return expr

    def _token_end_col(self, tok: Token) -> Optional[int]:
        if tok.kind == "IDENT" and isinstance(tok.value, str):
            return tok.col + len(tok.value)
        if tok.kind == "IVAR" and isinstance(tok.value, str):
            return tok.col + 1 + len(tok.value)
        if tok.kind == "KEYWORD" and isinstance(tok.value, str):
            return tok.col + len(tok.value)
        if tok.kind == "OP" and isinstance(tok.value, str):
            return tok.col + len(tok.value)
        return None

    def _has_gap_after(self, head_end: Token) -> bool:
        tok = self.peek()
        if tok.line != head_end.line:
            return False
        end_col = self._token_end_col(head_end)
        if end_col is None:
            return False
        return tok.col > end_col

    def _is_command_call_start(self, head_end: Token) -> bool:
        tok = self.peek()
        if not self._has_gap_after(head_end):
            return False
        if tok.kind in ("INT", "FLOAT", "STRING", "SYMBOL", "IDENT", "IVAR"):
            return True
        if tok.kind == "KEYWORD" and tok.value in (
                "true", "false", "maybe", "nil", "self", "super", "not"):
            return True
        if tok.kind == "OP" and tok.value == "{":
            # `value --> fn {3}` is the repetition modifier, not a command
            # call with a brace argument.
            if self.peek(1).kind == "INT" and self.peek(2).kind == "OP" \
                    and self.peek(2).value == "}":
                return False
            return True
        if tok.kind == "OP" and tok.value in ("-", "+"):
            # `puts -1` is a command call with a negative argument, while
            # `x - 1` and `x -1` stay arithmetic. To keep the latter safe we
            # only treat the sign as an argument start for the standard
            # printing builtins, and only when it hugs its operand.
            if head_end.kind != "IDENT" or \
                    head_end.value not in _SIGN_COMMAND_HEADS:
                return False
            nxt = self.tokens[self.i + 1] if self.i + 1 < len(self.tokens) else None
            return nxt is not None and nxt.line == tok.line and \
                nxt.col == tok.col + 1 and \
                (nxt.kind in ("INT", "FLOAT", "IDENT", "IVAR") or
                 (nxt.kind == "OP" and nxt.value == "("))
        return tok.kind == "OP" and tok.value in ("(", "[", "{", "!", "&")

    def parse_call_args(self) -> List[A.Node]:
        self.expect_op("(")
        args: List[A.Node] = []
        if not self.at_op(")"):
            while True:
                args.append(self.parse_expression())
                if self.match_op(","):
                    if self.at_op(")"):
                        break
                    continue
                break
        self.expect_op(")", incomplete=True)
        return args

    def parse_primary(self) -> A.Node:
        tok = self.peek()

        if tok.kind == "INT":
            self.advance()
            return A.IntLit(tok.value, line=tok.line)
        if tok.kind == "FLOAT":
            self.advance()
            return A.FloatLit(tok.value, line=tok.line)
        if tok.kind == "STRING":
            self.advance()
            return self.build_string(tok)
        if tok.kind == "SYMBOL":
            self.advance()
            return A.SymbolLit(tok.value, line=tok.line)
        if tok.kind == "IDENT":
            self.advance()
            return A.Var(tok.value, line=tok.line)
        if tok.kind == "IVAR":
            self.advance()
            return A.IVar(tok.value, line=tok.line)

        if tok.kind == "KEYWORD":
            kw = tok.value
            if kw == "true":
                self.advance()
                return A.BoolLit(True, line=tok.line)
            if kw == "false":
                self.advance()
                return A.BoolLit(False, line=tok.line)
            if kw == "maybe":
                self.advance()
                return A.MaybeLit(line=tok.line)
            if kw == "nil":
                self.advance()
                return A.NilLit(line=tok.line)
            if kw == "self":
                self.advance()
                return A.SelfExpr(line=tok.line)
            if kw == "super":
                self.advance()
                if self.at_op("("):
                    args = self.parse_call_args()
                    return A.SuperExpr(args, line=tok.line)
                return A.SuperExpr(None, line=tok.line)
            if kw in ("if", "unless"):
                return self.parse_if(unless=(kw == "unless"))
            if kw == "case":
                return self.parse_case()
            if kw == "begin":
                return self.parse_begin()

        if tok.kind == "OP":
            if tok.value == "(":
                self.advance()
                expr = self.parse_expression()
                self.expect_op(")", incomplete=True)
                return expr
            if tok.value == "[":
                return self.parse_array_literal()
            if tok.value == "{":
                return self.parse_hash_literal()

        self.error(f"expected expression, got {self.describe()}", tok,
                   incomplete=(tok.kind == "EOF"))

    def parse_array_literal(self) -> A.ArrayLit:
        open_tok = self.expect_op("[", incomplete=False)
        elements: List[A.Node] = []
        if not self.at_op("]"):
            while True:
                elements.append(self.parse_expression())
                if self.match_op(","):
                    if self.at_op("]"):
                        break
                    continue
                break
        self.expect_op("]", incomplete=True)
        return A.ArrayLit(elements, line=open_tok.line)

    def parse_hash_literal(self) -> A.DictLit:
        open_tok = self.expect_op("{", incomplete=False)
        pairs: List[Tuple[A.Node, A.Node]] = []
        if not self.at_op("}"):
            while True:
                if self.at("IDENT") and self.peek(1).kind == "OP" \
                        and self.peek(1).value == ":":
                    key_tok = self.advance()
                    self.advance()
                    key: A.Node = A.SymbolLit(key_tok.value, line=key_tok.line)
                    value = self.parse_expression()
                else:
                    key = self.parse_expression()
                    self.expect_op("=>", incomplete=True)
                    value = self.parse_expression()
                pairs.append((key, value))
                if self.match_op(","):
                    if self.at_op("}"):
                        break
                    continue
                break
        self.expect_op("}", incomplete=True)
        return A.DictLit(pairs, line=open_tok.line)

    def parse_type_name(self) -> str:
        tok = self.peek()
        if tok.kind == "IDENT":
            self.advance()
            return tok.value
        if tok.kind == "KEYWORD" and tok.value == "nil":
            self.advance()
            return "nil"
        self.error(f"expected type name, got {self.describe()}", tok,
                   incomplete=True)
        raise AssertionError("unreachable")

    # -- string interpolation ---------------------------------------------

    def build_string(self, tok: Token) -> A.Node:
        segments = tok.value
        if all(isinstance(s, str) for s in segments):
            return A.StringLit("".join(segments), line=tok.line)
        parts: List[A.Node] = []
        for seg in segments:
            if isinstance(seg, str):
                if seg:
                    parts.append(A.StringLit(seg, line=tok.line))
            else:
                parts.append(self._parse_interpolation(seg))
        return A.InterpolatedString(parts, line=tok.line)

    def _parse_interpolation(self, seg: InterpSource) -> A.Node:
        toks = tokenize(seg.source)
        line_off = seg.line - 1
        col_off = seg.col - 1
        for t in toks:
            if t.line == 1:
                t.col += col_off
            t.line += line_off
        sub = Parser(toks, self.source)
        try:
            expr = sub.parse_expression()
            if not sub.at("EOF"):
                sub.error(f"unexpected {sub.describe()} in string interpolation")
        except IncompleteInputError as exc:
            raise GGSyntaxError(
                f"in string interpolation: {exc.message}",
                exc.line, exc.col, self.source if self.source else None)
        except GGSyntaxError as exc:
            raise GGSyntaxError(
                f"in string interpolation: {exc.message}",
                exc.line, exc.col, self.source if self.source else None)
        return expr


def is_lvalue(node: A.Node) -> bool:
    return isinstance(node, (A.Var, A.IVar, A.PropertyAccess, A.Index))


def parse(source: str) -> A.Program:
    """Lex and parse a complete GGLang program."""
    lexer = Lexer(source)
    tokens = lexer.tokenize()
    parser = Parser(tokens, lexer.source)
    return parser.parse_program()


def parse_expression_only(source: str) -> A.Node:
    lexer = Lexer(source)
    tokens = lexer.tokenize()
    parser = Parser(tokens, lexer.source)
    expr = parser.parse_expression()
    parser.skip_seps()
    parser.expect("EOF", what="end of expression", incomplete=False)
    return expr
