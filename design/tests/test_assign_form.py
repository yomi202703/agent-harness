import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design"))
from assign_form import eligible, assign, read_forms  # noqa: E402

FORMS = [
    {"id": "04", "surfaces": ["persuade"], "requires": ["real-metric"], "tags": []},
    {"id": "13", "surfaces": ["persuade", "read"], "requires": ["browse-intent"], "tags": []},
    {"id": "05", "surfaces": ["operate"], "requires": ["existing-ui"], "tags": []},
]


class TestEligible(unittest.TestCase):
    def test_mode_filters(self):
        keep, _ = eligible(FORMS, "operate", {"existing-ui": True})
        self.assertEqual([f["id"] for f in keep], ["05"])

    def test_a_false_fact_excludes_the_shape(self):
        keep, why = eligible(FORMS, "persuade", {"real-metric": False, "browse-intent": True})
        self.assertNotIn("04", [f["id"] for f in keep])
        self.assertEqual(why["04"], "real-metric")

    def test_a_missing_fact_excludes_the_shape(self):
        keep, why = eligible(FORMS, "persuade", {"browse-intent": True})
        self.assertNotIn("04", [f["id"] for f in keep])
        self.assertEqual(why["04"], "real-metric")

    def test_empty_requires_is_vacuously_satisfied(self):
        forms = [{"id": "01", "surfaces": ["persuade"], "requires": [], "tags": []}]
        keep, _ = eligible(forms, "persuade", {})
        self.assertEqual([f["id"] for f in keep], ["01"])


class TestAssign(unittest.TestCase):
    def test_the_same_seed_returns_the_same_shape(self):
        a = assign(FORMS, "a3f19c4e")
        b = assign(FORMS, "a3f19c4e")
        self.assertEqual(a["id"], b["id"])

    def test_different_seeds_can_return_different_shapes(self):
        picked = {assign(FORMS, f"{i:08x}")["id"] for i in range(200)}
        self.assertGreater(len(picked), 1)


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "design" / "assign_form.py"), *args],
            capture_output=True, text=True, cwd=ROOT,
        )

    def facts(self, mapping):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(mapping, f)
        f.close()
        return f.name

    def test_an_empty_eligible_set_exits_non_zero_and_names_the_excluders(self):
        path = self.facts({k: False for k in (
            "multiple-ideas", "no-single-cta", "self-evident-value", "real-metric",
            "existing-ui", "secondary-slot", "non-transactional", "real-photography",
            "real-testimonials", "explicit-request", "flat-inventory", "browse-intent",
            "real-sequence", "splittable-attention", "desktop-primary",
            "custom-typeface", "service-business", "spatial-content",
            "multi-source-content")})
        r = self.run_cli("--mode", "persuade", "--facts", path)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("eligible set is empty", r.stdout + r.stderr)
        self.assertIn("real-metric", r.stdout + r.stderr)

    def test_exclude_without_a_reason_is_refused(self):
        path = self.facts({"real-metric": True})
        r = self.run_cli("--mode", "persuade", "--facts", path, "--exclude", "04")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--reason", r.stdout + r.stderr)

    def test_brief_is_not_an_input(self):
        r = self.run_cli("--brief", "a landing page for a bakery")
        self.assertNotEqual(r.returncode, 0)

    def test_real_forms_change_with_the_mode(self):
        forms = read_forms()
        self.assertEqual(len(forms), 21)
        facts = {k: True for k in (
            "multiple-ideas", "no-single-cta", "self-evident-value", "real-metric",
            "existing-ui", "secondary-slot", "non-transactional", "real-photography",
            "real-testimonials", "explicit-request", "flat-inventory", "browse-intent",
            "real-sequence", "splittable-attention", "desktop-primary",
            "custom-typeface", "service-business", "spatial-content",
            "multi-source-content")}
        p, _ = eligible(forms, "persuade", facts)
        o, _ = eligible(forms, "operate", facts)
        self.assertNotEqual({f["id"] for f in p}, {f["id"] for f in o})

    def test_stat_led_needs_a_real_metric(self):
        forms = read_forms()
        facts = {"real-metric": False}
        keep, why = eligible(forms, "persuade", facts)
        self.assertNotIn("04", [f["id"] for f in keep])
        self.assertEqual(why["04"], "real-metric")


if __name__ == "__main__":
    unittest.main()
