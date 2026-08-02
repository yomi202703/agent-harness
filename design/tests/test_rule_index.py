import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from rule_index import (ANTI_PATTERNS, MARKER, SLOP_TEST, VISUAL_DESIGN, all_ids,
                        gate_ids, house_ids, tell_ids)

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


def raw_marker_ids(text, prefix):
    """All <!-- rule:<prefix>-... --> markers as a list; duplicates preserved.

    marker_ids / tell_ids / house_ids return a dict and therefore collapse
    identical slugs to one key. Duplicate-slug checks need the raw list.
    """
    out = []
    for line in text.split("\n"):
        for m in MARKER.finditer(line):
            rule = m.group(1)
            if rule.startswith(prefix + "-"):
                out.append(rule)
    return out


class TestTellIds(unittest.TestCase):
    def test_marker_on_a_heading_is_read(self):
        text = "### The purple-gradient hero <!-- rule:tell-purple-gradient-hero -->\n"
        self.assertEqual(list(tell_ids(text)), ["tell-purple-gradient-hero"])

    def test_every_heading_in_the_real_file_carries_one(self):
        text = ANTI_PATTERNS.read_text(encoding="utf-8")
        tell_on_line = re.compile(r"<!--\s*rule:tell-[a-z0-9-]+\s*-->")
        for lineno, line in enumerate(text.split("\n"), 1):
            if not line.startswith("### "):
                continue
            found = tell_on_line.findall(line)
            self.assertEqual(
                len(found),
                1,
                f"heading at line {lineno} must carry exactly one tell marker: {line!r}",
            )

    def test_the_real_file_has_no_duplicate_slugs(self):
        text = ANTI_PATTERNS.read_text(encoding="utf-8")
        markers = raw_marker_ids(text, "tell")
        self.assertEqual(
            len(markers),
            len(set(markers)),
            f"duplicate tell slugs among {markers}",
        )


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
        lines = text.split("\n")
        house_on_line = re.compile(r"<!--\s*rule:house-[a-z0-9-]+\s*-->")
        for lineno in ledger_bullets(text):
            line = lines[lineno - 1]
            self.assertTrue(
                house_on_line.search(line),
                f"ledger bullet ending at line {lineno} has no house marker: {line!r}",
            )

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
        """The invariant is that no id is claimed twice, not that there are N of them.

        This asserted a literal total until 2026-08-03, and its own body had become a
        four-line changelog of the increments. A literal total fails on every rule added,
        which teaches the next author to bump the number rather than to read what broke -
        and it never once caught a duplicate, which is what the test is named for.
        `all_ids()` returns a dict, so a collision is silently collapsed; the only way to
        see one is to count the three sources separately and compare. Same rule as
        design/slop-test.md's head: cite by id, count with the command, never write a total
        as a literal (d-ah-20260803-006).
        """
        per_file = (
            len(gate_ids(SLOP_TEST.read_text(encoding="utf-8"))),
            len(tell_ids(ANTI_PATTERNS.read_text(encoding="utf-8"))),
            len(house_ids(VISUAL_DESIGN.read_text(encoding="utf-8"))),
        )
        self.assertEqual(len(all_ids()), sum(per_file),
                         f"an id is claimed twice: {per_file} sources vs "
                         f"{len(all_ids())} distinct ids")
        for n in per_file:
            self.assertGreater(n, 0)


if __name__ == "__main__":
    unittest.main()
