"""Parser tests: AST shapes, precedence, command calls and diagnostics."""

from __future__ import annotations

import unittest

from gglang import ast as A
from gglang.errors import GGSyntaxError, IncompleteInputError
from gglang.parser import parse, parse_expression_only


def stmts(source):
    return parse(source).statements


def expr(source):
    return stmts(source)[0].expr


class ParserBasicsTests(unittest.TestCase):
    def test_maybe_literal(self):
        node = expr("maybe")
        self.assertIsInstance(node, A.MaybeLit)
        # `p maybe` is a command call with `maybe` as its argument.
        stmt = stmts("p maybe")[0]
        self.assertIsInstance(stmt, A.ExprStmt)
        self.assertIsInstance(stmt.expr, A.Call)
        self.assertIsInstance(stmt.expr.args[0], A.MaybeLit)

    def test_declarations(self):
        prog = stmts("x: int = 1\ny := 2.5\nconst Z: str = 'z'\n@v: int\n@w := 3\n")
        self.assertIsInstance(prog[0], A.TypedDecl)
        self.assertEqual(prog[0].name, "x")
        self.assertEqual(prog[0].var_type, "int")
        self.assertIsInstance(prog[1], A.InferredDecl)
        self.assertEqual(prog[1].name, "y")
        self.assertIsInstance(prog[2], A.ConstDecl)
        self.assertEqual(prog[2].var_type, "str")
        self.assertIsInstance(prog[3], A.TypedDecl)
        self.assertIsNone(prog[3].value)
        self.assertTrue(prog[3].is_instance)
        self.assertTrue(prog[4].is_instance)

    def test_const_accepts_colon_equals_and_equals(self):
        prog = stmts("const A = 1\nconst B := 2\nconst C: int = 3\n")
        self.assertEqual([s.name for s in prog], ["A", "B", "C"])

    def test_assignment_right_associative(self):
        node = stmts("a = b = 1")[0]
        self.assertIsInstance(node, A.Assign)
        self.assertEqual(node.op, "=")
        self.assertIsInstance(node.value, A.Assign)
        self.assertEqual(node.value.target.name, "b")

    def test_compound_assignments(self):
        for op in ("+=", "-=", "*=", "/=", "%=", "**=", "&&=", "||="):
            node = stmts(f"x {op} 2")[0]
            self.assertIsInstance(node, A.Assign)
            self.assertEqual(node.op, op)

    def test_lvalue_errors(self):
        for src in ("1 = 2", "(a + b) = 3", "f() = 1"):
            with self.assertRaises(GGSyntaxError):
                parse(src)

    def test_function_declaration(self):
        node = stmts(
            "def f(a: int, b: &str, c = 3, d: float = 1.5) -> bool\n  true\nend")[0]
        self.assertIsInstance(node, A.FuncDecl)
        self.assertEqual(node.name, "f")
        self.assertEqual(node.return_type, "bool")
        self.assertEqual(len(node.params), 4)
        self.assertEqual(node.params[0].type, "int")
        self.assertTrue(node.params[1].is_ref)
        self.assertFalse(node.params[1].is_mut)
        self.assertEqual(node.params[1].type, "str")
        self.assertIsNotNone(node.params[2].default)
        self.assertEqual(node.params[3].type, "float")
        self.assertIsInstance(node.body[0], A.ExprStmt)

    def test_mutable_reference_parameter(self):
        node = stmts(
            "def f(a: &mut int, b: &str, c: &mut any)\n  a\nend")[0]
        self.assertTrue(node.params[0].is_ref)
        self.assertTrue(node.params[0].is_mut)
        self.assertEqual(node.params[0].type, "int")
        self.assertTrue(node.params[1].is_ref)
        self.assertFalse(node.params[1].is_mut)
        self.assertTrue(node.params[2].is_ref)
        self.assertTrue(node.params[2].is_mut)
        self.assertEqual(node.params[2].type, "any")

    def test_ref_param_cannot_have_default(self):
        for sig in ("a: &int = 1", "a: &mut int = 1"):
            with self.subTest(sig=sig):
                with self.assertRaises(GGSyntaxError):
                    parse(f"def f({sig})\nend")

    def test_missing_mut_reference_type(self):
        with self.assertRaises(GGSyntaxError):
            parse("def f(a: &mut)\n  a\nend")

    def test_single_line_and_semicolon_bodies(self):
        node = stmts("def f() end")[0]
        self.assertEqual(node.body, [])
        prog = stmts("x = 1; y = 2; puts x + y")
        self.assertEqual(len(prog), 3)

    def test_class_declaration(self):
        node = stmts("class Dog < Animal\n  KIND = 1\n  def bark()\n    'woof'\n  end\nend")[0]
        self.assertIsInstance(node, A.ClassDecl)
        self.assertEqual(node.name, "Dog")
        self.assertEqual(node.superclass, "Animal")
        self.assertIsInstance(node.body[0], A.Assign)
        self.assertIsInstance(node.body[1], A.FuncDecl)
        self.assertEqual(node.body[1].visibility, "public")

    def test_class_method_visibility(self):
        node = stmts("""
class Vault
  def open() end
  private
  def hidden() end
  public
  def visible() end
  private def one_line() end
  public def also_public() end
end
""")[0]
        methods = {n.name: n.visibility for n in node.body
                   if isinstance(n, A.FuncDecl)}
        self.assertEqual(methods, {
            "open": "public",
            "hidden": "private",
            "visible": "public",
            "one_line": "private",
            "also_public": "public",
        })

    def test_if_elsif_else(self):
        node = stmts("if a\n  1\nelsif b then 2\nelse\n  3\nend")[0]
        self.assertIsInstance(node, A.IfStmt)
        self.assertEqual(len(node.elifs), 1)
        self.assertEqual(len(node.else_body), 1)

    def test_unless(self):
        node = stmts("unless ok\n  x = 1\nend")[0]
        self.assertIsInstance(node, A.IfStmt)
        self.assertIsInstance(node.condition, A.Unary)
        self.assertEqual(node.condition.op, "not")

    def test_while_until_loop(self):
        w = stmts("while x < 3 do\n x += 1\nend")[0]
        self.assertIsInstance(w, A.WhileStmt)
        self.assertFalse(w.until)
        u = stmts("until done\n x = 1\nend")[0]
        self.assertTrue(u.until)
        lp = stmts("loop do\n break\nend")[0]
        self.assertIsInstance(lp, A.WhileStmt)

    def test_for(self):
        node = stmts("for x in items do\n puts x\nend")[0]
        self.assertIsInstance(node, A.ForStmt)
        self.assertEqual(node.variable, "x")

    def test_postfix_modifiers(self):
        node = stmts("puts x if ok")[0]
        self.assertIsInstance(node, A.IfStmt)
        self.assertIsInstance(node.then_body[0], A.ExprStmt)
        node = stmts("x += 1 while x < 3")[0]
        self.assertIsInstance(node, A.WhileStmt)
        self.assertFalse(node.until)
        node = stmts("x -= 1 until x == 0")[0]
        self.assertIsInstance(node, A.WhileStmt)
        self.assertTrue(node.until)

    def test_begin_rescue_clauses(self):
        node = stmts(
            "begin\n  work()\n"
            "rescue ValueError, TypeError => e\n  handle()\n"
            "rescue KeyError\n  other()\n"
            "rescue => e\n  any()\n"
            "else\n  fine()\n"
            "ensure\n  cleanup()\nend")[0]
        self.assertIsInstance(node, A.BeginStmt)
        self.assertEqual(len(node.rescues), 3)
        self.assertEqual(node.rescues[0].types, ["ValueError", "TypeError"])
        self.assertEqual(node.rescues[0].variable, "e")
        self.assertEqual(node.rescues[1].types, ["KeyError"])
        self.assertIsNone(node.rescues[1].variable)
        self.assertIsNone(node.rescues[2].types)
        self.assertEqual(node.rescues[2].variable, "e")
        self.assertIsNotNone(node.else_body)
        self.assertIsNotNone(node.ensure_body)

    def test_rescue_forms(self):
        node = stmts(
            "begin\n  1\n"
            "rescue e\n  2\n"
            "rescue ValueError => err\n  3\n"
            "rescue :custom_error => e2\n  4\n"
            "end")[0]
        self.assertEqual(node.rescues[0].types, None)
        self.assertEqual(node.rescues[0].variable, "e")
        self.assertEqual(node.rescues[1].types, ["ValueError"])
        self.assertEqual(node.rescues[1].variable, "err")
        self.assertEqual(node.rescues[2].types, ["custom_error"])
        self.assertEqual(node.rescues[2].variable, "e2")

    def test_case(self):
        node = stmts("case x\nwhen 1, 2 then 'a'\nwhen 3\n  'b'\nelse\n  'c'\nend")[0]
        self.assertIsInstance(node, A.CaseStmt)
        self.assertEqual(len(node.whens), 2)
        self.assertEqual(len(node.whens[0][0]), 2)
        node = stmts("case\nwhen ok\n  1\nend")[0]
        self.assertIsNone(node.subject)

    def test_return_break_next_raise(self):
        self.assertIsNone(stmts("def f()\n return\nend")[0].body[0].value)
        self.assertIsNotNone(stmts("def f()\n return 1\nend")[0].body[0].value)
        for src in ("break", "next"):
            node = stmts(f"while true\n  {src} 5\nend")[0].body[0]
            self.assertEqual(node.value.value, 5)
        node = stmts('raise ValueError, "boom"')[0]
        self.assertEqual(len(node.args), 2)

    def test_return_modifiers(self):
        node = stmts("def f(x)\n  return 1 if x\nend")[0].body[0]
        self.assertIsInstance(node, A.IfStmt)
        self.assertIsInstance(node.then_body[0], A.ReturnStmt)


class ParserExpressionTests(unittest.TestCase):
    def test_arithmetic_precedence(self):
        node = expr("1 + 2 * 3")
        self.assertEqual(node.op, "+")
        self.assertEqual(node.right.op, "*")
        node = expr("2 ** 3 ** 2")
        self.assertEqual(node.op, "**")
        self.assertEqual(node.right.op, "**")
        node = expr("(1 + 2) * 3")
        self.assertEqual(node.op, "*")
        self.assertEqual(node.left.op, "+")

    def test_unary_and_not(self):
        node = expr("-x")
        self.assertEqual(node.op, "-")
        node = expr("not a == b")
        self.assertEqual(node.op, "not")
        self.assertEqual(node.operand.op, "==")
        node = expr("not not a")
        self.assertEqual(node.operand.op, "not")
        # `!` binds tighter than comparison.
        node = expr("!a == b")
        self.assertEqual(node.op, "==")
        self.assertEqual(node.left.op, "!")
        # `not` is lower than `and`, higher than `or`.
        node = expr("not a and b or c")
        self.assertEqual(node.op, "or")
        self.assertEqual(node.left.op, "and")
        self.assertEqual(node.left.left.op, "not")

    def test_and_or_keywords_and_symbols(self):
        for src in ("a and b", "a && b", "a or b", "a || b"):
            node = expr(src)
            self.assertIsInstance(node, A.Binary)
        node = expr("a || b && c")
        self.assertEqual(node.op, "||")
        self.assertEqual(node.right.op, "&&")

    def test_comparison_range(self):
        node = expr("1 + 1 < 3")
        self.assertEqual(node.op, "<")
        self.assertEqual(node.left.op, "+")
        node = expr("1..3")
        self.assertIsInstance(node, A.RangeExpr)
        self.assertFalse(node.exclusive)
        node = expr("1...3")
        self.assertTrue(node.exclusive)

    def test_ternary(self):
        node = expr('a ? "x" : "y"')
        self.assertIsInstance(node, A.Ternary)
        self.assertEqual(node.condition.name, "a")
        node = expr('a ? b ? 1 : 2 : 3')
        self.assertIsInstance(node.then_expr, A.Ternary)

    def test_pipe_precedence(self):
        node = expr("a --> f")
        self.assertIsInstance(node, A.Pipe)
        self.assertEqual(node.op, "-->")
        node = expr("a || b --> f")
        self.assertIsInstance(node, A.Pipe)
        self.assertEqual(node.left.op, "||")
        node = expr("a --> f --> g")
        self.assertIsInstance(node, A.Pipe)
        self.assertIsInstance(node.left, A.Pipe)
        self.assertEqual(node.step.expr.name, "g")

    def test_pipe_modifiers(self):
        node = expr("x --> f {3}")
        self.assertEqual(node.step.repeat, 3)
        self.assertIsNone(node.step.condition)
        node = expr("x --> f if x > 0")
        self.assertIsNotNone(node.step.condition)
        node = expr("x --> f {2} if ok")
        self.assertEqual(node.step.repeat, 2)
        self.assertIsNotNone(node.step.condition)

    def test_coercion_and_assignment_pipe(self):
        node = expr("x ~~> f(_)")
        self.assertEqual(node.op, "~~>")
        self.assertEqual(len(node.step.expr.args), 1)
        node = expr("x -:> y: int")
        self.assertIsInstance(node, A.AssignPipe)
        self.assertEqual(node.name, "y")
        self.assertEqual(node.var_type, "int")
        self.assertFalse(node.is_instance)
        node = expr("x -:> @z")
        self.assertTrue(node.is_instance)
        self.assertEqual(node.name, "z")

    def test_literals_and_index(self):
        self.assertIsInstance(expr("[1, 2, 3]"), A.ArrayLit)
        self.assertIsInstance(expr("{a: 1, 'b' => 2}"), A.DictLit)
        node = expr("a[0]")
        self.assertIsInstance(node, A.Index)
        node = expr("a.b.c")
        self.assertIsInstance(node, A.PropertyAccess)
        self.assertIsInstance(node.receiver, A.PropertyAccess)
        node = expr("f(1, 2)")
        self.assertIsInstance(node, A.Call)
        self.assertEqual(len(node.args), 2)
        node = expr("obj.m(1)")
        self.assertIsInstance(node, A.MethodCall)

    def test_interpolation_expression(self):
        node = expr('"a #{1 + 2} b"')
        self.assertIsInstance(node, A.InterpolatedString)
        self.assertEqual(len(node.parts), 3)
        self.assertIsInstance(node.parts[1], A.Binary)

    def test_reference_expression(self):
        node = expr("&x")
        self.assertIsInstance(node, A.Unary)
        self.assertEqual(node.op, "&")
        self.assertFalse(node.mutable)
        with self.assertRaises(GGSyntaxError):
            parse("&(1 + 2)")
        node = expr("&arr[0]")
        self.assertIsInstance(node.operand, A.Index)
        node = expr("&mut arr[0]")
        self.assertIsInstance(node, A.Unary)
        self.assertEqual(node.op, "&")
        self.assertTrue(node.mutable)
        self.assertIsInstance(node.operand, A.Index)
        self.assertTrue(expr("&mut @value").mutable)
        self.assertTrue(expr("&mut self.value").mutable)

    def test_super_forms(self):
        node = expr("super")
        self.assertIsInstance(node, A.SuperExpr)
        self.assertIsNone(node.args)
        node = expr("super(1, 2)")
        self.assertEqual(len(node.args), 2)


class CommandCallTests(unittest.TestCase):
    def test_command_call_basic(self):
        node = stmts('puts "hi"')[0].expr
        self.assertIsInstance(node, A.Call)
        self.assertEqual(node.callee.name, "puts")
        self.assertEqual(len(node.args), 1)
        self.assertIsInstance(node.args[0], A.StringLit)

    def test_command_call_expression_args(self):
        node = stmts("puts x + 1")[0].expr
        self.assertIsInstance(node, A.Call)
        self.assertEqual(node.args[0].op, "+")
        node = stmts("puts [1, 2]")[0].expr
        self.assertIsInstance(node.args[0], A.ArrayLit)
        node = stmts("puts :sym")[0].expr
        self.assertIsInstance(node.args[0], A.SymbolLit)
        node = stmts("show x, y")[0].expr
        self.assertEqual(len(node.args), 2)

    def test_command_call_signed_numbers(self):
        for src, value in (("puts -1", -1), ("puts +2", 2)):
            node = stmts(src)[0].expr
            self.assertIsInstance(node, A.Call)
            self.assertIsInstance(node.args[0], A.Unary)
        node = stmts("puts -(2 ** 3)")[0].expr
        self.assertIsInstance(node, A.Call)
        self.assertIsInstance(node.args[0], A.Unary)
        node = stmts("puts -x")[0].expr
        self.assertIsInstance(node, A.Call)

    def test_command_call_gap_before_paren(self):
        node = stmts("puts (1 + 2) * 4")[0].expr
        self.assertIsInstance(node, A.Call)
        self.assertEqual(node.args[0].op, "*")
        node = stmts("puts(1 + 2)")[0].expr
        self.assertIsInstance(node, A.Call)
        self.assertEqual(node.args[0].op, "+")
        node = stmts("puts (1 + 2), 3")[0].expr
        self.assertEqual(len(node.args), 2)

    def test_subtraction_is_not_command_call(self):
        for src in ("x - 1", "x -1", "x - y"):
            node = stmts(src)[0].expr
            self.assertIsInstance(node, A.Binary)
            self.assertEqual(node.op, "-")

    def test_indexing_vs_array_argument(self):
        self.assertIsInstance(stmts("arr[0]")[0].expr, A.Index)
        node = stmts("puts arr[0]")[0].expr
        self.assertIsInstance(node, A.Call)
        self.assertIsInstance(node.args[0], A.Index)
        node = stmts("arr [0]")[0].expr
        self.assertIsInstance(node, A.Call)
        self.assertIsInstance(node.args[0], A.ArrayLit)

    def test_method_command_call(self):
        node = stmts("obj.m arg")[0].expr
        self.assertIsInstance(node, A.MethodCall)
        self.assertEqual(node.name, "m")
        self.assertEqual(len(node.args), 1)
        node = stmts("arr.push 4")[0].expr
        self.assertIsInstance(node, A.MethodCall)
        node = stmts("d.keys")[0].expr
        self.assertIsInstance(node, A.PropertyAccess)

    def test_command_call_with_braces(self):
        node = stmts('show {"a" => 1}')[0].expr
        self.assertIsInstance(node, A.Call)
        self.assertIsInstance(node.args[0], A.DictLit)
        # `{n}` after a pipe step is repetition, not an argument.
        node = stmts("x --> f {3}")[0].expr
        self.assertIsInstance(node, A.Pipe)
        self.assertEqual(node.step.repeat, 3)

    def test_command_call_not_confused_with_keywords(self):
        node = stmts("puts not false")[0].expr
        self.assertIsInstance(node, A.Call)
        self.assertEqual(node.args[0].op, "not")
        node = stmts("puts x if ok")[0]
        self.assertIsInstance(node, A.IfStmt)

    def test_callable_value_assignment_of_command_call(self):
        node = stmts("x = double 5")[0]
        self.assertIsInstance(node, A.Assign)
        self.assertIsInstance(node.value, A.Call)


class ParserErrorTests(unittest.TestCase):
    def test_syntax_error_has_location_and_caret(self):
        with self.assertRaises(GGSyntaxError) as cm:
            parse("x = 1\ny = = 2\n")
        err = cm.exception
        self.assertEqual(err.line, 2)
        self.assertGreaterEqual(err.col, 4)
        text = err.format("demo.gg")
        self.assertIn("demo.gg:2:", text)
        self.assertIn("^", text)

    def test_incomplete_inputs(self):
        incomplete = [
            "def f(x)\n  x\n",
            "if a\n  1\n",
            "while a\n  b\n",
            "class A\n  def f()\n  end\n",
            "begin\n  1\n",
            "case x\nwhen 1\n  2\n",
            "for x in [1, 2]\n  x\n",
            "loop do\n  break\n",
            "x = [1, 2\n",
            'x = "unterminated',
            "f(1, 2",
            "x = 1 +\n",
            "a --> f {\n",
            "x := ",
            "begin\n 1\nrescue => \n",
        ]
        for src in incomplete:
            with self.subTest(src=src):
                with self.assertRaises(IncompleteInputError):
                    parse(src)

    def test_void_declaration_parsed_but_checked_at_runtime(self):
        # `void` is syntactically a type; the interpreter rejects it in
        # declarations with a TypeError.
        node = stmts("x: void = nil")[0]
        self.assertEqual(node.var_type, "void")

    def test_missing_end_is_incomplete(self):
        with self.assertRaises(IncompleteInputError):
            parse("def f()\n  1\n")

    def test_extra_end_is_syntax_error(self):
        with self.assertRaises(GGSyntaxError):
            parse("end")

    def test_unterminated_interpolation_is_incomplete(self):
        with self.assertRaises(IncompleteInputError):
            parse('"value: #{1 + 2"')

    def test_bad_rescue_header(self):
        with self.assertRaises(GGSyntaxError):
            parse("begin\n  1\nrescue 42\n  2\nend")

    def test_parser_expression_only_helper(self):
        node = parse_expression_only("1 + 2")
        self.assertEqual(node.op, "+")
        with self.assertRaises(GGSyntaxError):
            parse_expression_only("1 + 2\n3")


if __name__ == "__main__":
    unittest.main()
