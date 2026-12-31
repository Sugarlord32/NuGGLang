"""Tests for GGLang's playful error flavor and clean-mode escape hatches."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from gglang.errors import GGSyntaxError, TimelineCasualtyError
from gglang.flavor import (
    ERROR_NOTES, ZERO_DIVISION_MESSAGE, ZERO_MODULO_MESSAGE,
)
from tests.helpers import run, run_error

ROOT = Path(__file__).resolve().parent.parent


def _run_cli(*args: str, env_extra=None):
    env = os.environ.copy()
    env.pop("GGLANG_FLAVOR", None)
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [sys.executable, "-m", "gglang", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


class ErrorFlavorTests(unittest.TestCase):
    def test_note_pool_contains_requested_flavors(self):
        self.assertGreaterEqual(len(ERROR_NOTES), 10)
        joined = "\n".join(ERROR_NOTES).lower()
        self.assertIn("expert programmer", joined)
        self.assertIn("vibecode", joined)
        self.assertIn("parallel universe", joined)

    def test_literal_zero_divisor_gets_flavor_message(self):
        for source in ("1 / 0", "1.0 / 0.0", "1 / -0", "1 / +0",
                       "1 / (0)", "x = 4\nx /= 0"):
            with self.subTest(source=source):
                err = run_error(source)
                self.assertEqual(err.type_name, "ZeroDivisionError")
                self.assertEqual(err.message, ZERO_DIVISION_MESSAGE)

        for source in ("1 % 0", "1.0 % 0.0", "x = 4\nx %= 0"):
            with self.subTest(source=source):
                err = run_error(source)
                self.assertEqual(err.type_name, "ZeroDivisionError")
                self.assertEqual(err.message, ZERO_MODULO_MESSAGE)

    def test_computed_zero_divisor_keeps_clear_message(self):
        for source in (
            "x = 0\n1 / x",
            "1 / (2 - 2)",
            "def zero()\n  0\nend\n1 / zero()\n",
            "x = 0\n1 % x",
        ):
            with self.subTest(source=source):
                err = run_error(source)
                self.assertEqual(err.type_name, "ZeroDivisionError")
                self.assertEqual(err.message, "division by zero")
                self.assertNotIn("really, man", err.message)

    def test_no_flavor_restores_plain_zero_division_messages(self):
        err = run_error("1 / 0", flavor=False)
        self.assertEqual(err.message, "division by zero")
        err = run_error("1 % 0", flavor=False)
        self.assertEqual(err.message, "division by zero")

    def test_explicit_zero_is_still_rescuable(self):
        out, _ = run("""
begin
  1 / 0
rescue ZeroDivisionError => e
  puts e.type
  puts e.message
end
puts "after"
""")
        self.assertEqual(
            out, f"ZeroDivisionError\n{ZERO_DIVISION_MESSAGE}\nafter\n"
        )

    def test_computed_zero_rescue_message_stays_plain(self):
        out, _ = run("""
zero = 0
begin
  10 / zero
rescue ZeroDivisionError => e
  puts e.message
end
""")
        self.assertEqual(out, "division by zero\n")

    def test_runtime_format_note_is_opt_in(self):
        err = run_error('raise ValueError, "boom"\n')
        plain = err.format("demo.gg")
        self.assertNotIn("note:", plain)
        self.assertEqual(plain, "ValueError: boom (line 1 in demo.gg)")

        with patch("gglang.flavor.pick_error_note",
                   return_value="wow, expert programmer here."):
            fancy = err.format("demo.gg", flavor=True)
        self.assertEqual(
            fancy,
            "ValueError: boom (line 1 in demo.gg)\n"
            "  note: wow, expert programmer here.",
        )

    def test_syntax_and_timeline_format_flavor(self):
        with patch("gglang.flavor.pick_error_note",
                   return_value="wow, expert programmer here."):
            syntax = GGSyntaxError("bad token", 1, 3, "1 = 2")
            self.assertNotIn("note:", syntax.format("demo.gg"))
            fancy = syntax.format("demo.gg", flavor=True)
            self.assertIn("syntax error at demo.gg:1:3: bad token", fancy)
            self.assertIn("       |   ^", fancy)
            self.assertTrue(fancy.endswith(
                "\n  note: wow, expert programmer here."
            ))

            timeline = TimelineCasualtyError(
                "orphaned non-merged branch", 1, 19, "5 --< {a: 1}"
            )
            fancy = timeline.format("demo.gg", flavor=True)
            self.assertIn("TimelineCasualtyError", fancy)
            self.assertTrue(fancy.endswith(
                "\n  note: wow, expert programmer here."
            ))

    def test_stack_frames_come_before_note(self):
        err = run_error("""
def inner()
  raise ValueError, "deep"
end
inner()
""")
        with patch("gglang.flavor.pick_error_note",
                   return_value="wow, expert programmer here."):
            fancy = err.format("demo.gg", flavor=True)
        lines = fancy.splitlines()
        self.assertEqual(lines[-1], "  note: wow, expert programmer here.")
        self.assertTrue(any("from inner" in line for line in lines[:-1]))

    def test_cli_shows_flavor_note_and_opt_out(self):
        result = _run_cli("-e", "1 / 0")
        self.assertEqual(result.returncode, 1)
        self.assertIn(ZERO_DIVISION_MESSAGE, result.stderr)
        self.assertIn("\n  note: ", result.stderr)
        self.assertTrue(any(note in result.stderr for note in ERROR_NOTES))

        result = _run_cli("--no-flavor", "-e", "1 / 0")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(
            result.stderr,
            "ZeroDivisionError: division by zero (line 1)\n",
        )

        result = _run_cli("-e", "1 / 0", env_extra={"GGLANG_FLAVOR": "0"})
        self.assertEqual(result.returncode, 1)
        self.assertEqual(
            result.stderr,
            "ZeroDivisionError: division by zero (line 1)\n",
        )

    def test_cli_dynamic_zero_keeps_clear_message_with_note(self):
        result = _run_cli("-e", "x = 0\n1 / x")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ZeroDivisionError: division by zero", result.stderr)
        self.assertNotIn(ZERO_DIVISION_MESSAGE, result.stderr)
        self.assertIn("\n  note: ", result.stderr)

    def test_cli_syntax_error_flavor_and_opt_out(self):
        result = _run_cli("-e", "1 = 2")
        self.assertEqual(result.returncode, 1)
        self.assertIn("syntax error", result.stderr)
        self.assertIn("\n  note: ", result.stderr)

        result = _run_cli("--no-flavor", "-e", "1 = 2")
        self.assertEqual(result.returncode, 1)
        self.assertIn("syntax error", result.stderr)
        self.assertNotIn("note:", result.stderr)


if __name__ == "__main__":
    unittest.main()
