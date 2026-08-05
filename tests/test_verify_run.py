"""run.sh ── receipt を書く wrapper。argv と exit と tree を残す。"""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

WRAPPER = Path(__file__).resolve().parents[1] / "harness" / "verify" / "run.sh"


class VerifyRunTest(unittest.TestCase):
    def test_receipt_records_argv_and_zero_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.json"
            proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out), "--", "true"],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0)
            receipt = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(receipt["argv"], ["true"])
            self.assertEqual(receipt["exit"], 0)
            self.assertTrue(receipt["started_at"] and receipt["finished_at"])

    def test_receipt_records_failure_and_wrapper_exits_with_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.json"
            proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out),
                                   "--", "bash", "-c", "exit 3"],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 3)
            receipt = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(receipt["exit"], 3)

    def test_receipt_carries_tree_id_inside_a_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.json"
            repo = Path(__file__).resolve().parents[1]
            proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out), "--", "true"],
                                  capture_output=True, text=True, cwd=str(repo))
            self.assertEqual(proc.returncode, 0)
            receipt = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(receipt["tree"]), 40)

    def test_missing_out_is_usage_error(self):
        proc = subprocess.run(["bash", str(WRAPPER), "--", "true"],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
