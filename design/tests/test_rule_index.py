import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from rule_index import gate_ids

SLOP = """# Slop test - 59 gates + pre-emit self-critique

1. Is the hero a purple gradient? If yes, fail.
32. Retired. Within-archetype variation knobs enforced diversification
across a deleted catalogue. The gate goes with that rule.
38a. Is any heading or display type italic? If yes, fail.
57. Retired. Catalog-theme enforcement belonged to a deleted stage.
59. Does any surface that needs identification fail 3:1? If yes, fail.
"""


class TestGateIds(unittest.TestCase):
    def test_numbered_lines_become_ids(self):
        ids = gate_ids(SLOP)
        self.assertIn("gate-1", ids)
        self.assertIn("gate-59", ids)

    def test_sub_numbered_gate_is_counted(self):
        self.assertIn("gate-38a", gate_ids(SLOP))

    def test_retired_gates_get_no_id(self):
        ids = gate_ids(SLOP)
        self.assertNotIn("gate-32", ids)
        self.assertNotIn("gate-57", ids)

    def test_id_carries_its_line_number(self):
        self.assertEqual(gate_ids(SLOP)["gate-1"], 3)


from rule_index import tell_ids, ANTI_PATTERNS  # noqa: E402


class TestTellIds(unittest.TestCase):
    def test_marker_on_a_heading_is_read(self):
        text = "### The purple-gradient hero <!-- rule:tell-purple-gradient-hero -->\n"
        self.assertEqual(list(tell_ids(text)), ["tell-purple-gradient-hero"])

    def test_every_heading_in_the_real_file_carries_one(self):
        text = ANTI_PATTERNS.read_text(encoding="utf-8")
        headings = [l for l in text.split("\n") if l.startswith("### ")]
        self.assertEqual(len(tell_ids(text)), len(headings))

    def test_the_real_file_has_no_duplicate_slugs(self):
        text = ANTI_PATTERNS.read_text(encoding="utf-8")
        headings = [l for l in text.split("\n") if l.startswith("### ")]
        self.assertEqual(len(tell_ids(text)), len(headings))


from rule_index import house_ids, VISUAL_DESIGN, all_ids  # noqa: E402

SKIP_SECTIONS = ("## Precedence", "## Principles")


def ledger_bullets(text):
    """Line numbers of the last line of each ledger bullet, Precedence and
    Principles excluded: those two sections are framing, not strikes."""
    lines = text.split("\n")
    section, spans, start = None, [], None
    for i, line in enumerate(lines, 1):
        if line.startswith("## "):
            if start:
                spans.append(start)
                start = None
            section = line.strip()
        elif line.startswith("- ") and section not in SKIP_SECTIONS:
            if start:
                spans.append(start)
            start = i
        elif start and line.startswith("  ") and line.strip():
            start = i
        elif start and not line.strip():
            spans.append(start)
            start = None
    if start:
        spans.append(start)
    return spans


class TestHouseIds(unittest.TestCase):
    def test_every_ledger_bullet_carries_a_marker(self):
        text = VISUAL_DESIGN.read_text(encoding="utf-8")
        self.assertEqual(len(house_ids(text)), len(ledger_bullets(text)))

    def test_marker_sits_on_the_last_line_of_a_multiline_bullet(self):
        text = VISUAL_DESIGN.read_text(encoding="utf-8")
        lines = text.split("\n")
        for lineno in house_ids(text).values():
            nxt = lines[lineno] if lineno < len(lines) else ""
            self.assertFalse(
                nxt.startswith("  ") and nxt.strip(),
                f"marker at line {lineno} has a continuation line after it",
            )


class TestAllIds(unittest.TestCase):
    def test_no_duplicates_across_the_three_files(self):
        ids = all_ids()
        self.assertEqual(len(ids), 183)


if __name__ == "__main__":
    unittest.main()
