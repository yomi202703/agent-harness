"""Tests for the grill plan skeleton check: four sections, a Validation line per phase."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_plan as checker


SECTION_WHAT = "## 1. What\n\nA tool.\n\n"
SECTION_DONE = "## 7. Done criteria (the oracle is derived from these)\n\n- it works\n\n"
SECTION_OPEN = "## 5. Open items for this discussion (first items, from the hand-off)\n\n- q1\n\n"
PHASE_0 = (
    "### Phase 0: the two checks\n\nWrite them.\n\n"
    "Validation (a): `python3 scripts/check_plan.py plan.md` returns 0.\n\n"
)
PHASE_1 = "### Phase 1: state\n\nWrite it.\n\nValidation: `python3 -m pytest -q`.\n\n"
PHASE_3_NO_VALIDATION = "### Phase 3: generation runner\n\nWrite it.\n\n"
SECTION_PHASES = "## 4. Phases\n\n" + PHASE_0 + PHASE_1


class CheckPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)

    def write_plan(self, text: str) -> Path:
        path = self.base / "plan.md"
        path.write_text(text, encoding="utf-8")
        return path

    def run_main(self, path: Path) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            returncode = checker.main([str(path)])
        return returncode, stdout.getvalue(), stderr.getvalue()

    @staticmethod
    def valid_plan() -> str:
        return "# plan\n\n" + SECTION_WHAT + SECTION_PHASES + SECTION_OPEN + SECTION_DONE

    def test_all_four_sections_with_validation_lines_pass_silently(self) -> None:
        returncode, stdout, stderr = self.run_main(self.write_plan(self.valid_plan()))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_missing_open_items_fails_and_names_the_required_name(self) -> None:
        plan = "# plan\n\n" + SECTION_WHAT + SECTION_PHASES + SECTION_DONE
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "missing section: Open items\n")

    def test_each_required_section_is_named_when_absent(self) -> None:
        sections = {
            "What": SECTION_WHAT,
            "Phases": SECTION_PHASES,
            "Open items": SECTION_OPEN,
            "Done criteria": SECTION_DONE,
        }
        for name in sections:
            with self.subTest(section=name):
                plan = "# plan\n\n" + "".join(
                    text for key, text in sections.items() if key != name
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertIn(f"missing section: {name}\n", stderr)
                self.assertEqual(stderr.count("missing section:"), 1)

    def test_section_match_is_case_insensitive_and_ignores_leading_number(self) -> None:
        plan = (
            "# plan\n\n## what\n\nx\n\n## 12. PHASES\n\n" + PHASE_1
            + "## open ITEMS now\n\nx\n\n## done Criteria\n\nx\n"
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_level_three_heading_does_not_count_as_a_section(self) -> None:
        plan = "# plan\n\n" + SECTION_WHAT + SECTION_PHASES + SECTION_DONE + "### Open items\n\nx\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: Open items\n")

    def test_phase_without_validation_line_fails_and_names_the_phase(self) -> None:
        plan = (
            "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + PHASE_0
            + PHASE_3_NO_VALIDATION + PHASE_1 + SECTION_OPEN + SECTION_DONE
        )
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 3: generation runner: no Validation line\n")

    def test_validation_line_after_the_next_heading_does_not_count(self) -> None:
        plan = (
            "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + PHASE_3_NO_VALIDATION
            + PHASE_1 + SECTION_OPEN + SECTION_DONE
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 3: generation runner: no Validation line\n")

    def test_validation_line_under_a_level_four_heading_still_counts(self) -> None:
        phase = "### Phase 2: briefs\n\n#### Notes\n\nValidation: `true`.\n\n"
        plan = (
            "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + phase
            + SECTION_OPEN + SECTION_DONE
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_validation_prose_without_colon_does_not_count(self) -> None:
        phase = "### Phase 5: owner gate\n\nValidation per phase, before any seat runs.\n\n"
        plan = (
            "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + phase
            + SECTION_OPEN + SECTION_DONE
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 5: owner gate: no Validation line\n")

    def test_validation_with_parenthesised_label_counts(self) -> None:
        for line in ("Validation (a): x", "Validation(b): x", "Validation (until Phase 3): x"):
            with self.subTest(line=line):
                phase = f"### Phase 6: adoption\n\n{line}\n\n"
                plan = (
                    "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + phase
                    + SECTION_OPEN + SECTION_DONE
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_missing_section_and_missing_validation_are_both_reported(self) -> None:
        plan = "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + PHASE_3_NO_VALIDATION + SECTION_DONE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(
            stderr,
            "missing section: Open items\nPhase 3: generation runner: no Validation line\n",
        )

    def test_absent_file_exits_two(self) -> None:
        returncode, stdout, stderr = self.run_main(self.base / "absent.md")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertIn("could not read", stderr)
        self.assertIn("absent.md", stderr)


if __name__ == "__main__":
    unittest.main()
