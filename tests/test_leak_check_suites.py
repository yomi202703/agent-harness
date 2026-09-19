"""Run leak-check's six A/B suites under the repository's test run.

The suites are shell (`skills/leak-check/tests/ab_*.sh`) and were only run by hand when the
hook or the scanner changed. Wiring them here makes `python3 -m pytest tests` cover the gate
too. Each suite prints one summary line last; `ab_detectors.sh` and `ab_prepush.sh` also carry
GAP cells for known holes, which are not failures. A CLOSED line is: a hole closed and its cell
must be promoted, so the suite exits 1 until someone does (SKILL.md「既知の穴と境界」).
"""

import subprocess
import unittest
from pathlib import Path

SUITES_DIR = Path(__file__).resolve().parents[1] / "skills" / "leak-check" / "tests"
SUITES = ["ab_detectors.sh", "ab_scan.sh", "ab_prepush.sh", "ab_dataok.sh", "ab_dumpgrep.sh", "ab_doctor.sh"]


class LeakCheckSuites(unittest.TestCase):
    def test_every_suite_is_green(self):
        for name in SUITES:
            with self.subTest(suite=name):
                proc = subprocess.run(
                    ["sh", str(SUITES_DIR / name)], capture_output=True, text=True, timeout=600
                )
                lines = [l for l in proc.stdout.splitlines() if l.strip()]
                last = lines[-1] if lines else ""
                self.assertEqual(
                    proc.returncode, 0,
                    f"{name} exit {proc.returncode}; last line: {last!r}\n{proc.stderr[-2000:]}",
                )
                self.assertNotIn("CLOSED", proc.stdout, f"{name}: a GAP cell closed; promote it")
                self.assertRegex(last, r"OK \d+ / MISS 0|pass=\d+ fail=0", f"{name}: {last!r}")


if __name__ == "__main__":
    unittest.main()
