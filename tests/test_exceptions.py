"""Interpreter tests for structured exceptions and begin/rescue/ensure."""

from __future__ import annotations

import unittest

from tests.helpers import run, run_error


class RaiseAndCatchTests(unittest.TestCase):
    def test_basic_raise_and_rescue(self):
        out, _ = run("""
begin
  raise "oops"
rescue RuntimeError => e
  puts e.message
  puts e.type
  puts e.line
end
puts "after"
""")
        self.assertEqual(out, "oops\nRuntimeError\n3\nafter\n")

    def test_exception_object_properties_and_methods(self):
        out, _ = run("""
e = ValueError("bad value")
puts e.message
puts e.message()
puts e.type
puts e.type()
puts e.is_a?("ValueError")
puts e.is_a?("Exception")
puts e.is_a?("Exception")
puts e.to_s
puts "#{e}"
puts type(e)
""")
        self.assertEqual(out, (
            "bad value\nbad value\nValueError\nValueError\ntrue\ntrue\ntrue\n"
            "bad value\nbad value\nexception\n"
        ))

    def test_exception_class_new(self):
        out, _ = run("""
e = ValueError.new("via new")
puts e.type
puts e.message
begin
  raise e
rescue ValueError => caught
  puts caught.message
end
""")
        self.assertEqual(out, "ValueError\nvia new\nvia new\n")

    def test_raise_with_type_and_message(self):
        for type_expr, expected in (
            ("ValueError", "ValueError"),
            (":ValueError", "ValueError"),
            ('"ValueError"', "ValueError"),
            ("ValueError", "ValueError"),
        ):
            with self.subTest(type_expr=type_expr):
                out, _ = run(f"""
begin
  raise {type_expr}, "boom"
rescue Exception => e
  puts e.type
  puts e.message
end
""")
                self.assertEqual(out, f"{expected}\nboom\n")

    def test_raise_with_non_string_message_converted(self):
        out, _ = run("""
begin
  raise ValueError, 42
rescue ValueError => e
  puts e.message
  puts type(e.message)
end
""")
        self.assertEqual(out, "42\nstr\n")

    def test_raise_requires_valid_types(self):
        err = run_error("raise 5, \"msg\"\n")
        self.assertEqual(err.type_name, "TypeError")
        err = run_error("raise 1, 2, 3\n")
        self.assertEqual(err.type_name, "ArgumentError")

    def test_raise_no_active_exception(self):
        err = run_error("raise\n")
        self.assertEqual(err.type_name, "RuntimeError")
        self.assertIn("no exception", err.message)

    def test_raise_exception_object_reuses_type_and_message(self):
        out, _ = run("""
def f()
  raise TypeError("inner")
end
begin
  begin
    f()
  rescue TypeError => e
    raise e
  end
rescue TypeError => outer
  puts outer.type
  puts outer.message
end
""")
        self.assertEqual(out, "TypeError\ninner\n")

    def test_uncaught_error(self):
        err = run_error('raise ValueError, "uncaught"\n')
        self.assertEqual(err.type_name, "ValueError")
        self.assertEqual(err.message, "uncaught")
        self.assertEqual(err.line, 1)
        formatted = err.format("demo.gg")
        self.assertIn("ValueError", formatted)
        self.assertIn("uncaught", formatted)
        self.assertIn("line 1 in demo.gg", formatted)

    def test_uncaught_error_stack_frames_inside_function(self):
        err = run_error("""
def inner()
  raise ValueError, "deep"
end
def outer()
  inner()
end
outer()
""")
        self.assertEqual(err.type_name, "ValueError")
        self.assertTrue(err.stack)
        joined = "\n".join(err.stack)
        self.assertIn("inner", joined)
        self.assertIn("outer", joined)

    def test_uncaught_runtime_errors_from_builtins(self):
        for src, expected in (
            ("1 / 0\n", "ZeroDivisionError"),
            ("[1][5]\n", "IndexError"),
            ('{"a" => 1}["b"]\n', "KeyError"),
            ("undefined_name\n", "NameError"),
            ("len()\n", "ArgumentError"),
            ("assert(false)\n", "AssertionError"),
            ('read_file("/nonexistent/path/xyz")\n', "IOError"),
            ("x = 1\nx.foo()\n", "NoMethodError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_assert_message(self):
        out, _ = run("""
assert(1 == 1)
assert(true, "never")
puts "ok"
""")
        self.assertEqual(out, "ok\n")
        err = run_error('assert(false, "custom failure")\n')
        self.assertEqual(err.type_name, "AssertionError")
        self.assertEqual(err.message, "custom failure")

    def test_runtime_error_can_be_rescued(self):
        out, _ = run("""
begin
  x = [1, 2]
  puts x[10]
rescue IndexError => e
  puts "caught " + e.type
  puts e.message.length > 0
end
""")
        self.assertEqual(out, "caught IndexError\ntrue\n")

    def test_catch_all_rescue(self):
        out, _ = run("""
begin
  raise "x"
rescue Exception => e
  puts "caught " + e.type
end
begin
  raise "y"
rescue StandardError => e
  puts "caught2 " + e.type
end
""")
        self.assertEqual(out, "caught RuntimeError\ncaught2 RuntimeError\n")

    def test_rescue_without_type_binds_variable(self):
        out, _ = run("""
begin
  raise ValueError, "bad"
rescue => e
  puts e.type + ": " + e.message
end
begin
  raise ValueError, "bad2"
rescue e
  puts e.type + ": " + e.message
end
""")
        self.assertEqual(out, "ValueError: bad\nValueError: bad2\n")

    def test_typed_rescue_clause_dispatch_order(self):
        out, _ = run("""
def handle(err_type, msg)
  begin
    raise err_type, msg
  rescue ValueError => e
    "value:" + e.message
  rescue TypeError => e
    "type:" + e.message
  rescue => e
    "other:" + e.type
  end
end
puts handle("ValueError", "a")
puts handle("TypeError", "b")
puts handle("IndexError", "c")
""")
        self.assertEqual(out, "value:a\ntype:b\nother:IndexError\n")

    def test_first_matching_clause_wins(self):
        out, _ = run("""
begin
  raise TypeError, "boom"
rescue Exception => e
  puts "catch-all first"
rescue TypeError => e
  puts "specific second"
end
""")
        self.assertEqual(out, "catch-all first\n")

    def test_multiple_types_in_one_rescue(self):
        out, _ = run("""
def run_with(err)
  begin
    raise err, "msg"
  rescue ValueError, TypeError => e
    e.type
  else
    "none"
  end
end
puts run_with("ValueError")
puts run_with("TypeError")
begin
  begin
    raise IndexError, "msg"
  rescue ValueError, TypeError => e
    "wrong"
  end
rescue IndexError
  puts "outer caught"
end
""")
        self.assertEqual(out, "ValueError\nTypeError\nouter caught\n")

    def test_key_error_matches_index_error(self):
        out, _ = run("""
begin
  {"a" => 1}["missing"]
rescue IndexError => e
  puts "index:" + e.type
end
begin
  {"a" => 1}["missing"]
rescue KeyError => e
  puts "key:" + e.type
end
""")
        self.assertEqual(out, "index:KeyError\nkey:KeyError\n")

    def test_coercion_error_matches_type_error(self):
        out, _ = run("""
def need_int(x: int) -> int
  x
end
begin
  "nope" ~~> need_int
rescue TypeError => e
  puts "type:" + e.type
end
begin
  "nope" ~~> need_int
rescue CoercionError => e
  puts "coercion:" + e.type
end
begin
  "nope" ~~> need_int
rescue Exception => e
  puts "any:" + e.type
end
""")
        self.assertEqual(
            out,
            "type:CoercionError\ncoercion:CoercionError\nany:CoercionError\n")

    def test_exception_is_a_inside_rescue(self):
        out, _ = run("""
begin
  raise IndexError, "bad index"
rescue Exception => e
  puts e.is_a?("IndexError")
  puts e.is_a?("Exception")
  puts e.is_a?("KeyError")
  puts e.is_a?(:IndexError)
end
""")
        self.assertEqual(out, "true\ntrue\nfalse\ntrue\n")

    def test_nested_begin_rescue(self):
        out, _ = run("""
def f()
  begin
    begin
      raise ValueError, "inner"
    rescue TypeError
      puts "not this"
    end
  rescue ValueError => e
    puts "outer caught " + e.message
  end
end
f()
""")
        self.assertEqual(out, "outer caught inner\n")

    def test_rescue_scope_isolated(self):
        out, _ = run("""
begin
  raise "x"
rescue => e
  inside = 1
end
begin
  puts inside
rescue NameError
  puts "scope isolated"
end
""")
        self.assertEqual(out, "scope isolated\n")

    def test_exception_does_not_leak_out_of_rescue(self):
        out, _ = run("""
x = 0
begin
  raise "err"
rescue
  x = 1
end
puts x
""")
        self.assertEqual(out, "1\n")

    def test_begin_as_expression_in_function(self):
        out, _ = run("""
def safe_div(a, b)
  begin
    a / b
  rescue ZeroDivisionError
    -1
  end
end
puts safe_div(10, 2)
puts safe_div(10, 0)
""")
        self.assertEqual(out, "5\n-1\n")

    def test_begin_value_with_else(self):
        out, _ = run("""
def f(fail)
  begin
    x = 10
    if fail
      raise "bad"
    end
    x + 1
  rescue
    -2
  else
    x + 100
  ensure
    puts "ensure"
  end
end
puts f(false)
puts f(true)
""")
        self.assertEqual(out, "ensure\n110\nensure\n-2\n")

    def test_else_runs_only_without_exception(self):
        out, _ = run("""
begin
  puts "body"
else
  puts "else"
ensure
  puts "ensure"
end
begin
  puts "body2"
  raise "x"
rescue
  puts "rescue"
else
  puts "should not run"
ensure
  puts "ensure2"
end
""")
        self.assertEqual(out, "body\nelse\nensure\nbody2\nrescue\nensure2\n")

    def test_ensure_runs_on_uncaught_exception(self):
        out, _ = run("""
begin
  begin
    raise ValueError, "boom"
  ensure
    puts "inner ensure"
  end
rescue ValueError
  puts "outer rescue"
end
""")
        self.assertEqual(out, "inner ensure\nouter rescue\n")

    def test_ensure_runs_on_return(self):
        out, _ = run("""
def f()
  begin
    return "value"
  ensure
    puts "cleanup"
  end
end
puts f()
""")
        self.assertEqual(out, "cleanup\nvalue\n")

    def test_ensure_runs_on_break_and_next(self):
        out, _ = run("""
r = []
for x in [1, 2, 3]
  begin
    next if x == 2
    break if x == 3
    r.push(x)
  ensure
    r.push("e" + x.to_s)
  end
end
puts r
""")
        self.assertEqual(out, "1\ne1\ne2\ne3\n")

    def test_bare_raise_reraises_current_exception(self):
        out, _ = run("""
begin
  begin
    raise ValueError, "original"
  rescue ValueError
    puts "inner handles partially"
    raise
  end
rescue ValueError => e
  puts "outer: " + e.message
end
""")
        self.assertEqual(out, "inner handles partially\nouter: original\n")

    def test_reraise_after_raise(self):
        out, _ = run("""
begin
  begin
    raise ValueError, "original"
  rescue
    raise TypeError, "replacement"
  end
rescue ValueError
  puts "wrong"
rescue TypeError => e
  puts e.type + ":" + e.message
end
""")
        self.assertEqual(out, "TypeError:replacement\n")

    def test_rescue_only_runtime_errors_not_control_flow(self):
        # `return` inside begin is not catchable by rescue, but ensure runs.
        out, _ = run("""
def f()
  begin
    return 1
  rescue Exception
    return 2
  end
end
puts f()
""")
        self.assertEqual(out, "1\n")

    def test_error_line_numbers(self):
        err = run_error("\n\nraise ValueError, \"line3\"\n")
        self.assertEqual(err.line, 3)
        out, _ = run("""
begin
  raise "err"
rescue => e
  puts e.line
end
""")
        self.assertEqual(out, "3\n")


if __name__ == "__main__":
    unittest.main()
