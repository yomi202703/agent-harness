"""Every kept test added after a binding revision carries an evidence line.

Every fixture is a real git repository: grandfathering reads the base revision
through git, and a stand-in for git would be testing the stand-in.
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_test_evidence as checker

OLD = '''import unittest


class OldTests(unittest.TestCase):
    def test_old(self):
        pass


def test_module_old():
    pass
'''


def line(guard: str, **change: object) -> dict:
    record = {
        "guard": guard, "ground": "contract", "contract": "d-fixture",
        "red": {"rev": "abc123", "assertion": "AssertionError: 1 != 0"},
        "green": {"rev": "def456"}, "status": "VERIFIED",
    }
    record.update(change)
    return record


class EvidenceFixture(unittest.TestCase):
    """A repository whose base holds two grandfathered tests."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Evidence Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.hooksPath", "/dev/null")
        self.write("tests/test_old.py", OLD)
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.evidence()

    def git(self, *args: str) -> str:
        result = subprocess.run(("git", "-C", str(self.root)) + args,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0,
                         f"git {' '.join(args)}: {result.stderr}")
        return result.stdout

    def write(self, relative: str, text: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def evidence(self, *records: object, directory: str = "tests",
                 base: str | None = None) -> None:
        rows = [json.dumps({"base": base or self.base})]
        rows += [r if isinstance(r, str) else json.dumps(r) for r in records]
        self.write(f"{directory}/EVIDENCE.jsonl", "\n".join(rows) + "\n")

    def check(self):
        return checker.check_root(self.root)

    def assertOneViolation(self, needle: str) -> str:
        result = self.check()
        self.assertEqual(result.returncode, 1, result)
        self.assertEqual(len(result.violations), 1, result.violations)
        self.assertIn(needle, result.violations[0])
        return result.violations[0]


class AdmissionTests(EvidenceFixture):
    def test_grandfathered_tests_pass_without_lines(self) -> None:
        result = self.check()
        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.bound, ("tests",))

    def test_a_new_test_without_a_line_is_refused(self) -> None:
        self.write("tests/test_new.py", "def test_new():\n    assert True\n")
        violation = self.assertOneViolation(
            "tests/test_new.py::test_new was added after")
        self.assertIn("has no line naming it", violation)

    def test_a_new_method_in_a_grandfathered_file_is_refused(self) -> None:
        self.write("tests/test_old.py",
                   OLD + "\n\nclass More:\n    def test_more(self):\n        pass\n")
        self.assertOneViolation("tests/test_old.py::More::test_more was added")

    def test_a_new_test_with_a_line_is_accepted(self) -> None:
        self.write("tests/test_new.py", "def test_new():\n    assert True\n")
        self.evidence(line("tests/test_new.py::test_new"))
        self.assertEqual(self.check().returncode, 0)

    def test_a_finding_ground_with_its_name_is_accepted(self) -> None:
        self.write("tests/test_new.py", "async def test_new():\n    pass\n")
        self.evidence(line("tests/test_new.py::test_new", ground="finding",
                           finding="duplicate-prompt", contract=None,
                           status="UNVERIFIED"))
        self.assertEqual(self.check().returncode, 0)

    def test_a_renamed_test_is_a_new_test(self) -> None:
        self.write("tests/test_old.py", OLD.replace("test_old", "test_renamed"))
        self.assertOneViolation("OldTests::test_renamed was added")

    def test_a_stale_line_is_refused(self) -> None:
        self.evidence(line("tests/test_old.py::OldTests::test_gone"))
        self.assertOneViolation(
            "tests/test_old.py::OldTests::test_gone names a test that does not exist")

    def test_a_line_for_a_deleted_file_is_stale(self) -> None:
        self.write("tests/test_new.py", "def test_new():\n    pass\n")
        self.evidence(line("tests/test_new.py::test_new"))
        (self.root / "tests/test_new.py").unlink()
        self.assertOneViolation("names a test that does not exist")

    def test_nested_functions_and_helpers_are_not_tests(self) -> None:
        self.write("tests/test_new.py",
                   "def helper():\n    def test_inner():\n        pass\n")
        self.write("tests/helpers.py", "def test_not_collected():\n    pass\n")
        self.assertEqual(self.check().returncode, 0)


class MalformedTests(EvidenceFixture):
    def setUp(self) -> None:
        super().setUp()
        self.write("tests/test_new.py", "def test_new():\n    pass\n")
        self.guard = "tests/test_new.py::test_new"

    def test_each_malformed_guard_line_is_refused(self) -> None:
        cases = {
            "not JSON": "{not json",
            "not a JSON object": "[1, 2]",
            "not a node id": line("tests/test_new.py"),
            "is not under tests/": line("other/test_new.py::test_new"),
            "ground is not one of": line(self.guard, ground="hunch"),
            "no 'contract' key names it": line(self.guard, contract=""),
            "red is not an object": line(self.guard, red={"rev": "abc"}),
            "green is not an object": line(self.guard, green={}),
            "status is not one of": line(self.guard, status="PASSED"),
        }
        for needle, record in cases.items():
            with self.subTest(needle=needle):
                self.evidence(record, line(self.guard))
                violation = self.assertOneViolation(":2: malformed line")
                self.assertIn(needle, violation)

    def test_a_missing_or_bad_header_is_refused(self) -> None:
        cases = {
            "first line must be": [json.dumps(line(self.guard))],
            "and nothing else": [json.dumps({"base": self.base, "x": 1})],
            "not a commit": [json.dumps({"base": "0" * 40})],
            "": [],
        }
        for needle, rows in cases.items():
            with self.subTest(needle=needle or "empty file"):
                self.write("tests/EVIDENCE.jsonl",
                           "".join(r + "\n" for r in rows))
                violation = self.assertOneViolation("EVIDENCE.jsonl:1:")
                self.assertIn(needle, violation)

    def test_a_guard_named_twice_is_refused(self) -> None:
        self.evidence(line(self.guard), line(self.guard))
        self.assertOneViolation(":3: tests/test_new.py::test_new is already named")

    def test_a_test_file_that_does_not_parse_is_refused(self) -> None:
        self.evidence(line(self.guard))
        self.write("tests/test_broken.py", "def test_x(:\n")
        self.assertOneViolation("tests/test_broken.py does not parse")


class DirectoryTests(EvidenceFixture):
    def test_each_skill_test_directory_binds_on_its_own(self) -> None:
        self.write("skills/s/scripts/tests/test_s.py", "def test_s():\n    pass\n")
        self.evidence(directory="skills/s/scripts/tests")
        self.assertOneViolation(
            "skills/s/scripts/tests/test_s.py::test_s was added after")
        self.evidence(line("skills/s/scripts/tests/test_s.py::test_s"),
                      directory="skills/s/scripts/tests")
        result = self.check()
        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.bound, ("tests", "skills/s/scripts/tests"))

    def test_a_directory_without_evidence_is_unbound_not_refused(self) -> None:
        self.write("skills/s/scripts/tests/test_s.py", "def test_s():\n    pass\n")
        result = self.check()
        self.assertEqual(result.returncode, 0, result)
        self.assertEqual(result.unbound, ("skills/s/scripts/tests",))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(checker.main(["--root", str(self.root)]), 0)
        self.assertIn("skills/s/scripts/tests/ has no EVIDENCE.jsonl; unbound",
                      out.getvalue())

    def test_a_subdirectory_of_a_repository_is_an_error(self) -> None:
        result = checker.check_root(self.root / "tests")
        self.assertEqual(result.returncode, 2)
        self.assertIn("not its root", result.errors[0])

    def test_the_command_line_reports_on_stderr_and_returns_one(self) -> None:
        self.write("tests/test_new.py", "def test_new():\n    pass\n")
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = checker.main(["--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("tests/test_new.py::test_new", err.getvalue())


if __name__ == "__main__":
    unittest.main()
