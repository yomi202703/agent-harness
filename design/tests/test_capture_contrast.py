import pathlib
import shutil
import sys
import tempfile
import unittest

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
CAPTURE = ROOT / "design" / "capture"
sys.path.insert(0, str(CAPTURE))
import contrast_pixels as cp  # noqa: E402


class ParseTest(unittest.TestCase):
    def test_an_rgb_string_parses(self):
        self.assertEqual(cp.parse_css_color("rgb(237, 237, 232)"), (237, 237, 232))

    def test_an_rgba_string_parses_and_drops_the_alpha(self):
        self.assertEqual(cp.parse_css_color("rgba(11, 11, 12, 0.5)"), (11, 11, 12))

    def test_a_hex_string_parses(self):
        self.assertEqual(cp.parse_css_color("#0b0b0c"), (11, 11, 12))

    def test_a_colour_it_cannot_read_raises(self):
        with self.assertRaises(ValueError):
            cp.parse_css_color("papayawhip-ish")


class FloorTest(unittest.TestCase):
    def test_body_text_takes_the_four_point_five_floor(self):
        self.assertEqual(cp.floor_for(16.0, "400"), 4.5)

    def test_large_text_takes_the_three_floor(self):
        self.assertEqual(cp.floor_for(24.0, "400"), 3.0)

    def test_bold_text_takes_the_three_floor_from_eighteen_point_six_six(self):
        self.assertEqual(cp.floor_for(19.0, "700"), 3.0)

    def test_bold_body_text_still_takes_four_point_five(self):
        self.assertEqual(cp.floor_for(16.0, "700"), 4.5)


class BackgroundTest(unittest.TestCase):
    def _crop(self, bg, text, text_pixels):
        img = Image.new("RGB", (40, 20), bg)
        for i in range(text_pixels):
            img.putpixel((i % 40, i // 40), text)
        return img

    def test_the_dominant_background_is_the_ground_not_the_glyphs(self):
        crop = self._crop((11, 11, 12), (237, 237, 232), 80)
        found = cp.background_of(crop, "edede8", 0.10)
        self.assertEqual(found["dominant"], (11, 11, 12))

    def test_a_crop_that_is_nearly_all_text_is_indeterminate(self):
        crop = self._crop((237, 237, 231), (237, 237, 232), 700)
        self.assertIsNone(cp.background_of(crop, "edede8", 0.10))

    def test_a_distant_ground_under_a_fifth_of_the_crop_is_indeterminate(self):
        # 40x20 = 800 pixels. 700 text, 100 ground: share 0.125, well under
        # MIN_BACKGROUND_SHARE 0.20. The ground is #0b0b0c, far from edede8, so
        # survivors exist and the distance filter is not what decides this.
        crop = self._crop((11, 11, 12), (237, 237, 232), 700)
        self.assertIsNone(cp.background_of(crop, "edede8", 0.10))

    def test_a_distant_ground_above_a_fifth_of_the_crop_is_kept(self):
        # Companion to the under-a-fifth case: 600 text, 200 ground, share
        # 0.25, well above 0.20. Same colours. The pair pins the constant.
        crop = self._crop((11, 11, 12), (237, 237, 232), 600)
        found = cp.background_of(crop, "edede8", 0.10)
        self.assertIsNotNone(found)
        self.assertGreater(found["share"], 0.20)
        self.assertEqual(found["dominant"], (11, 11, 12))


class JudgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _record(self, bg, text_colour, text_hex):
        img = Image.new("RGB", (200, 100), bg)
        for x in range(20, 60):
            img.putpixel((x, 50), text_colour)
        img.save(self.tmp / "s.png")
        return {"captured": [{"name": "s", "file": "s.png", "dpr": 1, "error": None,
                              "probes": {"text-boxes": [
                                  {"rect": [0, 0, 200, 100], "color": text_hex,
                                   "font_size": 16.0, "weight": "400",
                                   "path": "p#quiet", "text": "x"}]}}]}

    def test_readable_text_passes(self):
        record = self._record((11, 11, 12), (237, 237, 232), "rgb(237, 237, 232)")
        results = cp.judge(record, self.tmp)["results"]
        self.assertEqual(results[0]["verdict"], "pass")
        self.assertGreater(results[0]["ratio"], 4.5)

    def test_unreadable_text_fails_and_names_the_element(self):
        # #4a4a4e on #0b0b0c: 2.23:1, and 0.265 apart in HyAB so the ground
        # is not mistaken for the text.
        record = self._record((11, 11, 12), (74, 74, 78), "rgb(74, 74, 78)")
        results = cp.judge(record, self.tmp)["results"]
        self.assertEqual(results[0]["verdict"], "fail")
        self.assertLess(results[0]["ratio"], 4.5)
        self.assertEqual(results[0]["path"], "p#quiet")
        self.assertEqual(results[0]["floor"], 4.5)

    def test_a_state_with_no_text_boxes_probe_yields_nothing(self):
        record = {"captured": [{"name": "s", "file": "s.png", "dpr": 1,
                                "error": None, "probes": {}}]}
        out = cp.judge(record, self.tmp)
        self.assertEqual(out["results"], [])

    def test_an_undecidable_box_is_indeterminate(self):
        # Ground one step from the text colour so every pixel fails the HyAB
        # distance filter and background_of returns None. judge must name that
        # as indeterminate and still carry path and floor.
        record = self._record((237, 237, 231), (237, 237, 232),
                              "rgb(237, 237, 232)")
        results = cp.judge(record, self.tmp)["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["verdict"], "indeterminate")
        self.assertIsNone(results[0]["ratio"])
        self.assertIsNone(results[0]["worst"])
        self.assertEqual(results[0]["state"], "s")
        self.assertEqual(results[0]["path"], "p#quiet")
        self.assertEqual(results[0]["floor"], 4.5)

    def test_a_probe_error_is_reported_as_skipped_not_as_clean(self):
        # A crashed probe used to disappear: the summary looked like a clean
        # sweep even when most states were never measured. Skipped states must
        # name their reason, and the measured-out-of-total figure must show it.
        img = Image.new("RGB", (200, 100), (11, 11, 12))
        for x in range(20, 60):
            img.putpixel((x, 50), (237, 237, 232))
        img.save(self.tmp / "ok.png")
        record = {"captured": [
            {"name": "broken", "file": "ok.png", "dpr": 1, "error": None,
             "probes": {"text-boxes": {"error": "evaluate failed"}}},
            {"name": "ok", "file": "ok.png", "dpr": 1, "error": None,
             "probes": {"text-boxes": [
                 {"rect": [0, 0, 200, 100], "color": "rgb(237, 237, 232)",
                  "font_size": 16.0, "weight": "400",
                  "path": "p#quiet", "text": "x"}]}}],
        }
        out = cp.judge(record, self.tmp)
        skipped = {row["state"]: row["reason"] for row in out["skipped"]}
        self.assertIn("broken", skipped)
        self.assertIn("probe error:", skipped["broken"])
        self.assertIn("evaluate failed", skipped["broken"])
        self.assertNotIn("ok", skipped)
        self.assertEqual(len(out["results"]), 1)
        self.assertEqual(out["results"][0]["state"], "ok")
        total = len(record["captured"])
        measured = total - len(out["skipped"])
        self.assertEqual((measured, total), (1, 2))

        import io
        from contextlib import redirect_stdout
        import manifest
        path = manifest.write(self.tmp, {
            "run_id": "skip-demo", "inputs": {}, "environment": {},
            "captured": record["captured"], "compared": [], "sheets": [],
        })
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cp.main([str(path)])
        text = buf.getvalue()
        self.assertEqual(code, 0)
        self.assertIn("broken", text)
        self.assertRegex(text, r"measured 1 of 2")


if __name__ == "__main__":
    unittest.main()
