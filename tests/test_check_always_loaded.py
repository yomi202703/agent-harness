"""Tests for the always-loaded document validator."""

from __future__ import annotations

import io
import json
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

    def freeze(self, text: str) -> Path:
        ledger = self.base / "frozen.md"
        ledger.write_text(text, encoding="utf-8")
        (self.root / "README.md").write_text(
            "# decisions\n\n## Frozen prose ledger\n`frozen.md` is frozen.\n"
            "\n## Where new decisions go\n`docs/decisions/units/new.md`\n",
            encoding="utf-8",
        )
        return ledger

    def test_unit_pointer_resolves(self) -> None:
        path = self.write("unit.md", f"- rule ({self.unit_id})\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

    def test_sequence_resolves_in_frozen_ledger(self) -> None:
        self.freeze("## 2026-08-29 続21\nfixture\n")
        path = self.write("sequence.md", "- rule (→decisions 続21)\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

    def test_missing_sequence_fails(self) -> None:
        self.freeze("## 2026-08-29 続21\n")
        path = self.write("sequence.md", "- rule (→decisions 続99)\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.details[0]["rule"], "no-pointer")

    def test_date_resolves_in_frozen_ledger(self) -> None:
        self.freeze("## 2026-08-29 fixture\n")
        path = self.write("date.md", "- rule (→decisions 2026-08-29)\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

    def test_missing_date_heading_fails(self) -> None:
        self.freeze("## 2026-08-28 fixture\nmentions 2026-08-29\n")
        path = self.write("date.md", "- rule (→decisions 2026-08-29)\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 1)

    def test_parenthesized_bare_date_fails_even_with_freeze(self) -> None:
        self.freeze("## 2026-08-29 fixture\n")
        path = self.write("date.md", "- rule （2026-08-29）\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 1)

    def test_legacy_forms_require_freeze_pointer(self) -> None:
        (self.base / "frozen.md").write_text("## 2026-08-29 続21\n", encoding="utf-8")
        for token in ("続21", "decisions 2026-08-29"):
            with self.subTest(token=token):
                path = self.write("rule.md", f"- rule ({token})\n")
                self.assertEqual(checker.check_files([path], self.root).returncode, 1)

    def test_missing_frozen_ledger_exits_two_and_names_path(self) -> None:
        ledger = self.freeze("fixture\n")
        ledger.unlink()
        path = self.write("rule.md", "- rule (続21)\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 2)
        self.assertIn(str(ledger), "\n".join(result.errors))

    def test_json_keeps_whole_long_bullet_and_stderr_preview(self) -> None:
        missing = "d-fixture-20260101-999"
        bullet = "- " + "x" * 60 + f" ({missing})\n"
        path = self.write("long.md", bullet)
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = checker.main(["--json", "--decisions-root", str(self.root), str(path)])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stdout.getvalue())["violations"], [
            {"path": str(path), "rule": "missing-target", "bullet": bullet}
        ])
        self.assertIn(repr(bullet[:40]), stderr.getvalue())
        self.assertIn(f"pointer {missing} has 0 target files", stderr.getvalue())

    def test_multiple_roots_use_order_and_override(self) -> None:
        other = self.base / "report" / "decisions"
        (other / "units").mkdir(parents=True)
        (other / "relations").mkdir()
        path = self.write("rule.md", f"- rule ({self.unit_id})\n")
        result = checker.check_files([path])
        self.assertEqual(result.returncode, 0)
        self.assertIn(f"using {self.root.resolve()}", "\n".join(result.diagnostics))
        self.assertEqual(checker.check_files([path], other).returncode, 1)
        self.assertFalse(checker.check_files([path], other).diagnostics)

    def test_readme_relative_freeze_path(self) -> None:
        self.freeze("## 2026-08-29 fixture\n")
        (self.root / "README.md").write_text(
            "## Frozen prose ledger\n`../../frozen.md` is frozen.\n", encoding="utf-8"
        )
        path = self.write("rule.md", "- rule (decisions2026-08-29)\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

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
            "file-at-cap.md", checker._fenced_filler(prefix_size) + bullet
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

    def test_a_table_row_carrying_a_rule_needs_a_pointer(self) -> None:
        """Both per-bullet rules stopped at the first non-bullet line.

        The layer's own role table is five such lines, so a rule written as a
        table row was inspected by neither (d-ah-20261001-231540).
        """
        path = self.write("table.md", "| role | file |\n| --- | --- |\n| a | b |\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("0 decision unit pointers", "\n".join(result.violations))

    def test_a_pointer_anywhere_in_the_block_satisfies_it(self) -> None:
        path = self.write(
            "table.md",
            f"| role | file |\n| --- | --- |\n| a | b |\nSettled by ({self.unit_id}).\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

    def test_a_block_is_measured_against_the_bullet_cap(self) -> None:
        body = f"Prose rule ({self.unit_id}). "
        filler = "x" * (1_201 - len((body + "\n").encode("utf-8")))
        path = self.write("prose.md", body + filler + "\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("1201", "\n".join(result.violations))

    def test_a_blocks_pointer_must_resolve(self) -> None:
        path = self.write("prose.md", "Prose rule (d-fixture-20260101-999).\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("0 target files", "\n".join(result.violations))

    def test_a_heading_is_not_a_block(self) -> None:
        path = self.write("head.md", f"# Title\n\n## Section\n\n- rule ({self.unit_id})\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

    def test_a_fenced_literal_is_not_a_block(self) -> None:
        """The repository shape tree is one; a pointer inside it is a diagram edit."""
        path = self.write(
            "fence.md",
            f"- rule ({self.unit_id})\n\n```text\nrepo/\n└── docs/\n```\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

    def test_a_bullet_ends_at_the_blank_line_before_the_next_section(self) -> None:
        """The heading, table and paragraph that follow a section's last bullet
        are the next section's, and the table is already a block of its own.
        Measured 2026-10-05: the language-policy bullet of the global layer
        carried the whole role table and sat within one row of the cap."""
        table = "| a | b |\n| --- | --- |\n" + f"| {'t' * 600} | x ({self.unit_id}) |\n"
        path = self.write(
            "section.md",
            f"- short rule ({self.unit_id})\n\n## Next\n\n{table}\n"
            f"Trailing paragraph {'p' * 500} ({self.unit_id})\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 0, result.violations)
        self.assertEqual(checker._bullets(path.read_text())[0], f"- short rule ({self.unit_id})\n")

    def test_an_indented_paragraph_after_a_blank_line_stays_in_the_bullet(self) -> None:
        text = f"- rule ({self.unit_id})\n\n  still the item\n\nNot the item\n"
        self.assertEqual(checker._bullets(text), [f"- rule ({self.unit_id})\n\n  still the item\n"])

    def test_a_wrapped_bullets_continuation_is_not_a_block(self) -> None:
        """The pointer on the bullet's last line covers its first lines too."""
        self.freeze("## 2026-08-02 fixture\n")
        text = ("- **A rule that wraps over\n  three lines.** Reasons follow\n"
                "  here. (decisions 2026-08-02)\n"
                f"- second wraps\n  again ({self.unit_id})\n")
        self.assertEqual(checker._unbulleted_blocks(text), [])
        path = self.write("wrapped.md", text)
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

    def test_adjacent_bullets_are_not_merged_into_one_block(self) -> None:
        """A block splitter over bullets would weaken the per-bullet cap.

        Two bullets with no blank line between them measure as two, each
        against the cap, not as one group that passes because the group is
        what got measured (d-ah-20261001-231540).
        """
        half = "y" * 700
        path = self.write(
            "pair.md",
            f"- one {half} ({self.unit_id})\n- two {half} ({self.unit_id})\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

    def test_a_list_lead_in_needs_no_pointer_of_its_own(self) -> None:
        """The rules are in the list below it, each already carrying one.

        Found by running the block rule against this repository's root
        AGENTS.md, where two of three unpointed blocks were lead-ins
        (d-ah-20261001-231540).
        """
        path = self.write(
            "lead.md",
            f"Two symlinks point into this tree:\n- one ({self.unit_id})\n")
        self.assertEqual(checker.check_files([path], self.root).returncode, 0)

    def test_a_rule_written_as_a_paragraph_still_needs_a_pointer(self) -> None:
        path = self.write("para.md", "Editing the generated file is the mistake.\n")
        result = checker.check_files([path], self.root)
        self.assertEqual(result.returncode, 1)
        self.assertIn("0 decision unit pointers", "\n".join(result.violations))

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
