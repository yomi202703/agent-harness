"""The decision id allocator, tested on the failure it exists to prevent.

The defect was an id read from the directory and used much later, written
with a redirect that overwrote whatever had taken the name meanwhile. The
cases below are that story: a taken name must not be overwritten, a body that
would not validate must cost nothing, and callers racing each other must end
up with one record each.
"""

from __future__ import annotations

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

UNIT_BODY = """- question: Should ids come from the clock?
- choice: Yes, allocated at write time.
- rejected:
  - Directory scan plus one ── races every concurrent session
- unknown-then: Whether one second is granular enough.
- retrigger: When a record is about to be written.
- confirmation: Two sessions writing at once keep both records.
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
            [sys.executable, str(SCRIPT), "unit", "--root", str(self.root)],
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
            [sys.executable, str(SCRIPT), "unit", "--root", str(self.root)],
            input=UNIT_BODY,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        path = Path(proc.stdout.strip())
        self.assertTrue(path.is_file())
        self.assertEqual(path.parent, self.units)


if __name__ == "__main__":
    unittest.main()
