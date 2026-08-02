import json
import pathlib
import shutil
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design" / "capture"))
from states import DEFAULTS, StateError, load, probe_path  # noqa: E402


def _tree(case, states, page_names=("page.html",), probes=("text_boxes.js",)):
    """Write a throwaway states.json next to real page and probe files."""
    tmp = pathlib.Path(tempfile.mkdtemp())
    case.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
    for name in page_names:
        (tmp / name).write_text("<!doctype html><title>t</title>", encoding="utf-8")
    probes_dir = tmp / "probes"
    probes_dir.mkdir()
    for name in probes:
        (probes_dir / name).write_text("() => 1", encoding="utf-8")
    path = tmp / "states.json"
    path.write_text(json.dumps(states), encoding="utf-8")
    return path, probes_dir


MINIMAL = {"page": "page.html", "states": [{"name": "hero", "scroll": 0.0}]}


class ProbeNameTest(unittest.TestCase):
    def test_kebab_becomes_snake(self):
        self.assertEqual(probe_path("text-boxes", pathlib.Path("/p")).name, "text_boxes.js")

    def test_a_name_with_no_hyphen_is_unchanged(self):
        self.assertEqual(probe_path("boxes", pathlib.Path("/p")).name, "boxes.js")


class LoadTest(unittest.TestCase):
    def test_a_minimal_file_resolves_every_default(self):
        path, probes = _tree(self, MINIMAL)
        model = load(path, probes)
        state = model["states"][0]
        self.assertEqual(state["name"], "hero")
        self.assertEqual(state["viewport"], DEFAULTS["viewport"])
        self.assertEqual(state["dpr"], DEFAULTS["dpr"])
        self.assertEqual(state["settle"], DEFAULTS["settle"])
        self.assertEqual(state["compare"], DEFAULTS["compare"])
        self.assertEqual(state["mask"], [])
        self.assertEqual(state["probes"], [])
        self.assertTrue(state["page"].is_file())

    def test_a_state_overrides_one_default_and_inherits_the_rest(self):
        doc = {"page": "page.html", "defaults": {"dpr": 1},
               "states": [{"name": "a", "viewport": [390, 844]}]}
        path, probes = _tree(self, doc)
        state = load(path, probes)["states"][0]
        self.assertEqual(state["viewport"], [390, 844])
        self.assertEqual(state["dpr"], 1)
        self.assertEqual(state["settle"], DEFAULTS["settle"])

    def test_a_state_may_override_the_page(self):
        doc = {"page": "page.html",
               "states": [{"name": "a"}, {"name": "b", "page": "lab.html"}]}
        path, probes = _tree(self, doc, page_names=("page.html", "lab.html"))
        states = load(path, probes)["states"]
        self.assertEqual(states[0]["page"].name, "page.html")
        self.assertEqual(states[1]["page"].name, "lab.html")

    def test_a_leading_question_mark_is_stripped_from_query(self):
        doc = {"page": "page.html", "states": [{"name": "a", "query": "?ch=0.4"}]}
        path, probes = _tree(self, doc)
        self.assertEqual(load(path, probes)["states"][0]["query"], "ch=0.4")

    def test_a_declared_probe_resolves_to_its_file(self):
        doc = {"page": "page.html", "states": [{"name": "a", "probes": ["text-boxes"]}]}
        path, probes = _tree(self, doc)
        probe = load(path, probes)["states"][0]["probes"][0]
        self.assertEqual(probe["name"], "text-boxes")
        self.assertTrue(probe["path"].is_file())

    def test_resolved_states_do_not_share_default_objects(self):
        doc = {"page": "page.html", "states": [{"name": "a"}, {"name": "b"}]}
        path, probes = _tree(self, doc)
        states = load(path, probes)["states"]
        self.assertIsNot(states[0]["compare"], states[1]["compare"])
        states[0]["viewport"][0] = 1
        self.assertEqual(DEFAULTS["viewport"], [1440, 900])


class RejectionTest(unittest.TestCase):
    def _rejects(self, doc, fragment, **tree):
        path, probes = _tree(self, doc, **tree)
        with self.assertRaises(StateError) as caught:
            load(path, probes)
        self.assertIn(fragment, str(caught.exception))

    def test_a_duplicate_name_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a"}, {"name": "a"}]}, "duplicate")

    def test_an_empty_name_is_rejected(self):
        self._rejects({"page": "page.html", "states": [{"name": ""}]}, "name")

    def test_a_name_with_a_path_separator_is_rejected(self):
        self._rejects({"page": "page.html", "states": [{"name": "a/b"}]}, "name")

    def test_a_scroll_fraction_above_one_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "scroll": 1.5}]}, "0.0..1.0")

    def test_a_scroll_fraction_below_zero_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "scroll": -0.1}]}, "0.0..1.0")

    def test_an_unknown_probe_name_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "probes": ["no-such"]}]}, "no probe named")

    def test_an_empty_mask_selector_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "mask": [""]}]}, "mask")

    def test_a_missing_page_is_rejected(self):
        self._rejects({"page": "gone.html", "states": [{"name": "a"}]}, "page not found")

    def test_an_offset_without_a_selector_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "scroll": 0.5, "offset": 0.5}]}, "offset")

    def test_an_unknown_state_key_is_rejected(self):
        self._rejects({"page": "page.html",
                       "states": [{"name": "a", "freeze": 3.0}]}, "unknown keys")

    def test_an_empty_states_array_is_rejected(self):
        self._rejects({"page": "page.html", "states": []}, "non-empty")

    def test_broken_json_is_rejected(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        path = tmp / "states.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(StateError):
            load(path, tmp)

    def test_a_boolean_settle_timeout_is_rejected(self):
        self._rejects(
            {"page": "page.html",
             "states": [{"name": "a", "settle": {"timeout": True, "quiet_frames": 3}}]},
            "settle.timeout")

    def test_a_boolean_settle_quiet_frames_is_rejected(self):
        self._rejects(
            {"page": "page.html",
             "states": [{"name": "a", "settle": {"timeout": 6000, "quiet_frames": True}}]},
            "settle.quiet_frames")


if __name__ == "__main__":
    unittest.main()
