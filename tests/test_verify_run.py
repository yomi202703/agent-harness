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

    def test_argv_with_a_newline_stays_one_element(self):
        """改行を含む引数は一つのまま。分割されると別の命令が同じ受領証になる。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.json"
            proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out),
                                   "--", "printf", "%s", "one\ntwo"],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0)
            receipt = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(receipt["argv"], ["printf", "%s", "one\ntwo"])

    def test_argv_keeps_an_empty_and_a_trailing_newline_argument(self):
        """空文字列と末尾改行も落とさない。rstrip は本物の改行を消していた。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "r.json"
            proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out),
                                   "--", "printf", "%s", "", "trailing\n"],
                                  capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0)
            receipt = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(receipt["argv"], ["printf", "%s", "", "trailing\n"])

    def test_missing_out_is_usage_error(self):
        proc = subprocess.run(["bash", str(WRAPPER), "--", "true"],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)

    def test_missing_receipt_directory_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "missing" / "r.json"
            proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out),
                                   "--", "true"],
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("could not write receipt", proc.stderr)
            self.assertIn(str(out), proc.stderr)
            self.assertFalse(out.exists())
            self.assertFalse(out.parent.exists())

    def test_unwritable_receipt_path_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            # A directory cannot be opened as a file, even by a privileged user.
            out = Path(tmp) / "r.json"
            out.mkdir()
            proc = subprocess.run(["bash", str(WRAPPER), "--out", str(out),
                                   "--", "true"],
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("could not write receipt", proc.stderr)
            self.assertIn(str(out), proc.stderr)
            self.assertTrue(out.is_dir())


if __name__ == "__main__":
    unittest.main()
