"""Tests for the always-loaded document validator."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_always_loaded as checker


class CheckAlwaysLoadedTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.root = self.base / "docs" / "decisions"
        self.units = self.root / "units"
        self.relations = self.root / "relations"
        self.units.mkdir(parents=True)
        self.relations.mkdir()
        self.unit_id = "d-fixture-20260101-001"
        (self.units / f"{self.unit_id}.md").write_text(
            "fixture\n", encoding="utf-8"
        )

    def write(self, name: str, text: str) -> Path:
        path = self.base / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_file_size_rule_fires_and_reports_measured_number(self) -> None:
        path = self.base / "large.md"
        path.write_bytes(b"x" * 32_769)
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("32769", "\n".join(result.violations))

    def test_bullet_size_rule_fires_and_reports_measured_number(self) -> None:
        path = self.write("large-bullet.md", checker._exact_bullet(1_201, self.unit_id))
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("1201", "\n".join(result.violations))

    def test_missing_pointer_rule_fires_and_reports_zero(self) -> None:
        path = self.write("no-pointer.md", "- observable rule only\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("0 decision unit pointers", "\n".join(result.violations))

    def test_missing_target_rule_fires_and_names_id(self) -> None:
        missing = "d-fixture-20260101-999"
        path = self.write("missing-target.md", f"- rule ({missing})\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        message = "\n".join(result.violations)
        self.assertIn(missing, message)
        self.assertIn("0 target files", message)

    def test_file_size_boundary_is_inclusive(self) -> None:
        bullet = checker._exact_bullet(80, self.unit_id)
        prefix_size = checker.FILE_CAP - len(bullet.encode("utf-8"))
        passing = self.write(
            "file-at-cap.md", ("x" * (prefix_size - 1)) + "\n" + bullet
        )
        self.assertEqual(len(passing.read_bytes()), 32_768)
        self.assertEqual(checker.check_files([passing], self.root).returncode, 0)

        failing = self.base / "file-over-cap.md"
        failing.write_bytes(passing.read_bytes() + b"x")
        result = checker.check_files([failing], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("32769", "\n".join(result.violations))

    def test_bullet_size_boundary_is_inclusive(self) -> None:
        passing = self.write(
            "bullet-at-cap.md", checker._exact_bullet(1_200, self.unit_id)
        )
        self.assertEqual(checker.check_files([passing], self.root).returncode, 0)

        failing = self.write(
            "bullet-over-cap.md", checker._exact_bullet(1_201, self.unit_id)
        )
        result = checker.check_files([failing], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("1201", "\n".join(result.violations))

    def test_bare_date_is_not_a_pointer(self) -> None:
        path = self.write("date.md", "- ruling from 2026-07-17\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("0 decision unit pointers", "\n".join(result.violations))

    def test_prose_ledger_filename_is_not_a_pointer(self) -> None:
        path = self.write(
            "prose.md", "- see 2026-07-17-english-unification.md\n"
        )
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("0 decision unit pointers", "\n".join(result.violations))

    def test_nested_lines_belong_to_the_top_level_bullet(self) -> None:
        base = f"- rule ({self.unit_id})\n  - nested\n  continuation "
        target = 1_201
        filler = "x" * (target - len((base + "\n").encode("utf-8")))
        path = self.write("nested.md", base + filler + "\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("1201", "\n".join(result.violations))

    def test_no_path_exits_two(self) -> None:
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            returncode = checker.main([])
        self.assertEqual(returncode, 2)
        self.assertIn("no paths", stderr.getvalue())

    def test_unreadable_path_exits_two(self) -> None:
        result = checker.check_files([self.base], self.root)
        self.assertEqual(result.returncode, 2)
        self.assertIn("could not read", "\n".join(result.errors))

    def test_missing_decisions_root_exits_two(self) -> None:
        isolated = self.base / "isolated" / "more"
        isolated.mkdir(parents=True)
        path = isolated / "rules.md"
        path.write_text(f"- rule ({self.unit_id})\n", encoding="utf-8")
        # Move the candidate outside the fixture ledger's upward path.
        with tempfile.TemporaryDirectory() as other:
            other_path = Path(other) / "rules.md"
            other_path.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
            result = checker.check_files([other_path])
        self.assertEqual(result.returncode, 2)
        self.assertIn("no decisions root", "\n".join(result.errors))

    def test_self_test_prints_only_contract_token(self) -> None:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            returncode = checker.main(["--self-test"])
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout.getvalue(), "ALWAYS-LOADED-SELFTEST-OK\n")
        self.assertEqual(stderr.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
