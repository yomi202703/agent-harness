"""Tests for the repository documentation-role validator."""

from __future__ import annotations

import io
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_doc_roles as checker


class CheckDocRolesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.global_doc = self.base / "CLAUDE.md"
        self.detail_doc = self.base / "detail.md"

    def global_text(self, rows: list[str] | None = None, tree: list[str] | None = None) -> str:
        role_rows = rows or [
            "| always-loaded knowledge | `AGENTS.md` | every time | outside fact | facts |",
            "| what is next | `docs/TODO.jsonl` | when needed | next work | body, p, done |",
            "| why | `docs/decisions/units/` | when needed | decision | record |",
            "| what went wrong | `docs/failures/` | at collection | broken premise | record |",
        ]
        tree_lines = tree or [
            "<repo>/",
            "├── docs/                             governance",
            "│   ├── TODO.jsonl                    queue",
            "│   └── decisions/                    why",
            "├── _dev/                             drafts",
            "│   └── archive/                      frozen drafts",
            "└── source/                           code",
        ]
        return "\n".join(
            [
                "# Global",
                "",
                "## Documentation governance",
                "",
                "| role | file | when it is read | when it is written | what it holds |",
                "| --- | --- | --- | --- | --- |",
                *role_rows,
                "",
                "## Repository shape",
                "",
                "```text",
                *tree_lines,
                "```",
                "",
            ]
        )

    def write_pair(self, global_text: str | None = None, detail: str = "# Detail\n") -> None:
        self.global_doc.write_text(global_text or self.global_text(), encoding="utf-8")
        self.detail_doc.write_text(detail, encoding="utf-8")

    def test_valid_pair_prints_contract_token(self) -> None:
        self.write_pair()
        stdout = io.StringIO()
        stderr = io.StringIO()
        with (
            mock.patch.object(
                checker, "GOVERNANCE_DOCS", (self.global_doc, self.detail_doc)
            ),
            mock.patch.object(checker.governance_docs, "ROOT", Path("/")),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            returncode = checker.main([])
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout.getvalue(), "ROLES-OK\n")
        self.assertEqual(stderr.getvalue(), "")

    def test_retired_role_line_fails_rule_one_with_line_number(self) -> None:
        self.write_pair(detail="- STATUS.md = session snapshot\n")
        result = checker.check_files(self.global_doc, self.detail_doc)
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"{self.detail_doc}:1: rule 1", "\n".join(result.violations))

    def test_archive_in_prose_outside_role_line_passes(self) -> None:
        self.write_pair(detail="An archive mention in prose is not a role line.\n")
        self.assertEqual(checker.check_files(self.global_doc, self.detail_doc).returncode, 0)

    def test_a_live_path_carrying_a_retired_name_passes_rule_one(self) -> None:
        """Two retired role names are live directory names now.

        `harness/global/reference/` holds the conditional-read role documents
        and `_dev/archive/` is in the repository shape the index prints, so a
        role line defining either was refused for naming a retired role
        (d-ah-20261001-230352).
        """
        for line in ("- harness/global/reference/ = the role documents\n",
                     "- _dev/archive/ = frozen drafts\n"):
            with self.subTest(line=line.strip()):
                self.write_pair(detail=line)
                result = checker.check_files(self.global_doc, self.detail_doc)
                self.assertEqual(result.returncode, 0, "\n".join(result.violations))

    def test_the_bare_retired_name_is_still_refused(self) -> None:
        """What the qualification excludes is the path, not the word."""
        for line in ("- reference/ = conditional detail\n",
                     "- docs/reference/ = conditional detail\n",
                     "- archive = frozen decisions\n",
                     "- docs/archive/ = the prose ledger\n",
                     "- owner-rulings.md = standing conventions\n"):
            with self.subTest(line=line.strip()):
                self.write_pair(detail=line)
                result = checker.check_files(self.global_doc, self.detail_doc)
                self.assertEqual(result.returncode, 1, line)
                self.assertIn(f"{self.detail_doc}:1: rule 1", "\n".join(result.violations))

    def test_four_governance_rows_fail_rule_two(self) -> None:
        rows = [
            "| always-loaded knowledge | `AGENTS.md` | every time | outside fact | facts |",
            "| what is next | `docs/TODO.jsonl` | when needed | next work | queue |",
            "| why | `docs/decisions/units/` | when needed | decision | record |",
            "| notes | `docs/notes.md` | when needed | note | notes |",
        ]
        self.write_pair(self.global_text(rows=rows))
        result = checker.check_files(self.global_doc, self.detail_doc)
        self.assertEqual(result.returncode, 1)
        self.assertIn("rule 2", "\n".join(result.violations))

    def test_two_governance_rows_fail_rule_two(self) -> None:
        rows = [
            "| always-loaded knowledge | `AGENTS.md` | every time | outside fact | facts |",
            "| what is next | `docs/TODO.jsonl` | when needed | next work | queue |",
        ]
        self.write_pair(self.global_text(rows=rows))
        result = checker.check_files(self.global_doc, self.detail_doc)
        self.assertEqual(result.returncode, 1)
        self.assertIn("rule 2", "\n".join(result.violations))

    def test_cap_number_in_governance_section_fails_rule_three(self) -> None:
        text = self.global_text().replace(
            "\n## Repository shape", "\nA local cap is 32768 bytes.\n\n## Repository shape"
        )
        self.write_pair(text)
        result = checker.check_files(self.global_doc, self.detail_doc)
        self.assertEqual(result.returncode, 1)
        self.assertIn("rule 3", "\n".join(result.violations))

    def test_retired_docs_tree_entry_fails_rule_four_with_line_number(self) -> None:
        tree = [
            "<repo>/",
            "├── docs/                             governance",
            "│   ├── TODO.jsonl                    queue",
            "│   └── STATUS.md                     snapshot",
            "└── source/                           code",
        ]
        self.write_pair(self.global_text(tree=tree))
        result = checker.check_files(self.global_doc, self.detail_doc)
        self.assertEqual(result.returncode, 1)
        message = "\n".join(result.violations)
        self.assertIn("rule 4", message)
        self.assertRegex(message, rf"{re.escape(str(self.global_doc))}:\d+: rule 4")

    def test_dev_archive_outside_docs_tree_passes_rule_four(self) -> None:
        self.write_pair()
        self.assertEqual(checker.check_files(self.global_doc, self.detail_doc).returncode, 0)

    def test_missing_file_exits_two(self) -> None:
        self.detail_doc.write_text("# Detail\n", encoding="utf-8")
        result = checker.check_files(self.global_doc, self.detail_doc)
        self.assertEqual(result.returncode, 2)
        self.assertIn("could not read file", "\n".join(result.errors))


if __name__ == "__main__":
    unittest.main()
