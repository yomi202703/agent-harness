"""receipt 照合。argv 一致・exit 0・tree 一致の 3 つを見る。"""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "farm" / "receipts.py"
TREE = "c" * 40
CMD = ["python3", "-m", "unittest", "discover", "-s", "tests"]


def load_module():
    spec = importlib.util.spec_from_file_location("farm_receipts", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, name, argv=None, code=0, tree=TREE):
        payload = {"argv": argv if argv is not None else CMD, "exit": code,
                   "tree": tree, "started_at": "2026-08-05T00:00:00Z",
                   "finished_at": "2026-08-05T00:00:01Z", "cwd": "/w"}
        (self.dir / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")

    def test_a_matching_receipt_passes(self):
        self.write("tests")
        self.assertEqual(
            self.mod.check_receipts(self.dir, [("tests", CMD)], TREE), [])

    def test_a_missing_receipt_is_reported(self):
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertEqual(len(issues), 1)
        self.assertIn("no receipt", issues[0])

    def test_a_nonzero_exit_is_reported(self):
        self.write("tests", code=1)
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertIn("exit 1", issues[0])

    def test_a_receipt_from_another_tree_is_reported(self):
        """緑の commit で採った receipt を壊れた commit に使い回せないこと。"""
        self.write("tests", tree="d" * 40)
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertIn("tree", issues[0])

    def test_a_receipt_for_a_different_command_is_reported(self):
        self.write("tests", argv=["python3", "-c", "pass"])
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertIn("argv", issues[0])

    def test_an_unreadable_receipt_is_reported_not_skipped(self):
        (self.dir / "tests.json").write_text("{not json", encoding="utf-8")
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], TREE)
        self.assertEqual(len(issues), 1)

    def test_a_missing_directory_reports_every_expected_command(self):
        issues = self.mod.check_receipts(
            self.dir / "nope", [("tests", CMD), ("lint", ["true"])], TREE)
        self.assertEqual(len(issues), 2)

    def test_an_empty_tree_string_is_refused(self):
        """run.sh は git 外で走ると tree を空で書く。空一致で通してはならない。"""
        self.write("tests", tree="")
        issues = self.mod.check_receipts(self.dir, [("tests", CMD)], "")
        self.assertEqual(len(issues), 1)


if __name__ == "__main__":
    unittest.main()
