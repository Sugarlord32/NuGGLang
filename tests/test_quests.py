"""Tests for GGLang's built-in teaching quests."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from gglang import quests
from gglang.parser import parse

ROOT = Path(__file__).resolve().parent.parent


def _quest_main(args):
    out = io.StringIO()
    err = io.StringIO()
    code = quests.quest_main(args, stdin=io.StringIO(), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def _run_cli(*args: str, cwd=None):
    env = os.environ.copy()
    env.pop("GGLANG_FLAVOR", None)
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "gglang", *args],
        cwd=cwd or ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


class QuestContentTests(unittest.TestCase):
    def test_quest_ids_are_unique_and_metadata_is_present(self):
        ids = [q.id for q in quests.QUESTS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(quests.QUESTS), 12)
        self.assertIn("closure-counter", ids)
        self.assertIn("flatten-thyself", ids)
        self.assertIn("stack-machine", ids)
        self.assertIn("champions-road", ids)
        difficulties = {quest.difficulty for quest in quests.QUESTS}
        self.assertIn("extra hard", difficulties)
        self.assertIn("super expert", difficulties)
        self.assertIn("champion", difficulties)
        for quest in quests.QUESTS:
            with self.subTest(quest=quest.id):
                self.assertTrue(quest.title)
                self.assertTrue(quest.summary)
                self.assertTrue(quest.prompt)
                self.assertTrue(quest.starter)
                self.assertGreaterEqual(len(quest.hints), 3)
                self.assertEqual(len(quest.hints), len(set(quest.hints)))
                self.assertTrue(quest.solution)
                self.assertTrue(quest.tests)
                self.assertTrue(quest.cheese_rule)
                self.assertIn(quest.cheese_rule, quests._CHEESE_RULES)
                self.assertTrue(quest.cheese_title)
                self.assertTrue(quest.cheese_text)
                todo_lines = [
                    line.strip() for line in quest.starter.splitlines()
                    if "# TODO" in line
                ]
                self.assertTrue(todo_lines, "starter should include TODO guidance")
                for line in todo_lines:
                    self.assertRegex(line, r"# TODO: \S")
                self.assertIs(quests.get_quest(quest.id), quest)
                self.assertIsNone(quests.get_quest("no-such-quest"))

    def test_all_reference_solutions_avoid_cheese_achievements(self):
        for quest in quests.QUESTS:
            with self.subTest(quest=quest.id):
                features = quests._ast_features(parse(quest.solution))
                self.assertIsNone(quests._cheese_achievement(quest, features))
                self.assertTrue(quests._CHEESE_RULES[quest.cheese_rule](set()))

    def test_all_reference_solutions_pass_their_tests(self):
        for quest in quests.QUESTS:
            with self.subTest(quest=quest.id):
                interp = quests._new_quest_interpreter(io.StringIO(), io.StringIO())
                program = parse(quest.solution)
                interp.run(program)
                failure = quests._run_tests(quest, interp)
                self.assertIsNone(
                    failure,
                    f"{quest.id}: {failure.type_name}: {failure.message}"
                    if failure else None,
                )

    def test_all_starters_parse_and_fail_the_tests(self):
        for quest in quests.QUESTS:
            with self.subTest(quest=quest.id):
                interp = quests._new_quest_interpreter(io.StringIO(), io.StringIO())
                program = parse(quest.starter)
                interp.run(program)
                failure = quests._run_tests(quest, interp)
                self.assertIsNotNone(
                    failure, f"starter for {quest.id} unexpectedly passed")
                self.assertTrue(failure.message)


class QuestListingAndHelpTests(unittest.TestCase):
    def test_list_quests(self):
        code, out, err = _quest_main([])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("GGLang Quests", out)
        for quest in quests.QUESTS:
            self.assertIn(quest.id, out)
            self.assertIn(quest.title, out)
            self.assertIn(quest.summary, out)
        self.assertIn("gglang quest <id>", out)

        code, out2, _ = _quest_main(["--list"])
        self.assertEqual(code, 0)
        self.assertEqual(out, out2)

    def test_help(self):
        code, out, _ = _quest_main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("gglang quest <id>", out)
        self.assertIn(":check", out)
        self.assertIn(":hint", out)

        code, out, _ = _quest_main(["belt-basics", "--help"])
        self.assertEqual(code, 0)
        self.assertIn("gglang quest <id>", out)

    def test_hint_solution_and_starter_modes(self):
        quest = quests.get_quest("belt-basics")
        assert quest is not None

        code, out, err = _quest_main(["belt-basics", "--hint"])
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertIn("Quest 1/12: Belt Basics", out)
        self.assertIn(quest.prompt.strip().splitlines()[0], out)
        for hint in quest.hints:
            self.assertIn(hint, out)

        code, out, _ = _quest_main(["belt-basics", "--solution"])
        self.assertEqual(code, 0)
        self.assertIn("Reference solution", out)
        self.assertIn("x --> double --> add_one", out)

        code, out, _ = _quest_main(["belt-basics", "--starter"])
        self.assertEqual(code, 0)
        self.assertEqual(out, quest.starter)
        parse(out)  # starter must be valid syntax

    def test_unknown_quest_and_bad_options(self):
        code, _, err = _quest_main(["not-a-quest"])
        self.assertEqual(code, 2)
        self.assertIn("unknown quest 'not-a-quest'", err)
        self.assertIn("gglang quest", err)

        code, _, err = _quest_main(["--bogus"])
        self.assertEqual(code, 2)
        self.assertIn("unknown option '--bogus'", err)

        code, _, err = _quest_main(["belt-basics", "--bogus"])
        self.assertEqual(code, 2)
        self.assertIn("unknown option '--bogus'", err)

        code, _, err = _quest_main(["belt-basics", "--hint", "--solution"])
        self.assertEqual(code, 2)
        self.assertIn("choose only one", err)

    def test_too_many_positional_arguments(self):
        code, _, err = _quest_main(["belt-basics", "a.gg", "b.gg"])
        self.assertEqual(code, 2)
        self.assertIn("unexpected extra argument", err)


class QuestFileCheckTests(unittest.TestCase):
    def test_all_solutions_pass_when_checked_from_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for quest in quests.QUESTS:
                with self.subTest(quest=quest.id):
                    path = os.path.join(tmp, f"{quest.id}.gg")
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(quest.solution)
                    code, out, err = _quest_main([quest.id, path])
                    self.assertEqual(code, 0, out + err)
                    self.assertIn(f"Quest complete: {quest.title}!", out)
                    self.assertIn("All checks passed", out)
                    self.assertNotIn("Achievement unlocked", out)

    def test_cheesy_shortcut_unlocks_achievement(self):
        source = (
            "def double(x)\n"
            "  x * 2\n"
            "end\n"
            "def add_one(x)\n"
            "  x + 1\n"
            "end\n"
            "def pipeline(x)\n"
            "  add_one(double(x))\n"
            "end\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cheese.gg")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(source)
            code, out, err = _quest_main(["belt-basics", path])
        self.assertEqual(code, 0, out + err)
        self.assertIn("Achievement unlocked: No Belt Required", out)
        self.assertIn("without actually using a belt", out)

    def test_cheesy_universe_shortcut_unlocks_achievement(self):
        source = (
            "def branches(x)\n"
            "  [x * 2, x + 1]\n"
            "end\n"
            "def branch_total(x)\n"
            "  x * 2 + x + 1\n"
            "end\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "cheese.gg")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(source)
            code, out, err = _quest_main(["universes", path])
        self.assertEqual(code, 0, out + err)
        self.assertIn("Achievement unlocked: Timeline Denier", out)

    def test_starter_file_fails_with_hint(self):
        quest = quests.get_quest("belt-basics")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "belt-basics.gg")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(quest.starter)
            code, out, _ = _quest_main([quest.id, path])
        self.assertEqual(code, 1)
        self.assertIn("Not quite: AssertionError:", out)
        self.assertIn("got nil", out)
        self.assertIn("--hint", out)

    def test_syntax_runtime_exit_and_loop_errors(self):
        quest = quests.get_quest("belt-basics")
        cases = [
            ("def broken(\n", "syntax error"),
            ('raise ValueError, "boom"\n', "ValueError: boom"),
            ("exit(3)\n", "called exit(3)"),
            ("loop do\nend\n", "step limit exceeded"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for index, (source, needle) in enumerate(cases):
                with self.subTest(needle=needle):
                    path = os.path.join(tmp, f"bad{index}.gg")
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write(source)
                    code, out, _ = _quest_main([quest.id, path])
                    self.assertEqual(code, 1)
                    self.assertIn("Quest not complete", out)
                    self.assertIn(needle, out)

    def test_missing_file(self):
        code, _, err = _quest_main(["belt-basics", "/no/such/quest-file.gg"])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_start_creates_starter_and_force_overwrites(self):
        quest = quests.get_quest("classes")
        with tempfile.TemporaryDirectory() as tmp:
            dest = os.path.join(tmp, "my_counter.gg")
            code, out, err = _quest_main([quest.id, "--start", dest])
            self.assertEqual(code, 0, err)
            self.assertIn(dest, out)
            with open(dest, "r", encoding="utf-8") as fh:
                self.assertEqual(fh.read(), quest.starter)

            code, _, err = _quest_main([quest.id, "--start", dest])
            self.assertEqual(code, 1)
            self.assertIn("already exists", err)

            with open(dest, "w", encoding="utf-8") as fh:
                fh.write("# old\n")
            code, _, err = _quest_main([quest.id, "--start", dest, "--force"])
            self.assertEqual(code, 0, err)
            with open(dest, "r", encoding="utf-8") as fh:
                self.assertEqual(fh.read(), quest.starter)

    def test_start_default_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run_cli("quest", "exceptions", "--start", cwd=tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("exceptions.gg", result.stdout)
            self.assertTrue(os.path.exists(os.path.join(tmp, "exceptions.gg")))


class QuestInteractiveTests(unittest.TestCase):
    def _run(self, quest_id, script):
        quest = quests.get_quest(quest_id)
        out = io.StringIO()
        code = quests.run_quest_interactive(
            quest, stdin=io.StringIO(script), stdout=out, interactive=False)
        return code, out.getvalue()

    def test_solution_and_check_completes(self):
        quest = quests.get_quest("belt-basics")
        script = ":hint\n" + quest.solution + ":check\n"
        code, out = self._run("belt-basics", script)
        self.assertEqual(code, 0)
        self.assertIn("Quest 1/12: Belt Basics", out)
        self.assertIn("Hint 1:", out)
        self.assertIn("Quest complete: Belt Basics!", out)
        self.assertIn("Next up: Tap & Assign", out)
        self.assertIn("gglang quest tap-and-assign", out)

    def test_failed_check_can_be_retried_and_solution_command_works(self):
        quest = quests.get_quest("belt-basics")
        script = (
            ":check\n"
            ":bogus\n"
            ":hint\n"
            ":hint\n"
            ":hint\n"
            ":hint\n"
            ":hint\n"
            ":solution\n"
            + quest.solution
            + ":check\n"
        )
        code, out = self._run("belt-basics", script)
        self.assertEqual(code, 0)
        self.assertIn("Not quite", out)
        self.assertIn("Fix your code and type :check again", out)
        self.assertIn("Unknown quest command ':bogus'", out)
        self.assertIn("Hint 1:", out)
        self.assertIn("Hint 3:", out)
        self.assertIn("No more hints", out)
        self.assertIn("Reference solution for Belt Basics:", out)
        self.assertIn("Quest complete: Belt Basics!", out)

    def test_exit_quit_and_eof_leave_cleanly(self):
        code, out = self._run("belt-basics", ":exit\n")
        self.assertEqual(code, 0)
        self.assertNotIn("Quest complete", out)

        code, _ = self._run("belt-basics", ":quit\n")
        self.assertEqual(code, 0)

        code, _ = self._run("belt-basics", "1 + 2\n")
        self.assertEqual(code, 0)

    def test_multiline_snippets_echo_values_and_report_errors(self):
        code, out = self._run(
            "belt-basics",
            "1 + 2\n"
            "1 = 2\n"
            "1 / 0\n"
            "def double(x)\n"
            "  x * 2\n"
            "end\n"
            "double(6)\n"
            ":exit\n",
        )
        self.assertEqual(code, 0)
        self.assertIn("=> 3", out)
        self.assertIn("syntax error", out)
        self.assertIn("ZeroDivisionError", out)
        self.assertIn("=> 12", out)

    def test_completion_message_after_final_quest(self):
        quest = quests.QUESTS[-1]
        script = quest.solution + ":check\n"
        code, out = self._run(quest.id, script)
        self.assertEqual(code, 0)
        self.assertIn("You finished every quest!", out)


class QuestCliTests(unittest.TestCase):
    def test_cli_quest_list_and_check(self):
        result = _run_cli("quest")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Belt Basics", result.stdout)
        self.assertIn("Chaos Carnival", result.stdout)

        result = _run_cli("quest", "belt-basics", "--solution")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("x --> double --> add_one", result.stdout)

        result = _run_cli("--no-flavor", "quest", "belt-basics", "--hint")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Belt Basics", result.stdout)

        result = _run_cli("quest", "unknown-quest")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown quest", result.stderr)

    def test_cli_quest_interactive_script(self):
        quest = quests.get_quest("fun-and-maybe")
        script = quest.solution + ":check\n"
        result = subprocess.run(
            [sys.executable, "-m", "gglang", "quest", "fun-and-maybe"],
            cwd=ROOT,
            input=script,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Quest complete: Chaos Carnival!", result.stdout)

    def test_cli_quest_check_file(self):
        quest = quests.get_quest("universes")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "universes.gg")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(quest.solution)
            result = _run_cli("quest", "universes", path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Quest complete: Split the Timeline!", result.stdout)


if __name__ == "__main__":
    unittest.main()
