"""lane registry ── 契約 hash の外部錨。append-only。"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "registry.py"


def load_module():
    # Python 3.14 dataclasses need the module registered before exec_module.
    spec = importlib.util.spec_from_file_location("farm_registry", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class RegistryTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "lanes.jsonl"
        self.path.write_text("", encoding="utf-8")

    def entry(self, lane="demo"):
        return self.mod.LaneEntry(
            lane=lane, worktree=f"/w/{lane}", contract=f"contracts/{lane}.toml",
            contract_sha256="a" * 64, base_commit="b" * 40,
            opened_at="2026-08-05T00:00:00Z")

    def test_append_then_find(self):
        self.mod.append(self.path, self.entry())
        found = self.mod.find(self.path, "demo")
        self.assertEqual(found.contract_sha256, "a" * 64)

    def test_find_missing_lane_raises(self):
        with self.assertRaises(self.mod.RegistryError):
            self.mod.find(self.path, "nope")

    def test_reopening_the_same_lane_is_refused(self):
        """同名 lane の再登録を許すと、新しい hash で古い錨を上書きできる。"""
        self.mod.append(self.path, self.entry())
        with self.assertRaises(self.mod.RegistryError):
            self.mod.append(self.path, self.entry())

    def test_append_does_not_rewrite_earlier_lines(self):
        self.mod.append(self.path, self.entry("one"))
        first = self.path.read_text(encoding="utf-8")
        self.mod.append(self.path, self.entry("two"))
        self.assertTrue(self.path.read_text(encoding="utf-8").startswith(first))

    def test_read_skips_blank_lines(self):
        self.mod.append(self.path, self.entry())
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write("\n\n")
        self.assertEqual(len(self.mod.read(self.path)), 1)

    def test_a_row_missing_a_field_is_refused(self):
        with self.path.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps({"lane": "demo"}) + "\n")
        with self.assertRaises(self.mod.RegistryError):
            self.mod.read(self.path)


class CloseTest(RegistryTest):
    """Closing a lane ── the one write that is not an append."""

    def test_an_appended_lane_is_open(self):
        self.mod.append(self.path, self.entry())
        self.assertTrue(self.mod.find(self.path, "demo").is_open)
        self.assertEqual(self.mod.open_lanes(self.path), self.mod.read(self.path))

    def test_close_marks_only_its_own_lane(self):
        self.mod.append(self.path, self.entry("one"))
        self.mod.append(self.path, self.entry("two"))
        self.mod.close(self.path, "one", "2026-10-01T00:00:00Z")
        self.assertFalse(self.mod.find(self.path, "one").is_open)
        self.assertTrue(self.mod.find(self.path, "two").is_open)
        self.assertEqual([e.lane for e in self.mod.open_lanes(self.path)], ["two"])

    def test_close_leaves_the_anchor_untouched(self):
        """The file exists to hold contract_sha256. Closing must not touch it."""
        self.mod.append(self.path, self.entry())
        before = self.mod.find(self.path, "demo")
        self.mod.close(self.path, "demo", "2026-10-01T00:00:00Z")
        after = self.mod.find(self.path, "demo")
        for field in ("contract_sha256", "base_commit", "contract", "worktree", "opened_at"):
            self.assertEqual(getattr(before, field), getattr(after, field), field)

    def test_closing_twice_is_refused(self):
        """A second close would overwrite the only record of when it stopped."""
        self.mod.append(self.path, self.entry())
        self.mod.close(self.path, "demo", "2026-10-01T00:00:00Z")
        with self.assertRaises(self.mod.RegistryError):
            self.mod.close(self.path, "demo", "2026-10-02T00:00:00Z")
        self.assertEqual(self.mod.find(self.path, "demo").closed_at,
                         "2026-10-01T00:00:00Z")

    def test_closing_an_unregistered_lane_is_refused(self):
        with self.assertRaises(self.mod.RegistryError):
            self.mod.close(self.path, "nope", "2026-10-01T00:00:00Z")

    def test_an_open_row_carries_no_closed_at_key(self):
        """Absent, not empty: every row written before 2026-10-01 has no key."""
        self.mod.append(self.path, self.entry())
        row = json.loads(self.path.read_text(encoding="utf-8").strip())
        self.assertNotIn("closed_at", row)

    def test_a_row_without_the_key_reads_as_open(self):
        with self.path.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps({f: "x" for f in self.mod.FIELDS}) + "\n")
        self.assertTrue(self.mod.read(self.path)[0].is_open)

    def test_the_live_registry_reads_and_its_closed_lanes_are_readable(self):
        live = Path(__file__).resolve().parents[1] / "harness" / "farm" / "lanes.jsonl"
        entries = self.mod.read(live)
        self.assertGreater(len(entries), 0)
        self.assertEqual(
            [e.lane for e in entries if not e.is_open],
            [e.lane for e in entries if e.closed_at])


if __name__ == "__main__":
    unittest.main()
