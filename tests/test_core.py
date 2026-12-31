"""Interpreter tests for literals, variables, types and operators."""

from __future__ import annotations

import unittest

from tests.helpers import run, run_error


class LiteralAndOperatorTests(unittest.TestCase):
    def test_arithmetic(self):
        out, code = run("""
puts 1 + 2 * 3
puts (1 + 2) * 3
puts 7 / 2
puts 7.0 / 2
puts 7 % 3
puts 2 ** 10
puts -2 ** 2
puts -(2 ** 2)
puts 10 - 2 - 3
puts 1.5 + 2
""")
        self.assertEqual(out, "7\n9\n3\n3.5\n1\n1024\n-4\n-4\n5\n3.5\n")
        self.assertEqual(code, 0)

    def test_unary_and_comparison(self):
        out, _ = run("""
puts -5
puts +5
puts !true
puts !false
puts !nil
puts !0
puts 1 < 2
puts 2 <= 2
puts 3 > 4
puts 4 >= 4
puts 1 == 1.0
puts true == 1
puts "a" < "b"
puts :a < :b
puts nil == nil
puts 1 != 2
""")
        self.assertEqual(out, (
            "-5\n5\nfalse\ntrue\ntrue\nfalse\ntrue\ntrue\nfalse\ntrue\n"
            "true\nfalse\ntrue\ntrue\ntrue\ntrue\n"
        ))

    def test_not_and_logic(self):
        out, _ = run("""
puts not false
puts not true
puts not 1 == 2
puts not (1 == 1)
puts 1 == 1 && 2 == 2
puts 1 == 2 || 2 == 2
puts false and true
puts true or false
puts false || "fallback"
puts "first" || "second"
puts "first" && "second"
puts false && "never"
puts nil || 0
puts 0 || 5
puts "" || "empty is truthy"
puts [] || "list is truthy"
puts {} || "dict is truthy"
""")
        self.assertEqual(out, (
            "true\nfalse\ntrue\nfalse\n"
            "true\ntrue\nfalse\ntrue\nfallback\nfirst\nsecond\nfalse\n"
            "0\n0\n\n{}\n"
        ))

    def test_short_circuit_does_not_evaluate_rhs(self):
        out, _ = run("""
x = 0
false && (x = 1)
puts x
true || (x = 2)
puts x
true && (x = 3)
puts x
false || (x = 4)
puts x
""")
        self.assertEqual(out, "0\n0\n3\n4\n")

    def test_truthiness_of_zero_and_containers(self):
        out, _ = run("""
if 0
  puts "zero truthy"
end
if ""
  puts "empty str truthy"
end
if []
  puts "empty list truthy"
end
if {}
  puts "empty dict truthy"
end
if nil
  puts "nil truthy"
else
  puts "nil falsey"
end
if false
  puts "false truthy"
else
  puts "false falsey"
end
""")
        self.assertEqual(out, (
            "zero truthy\nempty str truthy\nempty list truthy\n"
            "empty dict truthy\nnil falsey\nfalse falsey\n"
        ))

    def test_string_operations(self):
        out, _ = run(r'''
puts "a" + "b"
puts "ab" * 3
puts 3 * "ab"
puts "a\nb\t\"c\"\\"
puts 'it\'s \\ ok'
puts "x #{1 + 2} y #{"in #{3 * 4}"} z"
puts "value: #{nil} / #{true} / #{[1, 2]}"
puts ""
''')
        self.assertEqual(out, (
            "ab\nababab\nababab\n"
            'a\nb\t"c"\\\n'  # literal characters in runtime string
            "it's \\ ok\n"
            "x 3 y in 12 z\n"
            "value:  / true / [1, 2]\n\n"
        ))

    def test_string_literal_backslashes(self):
        # Verify actual characters without escaping confusion.
        out, _ = run(r'puts "a\nb"')
        self.assertEqual(out, "a\nb\n")
        out, _ = run(r"puts 'a\nb'")
        self.assertEqual(out, "a\\nb\n")
        out, _ = run(r'puts "a\tb"')
        self.assertEqual(out, "a\tb\n")

    def test_list_dict_literals_and_inspect(self):
        out, _ = run("""
p [1, "two", :three, nil, true]
p {"a" => 1, :b => 2}
p []
p {}
p 1..3
p 1...3
""")
        self.assertEqual(out, (
            '[1, "two", :three, nil, true]\n'
            '{"a" => 1, :b => 2}\n'
            "[]\n{}\n1..3\n1...3\n"
        ))

    def test_collection_equality(self):
        out, _ = run("""
puts [1, 2] == [1, 2]
puts [1, 2] == [2, 1]
puts {"a" => 1} == {"a" => 1}
puts {"a" => 1} == {"a" => 2}
puts 1..3 == 1..3
puts :a == :a
""")
        self.assertEqual(out, "true\nfalse\ntrue\nfalse\ntrue\ntrue\n")

    def test_type_errors_for_operators(self):
        cases = [
            ('1 + "a"', "TypeError"),
            ('"a" - "b"', "TypeError"),
            ("[1] + 1", "TypeError"),
            ('"a" * "b"', "TypeError"),
            ("[1] * -1", "ValueError"),
            ('"a" * -1', "ValueError"),
            ("1 / 0", "ZeroDivisionError"),
            ("1 % 0", "ZeroDivisionError"),
            ("1.0 / 0", "ZeroDivisionError"),
            ("-(true)", "TypeError"),
            ("+nil", "TypeError"),
            ("1 < \"a\"", "TypeError"),
        ]
        for source, expected in cases:
            with self.subTest(source=source):
                err = run_error(source)
                self.assertEqual(err.type_name, expected)

    def test_zero_negative_power(self):
        err = run_error("0 ** -1")
        self.assertEqual(err.type_name, "ZeroDivisionError")


class VariableAndTypeTests(unittest.TestCase):
    def test_plain_assignment_creates_dynamic_variable(self):
        out, _ = run("""
x = 1
puts x
x = "now a string"
puts x
""")
        self.assertEqual(out, "1\nnow a string\n")

    def test_typed_declaration(self):
        out, _ = run("""
x: int = 5
puts x
x = 6
puts x
s: str = "hi"
puts s
""")
        self.assertEqual(out, "5\n6\nhi\n")

    def test_typed_declaration_checks_value(self):
        err = run_error('x: int = "no"')
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("int", err.message)
        self.assertEqual(err.line, 1)

    def test_typed_assignment_checks_later_values(self):
        err = run_error("x: int = 5\nx = 2.5\n")
        self.assertEqual(err.type_name, "TypeError")
        self.assertEqual(err.line, 2)

        err = run_error('x: str = "a"\nx = nil\n')
        self.assertEqual(err.type_name, "TypeError")

    def test_declared_without_value_is_uninitialized_until_assigned(self):
        out, _ = run("""
x: int
begin
  puts x
rescue NameError => e
  puts "uninit"
end
x = 3
puts x
""")
        self.assertEqual(out, "uninit\n3\n")

        err = run_error("x: int\nputs x\n")
        self.assertEqual(err.type_name, "NameError")
        self.assertIn("never assigned", err.message)

    def test_inferred_declaration_locks_type(self):
        out, _ = run("x := 10\nputs x\nx = 11\nputs x\n")
        self.assertEqual(out, "10\n11\n")
        err = run_error('x := 10\nx = "s"\n')
        self.assertEqual(err.type_name, "TypeError")
        err = run_error('x := [1, 2]\nx = {"a" => 1}\n')
        self.assertEqual(err.type_name, "TypeError")

    def test_redeclaration_keeps_type_and_rejects_change(self):
        err = run_error('x: int = 1\nx: str = "a"\n')
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("redeclare", err.message)
        # Redeclaring with the same type is allowed and assigns.
        out, _ = run("x: int = 1\nx: int = 2\nputs x\n")
        self.assertEqual(out, "2\n")

    def test_redeclaration_without_value_errors(self):
        err = run_error("x: int = 1\nx: int\n")
        self.assertEqual(err.type_name, "TypeError")

    def test_constants_are_immutable(self):
        for src in (
            "const K = 1\nK = 2\n",
            "const K = 1\nK += 1\n",
            "CONST = 1\nCONST = 2\n",
            "const K: int = 1\nK = 2\n",
            "const K := 1\nK = 2\n",
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, "ConstError")

    def test_constant_redeclaration_rejected(self):
        for src in ("const K = 1\nconst K = 2\n", "K = 1\nK = 2\n",
                    "const K = 1\nK = 1\n"):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, "ConstError")

    def test_constants_require_value(self):
        from gglang.errors import GGSyntaxError
        from gglang.parser import parse
        with self.assertRaises(GGSyntaxError):
            parse("const K: int")
        with self.assertRaises(GGSyntaxError):
            parse("const K")

    def test_typed_constant_checks_type(self):
        err = run_error('const K: int = "s"')
        self.assertEqual(err.type_name, "TypeError")

    def test_uppercase_instance_and_local_names(self):
        out, _ = run("""
class A
  def initialize()
    @VALUE = 5
  end
  def value()
    @VALUE
  end
end
a = A.new
puts a.value
puts a.VALUE
""")
        self.assertEqual(out, "5\n5\n")
        err = run_error("""
class A
  def initialize()
    @VALUE = 5
  end
  def bump()
    @VALUE += 1
  end
end
A.new.bump()
""")
        self.assertEqual(err.type_name, "ConstError")

    def test_type_aliases(self):
        out, _ = run("""
a: integer = 1
b: string = "s"
c: boolean = true
d: array = [1]
e: hash = {"a" => 1}
f: hash = {"a" => 1}
g: number = 1.5
h: any = nil
puts [a, b, c, d, e, f, g, h].length
""")
        self.assertEqual(out, "8\n")

    def test_void_cannot_declare(self):
        for src in ("x: void = nil\n", "def f(x: void)\nend\n",
                    "class A\n  def f()\n    @x: void = nil\n  end\nend\nA.new.f\n"):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, "TypeError")
                self.assertIn("void", err.message)

    def test_bool_is_not_int(self):
        for src in (
            "x: int = true\n",
            "x: bool = 1\n",
            "x: float = 1\n",
            'def f(x: int)\n  x\nend\nf(true)\n',
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, "TypeError")

    def test_nil_type_only_accepts_nil(self):
        out, _ = run("x: nil = nil\nputs x == nil\n")
        self.assertEqual(out, "true\n")
        err = run_error("x: nil = 0\n")
        self.assertEqual(err.type_name, "TypeError")

    def test_unknown_type_name_rejected_by_value(self):
        # A class name is a valid type; unknown names match no value.
        err = run_error("x: Missing = 1\n")
        self.assertEqual(err.type_name, "TypeError")

    def test_compound_assignments(self):
        out, _ = run("""
x = 10
x += 5
puts x
x -= 3
puts x
x *= 2
puts x
x /= 4
puts x
x %= 4
puts x
x **= 3
puts x
""")
        self.assertEqual(out, "15\n12\n24\n6\n2\n8\n")

    def test_logical_compound_assignments(self):
        out, _ = run("""
a = true
a &&= 5
puts a
b = false
b ||= "fallback"
puts b
c = true
c ||= "not used"
puts c
d = false
d &&= "not used"
puts d
""")
        self.assertEqual(out, "5\nfallback\ntrue\nfalse\n")

    def test_logical_assign_on_undefined(self):
        out, _ = run("""
missing &&= 5
puts missing == nil
other ||= 7
puts other
""")
        self.assertEqual(out, "true\n7\n")

    def test_const_through_compound_assignment_rejected(self):
        err = run_error("const K = 1\nK += 1\n")
        self.assertEqual(err.type_name, "ConstError")

    def test_undefined_variable(self):
        err = run_error("puts nope\n")
        self.assertEqual(err.type_name, "NameError")
        self.assertEqual(err.line, 1)


class LiteralEdgeTests(unittest.TestCase):
    def test_numeric_underscores_and_bases(self):
        out, _ = run("""puts 1_000
puts 0xFF
puts 0b1010
puts 0o17
puts 1e3
puts 2.5e-2
""")
        self.assertEqual(out, "1000\n255\n10\n15\n1000.0\n0.025\n")

    def test_zero_at_end_of_program(self):
        out, _ = run("x = 0")
        self.assertEqual(out, "")
        out, _ = run("puts 0")
        self.assertEqual(out, "0\n")

    def test_symbol_methods_and_equality(self):
        out, _ = run("""
s = :hello
puts s
puts s.name
puts s.to_sym == :hello
puts s.inspect
puts s.to_s
p s
""")
        self.assertEqual(out, "hello\nhello\ntrue\n:hello\nhello\n:hello\n")

    def test_ranges(self):
        out, _ = run("""
puts (1..4).to_list
puts (1...4).to_list
puts (1..4).length
puts (1..4).first
puts (1..4).last
puts (1..4).include?(3)
puts (1..4).include?(5)
puts (4..1).to_list
puts (1...1).to_list
p 1..3
puts (1..3).sum
puts (1..3).join("-")
""")
        self.assertEqual(out, (
            "1\n2\n3\n4\n"
            "1\n2\n3\n"
            "4\n1\n4\ntrue\nfalse\n"
            "4\n3\n2\n1\n"
            "1..3\n6\n1-2-3\n"
        ))

    def test_range_bounds_must_be_int(self):
        err = run_error("1.5..3")
        self.assertEqual(err.type_name, "TypeError")

    def test_range_builtin_returns_list(self):
        out, _ = run("""
p range(4)
p range(1, 4)
p range(1, 6, 2)
""")
        self.assertEqual(out, "[0, 1, 2, 3]\n[1, 2, 3]\n[1, 3, 5]\n")

    def test_ternary(self):
        out, _ = run("""
puts(true ? "a" : "b")
puts(false ? "a" : "b")
puts((1 < 2 ? 10 : 20) + 1)
x = false ? 1 : 2
puts x
""")
        self.assertEqual(out, "a\nb\n11\n2\n")


if __name__ == "__main__":
    unittest.main()
