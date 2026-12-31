"""Interpreter tests for control flow."""

from __future__ import annotations

import unittest

from tests.helpers import run, run_error


class BranchingTests(unittest.TestCase):
    def test_if_elsif_else(self):
        src = """
def classify(n)
  if n < 0
    "negative"
  elsif n == 0
    "zero"
  elsif n == 1 then "one"
  else
    "many"
  end
end
puts classify(-5)
puts classify(0)
puts classify(1)
puts classify(9)
"""
        out, _ = run(src)
        self.assertEqual(out, "negative\nzero\none\nmany\n")

    def test_if_without_else_returns_nil(self):
        out, _ = run("""
x = nil
if false
  x = 1
end
puts x == nil
""")
        self.assertEqual(out, "true\n")

    def test_unless_with_else(self):
        out, _ = run("""
unless false
  puts "unless body"
else
  puts "else body"
end
unless true
  puts "not printed"
else
  puts "unless else"
end
""")
        self.assertEqual(out, "unless body\nunless else\n")

    def test_postfix_if_unless(self):
        out, _ = run("""
x = 0
x = 1 if true
x = 2 if false
x = 3 unless true
x = 4 unless false
puts x
puts "yes" if 1
puts "no" unless 1
puts "unless" unless nil
""")
        self.assertEqual(out, "4\nyes\nunless\n")

    def test_nested_if(self):
        out, _ = run("""
def f(a, b)
  if a
    if b
      "ab"
    else
      "a"
    end
  else
    if b
      "b"
    else
      "none"
    end
  end
end
puts f(true, true)
puts f(true, false)
puts f(false, true)
puts f(false, false)
""")
        self.assertEqual(out, "ab\na\nb\nnone\n")

    def test_case_with_subject(self):
        src = """
def kind(x)
  case x
  when 1, 2
    "small"
  when "a", "b"
    "letter"
  when 3..5
    "range"
  when nil
    "nothing"
  else
    "other"
  end
end
puts kind(1)
puts kind(2)
puts kind("a")
puts kind(4)
puts kind(5)
puts kind(nil)
puts kind(99)
puts kind("z")
"""
        out, _ = run(src)
        self.assertEqual(out, "small\nsmall\nletter\nrange\nrange\nnothing\nother\nother\n")

    def test_case_without_subject(self):
        out, _ = run("""
def sign(n)
  case
  when n < 0
    "neg"
  when n > 0
    "pos"
  else
    "zero"
  end
end
puts sign(-1)
puts sign(1)
puts sign(0)
""")
        self.assertEqual(out, "neg\npos\nzero\n")

    def test_case_first_match_wins(self):
        out, _ = run("""
case 5
when 1..10
  puts "range first"
when 5
  puts "exact second"
end
""")
        self.assertEqual(out, "range first\n")


class LoopTests(unittest.TestCase):
    def test_while_and_until(self):
        out, _ = run("""
i = 0
while i < 3
  puts i
  i += 1
end
j = 3
until j == 0
  puts j
  j -= 1
end
""")
        self.assertEqual(out, "0\n1\n2\n3\n2\n1\n")

    def test_while_with_do_keyword(self):
        out, _ = run("""
i = 0
while i < 2 do
  puts i
  i += 1
end
""")
        self.assertEqual(out, "0\n1\n")

    def test_postfix_loops(self):
        out, _ = run("""
i = 0
i += 1 while i < 3
puts i
j = 5
j -= 1 until j == 2
puts j
""")
        self.assertEqual(out, "3\n2\n")

    def test_loop_with_break(self):
        out, _ = run("""
i = 0
loop do
  i += 1
  break if i == 4
  puts i
end
puts "done #{i}"
""")
        self.assertEqual(out, "1\n2\n3\ndone 4\n")

    def test_loop_without_do_is_allowed_on_next_line(self):
        out, _ = run("""
i = 0
loop
  i += 1
  break if i == 2
end
puts i
""")
        self.assertEqual(out, "2\n")

    def test_break_and_next(self):
        out, _ = run("""
result = []
for x in 1..8
  next if x % 2 == 0
  break if x > 5
  result.push(x)
end
puts result
""")
        self.assertEqual(out, "1\n3\n5\n")

    def test_break_value_stops_loop(self):
        out, _ = run("""
x = 0
while true
  x += 1
  if x == 3
    break 99
  end
end
puts x
""")
        self.assertEqual(out, "3\n")

    def test_nested_break_only_exits_inner_loop(self):
        out, _ = run("""
count = 0
for a in [1, 2, 3]
  for b in [1, 2, 3]
    break if b == 2
    count += 1
  end
end
puts count
""")
        self.assertEqual(out, "3\n")

    def test_for_over_list_string_dict_range(self):
        out, _ = run("""
for x in [10, 20]
  puts x
end
for c in "ab"
  puts c
end
for k in {"x" => 1, "y" => 2}
  puts k
end
for i in 1...4
  puts i
end
""")
        self.assertEqual(out, "10\n20\na\nb\nx\ny\n1\n2\n3\n")

    def test_for_updates_existing_outer_variable(self):
        out, _ = run("""
total = 0
for x in [1, 2, 3]
  total += x
end
puts total
""")
        self.assertEqual(out, "6\n")

    def test_for_variable_is_loop_scoped(self):
        err = run_error("for x in [1]\n  y = x\nend\nputs x\n")
        self.assertEqual(err.type_name, "NameError")
        err = run_error("for x in [1]\n  y = x\nend\nputs y\n")
        self.assertEqual(err.type_name, "NameError")

    def test_for_iterates_over_snapshot(self):
        out, _ = run("""
items = [1, 2, 3]
for x in items
  items.push(x * 10)
end
puts items.length
""")
        self.assertEqual(out, "6\n")

    def test_return_inside_loop(self):
        out, _ = run("""
def find_even(values)
  for v in values
    return v if v % 2 == 0
  end
  nil
end
puts find_even([1, 3, 4, 6])
puts find_even([1, 3]).nil?
""")
        self.assertEqual(out, "4\ntrue\n")

    def test_break_outside_loop_errors(self):
        err = run_error("break\n")
        self.assertEqual(err.type_name, "RuntimeError")
        self.assertIn("outside of a loop", err.message)

    def test_next_outside_loop_errors(self):
        err = run_error("next\n")
        self.assertEqual(err.type_name, "RuntimeError")
        self.assertIn("outside of a loop", err.message)

    def test_break_inside_function_called_from_loop_is_isolated(self):
        err = run_error("""
def f()
  break
end
while true
  f()
end
""")
        self.assertEqual(err.type_name, "RuntimeError")
        self.assertIn("outside of a loop", err.message)

    def test_for_non_iterable(self):
        err = run_error("for x in 5\n  puts x\nend\n")
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("not iterable", err.message)

    def test_while_body_shares_outer_scope(self):
        # Unlike `for` (which creates a per-iteration block scope), `while`
        # executes its body in the surrounding scope.
        out, _ = run("""
i = 0
while i < 1
  inside = 5
  i += 1
end
puts inside
""")
        self.assertEqual(out, "5\n")


if __name__ == "__main__":
    unittest.main()
