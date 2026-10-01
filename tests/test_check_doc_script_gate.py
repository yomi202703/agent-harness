"""Fixture and CLI contract tests for the documentation/script gate."""

from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_doc_script_gate as checker


class DocScriptGateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name)
        self.global_doc = base / "CLAUDE.md"
        self.detail_doc = base / "detail.md"
        self.names = "\n".join(f"`{rule.enforcer}` enforces this subject." for rule in checker.SCRIPT_RULES)
        self.prose = (
            "- A reader takes the lower `p` first.\n"
            "- Items with the same `p` stay in file order.\n"
            "- A finished item is deleted rather than marked complete.\n"
            "The checker cannot enforce which item a reader takes, cannot observe the order in which a reader reads equal-priority items, and cannot know when an item has finished.\n"
        )
        self.global_doc.write_text(self.names + "\n", encoding="utf-8")
        self.detail_doc.write_text(self.names + "\n" + self.prose, encoding="utf-8")
        self.list_output = "\n".join(f"CHECK /usr/bin/python3 {rule.enforcer}" for rule in checker.SCRIPT_RULES)

    def check(self, output=None):
        return checker.check_docs(
            (self.global_doc, self.detail_doc),
            self.list_output if output is None else output,
            index=self.global_doc,
        )

    def append(self, path, text):
        path.write_text(path.read_text(encoding="utf-8") + text + "\n", encoding="utf-8")

    def test_valid_pair(self):
        self.assertEqual(self.check(), checker.Result())

    def test_all_cap_spellings_and_pointer_template_in_both_documents(self):
        for path in (self.global_doc, self.detail_doc):
            original = path.read_text()
            for literal in ("32768", "32,768", "32_768", "1200", "1,200", "1_200", "d-<repo>-<8 digits>-<digits>"):
                with self.subTest(path=path, literal=literal):
                    self.append(path, f"The rule uses {literal}.")
                    result = self.check()
                    number = len(path.read_text().splitlines())
                    self.assertIn(f"{path}:{number}: rule content enforced by scripts/check_always_loaded.py must not appear here", result.violations)
                    path.write_text(original)

    def test_todo_shape_order_independent_and_range(self):
        for text in ("Exactly `body`, `p`, and `done`.", "`done`, `body`, `p`.", "Priority is 1 through 3."):
            with self.subTest(text=text):
                original = self.detail_doc.read_text()
                self.append(self.detail_doc, text)
                self.assertTrue(any("enforced by scripts/check_todo.py" in v for v in self.check().violations))
                self.detail_doc.write_text(original)

    def test_split_key_mentions_and_larger_numbers_do_not_match(self):
        self.append(self.detail_doc, "`body`\n`p`\n`done`\n132768 bytes and 12001 bytes")
        self.assertEqual(self.check().returncode, 0)

    def test_an_enforcer_named_in_no_document_is_not_a_violation(self):
        """Zero prose mentions is the state this gate exists to make reachable.

        The gate forbids a scripted rule from also being written as prose, so a
        rule that lives entirely in its script is the ideal, not a defect.  An
        earlier version required every enforcer to be named somewhere in scope,
        which forbade exactly that state and forced prose reproducing
        ``scripts/check.py --list`` (d-ah-20261001-223631).
        """
        for rule in checker.SCRIPT_RULES:
            with self.subTest(enforcer=rule.enforcer):
                originals = {p: p.read_text() for p in (self.global_doc, self.detail_doc)}
                for path, text in originals.items():
                    path.write_text(text.replace(rule.enforcer, "other.py"))
                result = self.check()
                self.assertEqual(
                    [v for v in result.violations if "is named in no document" in v], []
                )
                for path, text in originals.items():
                    path.write_text(text)

    def test_route_registration_still_enforced_when_nothing_names_the_enforcer(self):
        """Dropping the naming requirement must not take the route check with it.

        The two halves were decided together in one loop over SCRIPT_RULES, so
        the risk of removing one is that the other stops being reached.
        """
        missing = checker.SCRIPT_RULES[0].enforcer
        originals = {p: p.read_text() for p in (self.global_doc, self.detail_doc)}
        for path, text in originals.items():
            path.write_text(text.replace(missing, "other.py"))
        output = self.list_output.replace(missing, "other.py")
        self.assertIn(
            f"{self.global_doc}:0: {missing} is not registered in the route",
            self.check(output).violations,
        )
        for path, text in originals.items():
            path.write_text(text)

    def test_one_reference_per_document_that_names_enforcer(self):
        self.global_doc.write_text("# Global\n")
        self.assertEqual(self.check().returncode, 0)
        self.append(self.detail_doc, "See scripts/check_todo.py again.")
        self.assertEqual(self.check().returncode, 1)

    def test_every_enforcer_requires_runtime_registration(self):
        for rule in checker.SCRIPT_RULES:
            with self.subTest(enforcer=rule.enforcer):
                output = self.list_output.replace(rule.enforcer, "other.py")
                self.assertIn(f"{self.global_doc}:0: {rule.enforcer} is not registered in the route", self.check(output).violations)

    def test_only_check_lines_and_exact_argv_register(self):
        for output in (self.list_output.replace("CHECK ", "LOG "), self.list_output.replace(".py", ".py.extra")):
            self.assertEqual(
            sum("not registered" in v for v in self.check(output).violations),
            len(checker.SCRIPT_RULES),
        )

    def test_each_prose_rule_needs_same_document_explanation(self):
        self.detail_doc.write_text(self.names + "\n" + "\n".join(line for line, _ in checker.PROSE_RULES))
        self.append(self.global_doc, "The checker cannot enforce which item a reader takes, cannot observe the order in which a reader reads equal-priority items, and cannot know when an item has finished.")
        result = self.check()
        self.assertEqual(sum("has no sentence" in v for v in result.violations),
                         len(checker.PROSE_RULES))

    def test_prose_rules_cannot_disappear(self):
        """A rule line that is gone from every document in scope is reported as
        gone, not as missing its explanation: the two are different repairs."""
        self.detail_doc.write_text(self.names)
        self.assertEqual(
            sum("is in no document in scope" in v for v in self.check().violations),
            len(checker.PROSE_RULES),
        )

    def test_separate_explanations_pass(self):
        self.detail_doc.write_text(self.names + "\n" + "\n".join(line for line, _ in checker.PROSE_RULES) +
            "\nThe checker cannot enforce which item a reader takes."
            "\nThe checker cannot observe the order in which a reader reads equal-priority items."
            "\nThe checker cannot know when an item has finished.\n")
        self.assertEqual(self.check().returncode, 0)

    def test_read_errors_take_precedence(self):
        self.detail_doc.unlink()
        self.assertEqual(self.check().returncode, 2)
        self.assertIn("could not read file", self.check().errors[0])
        self.global_doc.write_bytes(b"\xff")
        self.assertEqual(len(self.check().errors), 2)

    def run_main(self, arguments=(), route=None):
        out, err = io.StringIO(), io.StringIO()
        route = route or subprocess.CompletedProcess([], 0, self.list_output, "")
        with mock.patch.object(
            checker, "GOVERNANCE_DOCS", (self.global_doc, self.detail_doc)
        ), mock.patch.object(
            checker, "INDEX_DOC", self.global_doc
        ), mock.patch.object(
            checker.subprocess, "run", return_value=route
        ) as run, redirect_stdout(out), redirect_stderr(err):
            code = checker.main(list(arguments))
        return code, out.getvalue(), err.getvalue(), run

    def test_cli_success_and_runtime_call(self):
        code, out, err, run = self.run_main()
        self.assertEqual((code, out, err), (0, "DOC-SCRIPT-GATE-OK\n", ""))
        self.assertEqual(run.call_args.args[0], [sys.executable, "scripts/check.py", "--list"])

    def test_cli_violations_on_stderr_only(self):
        self.append(self.global_doc, "Exactly `body`, `p`, and `done`.")
        code, out, err, _ = self.run_main()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("rule content enforced by scripts/check_todo.py", err)

    def test_cli_argument_and_route_failure_exit_two(self):
        code, out, err, run = self.run_main(["--list"])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("takes no arguments", err)
        run.assert_not_called()
        code, out, err, _ = self.run_main(route=subprocess.CompletedProcess([], 1, "", "broken"))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("route --list exited 1", err)

    def test_cli_route_spawn_error(self):
        with mock.patch.object(checker.subprocess, "run", side_effect=OSError("unavailable")), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(checker.main([]), 2)
        self.assertIn("could not run route --list", err.getvalue())


if __name__ == "__main__":
    unittest.main()
