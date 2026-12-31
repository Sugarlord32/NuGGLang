"""Interpreter tests for pipeline operators, assignment pipes and references."""

from __future__ import annotations

import unittest

from tests.helpers import run, run_error


class PipeTests(unittest.TestCase):
    def test_basic_pipe_calls_function(self):
        out, _ = run("""
def double(x)
  x * 2
end
def inc(x)
  x + 1
end
puts 3 --> double
puts 3 --> double --> inc
puts 3 --> inc --> double
""")
        self.assertEqual(out, "6\n7\n8\n")

    def test_pipe_with_explicit_call(self):
        out, _ = run("""
def add(a, b)
  a + b
end
puts 10 --> add(_, 5)
puts 10 --> add(5, _)
# A call without `_` is evaluated independently; the piped value is ignored.
puts 10 --> add(5, 3)
""")
        self.assertEqual(out, "15\n15\n8\n")

    def test_pipe_method_requires_placeholder_for_explicit_call(self):
        err = run_error("""
class Calc
  def add(x)
    x + 1
  end
end
5 --> Calc.new.add()
""")
        self.assertEqual(err.type_name, "ArgumentError")

    def test_pipe_to_method(self):
        out, _ = run("""
def double(x)
  x * 2
end
class Calc
  def initialize(base)
    @base = base
  end
  def add(x)
    @base + x
  end
  def scale(fn, x)
    @base + fn(x)
  end
end
c = Calc.new(100)
puts 5 --> c.add
puts 5 --> c.add(_)
puts 5 --> c.scale(double, _)
""")
        self.assertEqual(out, "105\n105\n110\n")

    def test_pipe_to_lambda_like_function_value(self):
        out, _ = run("""
def make_adder(n)
  def inner(x)
    x + n
  end
  inner
end
add3 = make_adder(3)
puts 4 --> add3
puts 4 --> add3 --> add3
""")
        self.assertEqual(out, "7\n10\n")

    def test_pipe_with_builtin(self):
        out, _ = run("""
puts -5 --> abs
puts [3, 1, 2] --> sorted
puts "abc" --> len
puts [1, 2, 3] --> sum
puts "hi" --> to_str
puts 7 --> to_str
puts "yo" --> to_s
puts 8 --> to_s
""")
        self.assertEqual(out, "5\n1\n2\n3\n3\n6\nhi\n7\nyo\n8\n")

    def test_pipe_precedence(self):
        out, _ = run("""
def tag(x)
  "[" + x + "]"
end
puts "a" + "b" --> tag
puts false || "x" --> tag
puts true ? "yes" --> tag : "no"
""")
        self.assertEqual(out, "[ab]\n[x]\n[yes]\n")

    def test_pipe_condition_modifier(self):
        out, _ = run("""
def double(x)
  x * 2
end
puts 3 --> double if true
puts 3 --> double if false
puts 3 --> double if 0
puts 3 --> double if nil
""")
        self.assertEqual(out, "6\n3\n6\n3\n")

    def test_pipe_condition_sees_underscore(self):
        out, _ = run("""
def double(x)
  x * 2
end
puts 3 --> double if _ > 2
puts 1 --> double if _ > 2
""")
        self.assertEqual(out, "6\n1\n")

    def test_pipe_repetition(self):
        out, _ = run("""
def inc(x)
  x + 1
end
def add_b(x)
  x + "b"
end
puts 0 --> inc {5}
puts 1 --> inc {0}
puts "a" --> add_b {3}
""")
        self.assertEqual(out, "5\n1\nabbb\n")

    def test_pipe_repeat_and_condition_combined(self):
        out, _ = run("""
def inc(x)
  x + 1
end
puts 0 --> inc {3} if true
puts 0 --> inc {3} if false
puts 0 --> inc if false
""")
        self.assertEqual(out, "3\n0\n0\n")

    def test_pipe_repeat_requires_integer_literal(self):
        from gglang.errors import GGSyntaxError
        from gglang.parser import parse
        with self.assertRaises(GGSyntaxError):
            parse("""
def inc(x)
  x + 1
end
0 --> inc {"a"}
""")

    def test_pipe_to_plain_expression_evaluates_expression(self):
        out, _ = run("""
puts 5 --> 10
puts 5 --> 10 + 2
""")
        self.assertEqual(out, "10\n12\n")

    def test_pipe_placeholder_positions(self):
        out, _ = run("""
def f(a, b)
  a - b
end
puts 10 --> f(3, _)
puts 10 --> f(_, 3)
""")
        self.assertEqual(out, "-7\n7\n")

    def test_assignment_pipe_typed(self):
        out, _ = run("""
5 -:> x: int
puts x
x -:> y
puts y
""")
        self.assertEqual(out, "5\n5\n")

    def test_assignment_pipe_checks_type(self):
        err = run_error('"s" -:> x: int\n')
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("int", err.message)

    def test_assignment_pipe_infers_lock_via_typed_decl(self):
        err = run_error("5 -:> x: int\nx = \"s\"\n")
        self.assertEqual(err.type_name, "TypeError")

    def test_assignment_pipe_const_rejects_redeclare(self):
        out, _ = run("5 -:> CONST\nputs CONST\n")
        self.assertEqual(out, "5\n")
        err = run_error("5 -:> CONST\n6 -:> CONST\n")
        self.assertEqual(err.type_name, "ConstError")

    def test_assignment_pipe_to_ivar(self):
        out, _ = run("""
class Box
  def initialize()
    7 -:> @v: int
  end
  def v()
    @v
  end
end
b = Box.new
puts b.v
puts b.v
""")
        self.assertEqual(out, "7\n7\n")
        err = run_error("""
class Box
  def initialize()
    "bad" -:> @v: int
  end
end
Box.new
""")
        self.assertEqual(err.type_name, "TypeError")

    def test_assignment_pipe_inside_method_typed_ivar_locks(self):
        err = run_error("""
class Box
  def initialize()
    7 -:> @v: int
  end
  def set()
    @v = "bad"
  end
end
Box.new.set
""")
        self.assertEqual(err.type_name, "TypeError")

    def test_coercion_pipe_user_function(self):
        out, _ = run("""
def need_str(s: str) -> str
  s
end
def need_int(i: int) -> int
  i
end
def need_float(f: float) -> float
  f
end
def need_bool(b: bool) -> bool
  b
end
def add(a: int, b: int) -> int
  a + b
end
puts 5 ~~> need_str
puts "42" ~~> need_int
puts "3.5" ~~> need_float
puts 7 ~~> need_float
puts 1 ~~> need_bool
puts "yes" ~~> need_bool
puts nil ~~> need_bool
puts "12" ~~> add(_, 30)
puts "12" ~~> add(30, _)
""")
        self.assertEqual(out, (
            "5\n42\n3.5\n7.0\ntrue\ntrue\nfalse\n42\n42\n"
        ))

    def test_coercion_pipe_collections(self):
        out, _ = run("""
def need_list(l: list) -> list
  l
end
def need_dict(d: dict) -> dict
  d
end
def need_sym(s: symbol) -> symbol
  s
end
def need_range(r: range) -> range
  r
end
p "abc" ~~> need_list
p [[1, 2], [3, 4]] ~~> need_dict
p "sym" ~~> need_sym
p [1, 4] ~~> need_range
""")
        self.assertEqual(out, (
            '["a", "b", "c"]\n'
            '{1 => 2, 3 => 4}\n'
            ":sym\n"
            "1..4\n"
        ))

    def test_coercion_pipe_failure_raises_coercion_error(self):
        err = run_error("""
def need_int(i: int) -> int
  i
end
"abc" ~~> need_int
""")
        self.assertEqual(err.type_name, "CoercionError")

    def test_coercion_pipe_failure_is_rescuable_as_type_error(self):
        out, _ = run("""
def need_int(i: int) -> int
  i
end
begin
  "abc" ~~> need_int
rescue TypeError => e
  puts e.type
  puts e.type == "CoercionError"
  puts e.is_a?("CoercionError")
  puts e.is_a?("TypeError")
end
""")
        self.assertEqual(out, "CoercionError\ntrue\ntrue\ntrue\n")

    def test_coercion_pipe_user_class(self):
        out, _ = run("""
class Point
  def initialize(x: int)
    @x = x
  end
  def x()
    @x
  end
end
def show(p: Point) -> str
  "x=" + p.x.to_s
end
p = Point.new(3)
puts p ~~> show
begin
  "5" ~~> show
rescue CoercionError => e
  puts e.message
end
""")
        self.assertEqual(out, (
            "x=3\n"
            "cannot coerce value of type 'str' to 'Point': "
            "argument 'x' of 'initialize' expects 'int', got 'str'\n"
        ))

    def test_coercion_pipe_method_parameters(self):
        out, _ = run("""
class Adder
  def add(a: int, b: int) -> int
    a + b
  end
end
a = Adder.new
puts "5" ~~> a.add(_, 10)
puts "5" ~~> a.add(10, _)
""")
        self.assertEqual(out, "15\n15\n")

    def test_coercion_pipe_does_not_mutate_source_value(self):
        out, _ = run("""
def need_str(s: str) -> str
  s
end
x = 5
y = x ~~> need_str
puts type(x)
puts type(y)
puts x
puts y
""")
        self.assertEqual(out, "int\nstr\n5\n5\n")

    def test_standard_pipe_does_not_coerce(self):
        err = run_error("""
def need_int(i: int) -> int
  i
end
"5" --> need_int
""")
        self.assertEqual(err.type_name, "TypeError")

    def test_coercion_pipe_builtin_rhs_evaluates_normally(self):
        out, _ = run("""
puts ("  hi  ") ~~> _.strip()
puts -3 ~~> abs
puts "5" ~~> int
puts 5 ~~> str
""")
        self.assertEqual(out, "hi\n3\n5\n5\n")

    def test_coercion_pipe_default_arguments(self):
        out, _ = run("""
def greet(name: str, greeting: str = "Hi") -> str
  greeting + " " + name
end
puts 42 ~~> greet
puts 42 ~~> greet(_, "Hello")
puts 42 ~~> greet("Hey", _)
""")
        self.assertEqual(out, "Hi 42\nHello 42\n42 Hey\n")

    def test_pipe_no_mutation_of_callable_args(self):
        out, _ = run("""
def pair(a, b)
  [a, b]
end
p 5 --> pair(6, _)
p 5 --> pair(_, 6)
""")
        self.assertEqual(out, "[6, 5]\n[5, 6]\n")


class ReferenceTests(unittest.TestCase):
    def test_immutable_reference_to_local_is_read_only(self):
        out, _ = run("""
x = 10
r = &x
puts r.value
puts r.get()
puts r.mutable?
puts r.immutable?
begin
  r.value = 20
rescue ConstError => e
  puts e.type
end
puts x
begin
  r.set(30)
rescue ConstError => e
  puts e.type
end
puts x
""")
        self.assertEqual(out, (
            "10\n10\nfalse\ntrue\nConstError\n10\nConstError\n10\n"
        ))

    def test_mutable_reference_to_local_writes(self):
        out, _ = run("""
x = 10
r = &mut x
puts r.mutable?
puts r.immutable?
r.value = 20
puts x
puts r.get()
r.set(30)
puts x
puts r.value
""")
        self.assertEqual(out, "true\nfalse\n20\n20\n30\n30\n")

    def test_mutable_reference_argument_aliases(self):
        out, _ = run("""
def bump(r: &mut int)
  r = r + 1
end
v = 10
bump(&mut v)
bump(&mut v)
puts v
""")
        self.assertEqual(out, "12\n")

    def test_immutable_reference_argument_is_read_only(self):
        out, _ = run("""
def peek(r: &int)
  puts r
  begin
    r = r + 1
  rescue ConstError => e
    puts e.type
  end
end
v = 5
peek(&v)
peek(&mut v)
puts v
""")
        self.assertEqual(out, "5\nConstError\n5\nConstError\n5\n")

    def test_untyped_mutable_reference_argument(self):
        out, _ = run("""
def set(r: &mut any)
  r = "changed"
end
s = "orig"
set(&mut s)
puts s
""")
        self.assertEqual(out, "changed\n")

    def test_reference_argument_requires_reference(self):
        for sig in ("&int", "&mut int"):
            with self.subTest(sig=sig):
                err = run_error(f"""
def bump(r: {sig})
  r
end
v = 1
bump(v)
""")
                self.assertEqual(err.type_name, "TypeError")
                self.assertIn("reference", err.message)

    def test_mutable_reference_argument_requires_mutable_reference(self):
        err = run_error("""
def bump(r: &mut int)
  r = r + 1
end
v = 1
bump(&v)
""")
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("mutable reference", err.message)
        self.assertIn("immutable", err.message)

    def test_reference_argument_target_type_checked(self):
        for sig, call in (("&int", "bump(&s)"), ("&mut int", "bump(&mut s)")):
            with self.subTest(sig=sig):
                err = run_error(f"""
def bump(r: {sig})
  r
end
s = "str"
{call}
""")
                self.assertEqual(err.type_name, "TypeError")
                self.assertIn("int", err.message)

    def test_reference_argument_writes_type_checked(self):
        err = run_error("""
def corrupt(r: &mut int)
  r = "oops"
end
v = 1
corrupt(&mut v)
""")
        self.assertEqual(err.type_name, "TypeError")

    def test_reference_to_typed_variable_checks_type(self):
        out, _ = run("""
x: int = 5
r = &mut x
begin
  r.value = "bad"
rescue TypeError => e
  puts "blocked"
end
r.value = 9
puts x
""")
        self.assertEqual(out, "blocked\n9\n")

    def test_immutable_reference_to_constant_reads_but_never_writes(self):
        out, _ = run("""
def read(r: &int)
  r + 1
end
const K = 1
r = &K
puts r.value
puts read(&K)
puts r.mutable?
begin
  r.value = 2
rescue ConstError => e
  puts e.type
end
begin
  r.set(3)
rescue ConstError => e
  puts e.type
end
puts K
""")
        self.assertEqual(out, "1\n2\nfalse\nConstError\nConstError\n1\n")

    def test_mutable_reference_to_constant_rejected(self):
        err = run_error("""
const K = 1
r = &mut K
""")
        self.assertEqual(err.type_name, "ConstError")

        err = run_error("""
def f(r: &mut int)
  r = 2
end
K = 5
f(&K)
""")
        self.assertEqual(err.type_name, "TypeError")

        err = run_error("""
def f(r: &mut int)
  r = 2
end
const K = 5
f(&mut K)
""")
        self.assertEqual(err.type_name, "ConstError")

    def test_reference_to_uninitialized_rejected(self):
        err = run_error("""
x: int
r = &x
""")
        self.assertEqual(err.type_name, "NameError")

    def test_reference_to_non_lvalue_is_syntax_error(self):
        from gglang.errors import GGSyntaxError
        from gglang.parser import parse
        for src in ("&(1 + 2)", "&f()", "&1", '&"s"',
                    "&mut (1 + 2)", "&mut f()", "&mut 1"):
            with self.subTest(src=src):
                with self.assertRaises(GGSyntaxError):
                    parse(src)

    def test_reference_to_list_index(self):
        out, _ = run("""
arr = [1, 2, 3]
r = &mut arr[1]
r.value = 20
puts arr
r.value += 5
puts arr
""")
        self.assertEqual(out, "1\n20\n3\n1\n25\n3\n")

    def test_reference_to_dict_index(self):
        out, _ = run("""
d = {"a" => 1}
r = &mut d["a"]
r.value = 42
puts d["a"]
r.value += 1
puts d["a"]
""")
        self.assertEqual(out, "42\n43\n")

    def test_string_index_reference_is_immutable(self):
        out, _ = run('s = "abc"\nr = &s[0]\nputs r.value\nputs r.mutable?\n')
        self.assertEqual(out, "a\nfalse\n")
        err = run_error('s = "abc"\nr = &mut s[0]\n')
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("immutable", err.message)
        err = run_error('s = "abc"\nr = &s[0]\nr.value = "z"\n')
        self.assertEqual(err.type_name, "ConstError")

    def test_reference_to_ivar(self):
        out, _ = run("""
class Holder
  def initialize()
    @x = 1
  end
  def immutable_ref()
    &@x
  end
  def mutable_ref()
    &mut @x
  end
  def x()
    @x
  end
end
h = Holder.new
ri = h.immutable_ref()
puts ri.value
begin
  ri.value = 4
rescue ConstError => e
  puts e.type
end
puts h.x
rm = h.mutable_ref()
rm.value = 8
puts h.x
puts h.x
""")
        self.assertEqual(out, "1\nConstError\n1\n8\n8\n")

    def test_reference_to_property(self):
        out, _ = run("""
class Box
  def initialize(v: int)
    @v: int = v
  end
  def v() -> int
    @v
  end
end
b = Box.new(5)
ri = &b.v
puts ri.value
puts ri.mutable?
begin
  ri.value = 6
rescue ConstError => e
  puts e.type
end
puts b.v
rm = &mut b.v
puts rm.mutable?
rm.value = 9
puts b.v
""")
        self.assertEqual(out, "5\nfalse\nConstError\n5\ntrue\n9\n")

    def test_reference_aliasing_through_ref_parameter(self):
        out, _ = run("""
def alias_test(a: &mut int)
  b = &mut a
  b.value = 99
end
q = 1
alias_test(&mut q)
puts q
""")
        self.assertEqual(out, "99\n")

    def test_immutable_ref_parameter_cannot_be_reborrowed_mutably(self):
        err = run_error("""
def alias_mut(a: &int)
  b = &mut a
end
q = 1
alias_mut(&q)
""")
        self.assertEqual(err.type_name, "ConstError")

    def test_reference_passed_through_to_another_function(self):
        out, _ = run("""
def inc(r: &mut int)
  r += 1
end
def twice(r: &mut int)
  inc(&mut r)
  inc(&mut r)
end
x = 0
twice(&mut x)
puts x
""")
        self.assertEqual(out, "2\n")

    def test_reference_compound_assignments(self):
        out, _ = run("""
x = 2
r = &mut x
r.value += 3
puts x
r.value *= 4
puts x
r.value -= 2
puts x
r.value /= 3
puts x
""")
        self.assertEqual(out, "5\n20\n18\n6\n")

    def test_reference_equality_and_type(self):
        out, _ = run("""
x = 1
r = &x
puts r.type
puts r.is_a?("ref")
puts r == r
puts r == &x
puts r.nil?
puts type(r)
""")
        self.assertEqual(out, "ref\ntrue\ntrue\nfalse\nfalse\nref\n")

    def test_reference_builtin_method_arity(self):
        err = run_error("x = 1\nr = &x\nr.get(1)\n")
        self.assertEqual(err.type_name, "ArgumentError")
        err = run_error("x = 1\nr = &x\nr.set()\n")
        self.assertEqual(err.type_name, "ArgumentError")
        err = run_error("x = 1\nr = &x\nr.nope\n")
        self.assertEqual(err.type_name, "NoMethodError")


if __name__ == "__main__":
    unittest.main()
