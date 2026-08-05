"""gate_metrics ── 未修飾な数値主張を落とす。stdlib only."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "harness" / "metrics" / "gate_metrics.py"


def load():
    spec = importlib.util.spec_from_file_location("gate_metrics", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GateMetricsTest(unittest.TestCase):
    def test_bare_percentage_is_a_violation(self):
        mod = load()
        hits = mod.find_unqualified_claims("cache hit は 97.6% だった。")
        self.assertEqual(len(hits), 1)
        self.assertIn("97.6%", hits[0][1])

    def test_freeze_and_n_in_same_paragraph_passes(self):
        mod = load()
        text = ("凍結 2026-08-05T00:00:00Z、n=212 の測定で cache hit は 97.6% だった。")
        self.assertEqual(mod.find_unqualified_claims(text), [])

    def test_freeze_in_another_paragraph_does_not_carry(self):
        mod = load()
        text = "凍結 2026-08-05T00:00:00Z、n=212。\n\ncache hit は 97.6% だった。"
        self.assertEqual(len(mod.find_unqualified_claims(text)), 1)

    def test_date_is_not_a_measurement(self):
        mod = load()
        self.assertEqual(mod.find_unqualified_claims("2026-08-05 に決めた。"), [])

    def test_file_line_reference_is_not_a_measurement(self):
        mod = load()
        self.assertEqual(
            mod.find_unqualified_claims("exec_guard.py:93 で返している。"), []
        )
        self.assertEqual(
            mod.find_unqualified_claims("suede-ship.js :330-334 の配分。"), []
        )

    def test_decision_id_is_not_a_measurement(self):
        mod = load()
        self.assertEqual(
            mod.find_unqualified_claims("根拠は d-ah-20260730-008 にある。"), []
        )

    def test_thousands_separator_counts_as_a_measurement(self):
        mod = load()
        self.assertEqual(
            len(mod.find_unqualified_claims("corpus は 121,670 ある。")), 1
        )

    def test_overlapping_measured_and_big_separated_is_one_hit(self):
        mod = load()
        hits = mod.find_unqualified_claims("budget is 200,000 tokens total.")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0][1], "200,000 tokens")

    def test_metrics_ok_suppresses_a_line(self):
        mod = load()
        text = "uid=501 で走っている。 metrics-ok"
        self.assertEqual(mod.find_unqualified_claims(text), [])

    def test_exit_1_on_violation(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "r.md"
            doc.write_text("出力は 2 倍だった。\n", encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), str(doc)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertTrue(
                "2 倍" in proc.stdout or "2 倍" in proc.stderr
            )

    def test_exit_0_when_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / "r.md"
            doc.write_text(
                "凍結 2026-08-05、n=51 で出力は 2 倍だった。\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, str(SCRIPT), str(doc)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0)

    def test_exit_2_without_arguments(self):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT)], capture_output=True, text=True
        )
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
