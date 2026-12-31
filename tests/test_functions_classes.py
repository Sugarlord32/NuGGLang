"""Interpreter tests for functions, closures, classes and objects."""

from __future__ import annotations

import unittest

from tests.helpers import run, run_error


class FunctionTests(unittest.TestCase):
    def test_definition_and_implicit_return(self):
        out, _ = run("""
def add(a, b)
  a + b
end
def last_expr()
  x = 5
  x * 2
end
def empty()
end
puts add(2, 3)
puts last_expr()
puts empty() == nil
""")
        self.assertEqual(out, "5\n10\ntrue\n")

    def test_explicit_return(self):
        out, _ = run("""
def classify(n)
  if n < 0
    return "neg"
  end
  return "nonneg" if n == 0
  "pos"
end
puts classify(-1)
puts classify(0)
puts classify(2)
""")
        self.assertEqual(out, "neg\nnonneg\npos\n")

    def test_recursion(self):
        out, _ = run("""
def fact(n: int) -> int
  if n <= 1
    1
  else
    n * fact(n - 1)
  end
end
def fib(n: int) -> int
  return n if n < 2
  fib(n - 1) + fib(n - 2)
end
puts fact(6)
puts fib(10)
""")
        self.assertEqual(out, "720\n55\n")

    def test_default_arguments(self):
        out, _ = run("""
def greet(name, greeting = "Hello", punctuation = "!")
  greeting + ", " + name + punctuation
end
puts greet("Ada")
puts greet("Bob", "Hi")
puts greet("Cy", "Yo", "?")
""")
        self.assertEqual(out, "Hello, Ada!\nHi, Bob!\nYo, Cy?\n")

    def test_default_expressions_evaluated_per_call(self):
        out, _ = run("""
def append_to(x, items = [])
  items.push(x)
  items
end
a = append_to(1)
b = append_to(2)
p a
p b
""")
        self.assertEqual(out, "[1]\n[2]\n")

    def test_default_can_reference_earlier_parameter(self):
        out, _ = run("""
def f(a, b = a + 1)
  [a, b]
end
p f(5)
p f(5, 10)
""")
        self.assertEqual(out, "[5, 6]\n[5, 10]\n")

    def test_argument_count_errors(self):
        for src, expected in (
            ("def f(a, b)\nend\nf(1)\n", "ArgumentError"),
            ("def f(a)\nend\nf(1, 2)\n", "ArgumentError"),
            ("def f(a, b = 1)\nend\nf()\n", "ArgumentError"),
            ("def f(a)\nend\nf(1, 2, 3)\n", "ArgumentError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_parameter_type_checking(self):
        err = run_error('def f(x: int)\n x\nend\nf("s")\n')
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("expects 'int'", err.message)
        self.assertIn("got 'str'", err.message)

    def test_return_type_checking(self):
        err = run_error('def f() -> int\n "s"\nend\nf()\n')
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("should return 'int'", err.message)

    def test_void_function(self):
        out, _ = run("""
def noop() -> void
  return
end
puts noop() == nil
def fallthrough() -> void
  1 + 2
end
""")
        self.assertEqual(out, "true\n")
        err = run_error("def bad() -> void\n return 3\nend\nbad()\n")
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("void", err.message)

    def test_void_function_implicit_result_is_discarded(self):
        out, _ = run("""
def f() -> void
  5
end
puts f() == nil
""")
        self.assertEqual(out, "true\n")

    def test_nested_functions_and_closures(self):
        out, _ = run("""
def make_counter(start)
  count = start
  def inc(step = 1)
    count += step
    count
  end
  inc
end
c1 = make_counter(0)
c2 = make_counter(10)
puts c1()
puts c1()
puts c1(5)
puts c2()
puts c1()
""")
        self.assertEqual(out, "1\n2\n7\n11\n8\n")

    def test_function_values_and_call_method(self):
        out, _ = run("""
def double(x)
  x * 2
end
f = double
puts f(4)
puts f.call(5)
def apply(fn, value)
  fn(value)
end
puts apply(double, 6)
puts apply(f, 7)
seq = [1, 2, 3].map(double)
p seq
""")
        self.assertEqual(out, "8\n10\n12\n14\n[2, 4, 6]\n")

    def test_method_named_call_is_callable(self):
        out, _ = run("""
def f(x)
  x + 1
end
puts f.call(1)
puts f.name
""")
        self.assertEqual(out, "2\nf\n")

    def test_too_many_nested_calls_not_broken(self):
        out, _ = run("""
def a(x)
  x + 1
end
def b(x)
  a(x) * 2
end
puts b(a(1))
""")
        self.assertEqual(out, "6\n")

    def test_return_outside_function_errors(self):
        err = run_error("return 1\n")
        self.assertEqual(err.type_name, "RuntimeError")
        self.assertIn("outside of a function", err.message)

    def test_function_redefinition(self):
        out, _ = run("""
def f()
  1
end
def f()
  2
end
puts f()
""")
        self.assertEqual(out, "2\n")

    def test_main_auto_run_zero_args(self):
        out, code = run("""
puts "top"
def main()
  puts "main"
end
""")
        self.assertEqual(out, "top\nmain\n")
        self.assertEqual(code, 0)

    def test_main_auto_run_with_argv_and_return_code(self):
        out, code = run("""
def main(args)
  puts args.join(",")
  return 3
end
""", argv=["a", "b"])
        self.assertEqual(out, "a,b\n")
        self.assertEqual(code, 3)

    def test_main_default_arg_is_optional(self):
        out, code = run("""
def main(args = [])
  puts "hi " + args.length.to_s
  4
end
""", argv=["x"])
        self.assertEqual(out, "hi 0\n")
        self.assertEqual(code, 4)

    def test_argv_constant(self):
        out, _ = run("""
puts ARGV.length
puts ARGV.join("|")
""", argv=["one", "two"])
        self.assertEqual(out, "2\none|two\n")

    def test_argv_is_constant(self):
        err = run_error("ARGV = []\n")
        self.assertEqual(err.type_name, "ConstError")

    def test_exit_builtin(self):
        out, code = run('puts "before"\nexit 7\nputs "after"\n')
        self.assertEqual(out, "before\n")
        self.assertEqual(code, 7)
        out, code = run("exit\n")
        self.assertEqual(out, "")
        self.assertEqual(code, 0)


class ClassTests(unittest.TestCase):
    def test_basic_class(self):
        out, _ = run("""
class Point
  def initialize(x, y)
    @x = x
    @y = y
  end
  def x()
    @x
  end
  def y()
    @y
  end
  def move(dx, dy)
    @x += dx
    @y += dy
    self
  end
  def to_s()
    "Point(#{@x}, #{@y})"
  end
end
p1 = Point.new(1, 2)
p2 = Point(3, 4)
puts p1.x
puts p1.y
puts p1.x()
puts p2.x
p1.move(10, 20)
puts p1
puts "#{p1}!"
puts str(p2)
puts p1.to_s()
""")
        self.assertEqual(out, (
            "1\n2\n1\n3\nPoint(11, 22)\nPoint(11, 22)!\nPoint(3, 4)\n"
            "Point(11, 22)\n"
        ))

    def test_class_new_without_parens(self):
        out, _ = run("""
class Box
  def initialize()
    @v = 5
  end
  def v()
    @v
  end
end
b = Box.new
puts b.v
c = Box.new()
puts c.v
""")
        self.assertEqual(out, "5\n5\n")

    def test_no_initializer(self):
        out, _ = run("class Empty\nend\ne = Empty.new\nputs e.type\ne.x = 3\nputs e.x\n")
        self.assertEqual(out, "Empty\n3\n")
        err = run_error("class Empty\nend\nEmpty.new(1)\n")
        self.assertEqual(err.type_name, "ArgumentError")

    def test_property_access_autocalls_zero_arg_methods(self):
        out, _ = run("""
class A
  def initialize()
    @n = 1
  end
  def value()
    @n * 10
  end
  def value_with_parens()
    @n * 100
  end
end
a = A.new
puts a.value
puts a.value()
puts a.value_with_parens
puts a.value_with_parens()
""")
        self.assertEqual(out, "10\n10\n100\n100\n")

    def test_method_referenced_as_value(self):
        out, _ = run("""
class Calc
  def initialize(base)
    @base = base
  end
  def add(x)
    @base + x
  end
end
c = Calc.new(10)
m = c.add
puts m(5)
puts m.call(6)
puts [1, 2].map(m).length
""")
        self.assertEqual(out, "15\n16\n2\n")

    def test_methods_with_question_and_bang_names(self):
        out, _ = run("""
class Stack
  def initialize()
    @items = []
  end
  def empty?()
    @items.empty?
  end
  def push!(item)
    @items.push(item)
    self
  end
  def pop!()
    @items.pop
  end
end
s = Stack.new
puts s.empty?
s.push!(1).push!(2)
puts s.empty?
puts s.pop!()
puts s.pop!()
puts s.empty?
""")
        self.assertEqual(out, "true\nfalse\n2\n1\ntrue\n")

    def test_inheritance_and_override(self):
        out, _ = run("""
class Animal
  def initialize(name)
    @name = name
  end
  def speak()
    "..."
  end
  def describe()
    @name + " says " + speak
  end
  def name()
    @name
  end
end
class Dog < Animal
  def speak()
    "woof"
  end
end
class Puppy < Dog
  def speak()
    "yip"
  end
end
a = Animal.new("thing")
d = Dog.new("Rex")
p = Puppy.new("Tiny")
puts a.describe
puts d.describe
puts p.describe
puts p.name
""")
        self.assertEqual(out, (
            "thing says ...\nRex says woof\nTiny says yip\nTiny\n"
        ))

    def test_super_with_arguments(self):
        out, _ = run("""
class Base
  def greet(name)
    "Hello, " + name
  end
end
class Loud < Base
  def greet(name)
    super(name).upcase
  end
end
class Formal < Base
  def greet(name)
    super + "."
  end
end
puts Loud.new.greet("Ada")
puts Formal.new.greet("Bob")
""")
        self.assertEqual(out, "HELLO, ADA\nHello, Bob.\n")

    def test_super_in_initialize(self):
        out, _ = run("""
class Base
  def initialize(a, b)
    @a = a
    @b = b
  end
  def sum()
    @a + @b
  end
end
class Child < Base
  def initialize(a, b, c)
    super(a, b)
    @c = c
  end
  def total()
    sum() + @c
  end
end
class Forwarding < Child
  def initialize(a, b, c)
    super
  end
end
puts Child.new(1, 2, 3).total
puts Forwarding.new(4, 5, 6).total
""")
        self.assertEqual(out, "6\n15\n")

    def test_super_zero_args_and_method_chain(self):
        out, _ = run("""
class A
  def f()
    "A"
  end
end
class B < A
  def f()
    super() + "B"
  end
end
class C < B
  def f()
    super + "C"
  end
end
puts C.new.f
""")
        self.assertEqual(out, "ABC\n")

    def test_super_errors(self):
        err = run_error("""
class A
  def f()
    super
  end
end
A.new.f
""")
        self.assertEqual(err.type_name, "NoMethodError")
        err = run_error("super\n")
        self.assertEqual(err.type_name, "RuntimeError")
        err = run_error("""
class A
  def f()
    super()
  end
end
class B < A
end
B.new.f
""")
        self.assertEqual(err.type_name, "NoMethodError")

    def test_self_and_this_inside_method(self):
        out, _ = run("""
class Chain
  def initialize()
    @total = 0
  end
  def add(n)
    @total += n
    this
  end
  def add_self(n)
    self.add(n)
  end
  def total()
    @total
  end
end
c = Chain.new
puts c.add(1).add_self(2).add(3).total
""")
        self.assertEqual(out, "6\n")

    def test_self_outside_method_errors(self):
        err = run_error("self\n")
        self.assertEqual(err.type_name, "RuntimeError")
        err = run_error("class A\n  self\nend\n")
        self.assertEqual(err.type_name, "RuntimeError")

    def test_ivars_outside_method_errors(self):
        err = run_error("@x = 1\n")
        self.assertEqual(err.type_name, "RuntimeError")
        err = run_error("puts @x\n")
        self.assertEqual(err.type_name, "RuntimeError")
        err = run_error("class A\n  @x = 1\nend\n")
        self.assertEqual(err.type_name, "RuntimeError")

    def test_undefined_ivar(self):
        err = run_error("class A\n  def f()\n    @missing\n  end\nend\nA.new.f\n")
        self.assertEqual(err.type_name, "NameError")

    def test_typed_and_inferred_ivars(self):
        out, _ = run("""
class Account
  def initialize(balance: int)
    @balance: int = balance
    @log := []
  end
  def deposit(amount: int)
    @balance += amount
    @log.push(amount)
  end
  def balance()
    @balance
  end
  def log()
    @log
  end
end
a = Account.new(10)
a.deposit(5)
puts a.balance
puts a.balance()
puts a.log.length
puts a.log().length
puts a.log
""")
        self.assertEqual(out, "15\n15\n1\n1\n5\n")

    def test_ivar_type_error(self):
        err = run_error("""
class A
  def initialize()
    @x: int = 1
  end
  def bad()
    @x = "s"
  end
end
A.new.bad
""")
        self.assertEqual(err.type_name, "TypeError")

    def test_plain_ivar_assignment_creates_field(self):
        out, _ = run("""
class A
  def set(v)
    @x = v
  end
  def get()
    @x
  end
end
a = A.new
a.set(42)
puts a.get
""")
        self.assertEqual(out, "42\n")

    def test_class_constants_and_inheritance(self):
        out, _ = run("""
class A
  KIND = "A"
  LIMIT: int = 5
  def limit()
    LIMIT
  end
  def kind()
    KIND
  end
end
class B < A
  def b_kind()
    KIND
  end
end
puts A::KIND
puts A.KIND
puts B::KIND
puts B.KIND
puts A.new.limit
puts A.new.kind
puts B.new.b_kind
puts B.new.kind
puts A::LIMIT
""")
        self.assertEqual(out, "A\nA\nA\nA\n5\nA\nA\nA\n5\n")

    def test_class_body_executable_statements(self):
        out, _ = run("""
class A
  puts "class body"
  X = 1 + 2
end
puts A::X
""")
        self.assertEqual(out, "class body\n3\n")

    def test_class_constants_immutable(self):
        err = run_error("class A\n  X = 1\n  X = 2\nend\n")
        self.assertEqual(err.type_name, "ConstError")
        err = run_error("class A\n  X = 1\nend\nA::X = 2\n")
        self.assertEqual(err.type_name, "ConstError")
        err = run_error("class A\n  X = 1\n  def f()\n    X = 2\n  end\nend\nA.new.f\n")
        self.assertEqual(err.type_name, "ConstError")

    def test_instances_constants(self):
        out, _ = run("""
class A
  def initialize()
    const @TAG = "tag"
  end
  def tag()
    @TAG
  end
end
a = A.new
puts a.tag
puts a.TAG
""")
        self.assertEqual(out, "tag\ntag\n")
        err = run_error("""
class A
  def initialize()
    const @TAG = "tag"
  end
  def bad()
    @TAG = "x"
  end
end
A.new.bad
""")
        self.assertEqual(err.type_name, "ConstError")

    def test_nested_function_in_method_sees_self_and_ivars(self):
        out, _ = run("""
class Greeter
  def initialize(name)
    @name = name
  end
  def greet()
    def build()
      "Hi " + @name
    end
    build()
  end
end
puts Greeter.new("Ada").greet
""")
        self.assertEqual(out, "Hi Ada\n")

    def test_class_metadata_properties(self):
        out, _ = run("""
class A
end
class B < A
end
puts A.name
puts B.name
puts B.superclass.name
puts A.superclass == nil
puts type(A)
puts type(B.new)
puts B.new.is_a?("A")
puts B.new.is_a?("B")
puts B.new.is_a?("C")
puts A.new.is_a?("B")
""")
        self.assertEqual(out, "A\nB\nA\ntrue\nclass\nB\ntrue\ntrue\nfalse\nfalse\n")

    def test_class_type_annotations(self):
        out, _ = run("""
class Animal
end
class Dog < Animal
end
def pet(a: Animal)
  a.type
end
def only_dog(d: Dog)
  d.type
end
puts pet(Dog.new)
puts pet(Animal.new)
puts only_dog(Dog.new)
x: Animal = Dog.new
puts x.type
""")
        self.assertEqual(out, "Dog\nAnimal\nDog\nDog\n")
        err = run_error("""
class Animal
end
class Dog < Animal
end
def only_dog(d: Dog)
  d.type
end
only_dog(Animal.new)
""")
        self.assertEqual(err.type_name, "TypeError")

    def test_superclass_must_be_class(self):
        from gglang.errors import GGSyntaxError
        from gglang.parser import parse
        with self.assertRaises(GGSyntaxError):
            parse("class A < 5\nend\n")
        err = run_error("class A < Missing\nend\n")
        self.assertEqual(err.type_name, "NameError")
        # The superclass name must resolve to a class.
        err = run_error("class A < puts\nend\n")
        self.assertEqual(err.type_name, "TypeError")

    def test_undefined_method_and_property(self):
        err = run_error("1.foo()\n")
        self.assertEqual(err.type_name, "NoMethodError")
        err = run_error("class A\nend\nA.new.foo\n")
        self.assertEqual(err.type_name, "NoMethodError")
        err = run_error("class A\nend\nA.foo\n")
        self.assertEqual(err.type_name, "NameError")

    def test_setting_property_on_non_instance_errors(self):
        err = run_error("x = 1\nx.foo = 2\n")
        self.assertEqual(err.type_name, "TypeError")

    def test_generic_methods_on_instances(self):
        out, _ = run("""
class A
end
a = A.new
puts a.nil?
puts a.type
puts a.is_a?("A")
puts a.is_a?("Exception")
puts a.inspect
puts a.to_s
""")
        self.assertEqual(out, "false\nA\ntrue\nfalse\n#<A>\n#<A>\n")

    def test_custom_to_s_used_by_puts_interpolation_str_and_inspect(self):
        out, _ = run("""
class Money
  def initialize(n)
    @n = n
  end
  def to_s()
    "$" + @n.to_s
  end
end
m = Money.new(5)
puts m
puts "cost: #{m}"
puts "cost: " + str(m)
p m
p [m]
""")
        # `p` uses inspect; GGInstance inspect does not call custom to_s.
        self.assertEqual(out, (
            "$5\ncost: $5\ncost: $5\n#<Money>\n[#<Money>]\n"
        ))

    def test_bang_methods_can_mutate(self):
        out, _ = run("""
class Box
  def initialize()
    @items = [3, 1, 2]
  end
  def sort!()
    @items.sort!
  end
  def items()
    @items
  end
end
b = Box.new
b.sort!
puts b.items
""")
        self.assertEqual(out, "1\n2\n3\n")

    def test_private_methods_callable_only_from_same_instance(self):
        out, _ = run("""
class Vault
  def initialize()
    @secret = 41
  end
  def reveal()
    helper + 1
  end
  def reveal_with_args()
    add_secret(1)
  end
  def reveal_explicit()
    self.helper() + 1
  end
  def reveal_property()
    self.helper + 1
  end
  private
  def helper()
    @secret
  end
  def add_secret(x)
    @secret + x
  end
end
v = Vault.new
puts v.reveal
puts v.reveal_with_args
puts v.reveal_explicit
puts v.reveal_property
puts v.type
""")
        self.assertEqual(out, "42\n42\n42\n42\nVault\n")

        for call in ("Vault.new.helper", "Vault.new.helper()",
                     "Vault.new.add_secret(1)"):
            with self.subTest(call=call):
                err = run_error("""
class Vault
  def initialize()
    @secret = 41
  end
  private
  def helper()
    @secret
  end
  def add_secret(x)
    @secret + x
  end
end
""" + call + "\n")
                self.assertEqual(err.type_name, "NoMethodError")
                self.assertIn("private", err.message)

    def test_private_method_cannot_be_called_on_another_instance(self):
        err = run_error("""
class Peer
  def peek(other)
    other.secret
  end
  private
  def secret()
    7
  end
end
p1 = Peer.new
p2 = Peer.new
p1.peek(p2)
""")
        self.assertEqual(err.type_name, "NoMethodError")
        self.assertIn("private", err.message)

    def test_private_bound_method_cannot_leak_out(self):
        err = run_error("""
class Leaker
  def grab()
    self.hidden
  end
  private
  def hidden(x)
    x + 1
  end
end
m = Leaker.new.grab
puts m.call(4)
""")
        self.assertEqual(err.type_name, "NoMethodError")
        self.assertIn("private", err.message)

    def test_public_private_sections_and_one_line_modifiers(self):
        out, _ = run("""
class Panel
  def open() "open" end
  private
  def hidden() "hidden" end
  public
  def shown() "shown" end
  private def one_off() "one" end
  def hidden_after_one_off() "after" end
  public def public_one_off() "pub" end
  def hidden_after_public_one_off() "after2" end
  def call_all()
    [hidden, shown, one_off, hidden_after_one_off,
     public_one_off, hidden_after_public_one_off].join(",")
  end
end
p = Panel.new
puts p.open
puts p.shown
puts p.public_one_off
puts p.call_all
puts p.type
""")
        self.assertEqual(out, (
            "open\nshown\npub\nhidden,shown,one,after,pub,after2\nPanel\n"
        ))
        for call in ("Panel.new.hidden", "Panel.new.one_off",
                     "Panel.new.hidden_after_one_off",
                     "Panel.new.hidden_after_public_one_off"):
            with self.subTest(call=call):
                err = run_error("""
class Panel
  private
  def hidden() "hidden" end
  private def one_off() "one" end
  def hidden_after_one_off() "after" end
  public def public_one_off() "pub" end
  def hidden_after_public_one_off() "after2" end
end
""" + call + "\n")
                self.assertEqual(err.type_name, "NoMethodError")
                self.assertIn("private", err.message)

    def test_private_methods_are_inherited_for_internal_calls(self):
        out, _ = run("""
class Base
  def reveal()
    secret + "!"
  end
  private
  def secret()
    "base"
  end
end
class Child < Base
  def reveal_child()
    secret + "?"
  end
end
puts Base.new.reveal
puts Child.new.reveal
puts Child.new.reveal_child
""")
        self.assertEqual(out, "base!\nbase!\nbase?\n")
        err = run_error("""
class Base
  private
  def secret()
    "base"
  end
end
class Child < Base
end
Child.new.secret
""")
        self.assertEqual(err.type_name, "NoMethodError")
        self.assertIn("private", err.message)

    def test_private_initialize_still_constructs(self):
        out, _ = run("""
class SecretInit
  private
  def initialize(v)
    @v = v
  end
  public
  def value()
    @v
  end
end
puts SecretInit.new(9).value
""")
        self.assertEqual(out, "9\n")


if __name__ == "__main__":
    unittest.main()
