"""Tests for the grill plan skeleton check: four sections, a Validation line per phase."""

from __future__ import annotations

import io
import os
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
        # P-l: the phase under ``## PhasesXYZ`` is that section's text, not a
        # phase heading, so the empty Phases section is reported too.
        self.assertEqual(
            stderr,
            "missing section: What\nmissing section: Done criteria\n"
            "missing section: Open items\nmissing section: Phases\nno phase headings\n",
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
    # P-l: without a Phases section no phase heading counts, so a plan missing
    # that one section is also ``no phase headings``.

    def test_a_plan_missing_exactly_one_section_names_it_alone(self) -> None:
        names = ("What", "Done criteria", "Open items", "Phases")
        for missing in names:
            with self.subTest(section=missing):
                plan = "".join(f"## {name}\n" for name in names if name != missing)
                plan += "### Phase 1: a\nValidation: `x`\n"
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                expected = f"missing section: {missing}\n"
                if missing == "Phases":
                    expected += "no phase headings\n"
                self.assertEqual(stderr, expected)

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
        # Rewritten for A46: an unindented line directly after the item's
        # paragraph is lazy continuation and the item's; the item's paragraph
        # ends at the blank line, after which the lines are the plan's.
        for after in ("Validation: x\n", " Validation: x\n", "text\nValidation: x\n"):
            with self.subTest(after=repr(after)):
                plan = self.SECTIONS + "### Phase 1: a\n- note\n  more\n\n" + after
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
        # Rewritten for A46: `Validation: z` directly under the item's paragraph
        # is lazy continuation and the item's; after a blank line it is the plan's.
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  - b\n    Validation: x\n  Validation: y\n\nValidation: z\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  - b\n    Validation: x\n  Validation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  - b\n    Validation: x\n  Validation: y\nValidation: z\n"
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
        # hides stay hidden until a less-indented line ends both.  Rewritten for
        # A46: `  tail` opens the item's paragraph, so the Validation line is
        # the plan's only after a blank line (or directly after the closing fence).
        plan = self.SECTIONS + "### Phase 1: a\n- note\n  ```\n  more\n  ```\n  tail\n\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        plan = self.SECTIONS + "### Phase 1: a\n- note\n  ```\n  more\n  ```\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        plan = self.SECTIONS + "### Phase 1: a\n- note\n  ```\n  more\n  ```\n  tail\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")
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

    # A46: lazy continuation (CommonMark 5.1, 5.2).  An unindented paragraph line
    # directly after a list item's or a block quote's paragraph line continues
    # that paragraph and is the container's, not the plan's; after a blank line
    # the container's paragraph has ended and the line is the plan's.

    def test_a_validation_line_directly_after_a_list_items_text_is_the_items(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- note\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_validation_line_directly_after_an_indented_continuation_line_is_the_items(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- note\n  more\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_validation_line_directly_after_a_block_quote_line_is_the_quotes(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n> note\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_validation_line_after_a_list_item_and_a_blank_line_is_the_plans(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- note\n\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_validation_line_after_a_block_quote_and_a_blank_line_is_the_plans(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n> note\n\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_lazy_continuation_follows_every_marker_shape_and_a_lazy_line(self) -> None:
        for marker in ("- ", "+ ", "* ", "1. ", "12) ", "   - ", "> ", "   > "):
            with self.subTest(marker=marker):
                plan = self.SECTIONS + "### Phase 1: a\n" + marker + "note\ntext\nValidation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_lazy_line_may_be_indented_any_amount(self) -> None:
        for lazy in (" Validation: x\n", "   Validation: x\n", "    Validation: x\n"):
            with self.subTest(lazy=repr(lazy)):
                plan = self.SECTIONS + "### Phase 1: a\n> note\n" + lazy
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_heading_fence_rule_or_html_block_ends_the_containers_paragraph(self) -> None:
        for container in ("- note\n", "> note\n"):
            for between in ("#### Notes\n", "```\ncode\n```\n", "---\n", "***\n", "<!-- note -->\n", "<div>\n\n"):
                with self.subTest(container=container.strip(), between=repr(between)):
                    plan = self.SECTIONS + "### Phase 1: a\n" + container + between + "Validation: x\n"
                    returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                    self.assertEqual(returncode, 0)
                    self.assertEqual(stderr, "")

    def test_a_phase_heading_directly_after_a_containers_paragraph_is_still_a_heading(self) -> None:
        for container in ("- note\n", "> note\n"):
            with self.subTest(container=container.strip()):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n" + container + "### Phase 2: b\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    def test_a_section_heading_as_lazy_text_is_impossible_so_it_satisfies_its_section(self) -> None:
        # An ATX heading is never lazy continuation; it ends the container.
        plan = "- note\n## What\n> note\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_rule_after_a_lazy_line_is_a_thematic_break(self) -> None:
        for container in ("- note\n", "> note\n"):
            with self.subTest(container=container.strip()):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n" + container + "text\n---\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")
                plan = self.SECTIONS + "### Phase 1: a\n" + container + "text\n---\nValidation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_lazy_line_is_no_setext_underline_target(self) -> None:
        # `Validation: y` is lazy, so the `---` under it is a thematic break and
        # not a setext underline of a paragraph of the plan; nothing is hidden,
        # but nothing serves the phase either.
        for container in ("- note\n", "> note\n"):
            with self.subTest(container=container.strip()):
                plan = self.SECTIONS + "### Phase 1: a\n" + container + "Validation: y\n---\nValidation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_lazy_marker_or_quote_line_starts_a_new_container(self) -> None:
        # `- item` after `> note` is a new list item: its Validation text is the
        # item's; `> note` after `- item` is a new quote.  A later unindented
        # Validation line is lazy of the new container.
        for first, second in (("> note\n", "- Validation: y\n"), ("- item\n", "> Validation: y\n")):
            with self.subTest(first=first.strip(), second=second.strip()):
                plan = self.SECTIONS + "### Phase 1: a\n" + first + second + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_lazy_line_keeps_the_item_open_for_indented_lines(self) -> None:
        # The item did not end at the lazy line, so `  Validation: y` is still content.
        plan = self.SECTIONS + "### Phase 1: a\n- note\ntext\n  Validation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_block_quote_whose_content_is_not_a_paragraph_leaves_no_paragraph_open(self) -> None:
        for quote in ("> ## Notes\n", ">\n", "> ---\n", "> ```\n", "> <div>\n", "> -\n"):
            with self.subTest(quote=repr(quote)):
                plan = self.SECTIONS + "### Phase 1: a\n" + quote + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_block_quote_holding_a_list_item_or_a_nested_quote_leaves_its_paragraph_open(self) -> None:
        for quote in ("> - item\n", "> > note\n", ">note\n", "> note\n> more\n"):
            with self.subTest(quote=repr(quote)):
                plan = self.SECTIONS + "### Phase 1: a\n" + quote + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_blank_quote_line_ends_the_quotes_paragraph(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n> note\n>\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_quote_inside_a_list_item_takes_lazy_lines_too(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  > note\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_an_item_whose_last_content_line_is_a_heading_takes_no_lazy_line(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- note\n  ## Notes\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # A47: a bare list marker (`-`, `+`, `*`, or digits with `.` or `)`, alone on
    # its line) opens an item whose content indent is the marker's width plus
    # one (CommonMark 5.2: an item that begins with a blank line), so an indented
    # line directly under it is the item's as A40 says.  A55 (failure record
    # f-ah-20261005-185527): the item may begin with at most one blank line, so
    # a blank line directly after the marker ends the empty item and the lines
    # below it are the plan's, whatever their indent.

    def test_a_validation_line_indented_under_a_bare_marker_is_the_items(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n-\n  Validation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_plan_indented_under_a_bare_marker_and_a_blank_line_is_the_plans(self) -> None:
        # Rewritten for A55: until round 8 this pinned 1 (the item kept open past
        # the blank line); the empty item ends at the blank line and the indented
        # headings and Validation line below are top-level.
        plan = (
            "-\n\n  ## What\n  ## Done criteria\n  ## Open items\n  ## Phases\n"
            "  ### Phase 1: a\n  Validation: x\n"
        )
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_a_blank_line_after_a_bare_marker_ends_the_item_for_every_marker_shape(self) -> None:
        # The Validation line sits at the old content indent, where round 8 made
        # it the item's.  Shapes whose content indent is four or more (`12)`,
        # `   -`) are left out: a top-level line indented that far is indented
        # code, so the rule is not observable through a Validation line there.
        for marker, indent in (("-", 2), ("+", 2), ("*", 2), ("1.", 3), ("-\t", 2), ("-  ", 2)):
            with self.subTest(marker=repr(marker)):
                pad = " " * indent
                plan = self.SECTIONS + "### Phase 1: a\n" + marker + "\n\n" + pad + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_bare_marker_given_content_then_a_blank_line_keeps_its_item_open(self) -> None:
        # The item began with one blank line at most and then had content, so a
        # later blank line is inside it (CommonMark 5.2) and `  Validation: x` is
        # still the item's.
        plan = self.SECTIONS + "### Phase 1: a\n-\n  note\n\n  Validation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_an_item_with_text_then_a_blank_line_and_an_indented_line_is_unchanged_by_a55(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- note\n\n  Validation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")
        plan = (
            "- example\n\n  ## What\n  ## Done criteria\n  ## Open items\n  ## Phases\n"
            "  ### Phase 1: a\n  Validation: x\n"
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)

    def test_a_nested_bare_marker_ends_at_a_blank_line_but_the_outer_item_stays_open(self) -> None:
        # `    Validation: x` is indented past the outer item's content indent,
        # so it is still the outer item's once the empty nested item has ended.
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  -\n\n    Validation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  -\n\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_every_bare_marker_shape_opens_an_item_of_marker_width_plus_one(self) -> None:
        for marker, indent in (("-", 2), ("+", 2), ("*", 2), ("1.", 3), ("12)", 4), ("   -", 5), ("-  ", 2), ("-\t", 2)):
            with self.subTest(marker=repr(marker)):
                pad = " " * indent
                plan = self.SECTIONS + "### Phase 1: a\n" + marker + "\n" + pad + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_line_indented_less_than_the_bare_markers_content_indent_ends_the_item(self) -> None:
        for after in ("Validation: x\n", " Validation: x\n", "\nValidation: x\n"):
            with self.subTest(after=repr(after)):
                plan = self.SECTIONS + "### Phase 1: a\n-\n" + after
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_bare_marker_takes_no_lazy_line(self) -> None:
        # The item begins with a blank line: no paragraph is open, so an unindented
        # line directly under the marker is the plan's.
        plan = self.SECTIONS + "### Phase 1: a\n-\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_fence_at_the_bare_markers_content_indent_is_the_items_fence(self) -> None:
        plan = "-\n  ```\n" + "".join("  " + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines())
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)
        plan = "-\n  ```\n  hidden\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_bare_marker_nested_in_an_item_opens_a_nested_item(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- a\n\n  -\n    Validation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_thematic_break_is_still_not_a_bare_marker(self) -> None:
        for rule in ("---\n", "***\n", "___\n", "- - -\n", "* * *\n", "-  -  -\n"):
            with self.subTest(rule=repr(rule)):
                plan = self.SECTIONS + "### Phase 1: a\n\n" + rule + "  Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_lone_dash_after_a_paragraph_line_is_still_a_setext_underline(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n-\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_bare_marker_after_a_paragraph_line_of_the_plan_is_paragraph_text(self) -> None:
        # An empty item cannot interrupt a paragraph (CommonMark 5.2), so `*`
        # continues the paragraph and `  Validation: y` is the plan's too.
        for marker in ("*\n", "+\n", "1.\n"):
            with self.subTest(marker=marker.strip()):
                plan = self.SECTIONS + "### Phase 1: a\ntext\n" + marker + "  Validation: y\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_bare_marker_after_an_items_paragraph_is_a_sibling_item(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n- note\n-\n  Validation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    # A51: a tab after a list marker is marker padding (CommonMark 5.2; tabs
    # reach the next tab stop of width 4, 2.2), so `-` TAB `note` opens an item
    # as `- note` does, with a content indent measured in columns.  Indentation
    # of the item's continuation lines is measured in columns the same way.

    def test_a_tab_after_the_marker_opens_an_item_whose_indented_line_is_the_items(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n-\tnote\n  Validation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_tab_after_the_marker_opens_a_paragraph_that_takes_a_lazy_line(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n-\tnote\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_tab_after_an_ordered_marker_opens_an_item_too(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n1.\tnote\n  Validation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_validation_line_after_a_tab_marker_item_and_a_blank_line_is_the_plans(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n-\tnote\n\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "")

    def test_tabs_mixed_with_spaces_after_the_marker_open_an_item_for_every_marker_shape(self) -> None:
        for marker in ("-\t", "+\t", "*\t", "1.\t", "12)\t", "- \t", "-\t ", "   -\t"):
            with self.subTest(marker=repr(marker)):
                plan = self.SECTIONS + "### Phase 1: a\n" + marker + "note\nValidation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_continuation_line_indented_with_a_tab_is_measured_in_columns(self) -> None:
        # `-` TAB `note` has a content indent of four columns; a tab reaches
        # column four, so the line is inside the item, and after a blank line
        # as well (the item has content).  Spaces then a tab reach column four
        # too; a line of two spaces after a blank line is indented less and
        # top-level.
        for indent in ("\t", "  \t", " \t"):
            with self.subTest(indent=repr(indent)):
                plan = self.SECTIONS + "### Phase 1: a\n-\tnote\n\n" + indent + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")
        plan = self.SECTIONS + "### Phase 1: a\n-\tnote\n\n  Validation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_tab_reaching_past_the_content_indent_leaves_its_remainder_as_spaces(self) -> None:
        # `- note` has a content indent of two columns; a tab reaches column
        # four, leaving two columns inside the item, so `\t- b` is a nested
        # marker line whose indented Validation line is content.
        plan = self.SECTIONS + "### Phase 1: a\n- note\n\n\t- b\n\t  Validation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_five_or_more_columns_after_the_marker_fall_back_to_marker_width_plus_one(self) -> None:
        # CommonMark 5.2: the text is indented code inside the item, whose content
        # indent is the marker's width plus one; no paragraph is open, so an
        # unindented line ends the item while an indented one is content.
        for marker in ("-     ", "-\t\t", "1.      ", "1.\t\t"):
            with self.subTest(marker=repr(marker)):
                plan = self.SECTIONS + "### Phase 1: a\n" + marker + "note\n   Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")
                plan = self.SECTIONS + "### Phase 1: a\n" + marker + "note\nValidation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_tab_after_the_marker_still_opens_a_list_fence(self) -> None:
        plan = "-\t```\n" + "".join("    " + line + "\n" for line in self.ALL_FOUR_AND_A_PHASE.splitlines())
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.ALL_HIDDEN)
        plan = "-\t```\n    hidden\n" + self.ALL_FOUR_AND_A_PHASE
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_column_helpers_expand_tabs_to_the_next_tab_stop(self) -> None:
        self.assertEqual(checker.columns("\t"), 4)
        self.assertEqual(checker.columns("\t", 1), 3)
        self.assertEqual(checker.columns(" \t"), 4)
        self.assertEqual(checker.columns("\t\t"), 8)
        self.assertEqual(checker.columns("  "), 2)
        self.assertEqual(checker.leading_columns("\tx"), 4)
        self.assertEqual(checker.leading_columns("  \tx"), 4)
        self.assertEqual(checker.leading_columns("     x"), 5)
        self.assertEqual(checker.strip_columns("\tValidation", 2), "  Validation")
        self.assertEqual(checker.strip_columns("\tValidation", 4), "Validation")
        self.assertEqual(checker.strip_columns("    Validation", 2), "  Validation")
        self.assertEqual(checker.strip_columns(" x", 2), "x")
        self.assertEqual(checker.list_item_indent("-\tnote"), 4)
        self.assertEqual(checker.list_item_indent("1.\tnote"), 4)
        self.assertEqual(checker.list_item_indent("-     note"), 2)
        self.assertEqual(checker.list_item_indent("- \tnote"), 4)
        self.assertEqual(checker.list_item_indent("-\t"), 2)

    # A56: a labelled Validation line carrying content is the phase's Validation
    # line, exactly as the sealed check feeds it (`VALIDATION_RE` unchanged).

    def test_a_labelled_validation_line_with_content_serves_the_phase(self) -> None:
        for vline in ("Validation (manual): x\n", "Validation(b): seen\n"):
            with self.subTest(line=vline.rstrip("\n")):
                plan = self.SECTIONS + "### Phase 1: a\n" + vline
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    # A58: only a bullet or a `1.` item may interrupt a paragraph (CommonMark
    # 5.2).  An ordered marker with another number continues the paragraph it
    # follows, so `Validation: x`, `2. note`, `---` is one setext heading and
    # the phase has no Validation line; `1. note` and `- note` interrupt, so the
    # Validation line stands and the `---` is a thematic break.

    def test_an_ordered_marker_not_starting_at_one_continues_the_paragraph_so_a_rule_underlines_it(
        self,
    ) -> None:
        for marker in ("2. note", "5. item", "2) note", "14. x", "999999999. x"):
            with self.subTest(marker=marker):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n" + marker + "\n---\n"
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_bullet_or_a_one_marker_interrupts_the_paragraph_so_the_rule_is_a_break(self) -> None:
        # `01.` has the number 1 (CommonMark 5.2 speaks of the start number).
        for marker in ("1. note", "1) note", "01. note", "- note", "+ note", "* note", "-\tnote"):
            with self.subTest(marker=marker):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n" + marker + "\n---\n"
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    def test_an_ordered_marker_not_starting_at_one_with_no_underline_leaves_the_paragraph(self) -> None:
        for marker in ("2. note", "5. item"):
            with self.subTest(marker=marker):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n" + marker + "\n"
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    def test_an_ordered_marker_after_a_blank_line_opens_an_item_whatever_its_number(self) -> None:
        for marker in ("2. note", "5. item", "2) note"):
            with self.subTest(marker=marker):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n\n" + marker + "\n---\n"
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    def test_an_ordered_marker_after_a_heading_opens_an_item(self) -> None:
        # No paragraph is open directly after the phase heading, so `2. x` is an
        # item and the `---` after it a thematic break; the Validation line below
        # is the plan's.
        plan = self.SECTIONS + "### Phase 1: a\n2. x\n---\nValidation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_the_setext_heading_text_takes_in_the_continued_marker_line(self) -> None:
        # The heading is `## Validation: x 2. Open items`: a level-2 heading that
        # satisfies no section (it ends the Phases section, P-l), so the missing
        # section and the phase are reported.
        plan = (
            "## What\n## Done criteria\n## Phases\n"
            "### Phase 1: a\nValidation: x\n2. Open items\n---\n"
        )
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: Open items\nPhase 1: a: no Validation line\n")

    def test_an_ordered_marker_at_an_items_content_indent_continues_the_items_paragraph(self) -> None:
        # Inside `- a`, `2.     code` after the item's paragraph line is that
        # paragraph's text (it cannot interrupt it), so the paragraph stays open
        # and `Validation: y` continues it lazily.  `1.     code` opens a nested
        # item whose text is indented code: no paragraph is open after it, and
        # the unindented Validation line ends the items and is the plan's.
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  2.     code\nValidation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  1.     code\nValidation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_an_ordered_marker_less_indented_than_the_item_is_a_sibling_item_whatever_its_number(
        self,
    ) -> None:
        # `2.     code` after `- note` fails the item's indent, not its paragraph:
        # it is a new item (indented code inside, no paragraph open), so the
        # Validation line below is the plan's, as before A58.
        plan = self.SECTIONS + "### Phase 1: a\n- note\n2.     code\nValidation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        plan = self.SECTIONS + "### Phase 1: a\n- note\n2. x\n---\nValidation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_bare_marker_after_a_paragraph_line_is_still_paragraph_text(self) -> None:
        for marker in ("2.\n", "1.\n", "*\n"):
            with self.subTest(marker=marker.strip()):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n" + marker + "---\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_marker_interrupts_paragraph_admits_bullets_and_the_number_one(self) -> None:
        for marker in ("-", "+", "*", "1.", "1)", "01.", "000000001."):
            with self.subTest(marker=marker):
                self.assertTrue(checker.marker_interrupts_paragraph(marker))
        for marker in ("2.", "2)", "0.", "10.", "14)", "999999999."):
            with self.subTest(marker=marker):
                self.assertFalse(checker.marker_interrupts_paragraph(marker))

    def test_list_item_indent_after_a_paragraph_line_admits_only_an_interrupting_marker(self) -> None:
        self.assertEqual(checker.list_item_indent("2. note", in_paragraph=True), None)
        self.assertEqual(checker.list_item_indent("5) item", in_paragraph=True), None)
        self.assertEqual(checker.list_item_indent("2.", in_paragraph=True), None)
        self.assertEqual(checker.list_item_indent("1. note", in_paragraph=True), 3)
        self.assertEqual(checker.list_item_indent("01. note", in_paragraph=True), 4)
        self.assertEqual(checker.list_item_indent("- note", in_paragraph=True), 2)
        self.assertEqual(checker.list_item_indent("2. note"), 3)
        self.assertEqual(checker.list_item_indent("5) item"), 3)
        self.assertEqual(checker.list_item_indent("2."), 3)

    def test_a_non_interrupting_marker_is_lazy_text_after_a_quote_and_a_sibling_after_an_item(
        self,
    ) -> None:
        # The quote's paragraph goes on through `2. x` as it does through a bare
        # marker; after an item's line the marker fails the item's indent and
        # starts a new container, as before.  Inside a quote, `> 2. x` after the
        # quote's paragraph line leaves that paragraph open.
        self.assertTrue(checker.is_lazy_continuation("2. x", "quote"))
        self.assertTrue(checker.is_lazy_continuation("2.", "quote"))
        self.assertFalse(checker.is_lazy_continuation("1. x", "quote"))
        self.assertFalse(checker.is_lazy_continuation("- x", "quote"))
        self.assertFalse(checker.is_lazy_continuation("2. x", "item"))
        self.assertFalse(checker.is_lazy_continuation("2.", "item"))
        self.assertTrue(checker.block_quote_paragraph("> 2. x", after_paragraph=True))
        self.assertTrue(checker.block_quote_paragraph("> 1. x", after_paragraph=True))
        self.assertTrue(checker.block_quote_paragraph("> 2. x", after_paragraph=False))

    # A61: a line ends at LF, CR or CRLF only (CommonMark 2.1).  Form feed,
    # vertical tab, U+001C to U+001E, U+0085, U+2028 and U+2029, which
    # `str.splitlines()` breaks on, are text inside their line, and none is a
    # word boundary after a required name.

    NON_LINE_ENDINGS = ("\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029")
    SKELETON = "## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: x\n"
    EVERY_SECTION_MISSING = (
        "missing section: What\nmissing section: Done criteria\n"
        "missing section: Open items\nmissing section: Phases\nno phase headings\n"
    )

    def test_a_skeleton_joined_with_form_feeds_is_one_line_with_every_section_missing(self) -> None:
        plan = self.SKELETON.replace("\n", "\x0c")
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, self.EVERY_SECTION_MISSING)

    def test_a_skeleton_joined_with_u2028_is_one_line_with_every_section_missing(self) -> None:
        plan = self.SKELETON.replace("\n", "\u2028")
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, self.EVERY_SECTION_MISSING)

    def test_every_other_splitlines_character_joins_the_skeleton_into_one_line_too(self) -> None:
        for character in self.NON_LINE_ENDINGS:
            with self.subTest(character=hex(ord(character))):
                plan = self.SKELETON.replace("\n", character)
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, self.EVERY_SECTION_MISSING)

    def test_a_form_feed_inside_a_line_makes_no_validation_line(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nnote\x0cValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_vertical_tab_before_a_section_heading_leaves_it_text(self) -> None:
        plan = "intro\x0b## What\n## Done criteria\n## Open items\n## Phases\n### Phase 1: a\nValidation: x\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "missing section: What\n")

    def test_each_splitlines_character_inside_a_line_hides_the_heading_or_validation_line(self) -> None:
        for character in self.NON_LINE_ENDINGS:
            with self.subTest(character=hex(ord(character)), case="heading"):
                plan = "intro" + character + self.SKELETON
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "missing section: What\n")
            with self.subTest(character=hex(ord(character)), case="validation"):
                plan = self.SECTIONS + "### Phase 1: a\nnote" + character + "Validation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_crlf_endings_pass(self) -> None:
        for text in (self.SKELETON, self.valid_plan()):
            with self.subTest(text=text[:20]):
                path = self.base / "plan.md"
                path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
                returncode, stdout, stderr = self.run_main(path)
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    def test_bare_cr_endings_pass(self) -> None:
        for text in (self.SKELETON, self.valid_plan()):
            with self.subTest(text=text[:20]):
                path = self.base / "plan.md"
                path.write_bytes(text.replace("\n", "\r").encode("utf-8"))
                returncode, stdout, stderr = self.run_main(path)
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    def test_mixed_lf_cr_and_crlf_endings_are_each_a_line_ending(self) -> None:
        plan = "## What\r\n## Done criteria\r## Open items\n## Phases\r\n### Phase 1: a\rValidation: x"
        path = self.base / "plan.md"
        path.write_bytes(plan.encode("utf-8"))
        returncode, _stdout, stderr = self.run_main(path)
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_cr_ending_hides_a_validation_line_as_an_lf_ending_does(self) -> None:
        # The CR-ended plan is read line by line as the LF one is: a Validation
        # line missing from a phase is still reported.
        plan = self.SECTIONS + "### Phase 1: a\nnote\n"
        for ending in ("\r", "\r\n"):
            with self.subTest(ending=repr(ending)):
                path = self.base / "plan.md"
                path.write_bytes(plan.replace("\n", ending).encode("utf-8"))
                returncode, _stdout, stderr = self.run_main(path)
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_split_lines_splits_at_lf_cr_and_crlf_only(self) -> None:
        self.assertEqual(checker.split_lines("a\nb\n"), ["a", "b"])
        self.assertEqual(checker.split_lines("a\r\nb\r\n"), ["a", "b"])
        self.assertEqual(checker.split_lines("a\rb\r"), ["a", "b"])
        self.assertEqual(checker.split_lines("a\r\n\r\nb"), ["a", "", "b"])
        self.assertEqual(checker.split_lines("a\n\n"), ["a", ""])
        self.assertEqual(checker.split_lines("a"), ["a"])
        self.assertEqual(checker.split_lines(""), [])
        self.assertEqual(checker.split_lines("\n"), [""])
        for character in self.NON_LINE_ENDINGS:
            with self.subTest(character=hex(ord(character))):
                self.assertEqual(checker.split_lines("a" + character + "b\n"), ["a" + character + "b"])
                self.assertEqual(("a" + character + "b").splitlines(), ["a", "b"])

    def test_a_character_that_ends_no_line_is_no_word_boundary_after_a_name(self) -> None:
        # `## What` FF `x` continues `What` with no boundary, as `## WhatX` does;
        # `### Phase` FF `1: a` is no phase heading the same way.  A space, a
        # colon or the end of the line are boundaries as before.
        for character in self.NON_LINE_ENDINGS:
            with self.subTest(character=hex(ord(character))):
                self.assertTrue(checker.continues_word(character + "x"))
                self.assertFalse(checker.satisfies("What" + character + "x", "What"))
                self.assertFalse(checker.is_phase_heading("### Phase" + character + "1: a"))
                plan = (
                    "## What" + character + "x\n## Done criteria\n## Open items\n## Phases\n"
                    "### Phase" + character + "1: a\nValidation: x\n"
                )
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stderr, "missing section: What\nno phase headings\n")
        self.assertTrue(checker.continues_word("X"))
        self.assertTrue(checker.continues_word("9"))
        self.assertFalse(checker.continues_word(""))
        self.assertFalse(checker.continues_word(" x"))
        self.assertFalse(checker.continues_word(": x"))
        self.assertTrue(checker.satisfies("What: x", "What"))
        self.assertTrue(checker.is_phase_heading("### Phase 1: a"))

    # A62: an ordered item that cannot interrupt a paragraph cannot do so by
    # holding a fence.  `Validation: x`, `2. ```, `---` is one setext heading
    # as `2. note` makes it (A58); `1. ```` interrupts, opens the item and its
    # fence, and the Validation line stands.

    def test_a_fence_held_by_a_non_interrupting_ordered_item_is_paragraph_text(self) -> None:
        for marker in ("2. ```", "5) ~~~", "14. ```", "2.\t```", "999999999. ````python"):
            with self.subTest(marker=marker):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n" + marker + "\n---\n"
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_fence_held_by_an_interrupting_item_opens_the_item_and_its_fence(self) -> None:
        for marker in ("1. ```", "1) ~~~", "01. ```", "- ```", "+ ~~~", "* ```", "-\t```"):
            with self.subTest(marker=marker):
                plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n" + marker + "\n---\n"
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, "")

    def test_a_non_interrupting_fence_item_opens_no_fence_so_the_heading_below_is_seen(self) -> None:
        # Were `2. ```` a fence, `   ### Phase 2: b` (at the item's content indent)
        # would be hidden inside it; as paragraph text it hides nothing, the
        # three-space heading is a heading, and Phase 2 lacks its Validation line.
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n2. ```\n   ### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n1. ```\n   ### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_fence_item_after_a_blank_line_or_a_heading_opens_whatever_its_number(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n\n2. ```\n---\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")
        # Directly after the heading no paragraph is open: `2. ```` opens the
        # item and its fence, which hides the Validation line at its content
        # indent below.
        plan = self.SECTIONS + "### Phase 1: a\n2. ```\n   Validation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_non_interrupting_fence_item_inside_an_item_is_the_items_paragraph_text(self) -> None:
        # `2. ```` at the item's content indent after its paragraph line continues
        # that paragraph, so `Validation: y` is lazy text of the item; `1. ````
        # opens a nested fence that ends at the less-indented Validation line,
        # which is the plan's.
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  2. ```\nValidation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")
        plan = self.SECTIONS + "### Phase 1: a\n- a\n  1. ```\nValidation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_non_interrupting_fence_item_after_a_quotes_paragraph_is_lazy_text(self) -> None:
        # `2. ```` after the quote's paragraph line is lazy text of the quote and
        # opens no fence, so the three-space heading below is seen; `1. ````
        # starts an item whose fence hides it.
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n> note\n2. ```\n   ### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n> note\n1. ```\n   ### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_fence_item_after_an_items_line_is_a_sibling_item_whatever_its_number(self) -> None:
        # The line fails the item's indent, not its paragraph (A58), so `2. ````
        # opens a sibling item and its fence, which hides the heading at its
        # content indent below.
        plan = self.SECTIONS + "### Phase 1: a\nValidation: x\n- note\n2. ```\n   ### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_list_fence_opener_after_a_paragraph_line_admits_only_an_interrupting_marker(self) -> None:
        self.assertEqual(checker.list_fence_opener("2. ```", in_paragraph=True), None)
        self.assertEqual(checker.list_fence_opener("5) ~~~", in_paragraph=True), None)
        self.assertEqual(checker.list_fence_opener("1. ```", in_paragraph=True), ("```", 3))
        self.assertEqual(checker.list_fence_opener("01. ```", in_paragraph=True), ("```", 4))
        self.assertEqual(checker.list_fence_opener("- ```", in_paragraph=True), ("```", 2))
        self.assertEqual(checker.list_fence_opener("2. ```"), ("```", 3))
        self.assertEqual(checker.list_fence_opener("5) ~~~"), ("~~~", 3))
        self.assertEqual(checker.list_fence_opener("2. ```bad`info", in_paragraph=True), None)

    # A54: PLAN, once symlinks are followed, must be a regular file or a
    # directory; a FIFO there is refused before it is opened.

    def test_a_fifo_plan_is_refused_before_it_is_opened(self) -> None:
        fifo = self.base / "plan.fifo"
        os.mkfifo(fifo)
        returncode, stdout, stderr = self.run_main(fifo)
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, f"{fifo}: not a regular file\n")

    def test_a_fifo_plan_reached_through_a_symlink_is_refused_too(self) -> None:
        fifo = self.base / "real.fifo"
        os.mkfifo(fifo)
        link = self.base / "plan.md"
        link.symlink_to(fifo)
        returncode, _stdout, stderr = self.run_main(link)
        self.assertEqual(returncode, 2)
        self.assertEqual(stderr, f"{link}: not a regular file\n")

    def test_a_directory_as_the_plan_keeps_the_could_not_read_message(self) -> None:
        directory = self.base / "plan.d"
        directory.mkdir()
        returncode, _stdout, stderr = self.run_main(directory)
        self.assertEqual(returncode, 2)
        self.assertTrue(stderr.startswith(f"{directory}: could not read UTF-8 file: "), stderr)
        self.assertNotIn("not a regular file", stderr)

    def test_a_dangling_symlink_as_the_plan_keeps_the_could_not_read_message(self) -> None:
        link = self.base / "plan.md"
        link.symlink_to(self.base / "nowhere.md")
        returncode, _stdout, stderr = self.run_main(link)
        self.assertEqual(returncode, 2)
        self.assertTrue(stderr.startswith(f"{link}: could not read UTF-8 file: "), stderr)
        self.assertNotIn("not a regular file", stderr)

    def test_a_regular_plan_file_is_read_as_before(self) -> None:
        returncode, _stdout, stderr = self.run_main(self.write_plan(self.valid_plan()))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_absent_file_exits_two(self) -> None:
        returncode, stdout, stderr = self.run_main(self.base / "absent.md")
        self.assertEqual(returncode, 2)
        self.assertEqual(stdout, "")
        self.assertIn("could not read", stderr)
        self.assertIn("absent.md", stderr)

    # A66: a heading's name is its raw content stripped of spaces and tabs
    # only, after the optional closing sequence of ``#``s (CommonMark 4.2); a
    # form feed is text of the name.

    PHASE_1_VALIDATED = "### Phase 1: a\nValidation: x\n"

    def test_a_form_feed_after_a_section_name_is_text_of_the_name(self) -> None:
        plan = "## What\x0c\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n" + self.PHASE_1_VALIDATED
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "missing section: What\n")

    def test_a_form_feed_after_phases_leaves_the_phases_section_missing(self) -> None:
        plan = "## What\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\x0c\n" + self.PHASE_1_VALIDATED
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "missing section: Phases\nno phase headings\n")

    def test_spaces_and_a_tab_after_a_section_name_are_stripped(self) -> None:
        plan = "## What \t \nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n" + self.PHASE_1_VALIDATED
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_closing_sequence_is_no_part_of_the_name(self) -> None:
        plan = "## What ##\n## Done criteria ##\n## Open items ##\n## Phases ##\n### Phase 1: a ###\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_heading_name_strips_spaces_tabs_and_the_closing_sequence_only(self) -> None:
        self.assertEqual(checker.heading_name(" What \t "), "What")
        self.assertEqual(checker.heading_name("What ##"), "What")
        self.assertEqual(checker.heading_name("What\t## "), "What")
        self.assertEqual(checker.heading_name("##"), "")
        self.assertEqual(checker.heading_name("What##"), "What##")
        self.assertEqual(checker.heading_name("What \\###"), "What \\###")
        self.assertEqual(checker.heading_name("What\x0c"), "What\x0c")
        self.assertEqual(checker.heading_name("\x0bWhat"), "\x0bWhat")
        self.assertEqual(checker.section_name("## 5.\x0cWhat"), "\x0cWhat")
        self.assertEqual(checker.phase_heading_text("### Phase 1: a\x0c"), "Phase 1: a\x0c")

    # A67: a link reference definition (CommonMark 4.7) is no text of the
    # phase and holds no Validation line.

    def test_a_validation_line_inside_a_multi_line_link_label_is_no_validation_line(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n[note\nValidation: seen red]: /nowhere\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_definition_whose_destination_sits_on_a_third_line_holds_the_validation_line(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n[note\nValidation: seen red\n]: /nowhere\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_validation_line_inside_a_multi_line_title_is_no_validation_line(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n[note]: /nowhere \"seen\nValidation: seen red\"\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_a_one_line_definition_followed_by_a_validation_line_keeps_it(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n[note]: /nowhere\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_bracket_line_without_a_destination_is_a_paragraph_with_a_validation_line(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n[note\nValidation: x\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_definition_with_an_invalid_destination_is_paragraph_text(self) -> None:
        for tail in ("<no<where>", "a(b", "", "/nowhere more"):
            with self.subTest(destination=tail):
                plan = self.SECTIONS + f"### Phase 1: a\n[note\nValidation: seen red]: {tail}\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_a_definition_cannot_begin_inside_a_paragraph(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\nnote\n[label\nValidation: seen red]: /nowhere\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_definitions_alone_make_no_setext_heading(self) -> None:
        # ``---`` after a paragraph of definitions is a thematic break and
        # ``===`` its text; neither hides the Validation line below.
        for underline in ("---", "==="):
            with self.subTest(underline=underline):
                plan = self.SECTIONS + f"### Phase 1: a\n[note]: /nowhere\n{underline}\nValidation: x\n"
                returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 0)
                self.assertEqual(stderr, "")

    def test_the_text_after_a_definition_is_the_setext_heading(self) -> None:
        plan = self.SECTIONS + "### Phase 1: a\n[note]: /nowhere\nValidation: x\n---\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 1: a: no Validation line\n")

    def test_link_definition_lines_counts_whole_definitions_off_the_front(self) -> None:
        self.assertEqual(checker.link_definition_lines(["[note", "Validation: seen red]: /nowhere"]), 2)
        self.assertEqual(checker.link_definition_lines(["[note", "Validation: seen red", "]: /nowhere"]), 3)
        self.assertEqual(checker.link_definition_lines(["[note]: /nowhere", "Validation: x"]), 1)
        self.assertEqual(checker.link_definition_lines(["[a]: /x", "[b]: <y<z>", "text"]), 1)
        self.assertEqual(checker.link_definition_lines(["[a]: /x", "[b]: <y z>", "text"]), 2)
        self.assertEqual(checker.link_definition_lines(["[a]: /x", "   [b]: /y 'title'", "text"]), 2)
        self.assertEqual(checker.link_definition_lines(["[a]: /x", "'title' more"]), 1)
        self.assertEqual(checker.link_definition_lines(["[note", "Validation: x"]), 0)
        self.assertEqual(checker.link_definition_lines(["[ ]: /x"]), 0)
        self.assertEqual(checker.link_definition_lines(["[a\\]: /x"]), 0)
        self.assertEqual(checker.link_definition_lines(["[a]: /x \"t\" more"]), 0)
        self.assertEqual(checker.link_definition_lines(["[a]: <>"]), 1)
        self.assertEqual(checker.link_definition_lines(["[a]:", "/x", "(t)"]), 3)

    # A68: a list item whose first line is an ATX heading holds that heading
    # and no open paragraph, so a kind-7 HTML block opens on the next line.

    EVERY_SECTION_HIDDEN = (
        "missing section: What\nmissing section: Done criteria\n"
        "missing section: Open items\nmissing section: Phases\nno phase headings\n"
    )

    def test_an_html_tag_after_a_heading_item_opens_a_block_that_hides_the_sections(self) -> None:
        for marker in ("- ", "1. "):
            with self.subTest(marker=marker):
                plan = f"{marker}## What\n<a>\n" + self.SECTIONS + self.PHASE_1_VALIDATED
                returncode, stdout, stderr = self.run_main(self.write_plan(plan))
                self.assertEqual(returncode, 1)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, self.EVERY_SECTION_HIDDEN)

    def test_an_html_tag_after_a_text_item_is_its_paragraphs_text(self) -> None:
        plan = "- note\n<a>\n" + self.SECTIONS + self.PHASE_1_VALIDATED
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_an_html_tag_after_a_heading_still_opens_a_block(self) -> None:
        plan = "## Intro\n<a>\n" + self.SECTIONS + self.PHASE_1_VALIDATED
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, self.EVERY_SECTION_HIDDEN)

    def test_list_item_paragraph_is_false_for_a_marker_holding_a_block(self) -> None:
        self.assertTrue(checker.list_item_paragraph("- note"))
        self.assertTrue(checker.list_item_paragraph("1. note"))
        self.assertFalse(checker.list_item_paragraph("- ## What"))
        self.assertFalse(checker.list_item_paragraph("1. ## What"))
        self.assertFalse(checker.list_item_paragraph("- ***"))
        self.assertFalse(checker.list_item_paragraph("- <a>"))
        self.assertFalse(checker.list_item_paragraph("-"))
        self.assertFalse(checker.list_item_paragraph("-      code"))

    # A69: after a heading item an unindented line closes the list, and an
    # indented ``### Phase`` heading after it is a top-level phase heading.

    def test_an_indented_phase_heading_after_a_closed_heading_item_is_the_plans(self) -> None:
        plan = self.SECTIONS + self.PHASE_1_VALIDATED + "- ## note\ntext\n  ### Phase 2: b\nnothing here\n"
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    def test_an_indented_validation_line_serves_that_phase_heading(self) -> None:
        plan = self.SECTIONS + self.PHASE_1_VALIDATED + "- ## note\ntext\n  ### Phase 2: b\n  Validation: y\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_lazy_line_after_a_text_item_keeps_the_indented_heading_inside_it(self) -> None:
        plan = self.SECTIONS + self.PHASE_1_VALIDATED + "- note\ntext\n  ### Phase 2: b\nnothing here\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_an_indented_heading_directly_after_a_heading_item_is_inside_it(self) -> None:
        plan = self.SECTIONS + self.PHASE_1_VALIDATED + "- ## note\n  ### Phase 2: b\nnothing here\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    # P-l: a ``### Phase`` heading counts only inside the Phases section, from
    # ``## Phases`` to the next level-2 heading or the end of the plan.

    def test_a_phase_under_another_section_leaves_an_empty_phases_section_refused(self) -> None:
        plan = self.SECTIONS + "## Appendix\n" + self.PHASE_1_VALIDATED
        returncode, stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "no phase headings\n")

    def test_a_phase_heading_under_an_appendix_is_not_asked_for_a_validation_line(self) -> None:
        plan = self.SECTIONS + self.PHASE_1_VALIDATED + "## Appendix\n### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_phase_heading_under_what_is_that_sections_text(self) -> None:
        plan = "## What\n### Phase 0: z\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n" + self.PHASE_1_VALIDATED
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_an_empty_phases_section_alone_is_refused(self) -> None:
        plan = "## What\nx\n## Done criteria\nx\n## Open items\nx\n## Phases\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "no phase headings\n")

    def test_the_first_of_two_phases_headings_opens_the_phases_section(self) -> None:
        plan = self.SECTIONS + "## Phases\n" + self.PHASE_1_VALIDATED
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "no phase headings\n")
        plan = self.SECTIONS + self.PHASE_1_VALIDATED + "## Phases\n### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_setext_level_two_heading_ends_the_phases_section(self) -> None:
        plan = self.SECTIONS + self.PHASE_1_VALIDATED + "\nAppendix\n--------\n### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 0)
        self.assertEqual(stderr, "")

    def test_a_level_one_heading_does_not_end_the_phases_section(self) -> None:
        plan = self.SECTIONS + "# Title\n" + self.PHASE_1_VALIDATED + "### Phase 2: b\n"
        returncode, _stdout, stderr = self.run_main(self.write_plan(plan))
        self.assertEqual(returncode, 1)
        self.assertEqual(stderr, "Phase 2: b: no Validation line\n")

    def test_phases_section_is_the_lines_after_the_first_phases_heading(self) -> None:
        lines = ["## What", "### Phase 0: z", "## Phases", "### Phase 1: a", "## Appendix", "### Phase 2: b"]
        self.assertEqual(checker.phases_section(lines), ["### Phase 1: a"])
        self.assertEqual(checker.phases_section(lines[:4]), ["### Phase 1: a"])
        self.assertEqual(checker.phases_section(lines[:2]), [])
        self.assertEqual(checker.phases_section(["## 4. Phases ##", "x"]), ["x"])


if __name__ == "__main__":
    unittest.main()
