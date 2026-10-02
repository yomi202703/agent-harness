"""A plan's line citation into a companion must resolve, and may carry its claim."""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_plan_citations.py"
sys.path.insert(0, str(ROOT / "scripts"))

import check_plan_citations as checker  # noqa: E402


class PlanFixture(unittest.TestCase):
    """A tree with `_dev/plan/topic.md` and a companion `topic/`."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.companion = self.root / "_dev/plan/topic"
        self.companion.mkdir(parents=True)
        self.plan = self.root / "_dev/plan/topic.md"

    def write_plan(self, *lines: str) -> None:
        self.plan.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def write_companion(self, name: str, *lines: str) -> Path:
        path = self.companion / name
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path

    def check(self, **kwargs):
        kwargs.setdefault("plan_root", self.root)
        return checker.check_plan(self.plan, **kwargs)


class ExistenceTests(PlanFixture):
    def test_a_citation_in_range_passes(self) -> None:
        self.write_companion("worker.md", "one", "two", "three")
        self.write_plan("the worker step (`worker.md:2`) does it")
        result = self.check()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.citations, 1)

    def test_a_citation_past_the_end_names_the_line_count(self) -> None:
        self.write_companion("worker.md", "one", "two")
        self.write_plan("the worker step (`worker.md:9`) does it")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("worker.md has 2 lines", result.violations[0])

    def test_a_range_whose_end_is_past_the_end_is_a_violation(self) -> None:
        self.write_companion("worker.md", "one", "two")
        self.write_plan("see (`worker.md:1-5`)")
        self.assertEqual(self.check().returncode, 1)

    def test_a_backwards_range_is_a_violation(self) -> None:
        self.write_companion("worker.md", "one", "two", "three")
        self.write_plan("see (`worker.md:3-1`)")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("runs backwards", result.violations[0])

    def test_line_zero_is_a_violation_because_a_file_starts_at_one(self) -> None:
        """Found by a seat on 2026-10-02: the docstring promised the lines exist.

        `end < start` passes for 0-0 and `end > len(body)` passes for 0, so a
        citation at line 0 was counted as checked and the range `body[-1:0]`
        it would anchor against is empty.
        """
        self.write_companion("worker.md", "one", "two")
        for line in ("see (`worker.md:0`)", "see (`worker.md:0-1`)"):
            with self.subTest(line=line):
                self.write_plan(line)
                result = self.check()
                self.assertEqual(result.returncode, 1, line)
                self.assertIn("first line is 1", result.violations[0])

    def test_an_unbackticked_file_line_shape_is_not_read_as_a_citation(self) -> None:
        """Prose carries file:line shapes that are not citations."""
        self.write_plan("a traceback mentions worker.md:999 in passing")
        result = self.check()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.citations, 0)


class AnchorTests(PlanFixture):
    def test_an_anchor_inside_the_cited_range_passes(self) -> None:
        self.write_companion("wiring.md", "one", 'the "status" field', "three")
        self.write_plan('see (`wiring.md:2` `the "status" field`)')
        result = self.check()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.anchored, 1)

    def test_an_anchor_absent_from_the_range_is_the_measured_failure(self) -> None:
        """The pair d-ah-20261002-003347 repaired: wiring.md 320-322 -> 208-209.

        None of the three mechanisms this checker's docstring records as refuted
        catches this. The companion is older than the citing line, the citing
        sentence's other backticks sit in a neighbouring clause, and token
        overlap scored the wrong line higher. An anchor decides it outright.
        """
        lines = ["filler"] * 400
        lines[207] = '    a folded document gets `"status": "merged"` in place'
        lines[319] = "    an unrelated paragraph about ranking"
        self.write_companion("wiring.md", *lines)
        self.write_plan('criterion (2) is (`wiring.md:320-322` `"status": "merged"`)')
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("wiring.md:320-322", result.violations[0])
        self.assertIn("re-derive", result.violations[0])
        self.write_plan('criterion (2) is (`wiring.md:208-209` `"status": "merged"`)')
        self.assertEqual(self.check().returncode, 0)

    def test_a_backtick_separated_by_anything_but_whitespace_is_not_an_anchor(self) -> None:
        """The ambiguity that refuted any-backtick-on-the-line.

        `(`worker.md:24`, `worker.md:54`); `record: bool`` puts the next clause's
        subject one character away from a citation. Whitespace alone is the one
        position no other clause can occupy.
        """
        self.write_companion("worker.md", "one", "two", "three")
        for line in ("see (`worker.md:2`, `record: bool`)",
                     "see (`worker.md:2`); `record: bool` follows",
                     "see (`worker.md:2`'s count) and `record: bool`"):
            with self.subTest(line=line):
                self.write_plan(line)
                result = self.check()
                self.assertEqual(result.anchored, 0, line)
                self.assertEqual(result.returncode, 0, line)

    def test_a_second_citation_in_the_anchor_position_is_not_an_anchor(self) -> None:
        """Found by a seat on 2026-10-02, and it was a false positive.

        Two citations written side by side put the second in the one position
        the anchor rule claimed nothing else could occupy, so the checker
        demanded the literal text `b.md:2` inside a.md's line 1 and refused the
        plan for its spacing. The whitespace direction is the one the original
        test omitted: it subtested only non-whitespace separators.
        """
        self.write_companion("a.md", "alpha", "beta")
        self.write_companion("b.md", "gamma", "delta")
        self.write_plan("see (`a.md:1` `b.md:2`)")
        result = self.check()
        self.assertEqual(result.returncode, 0, result.violations)
        self.assertEqual(result.anchored, 0)
        self.assertEqual(result.citations, 2)

    def test_a_real_anchor_still_reads_in_that_same_position(self) -> None:
        """The skip is for citations only, not for the position."""
        self.write_companion("a.md", "alpha", "beta")
        self.write_plan("see (`a.md:2` `beta`)")
        result = self.check()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.anchored, 1)

    def test_require_anchor_turns_the_unanchored_remainder_into_violations(self) -> None:
        self.write_companion("worker.md", "one", "two")
        self.write_plan("see (`worker.md:1`) and (`worker.md:2`)")
        self.assertEqual(self.check().returncode, 0)
        result = self.check(require_anchor=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(result.violations), 2)


class ResolutionTests(PlanFixture):
    def test_a_qualified_name_resolves_from_the_repository_root(self) -> None:
        skill = self.root / "skills/exsource"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("one\ntwo\nthree\n", encoding="utf-8")
        self.write_plan("see (`skills/exsource/SKILL.md:2`)")
        self.assertEqual(self.check().returncode, 0)

    def test_a_qualified_name_that_is_missing_is_a_violation(self) -> None:
        self.write_plan("see (`skills/absent/SKILL.md:2`)")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("not a readable file", result.violations[0])

    def test_a_bare_name_outside_the_companion_is_counted_not_failed(self) -> None:
        """`SKILL.md:109` in the live plan is correct and unresolvable by command."""
        self.write_plan("see (`SKILL.md:109`)")
        result = self.check()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.unqualified, 1)
        self.assertEqual(result.anchored, 0)

    def test_require_qualified_turns_that_into_a_violation(self) -> None:
        self.write_plan("see (`SKILL.md:109`)")
        result = self.check(require_qualified=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("write the repository path", result.violations[0])

    def test_a_plan_with_no_companion_directory_is_an_error(self) -> None:
        lone = self.root / "_dev/plan/lone.md"
        lone.write_text("no companion here\n", encoding="utf-8")
        result = checker.check_plan(lone, plan_root=self.root)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no companion directory", result.errors[0])

    def test_a_missing_plan_is_an_error(self) -> None:
        result = checker.check_plan(self.root / "_dev/plan/absent.md",
                                    plan_root=self.root)
        self.assertEqual(result.returncode, 2)


class CommandLineTests(PlanFixture):
    def test_the_default_walks_only_plans_that_have_companions(self) -> None:
        (self.root / "_dev/plan/lone.md").write_text("see (`x.md:1`)\n",
                                                     encoding="utf-8")
        self.write_companion("worker.md", "one")
        self.write_plan("see (`worker.md:1`)")
        found = checker.plans_with_companions(self.root)
        self.assertEqual([p.name for p in found], ["topic.md"])

    def test_a_named_plan_is_resolved_against_root_when_relative(self) -> None:
        self.write_companion("worker.md", "one")
        self.write_plan("see (`worker.md:1`)")
        out = io.StringIO()
        with redirect_stdout(out):
            code = checker.main(["--root", str(self.root),
                                 "--plan", "_dev/plan/topic.md"])
        self.assertEqual(code, 0)
        self.assertIn("PLAN-CITATIONS-OK 1 cited", out.getvalue())

    def test_the_summary_accounts_for_every_citation(self) -> None:
        self.write_companion("worker.md", "one", "anchored text")
        self.write_plan("see (`worker.md:2` `anchored text`)",
                        "and (`worker.md:1`)",
                        "and (`SKILL.md:9`)")
        out = io.StringIO()
        with redirect_stdout(out):
            code = checker.main(["--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("3 cited, 1 anchored, 1 unqualified and unresolved, "
                      "1 checked for existence only", out.getvalue())

    def test_a_violation_goes_to_stderr_and_exits_one(self) -> None:
        self.write_companion("worker.md", "one")
        self.write_plan("see (`worker.md:7`)")
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            code = checker.main(["--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("worker.md has 1 lines", err.getvalue())


class LiveTreeTests(unittest.TestCase):
    def test_this_repository_passes_and_prints_its_token(self) -> None:
        result = subprocess.run((sys.executable, str(SCRIPT)),
                                capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PLAN-CITATIONS-OK", result.stdout)

    def test_the_live_tree_has_a_plan_with_a_companion_to_check(self) -> None:
        """A check that can report nothing cannot report a pass."""
        self.assertGreater(len(checker.plans_with_companions(ROOT)), 0)

    def test_the_live_tree_has_citations_to_check(self) -> None:
        total = sum(checker.check_plan(p).citations
                    for p in checker.plans_with_companions(ROOT))
        self.assertGreater(total, 0)


if __name__ == "__main__":
    unittest.main()
