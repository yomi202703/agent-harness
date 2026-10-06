"""The decision id allocator, tested on the failure it exists to prevent.

The defect was an id read from the directory and used much later, written
with a redirect that overwrote whatever had taken the name meanwhile. The
cases below are that story: a taken name must not be overwritten, a body that
would not validate must cost nothing, and callers racing each other must end
up with one record each.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import new_decision

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "new_decision.py"

# The confirmation carries a runnable command because one test allocates
# from the real clock, and from 2026-10-02 the validator requires one of
# any record dated on or after that day. A prose confirmation here made
# that test fail the moment the clock crossed midnight.
UNIT_BODY = """- question: Should ids come from the clock?
- choice: Yes, allocated at write time.
- rejected:
  - Directory scan plus one ── races every concurrent session
- unknown-then: Whether one second is granular enough.
- retrigger: When a record is about to be written.
- confirmation: `python3 -m pytest tests/test_new_decision.py` passes, and two sessions writing at once keep both records.
- provenance: date=2026-09-20; actor=test; model=UNKNOWN; basis=fixture; kind=code
"""

FIXED = datetime(2026, 9, 20, 14, 30, 12)


class AllocatorTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.units = self.root / "units"
        self.relations = self.root / "relations"
        self.units.mkdir()
        self.relations.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def allocate(self, now=FIXED, body=UNIT_BODY):
        return new_decision.allocate(self.units, "d-ah-", body, "unit", now)

    def test_the_id_is_the_write_time_and_the_record_carries_it(self):
        path = self.allocate()
        self.assertEqual(path.name, "d-ah-20260920-143012.md")
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# d-ah-20260920-143012\n"))
        self.assertIn("- id: d-ah-20260920-143012\n", text)

    def test_a_taken_id_steps_forward_instead_of_overwriting(self):
        held = self.units / "d-ah-20260920-143012.md"
        held.write_text("someone else's record\n", encoding="utf-8")
        path = self.allocate()
        self.assertEqual(path.name, "d-ah-20260920-143013.md")
        self.assertEqual(held.read_text(encoding="utf-8"), "someone else's record\n")

    def test_a_body_that_would_not_validate_costs_no_id(self):
        broken = UNIT_BODY.replace("- retrigger: When a record is about to be written.\n", "")
        with self.assertRaises(SystemExit):
            self.allocate(body=broken)
        self.assertEqual(list(self.units.iterdir()), [])

    def test_a_body_carrying_its_own_id_is_refused(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "unit", "--root", str(self.root),
             "--prefix", "d-ah-"],
            input="- id: d-ah-20260920-001\n" + UNIT_BODY,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("id", proc.stderr)
        self.assertEqual(list(self.units.iterdir()), [])

    def test_racing_callers_each_keep_their_own_record(self):
        # Every caller asks for the same second, which is the worst case the
        # clock can produce. None of them may lose a record to another.
        count = 12
        with ThreadPoolExecutor(max_workers=count) as pool:
            paths = list(pool.map(lambda _: self.allocate(), range(count)))
        self.assertEqual(len({path.name for path in paths}), count)
        self.assertEqual(len(list(self.units.iterdir())), count)
        for path in paths:
            self.assertIn("- id: " + path.stem + "\n", path.read_text(encoding="utf-8"))

    def test_the_cli_writes_into_the_named_root_and_prints_the_path(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "unit", "--root", str(self.root),
             "--prefix", "d-ah-"],
            input=UNIT_BODY,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        path = Path(proc.stdout.strip())
        self.assertTrue(path.is_file())
        self.assertEqual(path.parent, self.units)


class WorktreeClaimTest(unittest.TestCase):
    """Two worktrees of one repository each have their own `units/`, so the
    per-directory O_EXCL cannot see the other; the claim in the common git
    directory can."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.main = base / "main"
        self.main.mkdir()
        git = lambda *a, cwd=self.main: subprocess.run(
            ("git", *a), cwd=cwd, check=True, capture_output=True)
        git("init", "-q")
        (self.main / "units").mkdir()
        (self.main / "units" / ".keep").write_text("")
        git("add", ".")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--no-verify", "-m", "init")
        self.other = base / "other"
        git("worktree", "add", "-q", str(self.other), "-b", "other")

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_same_second_in_two_worktrees_yields_two_ids(self):
        first = new_decision.allocate(self.main / "units", "d-ah-", UNIT_BODY, "unit", FIXED)
        second = new_decision.allocate(self.other / "units", "d-ah-", UNIT_BODY, "unit", FIXED)
        self.assertEqual(first.name, "d-ah-20260920-143012.md")
        self.assertEqual(second.name, "d-ah-20260920-143013.md")


class LedgerDiscoveryTest(unittest.TestCase):
    """Finding the ledger and its namespace, so no repo has to be named here."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        self._previous = Path.cwd()

    def tearDown(self):
        os.chdir(self._previous)
        self._tmp.cleanup()

    def _ledger(self, relative: str) -> Path:
        root = self.repo / relative
        (root / "units").mkdir(parents=True)
        (root / "relations").mkdir(parents=True)
        return root

    def test_the_root_is_found_by_walking_up_from_the_working_directory(self):
        root = self._ledger("docs/decisions")
        deep = self.repo / "skills" / "something" / "scripts"
        deep.mkdir(parents=True)
        os.chdir(deep)
        self.assertEqual(new_decision.find_root(Path.cwd()), root.resolve())

    def test_a_ledger_kept_somewhere_other_than_docs_is_found(self):
        # MSprimary keeps its ledger under report/, not docs/.
        root = self._ledger("report/decisions")
        os.chdir(self.repo)
        self.assertEqual(new_decision.find_root(Path.cwd()), root.resolve())

    def test_no_ledger_above_the_working_directory_is_reported(self):
        os.chdir(self.repo)
        self.assertIsNone(new_decision.find_root(Path.cwd()))

    def test_the_namespace_is_read_off_the_records_already_there(self):
        root = self._ledger("docs/decisions")
        for name in ("d-xy-20260101-001", "d-xy-20260101-002", "d-zz-20260101-001"):
            (root / "units" / f"{name}.md").write_text("x", encoding="utf-8")
        self.assertEqual(new_decision.infer_prefix(root / "units", "d"), "d-xy-")

    def test_a_relation_takes_its_namespace_from_the_units_beside_it(self):
        root = self._ledger("docs/decisions")
        (root / "units" / "d-xy-20260101-001.md").write_text("x", encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "relation", "--root", str(root)],
            input=(
                "- subject: d-xy-20260101-001\n"
                "- type: supersedes\n"
                "- object: d-xy-20260101-001\n"
                "- provenance: date=2026-09-20; actor=test; kind=code\n"
            ),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(Path(proc.stdout.strip()).name.startswith("r-xy-"))

    def test_an_empty_ledger_asks_for_its_namespace_rather_than_guessing(self):
        root = self._ledger("docs/decisions")
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "unit", "--root", str(root)],
            input=UNIT_BODY,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--prefix", proc.stderr)
        self.assertEqual(list((root / "units").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
