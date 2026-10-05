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

    # A4: a heading satisfies a section name exactly or past a non-alphanumeric character.

    def test_headings_that_continue_a_name_past_a_word_boundary_pass(self) -> None:
        plan = (
            "# plan\n\n## 1. What\n\nx\n\n## 4. Phases\n\n" + PHASE_1
            + "## 5. Open items for this discussion (first items)\n\nx\n\n"
            + "## 7. Done criteria (the oracle is derived from these)\n\nx\n"
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_headings_that_merely_begin_with_a_name_satisfy_none(self) -> None:
        plan = (
            "# plan\n\n## Whatever\n\nx\n\n## Done criterias\n\nx\n\n## Open itemsXYZ\n\nx\n\n"
            "## PhasesXYZ\n\n" + PHASE_1
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(
            stderr,
            "missing section: What\nmissing section: Done criteria\n"
            "missing section: Open items\nmissing section: Phases\n",
        )

    def test_a_name_continued_by_a_digit_does_not_satisfy_it(self) -> None:
        plan = "# plan\n\n" + SECTION_WHAT + SECTION_PHASES + "## Open items2\n\nx\n\n" + SECTION_DONE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: Open items\n")

    # A3: fenced code blocks hide headings and Validation lines.

    def test_headings_and_validation_lines_inside_a_fence_do_not_count(self) -> None:
        plan = (
            "intro\n```markdown\n## What\n## Done criteria\n## Open items\n## Phases\n"
            "### Phase 1: a\nValidation: x\n```\n"
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(
            stderr,
            "missing section: What\nmissing section: Done criteria\n"
            "missing section: Open items\nmissing section: Phases\nno phase headings\n",
        )

    def test_validation_line_only_inside_a_fence_leaves_the_phase_unvalidated(self) -> None:
        for opener, closer in (("```", "```"), ("~~~~", "~~~~"), ("   ```python", "```")):
            with self.subTest(fence=opener):
                phase = f"### Phase 3: generation runner\n\n{opener}\nValidation: `x`\n{closer}\n\n"
                plan = (
                    "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + phase
                    + SECTION_OPEN + SECTION_DONE
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 3: generation runner: no Validation line\n")

    def test_a_fenced_heading_does_not_end_the_phase_block(self) -> None:
        phase = (
            "### Phase 2: briefs\n\n```\n## not a heading\n### Phase 9: not a phase\n```\n\n"
            "Validation: `true`.\n\n"
        )
        plan = "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + phase + SECTION_OPEN + SECTION_DONE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_fence_indented_four_spaces_is_not_a_fence(self) -> None:
        plan = self.valid_plan() + "    ```\n## ignored\n    ```\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A8: a fence closes only on a fence of the same character, at least as long as the
    # opener, with nothing but spaces after it (CommonMark 4.5).

    ALL_FOUR_AND_A_PHASE = (
        "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n"
    )
    ALL_HIDDEN = (
        "missing section: What\nmissing section: Done criteria\n"
        "missing section: Open items\nmissing section: Phases\nno phase headings\n"
    )

    def test_a_tilde_fence_does_not_close_a_backtick_block(self) -> None:
        plan = "```markdown\n~~~\n" + self.ALL_FOUR_AND_A_PHASE + "```\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_backtick_fence_does_not_close_a_tilde_block(self) -> None:
        plan = "~~~\n```\n" + self.ALL_FOUR_AND_A_PHASE + "~~~\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_shorter_fence_does_not_close_a_longer_block(self) -> None:
        plan = "````\n```\n" + self.ALL_FOUR_AND_A_PHASE + "````\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_fence_with_an_info_string_does_not_close_a_block(self) -> None:
        plan = "```text\n```markdown\n" + self.ALL_FOUR_AND_A_PHASE + "```\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_block_closed_by_a_longer_fence_passes(self) -> None:
        plan = "```\nx\n````\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_closing_fence_may_carry_trailing_spaces_and_indentation(self) -> None:
        plan = "~~~python\nx\n   ~~~   \n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_block_left_open_runs_to_the_end_of_the_file(self) -> None:
        plan = "# plan\n\n```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_the_opening_fence_may_carry_an_info_string(self) -> None:
        plan = self.valid_plan() + "```markdown\n## ignored\n### Phase 9: ignored\n```\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A10: `### Phase` is a phase heading only at the end of the line or before a
    # character that is not a letter or digit.

    def test_phasebook_and_phases_level_three_headings_are_not_phase_headings(self) -> None:
        for head in ("### Phasebook\n", "### Phases\n", "### Phase1: a\n"):
            with self.subTest(head=head.strip()):
                plan = (
                    "## What\n## Done criteria\n## Open items\n## Phases\n" + head
                    + "Validation: `x`\n"
                )
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "no phase headings\n")

    def test_phase_followed_by_a_non_alphanumeric_character_or_the_end_is_a_phase_heading(
        self,
    ) -> None:
        for head in ("### Phase: a\n", "### Phase\n", "### Phase 1: a\n", "### Phase-2\n"):
            with self.subTest(head=head.strip()):
                plan = (
                    "## What\n## Done criteria\n## Open items\n## Phases\n" + head
                    + "Validation: `x`\n"
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_phase_heading_without_validation_still_names_itself(self) -> None:
        plan = "## What\n## Done criteria\n## Open items\n## Phases\n### Phase: a\n\nx\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase: a: no Validation line\n")

    def test_a_phasebook_heading_still_ends_the_preceding_phase_block(self) -> None:
        plan = (
            "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + PHASE_3_NO_VALIDATION
            + "### Phasebook\n\nValidation: `x`\n\n" + PHASE_1 + SECTION_OPEN + SECTION_DONE
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 3: generation runner: no Validation line\n")

    # A5: a plan without any phase heading is refused.

    def test_four_sections_without_a_phase_heading_are_refused(self) -> None:
        plan = "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\nnone yet\n\n" + SECTION_OPEN + SECTION_DONE
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "no phase headings\n")

    def test_no_phase_headings_is_reported_after_missing_sections(self) -> None:
        plan = "# plan\n\n" + SECTION_WHAT + "## 4. Phases\n\n" + SECTION_DONE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: Open items\nno phase headings\n")

    # A12: a Validation line counts only with something other than spaces or tabs
    # after the colon.

    def test_validation_with_nothing_after_the_colon_does_not_count(self) -> None:
        for vline in ("Validation:\n", "Validation:   \n", "Validation (manual):\n", "Validation:\t\n"):
            with self.subTest(line=vline.rstrip("\n")):
                plan = (
                    "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n" + vline
                )
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_validation_with_content_after_the_colon_counts(self) -> None:
        for vline in ("Validation: seen red\n", "Validation: `x`\n", "Validation (manual):  x\n"):
            with self.subTest(line=vline.rstrip("\n")):
                plan = (
                    "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n" + vline
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    # A15: a phase heading with no Validation line at all is named.

    def test_phase_with_prose_only_and_no_validation_line_is_named(self) -> None:
        plan = "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nsome text\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    # A13: HTML comment blocks (CommonMark 4.6, type 2) hide every line of theirs.

    def test_everything_inside_a_comment_block_is_hidden(self) -> None:
        plan = "<!--\n" + self.ALL_FOUR_AND_A_PHASE + "-->\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_comment_opener_indented_up_to_three_spaces_opens_a_block(self) -> None:
        plan = "   <!--\n" + self.ALL_FOUR_AND_A_PHASE + "-->\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_comment_opener_indented_four_spaces_opens_nothing(self) -> None:
        plan = "    <!--\n" + self.ALL_FOUR_AND_A_PHASE + "-->\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_one_line_comment_hides_only_its_line(self) -> None:
        plan = "<!-- a note -->\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_comment_opener_inside_a_fence_is_content(self) -> None:
        plan = "```\n<!--\n```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_fence_inside_a_comment_block_is_content(self) -> None:
        plan = "<!--\n```\n-->\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_comment_block_left_open_runs_to_the_end_of_the_file(self) -> None:
        plan = "<!--\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_the_closing_line_of_a_comment_block_is_dropped_too(self) -> None:
        plan = (
            "<!--\n## What -->\n## Done criteria\n## Open items\n## Phases\n"
            "### Phase 1: a\nValidation: `x`\n"
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: What\n")

    # A14: an ATX heading may be indented one to three spaces (CommonMark 4.2);
    # four spaces make indented code.

    def test_an_indented_phase_heading_without_validation_is_named_without_indent(self) -> None:
        plan = self.ALL_FOUR_AND_A_PHASE + "   ### Phase 2: b\ntext\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    def test_a_section_heading_indented_one_space_satisfies_its_section(self) -> None:
        plan = " ## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_section_heading_indented_four_spaces_satisfies_nothing(self) -> None:
        plan = "    ## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: What\n")

    def test_a_phase_heading_indented_four_spaces_is_not_a_phase_heading(self) -> None:
        plan = self.ALL_FOUR_AND_A_PHASE + "    ### Phase 2: b\ntext\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_an_indented_heading_ends_the_preceding_phase_block(self) -> None:
        plan = (
            "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n"
            "  ## Notes\nValidation: `x`\n"
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    # A25: a Validation line indented one to three spaces counts, like a heading;
    # four spaces make indented code and a list item is not a Validation line.

    def test_a_validation_line_indented_one_to_three_spaces_counts(self) -> None:
        for indent in (" ", "  ", "   "):
            with self.subTest(indent=len(indent)):
                plan = (
                    "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n"
                    f"{indent}Validation: `x`\n"
                )
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    def test_a_validation_line_indented_four_spaces_does_not_count(self) -> None:
        plan = (
            "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n"
            "    Validation: `x`\n"
        )
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_validation_list_item_does_not_count(self) -> None:
        for vline in ("- Validation: `x`\n", "* Validation: `x`\n", "1. Validation: `x`\n"):
            with self.subTest(line=vline.rstrip("\n")):
                plan = (
                    "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n" + vline
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_an_indented_validation_line_still_needs_content_after_the_colon(self) -> None:
        plan = "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n  Validation:\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    # A19: a closing fence may be followed by spaces or tabs (CommonMark 4.5).

    def test_a_closing_fence_followed_by_a_tab_closes_the_block(self) -> None:
        for closer in ("```\t\n", "``` \t \n", "```\t\t\n"):
            with self.subTest(closer=repr(closer)):
                plan = "```\nx\n" + closer + self.ALL_FOUR_AND_A_PHASE
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    # A21: the other six HTML block kinds (CommonMark 4.6) hide their lines as
    # comment blocks (A13) do.

    HTML_BLOCKS = (
        ("pre", "<pre>\n", "</pre>\n"),
        ("script", "<script>\n", "</script>\n"),
        ("style", "<style>\n", "</style>\n"),
        ("textarea", "<textarea>\n", "</textarea>\n"),
        ("php", "<?php\n", "?>\n"),
        ("doctype", "<!DOCTYPE html\n", ">\n"),
        ("cdata", "<![CDATA[\n", "]]>\n"),
        ("div", "<div>\n", "</div>\n"),
        ("custom", "<custom>\n", "</custom>\n"),
    )

    def test_a_plan_inside_an_html_block_of_any_kind_is_hidden(self) -> None:
        for name, opener, closer in self.HTML_BLOCKS:
            with self.subTest(kind=name):
                plan = opener + self.ALL_FOUR_AND_A_PHASE + closer
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_html_tag_names_are_case_insensitive(self) -> None:
        for opener, closer in (("<PRE>\n", "</Pre>\n"), ("<DIV>\n", "</DIV>\n"), ("<Script>\n", "</SCRIPT>\n")):
            with self.subTest(opener=opener.strip()):
                plan = opener + self.ALL_FOUR_AND_A_PHASE + closer
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_block_tag_block_ends_at_the_blank_line_which_is_not_part_of_it(self) -> None:
        plan = "<div>\n</div>\n\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_complete_tag_block_ends_at_the_blank_line(self) -> None:
        plan = "<custom>\n\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_raw_text_block_does_not_end_at_a_blank_line(self) -> None:
        plan = "<pre>\n\n" + self.ALL_FOUR_AND_A_PHASE + "</pre>\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_kinds_one_to_five_may_open_and_close_on_one_line(self) -> None:
        for line in ("<pre>x</pre>\n", "<?php echo 1; ?>\n", "<!DOCTYPE html>\n", "<![CDATA[x]]>\n"):
            with self.subTest(line=line.strip()):
                plan = line + self.ALL_FOUR_AND_A_PHASE
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_block_tag_with_attributes_or_a_closing_tag_opens_a_block(self) -> None:
        for opener in ('<div class="x">\n', "</div>\n", "<table\n", "<hr/>\n"):
            with self.subTest(opener=opener.strip()):
                plan = opener + self.ALL_FOUR_AND_A_PHASE
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_complete_tag_with_attributes_opens_a_block_but_an_incomplete_one_does_not(self) -> None:
        for opener, want in (
            ('<custom data-x="1" y>\n', 1),
            ("<custom />\n", 1),
            ("</custom>  \n", 1),
            ("<custom\n", 0),
            ("<custom> text\n", 0),
            ("</pre>\n", 0),
        ):
            with self.subTest(opener=opener.rstrip("\n")):
                plan = opener + self.ALL_FOUR_AND_A_PHASE
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, want)
                self.assertEqual(stderr, self.ALL_HIDDEN if want else "")

    def test_an_html_block_opener_indented_four_spaces_opens_nothing(self) -> None:
        for opener in ("    <pre>\n", "    <div>\n", "    <custom>\n"):
            with self.subTest(opener=opener.strip()):
                plan = opener + self.ALL_FOUR_AND_A_PHASE
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_an_html_block_opener_inside_a_fence_is_content(self) -> None:
        plan = "```\n<pre>\n<div>\n```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_fence_inside_an_html_block_is_content(self) -> None:
        plan = "<div>\n```\n\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_an_html_block_left_open_runs_to_the_end_of_the_file(self) -> None:
        for opener in ("<pre>\n", "<?\n", "<![CDATA[\n", "<div>\n", "<custom>\n"):
            with self.subTest(opener=opener.strip()):
                plan = opener + self.ALL_FOUR_AND_A_PHASE
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, self.ALL_HIDDEN)

    # A22: an ATX heading is one to six `#` followed by a space, a tab or the end
    # of the line (CommonMark 4.2).

    def test_a_bare_level_two_heading_ends_the_preceding_phase_block(self) -> None:
        plan = "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n##\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_heading_marker_followed_by_a_tab_is_a_heading(self) -> None:
        plan = "##\tWhat\n## Done criteria\n## Open items\n## Phases\n###\tPhase 1: a\nValidation: `x`\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_heading_marker_without_a_following_space_is_not_a_heading(self) -> None:
        plan = "##What\n## Done criteria\n## Open items\n## Phases\n###Phase 1: a\nValidation: `x`\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: What\nno phase headings\n")

    def test_a_bare_heading_of_level_one_to_three_ends_the_phase_block(self) -> None:
        for bare in ("#\n", "##\n", "###\n", "   ##\n", "## \n"):
            with self.subTest(bare=repr(bare)):
                plan = (
                    "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n"
                    + bare + "Validation: x\n"
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_bare_level_four_heading_does_not_end_the_phase_block(self) -> None:
        plan = "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\n####\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A23: a plan missing exactly one section names that section and no other.

    def test_a_plan_missing_exactly_one_section_names_it_alone(self) -> None:
        names = ("What", "Done criteria", "Open items", "Phases")
        for missing in names:
            with self.subTest(section=missing):
                plan = "".join(f"## {name}\n" for name in names if name != missing)
                plan += "### Phase 1: a\nValidation: `x`\n"
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, f"missing section: {missing}\n")

    # A26: a backtick fence opener's info string may not contain a backtick
    # (CommonMark 4.5); such a line is text.  A tilde fence's info string may.

    VALIDATED_PHASE_1 = (
        "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n"
    )

    def test_a_backtick_fence_with_a_backtick_in_its_info_string_is_not_a_fence(self) -> None:
        plan = self.VALIDATED_PHASE_1 + "```bad`info\n### Phase 2: b\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    def test_a_tilde_fence_with_a_backtick_in_its_info_string_is_a_fence(self) -> None:
        plan = self.VALIDATED_PHASE_1 + "~~~bad`info\n### Phase 2: b\n~~~\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_backtick_in_the_info_string_hides_nothing_after_it(self) -> None:
        for opener in ("```bad`info\n", "````a ` b\n", "   ```x`\n"):
            with self.subTest(opener=opener.strip()):
                plan = opener + self.ALL_FOUR_AND_A_PHASE
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    # A27: a fence opened inside a list item hides its lines like a top-level
    # fence; it closes on a matching fence indented to the item's content.

    def test_a_plan_entirely_inside_a_bullet_list_fence_is_hidden(self) -> None:
        plan = (
            "- ```markdown\n  ## What\n  ## Done criteria\n  ## Open items\n  ## Phases\n"
            "  ### Phase 1: a\n  Validation: x\n  ```\n"
        )
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_plan_entirely_inside_an_ordered_list_fence_is_hidden(self) -> None:
        plan = (
            "1. ```\n   ## What\n   ## Done criteria\n   ## Open items\n   ## Phases\n"
            "   ### Phase 1: a\n   Validation: x\n   ```\n"
        )
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_list_fence_closed_by_an_indented_fence_hides_nothing_after_it(self) -> None:
        plan = "- ```\n  x\n  ```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_every_list_marker_shape_opens_a_list_fence(self) -> None:
        # (opener line, content indent): marker indent + marker width + following spaces
        for opener, indent in (
            ("- ~~~", 2), ("+ ~~~", 2), ("* ~~~", 2), ("1. ~~~", 3), ("12) ~~~", 4),
            ("-   ~~~", 4), ("-    ~~~", 5), ("   - ~~~", 5), ("123456789. ~~~", 11),
        ):
            with self.subTest(opener=opener):
                pad = " " * indent
                plan = (
                    opener + "\n"
                    + "".join(pad + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines())
                    + pad + "~~~\n"
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_list_fence_closer_may_be_indented_up_to_three_more_spaces(self) -> None:
        for closer in ("  ```\n", "     ```\n", "  ```  \t\n"):
            with self.subTest(closer=repr(closer)):
                plan = "- ```\n  ## hidden\n" + closer + self.ALL_FOUR_AND_A_PHASE
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_list_fence_closer_of_the_wrong_shape_does_not_close(self) -> None:
        for closer in ("  ~~~\n", "  ``\n", "  ```x\n", "      ```\n", "  \n"):
            with self.subTest(closer=repr(closer)):
                plan = "- ```\n" + closer + "".join(
                    "  " + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines()
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_list_fence_ends_at_a_less_indented_line_which_is_read_normally(self) -> None:
        plan = "- ```\n  hidden\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_list_fence_left_open_runs_to_the_end_of_the_file(self) -> None:
        plan = "- ```\n" + "".join("  " + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines())
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_list_marker_followed_by_five_spaces_and_a_fence_opens_nothing(self) -> None:
        plan = "-     ```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_list_fence_with_a_backtick_in_its_info_string_opens_nothing(self) -> None:
        plan = "- ```bad`info\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_validation_list_item_is_still_not_a_validation_line(self) -> None:
        plan = self.ALL_FOUR_AND_A_PHASE + "### Phase 2: b\n- Validation: `x`\n  more\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    # A28: a setext heading (CommonMark 4.3) ends a phase block; a `---` line
    # after a blank line is a thematic break and ends nothing.

    SECTIONS = "## What\n## Done criteria\n## Open items\n## Phases\n"

    def test_a_setext_level_two_heading_ends_the_phase_block(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n\nOther section\n-------------\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_setext_level_one_heading_ends_the_phase_block(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n\nOther section\n=============\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_thematic_break_after_a_blank_line_ends_nothing(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n\n---\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_setext_underline_may_be_short_indented_and_trailed_by_spaces(self) -> None:
        for underline in ("-\n", "=\n", "   ---\n", "--- \t\n", "   =  \n"):
            with self.subTest(underline=repr(underline)):
                plan = self.SECTIONS + "### Phase 1: a\nnotes\n" + underline + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_an_underline_indented_four_spaces_or_mixed_is_not_a_setext_underline(self) -> None:
        for line in ("    ---\n", "=-=\n", "--- x\n", "* * *\n"):
            with self.subTest(line=repr(line)):
                plan = self.SECTIONS + "### Phase 1: a\nnotes\n" + line + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_validation_line_underlined_becomes_heading_text(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n---\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_setext_level_two_heading_satisfies_its_section(self) -> None:
        plan = (
            "What\n----\n\n## Done criteria\n\nOpen items for this discussion\n---\n\n## Phases\n"
            "### Phase 1: a\nValidation: `x`\n"
        )
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_setext_level_one_heading_satisfies_no_section(self) -> None:
        plan = "What\n====\n\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: What\n")

    def test_an_underline_after_a_heading_fence_or_html_block_is_no_setext_underline(self) -> None:
        for before in ("#### Notes\n", "```\nx\n```\n", "<!-- note -->\n", "<div>\n\n", "***\n"):
            with self.subTest(before=repr(before)):
                plan = self.SECTIONS + "### Phase 1: a\n" + before + "---\nValidation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_an_indented_code_line_after_a_blank_is_no_setext_paragraph(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n\n    code\n---\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_setext_heading_is_not_a_phase_heading(self) -> None:
        plan = self.SECTIONS + "Phase 1: a\n----------\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "no phase headings\n")

    # A30: a kind-7 HTML block cannot interrupt a paragraph (CommonMark 4.6);
    # kinds 1 to 6 can.

    def test_a_complete_tag_after_a_text_line_is_text(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\ntext\n<custom>\n### Phase 2: b\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    def test_a_complete_tag_after_a_blank_line_opens_a_block(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n\n<custom>\n### Phase 2: b\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_block_tag_after_a_text_line_opens_a_block(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\ntext\n<div>\n### Phase 2: b\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_kinds_one_to_five_after_a_text_line_open_a_block(self) -> None:
        for opener in ("<pre>\n", "<!--\n", "<?\n", "<!X\n", "<![CDATA[\n"):
            with self.subTest(opener=opener.strip()):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\ntext\n" + opener + "### Phase 2: b\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_complete_tag_after_a_heading_or_a_closed_block_opens_a_block(self) -> None:
        for before in ("", "#### Notes\n", "```\nx\n```\n", "<!-- note -->\n", "---\n"):
            with self.subTest(before=repr(before)):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n\n" + before + "<custom>\n### Phase 2: b\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_complete_tag_after_a_validation_line_is_text(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n</custom>\n### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    def test_a_complete_tag_that_is_text_keeps_the_paragraph_open(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\ntext\n<custom>\n<other/>\n### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    # A34: a setext underline makes the whole preceding paragraph the heading
    # (CommonMark 4.3), so a Validation line anywhere in it is heading text.

    def test_a_validation_line_inside_an_underlined_paragraph_is_heading_text(self) -> None:
        for underline in ("---\n", "===\n"):
            with self.subTest(underline=underline.strip()):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: `x`\ntrailing\n" + underline
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_blank_line_ends_the_paragraph_so_only_the_lines_below_it_are_the_heading(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: `x`\n\ntrailing\n---\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_validation_line_directly_over_the_underline_is_still_heading_text(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n---\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_validation_line_three_lines_above_the_underline_is_heading_text(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: `x`\nmore\ntrailing\n---\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_heading_fence_or_html_block_ends_the_paragraph_above_the_underline(self) -> None:
        for between in ("#### Notes\n", "```\ncode\n```\n", "<!-- note -->\n", "<div>\n\n"):
            with self.subTest(between=repr(between)):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: `x`\n" + between + "trailing\n---\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_multi_line_setext_heading_text_is_the_lines_joined_by_one_space(self) -> None:
        # "Open" and "items" on their own satisfy nothing; joined they are the section name.
        plan = (
            "## What\n## Done criteria\n\nOpen\nitems\n---\n\n## Phases\n"
            "### Phase 1: a\nValidation: `x`\n"
        )
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_multi_line_setext_heading_keeps_its_level(self) -> None:
        # Level 1 (`=`) satisfies no section; level 2 (`-`) does.
        plan = "What\nis it\n===\n\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: What\n")
        plan = "What\nis it\n---\n\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: `x`\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_multi_line_setext_heading_is_not_a_phase_heading(self) -> None:
        plan = self.SECTIONS + "Phase 1: a\nnotes\n----\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "no phase headings\n")

    # A35: a fence opened on a continuation line of a list item, at the item's
    # content indent, belongs to the item (CommonMark 5.2): its lines are hidden
    # and it ends when the item ends at a less-indented line, read normally.

    def test_an_unclosed_continuation_line_fence_ends_with_the_item(self) -> None:
        plan = "- example\n  ```\n  content\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_closed_continuation_line_fence_hides_nothing_after_it(self) -> None:
        plan = "- example\n  ```\n  content\n  ```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_continuation_line_fence_hides_its_lines_and_the_plan_after_it_is_read(self) -> None:
        plan = "- example\n  ```\n  ### Phase 9: x\n" + self.SECTIONS + "### Phase 1: a\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")
        self.assertNotIn("Phase 9", stderr)

    def test_a_continuation_line_fence_hides_an_indented_plan(self) -> None:
        for marker, indent in (("- ", 2), ("+ ", 2), ("* ", 2), ("1. ", 3), ("12) ", 4), ("-   ", 4)):
            with self.subTest(marker=marker):
                pad = " " * indent
                plan = (
                    marker + "example\n" + pad + "```\n"
                    + "".join(pad + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines())
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_blank_lines_inside_the_item_do_not_end_it(self) -> None:
        plan = "- example\n\n  ```\n\n" + "".join(
            "  " + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines()
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_continuation_line_fence_opener_may_sit_up_to_three_spaces_past_the_content_indent(self) -> None:
        for extra in ("", " ", "  ", "   "):
            with self.subTest(extra=len(extra)):
                plan = "- example\n  " + extra + "```\n" + "".join(
                    "  " + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines()
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_continuation_line_four_spaces_past_the_content_indent_is_not_a_fence(self) -> None:
        plan = "- example\n      ```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_continuation_line_fence_closer_may_be_indented_up_to_three_more_spaces(self) -> None:
        for closer in ("  ```\n", "     ```\n", "  ```  \t\n"):
            with self.subTest(closer=repr(closer)):
                plan = "- example\n  ```\n  ## hidden\n" + closer + self.ALL_FOUR_AND_A_PHASE
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_continuation_line_fence_closer_of_the_wrong_shape_does_not_close(self) -> None:
        for closer in ("  ~~~\n", "  ``\n", "  ```x\n", "      ```\n"):
            with self.subTest(closer=repr(closer)):
                plan = "- example\n  ```\n" + closer + "".join(
                    "  " + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines()
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_fence_in_a_nested_item_belongs_to_the_nested_item(self) -> None:
        plan = "- a\n  - b\n    ```\n" + "".join(
            "    " + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines()
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_fence_at_the_outer_content_indent_after_a_nested_item_belongs_to_the_outer_item(self) -> None:
        plan = "- a\n  - b\n  ```\n" + "".join(
            "  " + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines()
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_thematic_break_is_not_a_list_marker_line(self) -> None:
        # `- - -` opens no item, so the two-space fence after it is a top-level fence.
        plan = "- - -\n  ```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_two_space_fence_with_no_item_before_it_is_still_a_top_level_fence(self) -> None:
        plan = "text\n\n  ```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    # A40: a list item's marker line and continuation lines (indented to its
    # content, blank lines included) are the item's content, not plan structure
    # (CommonMark 5.2); once the item ends at a less-indented line the plan is
    # read normally, and an indented line with no item open is top-level.

    def test_a_validation_line_inside_a_list_item_does_not_serve_the_phase(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- note\n  Validation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_phase_heading_inside_a_list_item_is_not_a_phase_heading(self) -> None:
        plan = self.SECTIONS + "- note\n  ### Phase 1: a\n  Validation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "no phase headings\n")

    def test_a_plan_indented_under_a_list_item_is_the_items_content(self) -> None:
        plan = (
            "- example\n\n  ## What\n  ## Done criteria\n  ## Open items\n  ## Phases\n"
            "  ### Phase 1: a\n  Validation: x\n"
        )
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_an_unindented_heading_ends_the_item_and_is_read_normally(self) -> None:
        plan = self.SECTIONS + "- note\n\n### Phase 1: a\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_an_indented_validation_line_with_no_item_open_is_top_level(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\ntext\n\n  Validation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_blank_line_does_not_end_the_item_so_the_line_after_it_is_still_content(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- note\n\n  Validation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_validation_line_after_the_item_ended_serves_the_phase(self) -> None:
        for after in ("Validation: x\n", " Validation: x\n", "text\nValidation: x\n"):
            with self.subTest(after=repr(after)):
                plan = self.SECTIONS + "### Phase 1: a\n- note\n  more\n" + after
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_every_marker_shape_makes_its_continuation_lines_content(self) -> None:
        for marker, indent in (("- ", 2), ("+ ", 2), ("* ", 2), ("1. ", 3), ("12) ", 4), ("-   ", 4), ("   - ", 5)):
            with self.subTest(marker=marker):
                pad = " " * indent
                plan = self.SECTIONS + "### Phase 1: a\n" + marker + "note\n" + pad + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_section_heading_inside_a_list_item_satisfies_no_section(self) -> None:
        plan = "- note\n  ## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: What\n")

    def test_a_heading_inside_a_list_item_does_not_end_the_phase_block(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- note\n  ## Notes\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_nested_items_content_is_content_until_the_outer_item_ends(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  - b\n    Validation: x\n  Validation: y\nValidation: z\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  - b\n    Validation: x\n  Validation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_setext_underline_inside_a_list_item_is_content(self) -> None:
        # Indented to the item, `---` under `text` is the item's content, not a
        # heading that ends the phase block, so the top-level Validation line
        # after the item still serves the phase.
        plan = self.SECTIONS + "### Phase 1: a\n- note\n  text\n  ---\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_fence_inside_a_list_item_still_hides_its_lines_past_the_item(self) -> None:
        # The fence is read on the item's content lines (A35), so the lines it
        # hides stay hidden until a less-indented line ends both.
        plan = self.SECTIONS + "### Phase 1: a\n- note\n  ```\n  more\n  ```\n  tail\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        plan = "- note\n  ```\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A41: a block-quote line or a list-marker line starts a container and ends
    # the paragraph above it (CommonMark 4.3, 5.1, 5.2), so a `---` after one is a
    # thematic break, not a setext underline of the lines above.

    def test_a_rule_after_a_block_quote_line_is_a_thematic_break(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n> note\n---\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_rule_after_a_list_marker_line_is_a_thematic_break(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n- item\n---\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_validation_line_after_an_item_and_a_rule_serves_the_phase(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- item\n---\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_text_line_then_a_rule_is_still_a_setext_heading(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\ntext\n---\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_an_equals_underline_after_a_container_line_is_no_setext_underline_either(self) -> None:
        for between in ("> note\n", "- item\n", "1. item\n", "   > note\n"):
            with self.subTest(between=repr(between)):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n" + between + "===\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_block_quote_line_indented_four_spaces_is_not_a_block_quote(self) -> None:
        # Four spaces after a paragraph line continue the paragraph, so the rule
        # under `    > note` is a setext underline of the whole paragraph.
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n    > note\n---\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_text_after_a_block_quote_line_continues_its_paragraph_so_a_rule_is_a_break(self) -> None:
        # CommonMark lazy continuation: the paragraph is the block quote's, and no
        # underline in the plan closes it.
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n> note\ntext\n---\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_paragraph_after_a_blank_line_below_a_block_quote_is_underlineable_again(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n> note\n\ntext\n---\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        plan = self.SECTIONS + "### Phase 1: a\n> note\n\nValidation: x\n---\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_heading_inside_a_block_quote_is_still_not_a_heading_and_ends_no_block(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n> ### Phase 9: x\n> ## What\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        plan = self.SECTIONS + "> ### Phase 9: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "no phase headings\n")

    def test_a_complete_tag_after_a_block_quote_line_is_still_text(self) -> None:
        # Unchanged for block quotes: a kind-7 tag cannot interrupt the quote's paragraph.
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n> note\n<custom>\n### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    def test_absent_file_exits_two(self) -> None:
        returncode, stdout, stderr = self.run_main(self.base / "absent.md")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertIn("could not read", stderr)
        self.assertIn("absent.md", stderr)


if __name__ == "__main__":
    unittest.main()
