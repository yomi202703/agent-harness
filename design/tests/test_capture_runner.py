import importlib.util
import json
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
CAPTURE = ROOT / "design" / "capture"
FIXTURES = ROOT / "design" / "tests" / "fixtures" / "capture"
sys.path.insert(0, str(CAPTURE))

HAS_PLAYWRIGHT = importlib.util.find_spec("playwright") is not None
WHY = "playwright is not on this interpreter; run through design/capture/.venv"


def _model(states, tmp):
    """Write a states.json pointing at the fixtures and load it."""
    import states as state_model
    path = pathlib.Path(tmp) / "states.json"
    path.write_text(json.dumps(states), encoding="utf-8")
    return state_model.load(path, CAPTURE / "probes")


@unittest.skipUnless(HAS_PLAYWRIGHT, WHY)
class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.out = self.tmp / "out"

    def _run(self, states, parallel=1):
        import runner
        return runner.run(_model(states, self.tmp), self.out, parallel=parallel)

    def _doc(self, page, extra):
        return {"page": str(FIXTURES / page), "states": [dict(extra)]}

    def test_a_still_page_captures_a_png(self):
        result = self._run(self._doc("static.html", {"name": "hero"}))
        entry = result["captured"][0]
        self.assertIsNone(entry["error"])
        self.assertTrue((self.out / entry["file"]).is_file())
        self.assertTrue(entry["settled"])

    def test_the_environment_carries_the_gl_renderer_and_the_parallel_count(self):
        result = self._run(self._doc("static.html", {"name": "hero"}))
        env = result["environment"]
        self.assertEqual(env["parallel"], 1)
        self.assertIn("chromium", env)
        self.assertIn("gl_renderer", env)
        self.assertIn("os", env)

    def test_a_context_failure_on_one_state_leaves_the_other_intact(self):
        # new_context raising used to escape _capture_one, abort gather, and
        # kill the process before a manifest could be written. One bad context
        # must become one red entry; its sibling still captures.
        import runner
        import manifest

        real = runner._capture_one

        async def flaky(browser, state, out_dir, assets):
            if state["name"] == "bad":
                class BadBrowser:
                    async def new_context(self, **kwargs):
                        raise RuntimeError("context refused")
                return await real(BadBrowser(), state, out_dir, assets)
            return await real(browser, state, out_dir, assets)

        model = _model({"page": str(FIXTURES / "static.html"),
                        "states": [{"name": "bad", "scroll": 0.0},
                                   {"name": "good", "scroll": 0.0}]}, self.tmp)
        runner._capture_one = flaky
        try:
            result = runner.run(model, self.out)
        finally:
            runner._capture_one = real

        by_name = {e["name"]: e for e in result["captured"]}
        self.assertIn("context refused", by_name["bad"]["error"])
        self.assertIsNone(by_name["bad"]["file"])
        self.assertIsNone(by_name["good"]["error"])
        self.assertTrue((self.out / by_name["good"]["file"]).is_file())
        path = manifest.write(self.out, {
            "run_id": "context-fail",
            "inputs": {},
            "environment": result["environment"],
            "captured": result["captured"],
            "compared": [],
            "sheets": [],
        })
        self.assertTrue(path.is_file())

    # The default threshold 0.2 is very lax on greyscale: a pixel counts as
    # different only past roughly 53 RGB units of step. This state tightens
    # it so the settle loop is genuinely driven by observing the motion
    # rather than by the screenshot cadence happening to outlast it.
    # wait is ["fonts"] rather than the default ["fonts", "networkidle"]:
    # networkidle holds for roughly 500ms of silence after load, and this
    # fixture starts easing at load, so networkidle would consume most of
    # the move before either arm began and the comparison would no longer
    # be about waiting. Both arms below wait for fonts only; they differ
    # solely in fixed 400ms versus observation.
    LAGGED = {"name": "lag", "wait": ["fonts"],
              "compare": {"threshold": 0.02, "max_diff_ratio": 0.0005}}

    def test_a_lagging_colour_is_captured_after_it_converges(self):
        from PIL import Image
        result = self._run(self._doc("lagged.html", dict(self.LAGGED)))
        entry = result["captured"][0]
        img = Image.open(self.out / entry["file"]).convert("RGB")
        self.assertGreater(img.getpixel((10, 10))[0], 240)

    def test_a_fixed_four_hundred_millisecond_wait_would_have_caught_it_midway(self):
        # Not a product setting. Both arms hold wait=["fonts"] constant and
        # vary only fixed 400ms versus observation. At 60fps, 400ms is about
        # 24 frames, which reaches roughly 190 of 255.
        from PIL import Image
        import runner
        model = _model(self._doc("lagged.html", dict(self.LAGGED)), self.tmp)
        png = runner.capture_after_fixed_wait(model["states"][0], self.out / "fixed.png", 400)
        img = Image.open(png).convert("RGB")
        self.assertLess(img.getpixel((10, 10))[0], 230)

    def test_a_masked_ticking_canvas_settles(self):
        result = self._run(self._doc("ticking.html", {"name": "tick", "mask": ["#stage"]}))
        entry = result["captured"][0]
        self.assertTrue(entry["settled"])
        self.assertEqual(entry["warnings"], [])

    def test_an_unmasked_ticking_canvas_warns_and_still_writes_its_png(self):
        # ticking.html repaints the canvas every frame with a new hue, so
        # successive unmasked screenshots differ above the default threshold.
        # stuck.html only caps scrollY and is still as pixels once it sits on
        # its cap, so it is not the moving fixture for settle.
        #
        # The timeout must admit at least quiet_frames comparisons, so that the
        # warning is about a page that kept differing rather than about a
        # budget that never got that far. Screenshot cost varies by renderer;
        # 60s is room for several shots even under a software path. This case
        # never settles, so it always spends the whole budget: one such test is
        # the price of pinning this branch, and a second would be another 60s
        # for the same evidence.
        result = self._run({"page": str(FIXTURES / "ticking.html"),
                            "states": [{"name": "tick",
                                        "settle": {"timeout": 60000,
                                                   "quiet_frames": 3}}]})
        entry = result["captured"][0]
        self.assertFalse(entry["settled"])
        self.assertIn("not settled", entry["warnings"])
        # The budget branch must not be what fired here; without this the test
        # would pass on either warning and would not pin the distinction.
        self.assertNotIn("settle budget too short", " ".join(entry["warnings"]))
        self.assertGreaterEqual(entry["settle_frames"], 3)
        self.assertTrue((self.out / entry["file"]).is_file())
        self.assertIsNone(entry["error"])

    def test_a_still_page_with_a_short_budget_warns_about_the_budget(self):
        result = self._run({"page": str(FIXTURES / "static.html"),
                            "states": [{"name": "still",
                                        "settle": {"timeout": 1,
                                                   "quiet_frames": 3}}]})
        entry = result["captured"][0]
        self.assertIsNone(entry["error"])
        self.assertFalse(entry["settled"])
        self.assertLess(entry["settle_frames"], 3)
        self.assertEqual(len(entry["warnings"]), 1)
        warning = entry["warnings"][0]
        self.assertRegex(
            warning,
            r"^settle budget too short: \d+ comparisons in \d+ms, "
            r"quiet_frames 3 needs 4 screenshots$")
        compared = int(re.search(r"(\d+) comparisons", warning).group(1))
        self.assertEqual(compared, entry["settle_frames"])

    def test_a_still_page_with_a_generous_budget_still_settles(self):
        result = self._run(self._doc("static.html", {
            "name": "still",
            "settle": {"timeout": 60000, "quiet_frames": 3},
        }))
        entry = result["captured"][0]
        self.assertIsNone(entry["error"])
        self.assertTrue(entry["settled"])
        self.assertEqual(entry["warnings"], [])
        self.assertGreaterEqual(entry["settle_frames"], 3)

    def test_a_smooth_scroll_page_converges_on_the_target(self):
        result = self._run(self._doc("scrolled.html", {"name": "mark", "scroll": "#marker"}))
        entry = result["captured"][0]
        self.assertLessEqual(abs(entry["scroll_actual"] - entry["scroll_target"]), 2)
        self.assertEqual(entry["warnings"], [])

    def test_a_page_that_refuses_to_scroll_warns_and_records_what_it_got(self):
        result = self._run(self._doc("stuck.html", {"name": "stuck", "scroll": 0.9}))
        entry = result["captured"][0]
        self.assertIn("scroll not converged", entry["warnings"])
        self.assertLess(entry["scroll_actual"], entry["scroll_target"])
        self.assertIsNotNone(entry["scroll_actual"])

    def test_a_missing_selector_is_an_error_on_that_state_only(self):
        result = self._run({"page": str(FIXTURES / "missing.html"),
                            "states": [{"name": "gone", "scroll": "#absent"},
                                       {"name": "fine", "scroll": 0.0}]})
        by_name = {e["name"]: e for e in result["captured"]}
        self.assertIn("#absent", by_name["gone"]["error"])
        self.assertIsNone(by_name["gone"]["file"])
        self.assertIsNone(by_name["fine"]["error"])
        self.assertTrue((self.out / by_name["fine"]["file"]).is_file())

    def test_local_assets_are_hashed_into_the_inputs(self):
        result = self._run(self._doc("static.html", {"name": "hero"}))
        self.assertTrue(any(a["sha256"] for a in result["assets"]))


@unittest.skipUnless(HAS_PLAYWRIGHT, WHY)
class TextBoxesProbeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.out = self.tmp / "out"

    def _boxes(self):
        import runner
        model = _model({"page": str(FIXTURES / "static.html"),
                        "states": [{"name": "hero", "probes": ["text-boxes"]}]}, self.tmp)
        result = runner.run(model, self.out)
        return result["captured"][0]["probes"]["text-boxes"]

    def test_visible_text_is_returned_with_a_rect_and_a_colour(self):
        boxes = self._boxes()
        self.assertTrue(boxes)
        titles = [b for b in boxes if "title" in b["path"]]
        self.assertEqual(len(titles), 1)
        box = titles[0]
        self.assertEqual(len(box["rect"]), 4)
        self.assertGreater(box["rect"][2], 0)
        self.assertTrue(box["color"].startswith("rgb"))
        self.assertGreater(box["font_size"], 0)
        # weight and text are asserted here because contrast_pixels.py reads
        # both: floor_for takes the weight, and the text is what a failing
        # verdict names. Without this, dropping either key would surface as a
        # KeyError inside the consumer rather than as a failure of the probe.
        self.assertTrue(box["weight"])
        self.assertIn("still document", box["text"])

    def test_a_hidden_element_is_not_returned(self):
        self.assertFalse(any("secret" in b["path"] for b in self._boxes()))

    def test_a_zero_sized_element_is_not_returned(self):
        self.assertFalse(any("collapsed" in b["path"] for b in self._boxes()))

    def test_an_offscreen_element_is_not_returned(self):
        # #findings sits 1200px down; the default viewport is 900 tall.
        self.assertFalse(any("findings-head" in b["path"] for b in self._boxes()))


if __name__ == "__main__":
    unittest.main()
