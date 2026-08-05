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


if __name__ == "__main__":
    unittest.main()
