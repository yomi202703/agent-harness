"""A live file citing a superseded decision must name what superseded it."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_superseded_citations.py"


def load_module():
    spec = importlib.util.spec_from_file_location("check_superseded_citations", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class TreeFixture(unittest.TestCase):
    """A throwaway git repository holding a two-record ledger."""

    def setUp(self) -> None:
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.relations = self.root / "docs" / "decisions" / "relations"
        self.relations.mkdir(parents=True)
        self.write_relation("r-x-1", "d-ah-20260101-002", "supersedes",
                            "d-ah-20260101-001")
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")

    def git(self, *args: str) -> None:
        result = subprocess.run(("git", "-C", str(self.root)) + args,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def write_relation(self, name: str, subject: str, kind: str, obj: str) -> None:
        (self.relations / f"{name}.md").write_text(
            f"# {name}\n\n- id: {name}\n- subject: {subject}\n"
            f"- type: {kind}\n- object: {obj}\n", encoding="utf-8")

    def write(self, relative: str, text: str) -> None:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.git("add", relative)

    def check(self):
        return self.mod.check_tree(self.root, self.relations)


class CitationRuleTests(TreeFixture):
    def test_a_clean_tree_passes(self) -> None:
        self.write("scripts/thing.py", "# nothing cited here\n")
        self.assertEqual(self.check().returncode, 0)

    def test_a_superseded_citation_alone_is_a_violation(self) -> None:
        self.write("scripts/thing.py", "# why (d-ah-20260101-001)\n")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("scripts/thing.py:1", result.violations[0])
        self.assertIn("d-ah-20260101-002", result.violations[0])

    def test_naming_the_successor_clears_it(self) -> None:
        self.write("scripts/thing.py",
                   "# why (d-ah-20260101-001, superseded by d-ah-20260101-002)\n")
        self.assertEqual(self.check().returncode, 0)

    def test_the_successor_may_be_named_anywhere_in_the_file(self) -> None:
        """The rule is one grep away, not one line away."""
        self.write("scripts/thing.py",
                   "# why (d-ah-20260101-001)\n\n# see also d-ah-20260101-002\n")
        self.assertEqual(self.check().returncode, 0)

    def test_the_same_day_shorthand_counts_as_naming_it(self) -> None:
        """`README.md` cites a pair from one day as the id and then `-NNN.md`."""
        self.write("README.md",
                   "`docs/decisions/units/d-ah-20260101-001.md` and `-002.md`\n")
        self.assertEqual(self.check().returncode, 0)

    def test_the_shorthand_does_not_count_across_days(self) -> None:
        """A bare -002 from some other day is not this successor."""
        self.write_relation("r-x-2", "d-ah-20260202-002", "supersedes",
                            "d-ah-20260101-003")
        self.write("scripts/thing.py", "# d-ah-20260101-003 and -002.md\n")
        self.assertEqual(self.check().returncode, 1)

    def test_two_successors_are_both_offered_and_either_clears_it(self) -> None:
        self.write_relation("r-x-3", "d-ah-20260101-003", "supersedes",
                            "d-ah-20260101-001")
        self.write("scripts/thing.py", "# d-ah-20260101-001\n")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("d-ah-20260101-002, d-ah-20260101-003", result.violations[0])
        self.write("scripts/thing.py", "# d-ah-20260101-001 -> d-ah-20260101-003\n")
        self.assertEqual(self.check().returncode, 0)

    def test_a_relation_that_is_not_supersedes_is_ignored(self) -> None:
        self.write_relation("r-x-4", "d-ah-20260301-001", "constrained-by",
                            "d-ah-20260101-009")
        self.write("scripts/thing.py", "# d-ah-20260101-009\n")
        self.assertEqual(self.check().returncode, 0)

    def test_every_violation_names_a_line(self) -> None:
        self.write("scripts/thing.py",
                   "# head\n# d-ah-20260101-001\n# tail\n# d-ah-20260101-001\n")
        result = self.check()
        self.assertEqual(len(result.violations), 2)
        self.assertIn("scripts/thing.py:2", result.violations[0])
        self.assertIn("scripts/thing.py:4", result.violations[1])


class ScopeTests(TreeFixture):
    def test_only_closed_lanes_contracts_are_out_of_scope(self) -> None:
        for lane in ("closed", "open", "empty-close", "unregistered"):
            self.write(f"contracts/{lane}.toml", "# d-ah-20260101-001\n")
        rows = [
            {"lane": "closed", "contract": "contracts/closed.toml",
             "closed_at": "2026-01-02T00:00:00Z"},
            {"lane": "open", "contract": "contracts/open.toml"},
            {"lane": "empty-close", "contract": "contracts/empty-close.toml",
             "closed_at": ""},
        ]
        self.write("harness/farm/lanes.jsonl",
                   "".join(json.dumps(row) + "\n" for row in rows))
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertEqual({v.split(":", 1)[0] for v in result.violations},
                         {"contracts/open.toml", "contracts/empty-close.toml",
                          "contracts/unregistered.toml"})
        self.assertEqual(len(result.violations), 3)

    def test_contracts_stay_live_without_a_lane_registry(self) -> None:
        self.write("contracts/unregistered.toml", "# d-ah-20260101-001\n")
        self.assertEqual(self.check().returncode, 1)

    def test_a_malformed_lane_registry_is_an_error_not_a_pass(self) -> None:
        self.write("contracts/closed.toml", "# d-ah-20260101-001\n")
        self.write("harness/farm/lanes.jsonl", "not json\n")
        result = subprocess.run((sys.executable, str(SCRIPT), "--root", str(self.root)),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("lanes.jsonl:1: not json", result.stderr)
        self.assertNotIn("SUPERSEDED-CITATIONS-OK", result.stdout)

    def test_the_ledger_itself_is_out_of_scope(self) -> None:
        """Append-only: a record states what was decided on its date."""
        self.write("docs/decisions/units/d-ah-20260101-004.md",
                   "- choice: as d-ah-20260101-001 said\n")
        self.assertEqual(self.check().returncode, 0)

    def test_drafts_and_dated_logs_are_out_of_scope(self) -> None:
        for relative in ("_dev/plan/x.md", "docs/archive/x.md",
                         "docs/superpowers/plans/x.md"):
            with self.subTest(relative=relative):
                self.write(relative, "cites d-ah-20260101-001\n")
                self.assertEqual(self.check().returncode, 0, relative)

    def test_an_untracked_file_is_not_inspected(self) -> None:
        (self.root / "stray.py").write_text("# d-ah-20260101-001\n", encoding="utf-8")
        self.assertEqual(self.check().returncode, 0)

    def test_no_supersedes_relation_at_all_is_an_error_not_a_pass(self) -> None:
        """A check that can report nothing cannot report a pass."""
        for path in self.relations.glob("r-*.md"):
            path.unlink()
        result = self.check()
        self.assertEqual(result.returncode, 2)

    def test_a_missing_relations_directory_is_an_error(self) -> None:
        for path in self.relations.glob("r-*.md"):
            path.unlink()
        self.relations.rmdir()
        self.assertEqual(self.check().returncode, 2)


class LiveTreeTests(unittest.TestCase):
    def test_this_repository_passes_and_prints_its_token(self) -> None:
        result = subprocess.run((sys.executable, str(SCRIPT)),
                                capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("SUPERSEDED-CITATIONS-OK", result.stdout)

    def test_the_live_ledger_has_supersedes_relations_to_check(self) -> None:
        mod = load_module()
        self.assertGreater(len(mod.supersessions(ROOT / mod.RELATIONS)), 0)


if __name__ == "__main__":
    unittest.main()
