import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
GOVERNOR = ROOT / "harness" / "quota" / "governor.py"
sys.path.insert(0, str(GOVERNOR.parent))
SPEC = importlib.util.spec_from_file_location("governor", GOVERNOR)
governor = importlib.util.module_from_spec(SPEC)
assert SPEC.loader
sys.modules[SPEC.name] = governor
SPEC.loader.exec_module(governor)

NOW = 1_000_000.0


def limits(five_used, seven_used, five_reset=NOW + 3600, seven_reset=NOW + 7200):
    return {
        "five_hour": {"used_percentage": five_used, "resets_at": five_reset},
        "seven_day": {"used_percentage": seven_used, "resets_at": seven_reset},
    }


class DecideTest(unittest.TestCase):
    def test_healthy_go(self):
        result = governor.decide(limits(30, 6), reserve_pct=15, min_remaining_pct=20, now=NOW)
        self.assertEqual(result["verdict"], "go")
        self.assertEqual(result["binding"], "five_hour")  # 70% vs 94% headroom

    def test_near_cap_parks_with_deadline(self):
        result = governor.decide(limits(90, 20), reserve_pct=15, min_remaining_pct=20, now=NOW)
        self.assertEqual(result["verdict"], "park")
        self.assertEqual(result["binding"], "five_hour")
        self.assertAlmostEqual(result["deadline_s"], 3600, delta=1)

    def test_reserve_alone_parks(self):
        # 12% headroom is above 0 but below the 15% reserve -> park
        result = governor.decide(limits(88, 10), reserve_pct=15, min_remaining_pct=0, now=NOW)
        self.assertEqual(result["verdict"], "park")

    def test_insufficient_spendable_parks(self):
        # 25% headroom, reserve 15 -> 10% spendable, but a unit needs 20 -> park
        result = governor.decide(limits(75, 10), reserve_pct=15, min_remaining_pct=20, now=NOW)
        self.assertEqual(result["verdict"], "park")

    def test_binding_is_the_least_headroom_window(self):
        # seven_day is tighter than five_hour here
        result = governor.decide(limits(20, 88), reserve_pct=15, min_remaining_pct=20, now=NOW)
        self.assertEqual(result["binding"], "seven_day")
        self.assertEqual(result["verdict"], "park")

    def test_no_cache_fails_open(self):
        result = governor.decide(None, reserve_pct=15, min_remaining_pct=20, now=NOW)
        self.assertEqual(result["verdict"], "go")
        self.assertIsNone(result["binding"])

    def test_missing_usage_field_skips_window(self):
        rl = {"five_hour": {"resets_at": NOW + 3600}, "seven_day": {"used_percentage": 6, "resets_at": NOW + 7200}}
        result = governor.decide(rl, reserve_pct=15, min_remaining_pct=20, now=NOW)
        self.assertEqual(result["binding"], "seven_day")
        self.assertEqual(result["verdict"], "go")


if __name__ == "__main__":
    unittest.main()
