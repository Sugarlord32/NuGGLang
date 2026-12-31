"""Tests for GGLang's fun built-ins, `maybe`, `pray()`, and `--seed`."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

from gglang.builtins import FORTUNES
from gglang.errors import GGSyntaxError
from tests.helpers import run, run_error

ROOT = Path(__file__).resolve().parent.parent


def _run_cli(*args: str):
    env = os.environ.copy()
    env.pop("GGLANG_FLAVOR", None)
    return subprocess.run(
        [sys.executable, "-m", "gglang", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


class MaybeTests(unittest.TestCase):
    def test_maybe_is_a_bool_literal(self):
        out, _ = run("""
v = maybe
puts type(v)
puts v == true || v == false
""", seed=42)
        self.assertEqual(out, "bool\ntrue\n")

    def test_maybe_can_be_used_in_command_calls(self):
        out, _ = run("p maybe\n", seed=42)
        self.assertIn(out, ("true\n", "false\n"))

    def test_maybe_produces_both_values_with_seed(self):
        out, _ = run("""
seen_true = false
seen_false = false
for i in 1..200
  v = maybe
  if v
    seen_true = true
  else
    seen_false = true
  end
end
puts seen_true
puts seen_false
""", seed=42)
        self.assertEqual(out, "true\ntrue\n")

    def test_maybe_is_deterministic_for_the_same_seed(self):
        program = "p [maybe, maybe, maybe, maybe, maybe, maybe, maybe, maybe]\n"
        first, _ = run(program, seed=99)
        second, _ = run(program, seed=99)
        self.assertEqual(first, second)
        self.assertRegex(first.strip(), r"^\[(true|false)(, (true|false))*\]$")

    def test_maybe_keyword_cannot_be_reassigned(self):
        with self.assertRaises(GGSyntaxError):
            run("maybe = 5\n", seed=1)


class DiceTests(unittest.TestCase):
    def test_dice_default_and_sides(self):
        out, _ = run("""
puts dice(1)
for i in 1..100
  r = dice()
  assert r >= 1 && r <= 6
  r = dice(20)
  assert r >= 1 && r <= 20
end
puts "ok"
""", seed=7)
        self.assertEqual(out, "1\nok\n")

    def test_dice_errors(self):
        for src, expected in (
            ("dice(0)\n", "ValueError"),
            ("dice(-4)\n", "ValueError"),
            ('dice("6")\n', "TypeError"),
            ("dice(2.5)\n", "TypeError"),
            ("dice(1, 2)\n", "ArgumentError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)


class CoinflipTests(unittest.TestCase):
    def test_coinflip_returns_both_bools(self):
        out, _ = run("""
saw_true = false
saw_false = false
for i in 1..100
  v = coinflip()
  assert v == true || v == false
  if v
    saw_true = true
  else
    saw_false = true
  end
end
puts saw_true
puts saw_false
""", seed=11)
        self.assertEqual(out, "true\ntrue\n")

    def test_coinflip_arity(self):
        err = run_error("coinflip(1)\n")
        self.assertEqual(err.type_name, "ArgumentError")


class PickTests(unittest.TestCase):
    def test_pick_collections(self):
        out, _ = run("""
items = ["a", "b", "c"]
for i in 1..100
  assert items.include?(pick(items))
end
for i in 1..100
  ch = pick("xyz")
  assert "xyz".include?(ch)
  n = pick(1..5)
  assert n >= 1 && n <= 5
end
p items
puts pick([]) == nil
puts pick("") == nil
puts pick(1...1) == nil
""", seed=3)
        self.assertEqual(out, '["a", "b", "c"]\ntrue\ntrue\ntrue\n')

    def test_pick_errors(self):
        for src, expected in (
            ("pick(5)\n", "TypeError"),
            ('pick({"a" => 1})\n', "TypeError"),
            ("pick()\n", "ArgumentError"),
            ("pick([1], [2])\n", "ArgumentError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)


class ShuffleTests(unittest.TestCase):
    def test_shuffle_returns_new_list_and_keeps_original(self):
        out, _ = run("""
original = [1, 2, 3, 4, 5]
result = shuffle(original)
puts result.length
puts result.sort == original
p original
puts type(result)
changed = false
for i in 1..20
  if shuffle(original) != original
    changed = true
  end
end
puts changed
puts shuffle([]) == []
""", seed=5)
        self.assertEqual(out, "5\ntrue\n[1, 2, 3, 4, 5]\nlist\ntrue\ntrue\n")

    def test_shuffle_range(self):
        out, _ = run("""
r = shuffle(1..4)
puts type(r)
puts r.length
puts r.sort == [1, 2, 3, 4]
""", seed=5)
        self.assertEqual(out, "list\n4\ntrue\n")

    def test_shuffle_errors(self):
        for src, expected in (
            ('shuffle("abc")\n', "TypeError"),
            ('shuffle({"a" => 1})\n', "TypeError"),
            ("shuffle(5)\n", "TypeError"),
            ("shuffle()\n", "ArgumentError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)


class FortuneTests(unittest.TestCase):
    def test_fortune_returns_a_fortune(self):
        out, _ = run("puts fortune()\n", seed=4)
        self.assertTrue(out.endswith("\n"))
        self.assertIn(out[:-1], FORTUNES)

    def test_fortune_is_deterministic_with_seed(self):
        first, _ = run("puts fortune()\n", seed=4)
        second, _ = run("puts fortune()\n", seed=4)
        self.assertEqual(first, second)

    def test_fortune_arity(self):
        err = run_error("fortune(1)\n")
        self.assertEqual(err.type_name, "ArgumentError")


class PrayTests(unittest.TestCase):
    def test_pray_does_nothing_and_does_not_error(self):
        out, _ = run("""
x = pray()
puts x == nil
puts "still here"
""")
        self.assertEqual(out, "true\nstill here\n")

    def test_user_can_override_pray(self):
        out, _ = run("""
def pray()
  "answered"
end

def ask()
  pray()
end

puts pray()
puts ask()
""")
        self.assertEqual(out, "answered\nanswered\n")

    def test_user_override_can_come_after_builtin_was_called(self):
        out, _ = run("""
puts pray() == nil
def pray()
  123
end
puts pray()
""")
        self.assertEqual(out, "true\n123\n")

    def test_pray_arity(self):
        err = run_error("pray(1)\n")
        self.assertEqual(err.type_name, "ArgumentError")


class SeedCliTests(unittest.TestCase):
    def test_seed_flag_makes_random_output_reproducible(self):
        program = "puts maybe\nputs maybe\nputs dice(20)\nputs coinflip()\nputs fortune()"
        first = _run_cli("--seed", "123", "-e", program)
        self.assertEqual(first.returncode, 0)
        second = _run_cli("--seed", "123", "-e", program)
        self.assertEqual(second.returncode, 0)
        self.assertEqual(first.stdout, second.stdout)
        third = _run_cli("--seed=123", "-e", program)
        self.assertEqual(third.returncode, 0)
        self.assertEqual(first.stdout, third.stdout)

    def test_seed_flag_rejects_bad_values(self):
        result = _run_cli("--seed", "nope", "-e", "puts 1")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--seed expects an integer", result.stderr)

        result = _run_cli("--seed")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--seed requires an argument", result.stderr)

    def test_seed_in_repl(self):
        def run_repl():
            return subprocess.run(
                [sys.executable, "-m", "gglang", "--seed", "123", "repl"],
                cwd=ROOT,
                input="puts maybe\nputs maybe\nexit\n",
                capture_output=True,
                text=True,
            )

        first = run_repl()
        second = run_repl()
        self.assertEqual(first.returncode, 0)
        self.assertEqual(first.stdout, second.stdout)
        lines = first.stdout.strip().splitlines()
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertIn(line, ("true", "false"))


if __name__ == "__main__":
    unittest.main()
