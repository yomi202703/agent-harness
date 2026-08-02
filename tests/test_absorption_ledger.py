"""The absorption ledger's offline check, in the repo suite.

Offline only: no clone and no network, so a green suite never depends on
whether someone has the upstream checked out. The drift check is --upstream
and runs from rika-chan instead.
"""
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKER = ROOT / "design" / "absorption" / "check_absorption.py"


class TestAbsorptionLedger(unittest.TestCase):
    def test_the_ledger_is_closed(self):
        r = subprocess.run([sys.executable, str(CHECKER)],
                           capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
