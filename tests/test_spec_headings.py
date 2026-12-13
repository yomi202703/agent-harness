import sys
from pathlib import Path

import pytest

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "AGENTS.md").is_file())
sys.path.insert(0, str(ROOT / "scripts"))
import todo_v3

SPEC = ("# example\n\n## Aim\n\n## Repository\n\n~/harness/example\n\n## Scope\n\nx\n\n## Verification\n\n- Owner: look\n\n## Preconditions\n\n"
        "## Narrow path\n\n## Constraints\n\n## Non-goals\n\n## Follow-ups\n\n- later\n")


@pytest.mark.parametrize("heading", todo_v3.SPEC_HEADINGS)
def test_a_heading_with_a_trailing_space_breaks_the_form(heading):
    assert todo_v3.spec_form_breaks(SPEC, "example") == []
    text = SPEC.replace(f"## {heading}\n", f"## {heading} \n")
    assert heading not in todo_v3.sections(text)
    assert todo_v3.spec_form_breaks(text, "example"), "the form takes a heading no reader finds"


def test_the_mutation_item_the_template_no_longer_holds_is_refused():
    item = ("- Test: Mutation testing where a wrong result would not be tolerated: the code the work changes "
            "is altered on purpose, one small change at a time, and the item says which alterations no test "
            "noticed. Only the fast tests that reach the changed code run, one run at a time, never a test "
            "that drives a browser.")
    breaks = todo_v3.spec_form_breaks(SPEC.replace("- Owner: look", item), "example")
    assert len(breaks) == 1 and "a line the template no longer holds" in breaks[0], breaks
