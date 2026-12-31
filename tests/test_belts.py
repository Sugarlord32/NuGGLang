"""Interpreter tests for belts (pipes), taps (`->>`) and parallel universes."""

from __future__ import annotations

import unittest

from gglang.errors import GGSyntaxError, TimelineCasualtyError
from gglang.parser import parse
from tests.helpers import run, run_error


class TapBeltTests(unittest.TestCase):
    def test_basic_tap_keeps_belt_value(self):
        out, _ = run("""
def add(a, b)
  a + b
end
x = 5 ->> add(_, 3)
puts x
puts 5 ->> add(_, 3) --> add(_, 100)
puts 5 ->> add(_, 3) --> puts
""")
        # `5 ->> ... --> puts` prints 5 via puts, and the outer puts prints
        # the nil returned by puts.
        self.assertEqual(out, "5\n105\n5\n\n")

    def test_tap_bare_callable_and_method(self):
        out, _ = run("""
def remember(x)
  puts "saw " + x.to_s
  x * 100
end
class Logger
  def initialize()
    @items = []
  end
  def log(v)
    @items.push(v)
    v * 10
  end
  def items()
    @items
  end
end
l = Logger.new
puts 4 ->> remember
puts 4 ->> l.log
puts l.items
""")
        self.assertEqual(out, "saw 4\n4\n4\n4\n")

    def test_tap_does_not_change_next_belt_step(self):
        out, _ = run("""
def add(a, b)
  a + b
end
def record(x)
  puts "record " + x.to_s
  x * 1000
end
puts 5 ->> record --> add(_, 3) --> add(_, 10)
""")
        self.assertEqual(out, "record 5\n18\n")

    def test_tap_chain_multiple(self):
        out, _ = run("""
def add(a, b)
  a + b
end
def show(x)
  puts "show " + x.to_s
  x + 1000
end
puts 1 ->> show ->> show --> add(_, 10)
""")
        self.assertEqual(out, "show 1\nshow 1\n11\n")

    def test_tap_repetition_and_condition(self):
        out, _ = run("""
def bump(x)
  puts "bump " + x.to_s
  x + 1
end
puts 1 ->> bump {3}
puts 1 ->> bump if false
puts 1 ->> bump if true
""")
        self.assertEqual(out, "bump 1\nbump 1\nbump 1\n1\n1\nbump 1\n1\n")

    def test_tap_with_non_callable_expression_is_discarded(self):
        out, _ = run("""
puts 5 ->> 10
puts 5 ->> 10 + 2
""")
        self.assertEqual(out, "5\n5\n")

    def test_tap_coercion_belt_not_confused(self):
        out, _ = run("""
def need_str(s: str) -> str
  s
end
puts 7 ~~> need_str
""")
        self.assertEqual(out, "7\n")


class ParallelUniverseTests(unittest.TestCase):
    def test_basic_universe(self):
        out, _ = run("""
def add(a, b)
  a + b
end
def subs(a, b)
  a - b
end
p 5 --< {x: add(_, 3), y: subs(_, 3)} >--
puts 5 --< {x: add(_, 3), y: subs(_, 3)} >-- sum
puts 5 --< {x: add(_, 3), y: subs(_, 3)} >-- --> sum
""")
        self.assertEqual(out, "[8, 2]\n10\n10\n")

    def test_universe_branch_expressions_and_order(self):
        out, _ = run("""
def double(x)
  x * 2
end
class Box
  def initialize(base)
    @base = base
  end
  def add(x)
    @base + x
  end
end
b = Box.new(10)
p 3 --< {a: _ + 1, b: double(_), c: b.add(_)} >--
p "ab" --< {upper: _.upper(), lower: _.lower(), rev: _.reverse()} >--
""")
        self.assertEqual(out, '[4, 6, 13]\n["AB", "ab", "ba"]\n')

    def test_universe_result_is_a_list(self):
        out, _ = run("""
r = 5 --< {a: _ + 1, b: _ + 2} >--
puts type(r)
puts r.length
puts r[0]
puts r[1]
puts r == [6, 7]
""")
        self.assertEqual(out, "list\n2\n6\n7\ntrue\n")

    def test_universe_with_implicit_step(self):
        out, _ = run("""
def square(x)
  x * x
end
puts 5 --< {a: _ + 1, b: _ + 2} >-- sum
p 5 --< {a: _ + 1, b: _ + 2} >-- sorted
p (5 --< {a: _ + 1, b: _ + 2} >--).map(square)
""")
        self.assertEqual(out, "13\n[6, 7]\n[36, 49]\n")

    def test_universe_with_explicit_belt_chain(self):
        out, _ = run("""
def add(a, b)
  a + b
end
puts 5 --< {a: add(_, 1), b: add(_, 2)} >-- --> len
puts 5 --< {a: add(_, 1), b: add(_, 2)} >-- sum --> add(_, 100)
""")
        self.assertEqual(out, "2\n113\n")

    def test_universe_branch_returning_list_is_not_flattened(self):
        out, _ = run("""
p 5 --< {a: [1, 2], b: [3]} >--
puts (5 --< {a: [1, 2], b: [3]} >--).length
""")
        self.assertEqual(out, "[[1, 2], [3]]\n2\n")

    def test_universe_inside_pipe_workflow(self):
        out, _ = run("""
def double(x)
  x * 2
end
puts 3 --> double --< {a: _ + 1, b: _ + 2} >-- sum
""")
        self.assertEqual(out, "15\n")

    def test_nested_universes_flatten_leaves(self):
        out, _ = run("""
def add(a, b)
  a + b
end
p 5 --< {
  a: _ --< {n: add(_, 1), m: add(_, 2)} >--,
  b: _ --< {x: add(_, 3), y: add(_, 4)} >--
} >--
puts 5 --< {
  a: _ --< {n: add(_, 1), m: add(_, 2)} >--,
  b: _ --< {x: add(_, 3), y: add(_, 4)} >--
} >-- sum
""")
        self.assertEqual(out, "[6, 7, 8, 9]\n30\n")

    def test_nested_universe_shorthand_leading_branch(self):
        out, _ = run("""
def add(a, b)
  a + b
end
p 5 --< {
  a: --< {n: add(_, 1), m: add(_, 2)} >--,
  b: --< {x: add(_, 3), y: add(_, 4)} >--
} >--
""")
        self.assertEqual(out, "[6, 7, 8, 9]\n")

    def test_nested_universe_with_step_collapses_branch(self):
        out, _ = run("""
def add(a, b)
  a + b
end
p 5 --< {
  a: _ --< {n: add(_, 1), m: add(_, 2)} >-- sum,
  b: _ --< {x: add(_, 3), y: add(_, 4)} >-- sum
} >--
""")
        self.assertEqual(out, "[13, 17]\n")

    def test_deeply_nested_universes(self):
        out, _ = run("""
p 1 --< {
  a: --< {
    p: --< {u: _ + 1, v: _ + 2} >--,
    q: _ + 10
  } >--,
  b: _ + 100
} >--
""")
        self.assertEqual(out, "[2, 3, 11, 101]\n")

    def test_universe_multiple_branches_with_same_value(self):
        out, _ = run("""
p 7 --< {a: _, b: _ + 1, c: _ + 2, d: _ + 3} >--
""")
        self.assertEqual(out, "[7, 8, 9, 10]\n")

    def test_universe_multiline_dict(self):
        out, _ = run("""
p 5 --< {
  x: _ + 1,
  y: _ + 2,
} >--
""")
        self.assertEqual(out, "[6, 7]\n")

    def test_universe_without_closing_merges_raises_casualty_error(self):
        with self.assertRaises(TimelineCasualtyError) as cm:
            parse("5 --< {x: _ + 1, y: _ + 2}\n")
        err = cm.exception
        self.assertIsInstance(err, GGSyntaxError)
        self.assertIn("orphaned", err.message)
        formatted = err.format("demo.gg")
        self.assertIn("TimelineCasualtyError", formatted)
        self.assertIn("orphaned", formatted)

    def test_nested_universe_without_closing_raises_casualty_error(self):
        with self.assertRaises(TimelineCasualtyError):
            parse("5 --< {a: --< {n: 1}, b: 2} >--\n")

    def test_universe_extra_merge_without_open_is_syntax_error(self):
        with self.assertRaises(GGSyntaxError):
            parse("5 >-- 6\n")

    def test_timeline_casualty_exception_name_is_usable(self):
        out, _ = run("""
begin
  raise TimelineCasualtyError, "orphan"
rescue TimelineCasualtyError => e
  puts e.type
  puts e.message
end
""")
        self.assertEqual(out, "TimelineCasualtyError\norphan\n")


if __name__ == "__main__":
    unittest.main()
