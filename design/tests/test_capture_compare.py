import pathlib
import shutil
import sys
import tempfile
import unittest

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design" / "capture"))
import compare  # noqa: E402

W, H = 200, 100


def _flat(colour=(11, 11, 12)):
    return Image.new("RGB", (W, H), colour)


def _with_block(colour, box, fill):
    img = _flat(colour)
    x, y, w, h = box
    img.paste(Image.new("RGB", (w, h), fill), (x, y))
    return img


class DifferingTest(unittest.TestCase):
    def test_identical_images_differ_nowhere(self):
        a = _flat()
        self.assertEqual(sum(compare.differing(a, a.copy(), 0.2).histogram()[1:]), 0)

    def test_one_loud_pixel_is_counted_once(self):
        a = _flat()
        b = a.copy()
        b.putpixel((5, 5), (255, 0, 0))
        self.assertEqual(sum(compare.differing(a, b, 0.2).histogram()[1:]), 1)

    def test_a_block_is_counted_by_area(self):
        a = _flat()
        b = _with_block((11, 11, 12), (10, 10, 20, 10), (200, 180, 20))
        self.assertEqual(sum(compare.differing(a, b, 0.2).histogram()[1:]), 200)

    def test_a_quiet_difference_is_below_the_default_threshold(self):
        a = _flat((100, 100, 100))
        b = _flat((101, 100, 100))
        self.assertEqual(sum(compare.differing(a, b, 0.2).histogram()[1:]), 0)

    def test_the_same_quiet_difference_is_visible_at_a_strict_threshold(self):
        a = _flat((100, 100, 100))
        b = _flat((101, 100, 100))
        self.assertEqual(sum(compare.differing(a, b, 0.0).histogram()[1:]), W * H)

    def test_a_size_mismatch_raises(self):
        with self.assertRaises(ValueError):
            compare.differing(_flat(), Image.new("RGB", (10, 10)), 0.2)


class RatioTest(unittest.TestCase):
    def test_a_mask_hides_a_difference_inside_it(self):
        a = _flat()
        b = _with_block((11, 11, 12), (10, 10, 40, 40), (200, 180, 20))
        count, share = compare.ratio(a, b, 0.2, rects=[(0, 0, 60, 60)])
        self.assertEqual(count, 0)
        self.assertEqual(share, 0.0)

    def test_a_mask_does_not_hide_a_difference_outside_it(self):
        a = _flat()
        b = _with_block((11, 11, 12), (100, 10, 40, 40), (200, 180, 20))
        count, _ = compare.ratio(a, b, 0.2, rects=[(0, 0, 60, 60)])
        self.assertEqual(count, 1600)


class CompareFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _save(self, img, name):
        path = self.tmp / name
        img.save(path)
        return path

    def test_the_same_image_passes(self):
        path = self._save(_flat(), "a.png")
        result = compare.compare_files(path, path, 0.2, 0.002)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["diff_pixels"], 0)

    def test_one_changed_pixel_passes_at_the_default_ratio(self):
        a = _flat()
        b = a.copy()
        b.putpixel((5, 5), (255, 0, 0))
        result = compare.compare_files(self._save(a, "a.png"), self._save(b, "b.png"),
                                       0.2, 0.002)
        self.assertEqual(result["verdict"], "pass")
        self.assertEqual(result["diff_pixels"], 1)

    def test_one_changed_pixel_fails_when_the_ratio_is_zero(self):
        a = _flat()
        b = a.copy()
        b.putpixel((5, 5), (255, 0, 0))
        result = compare.compare_files(self._save(a, "a.png"), self._save(b, "b.png"),
                                       0.2, 0.0)
        self.assertEqual(result["verdict"], "fail")

    def test_a_failing_comparison_writes_a_diff_image(self):
        a = _flat()
        b = _with_block((11, 11, 12), (10, 10, 40, 40), (200, 180, 20))
        out = self.tmp / "diff" / "state.png"
        result = compare.compare_files(self._save(a, "a.png"), self._save(b, "b.png"),
                                       0.2, 0.002, diff_path=out)
        self.assertEqual(result["verdict"], "fail")
        self.assertTrue(out.is_file())
        diff = Image.open(out).convert("RGB")
        self.assertEqual(diff.getpixel((20, 20)), (255, 0, 0))
        self.assertNotEqual(diff.getpixel((150, 80)), (255, 0, 0))

    def test_a_size_mismatch_fails_with_a_named_reason(self):
        a = self._save(_flat(), "a.png")
        b = self._save(Image.new("RGB", (10, 10), (0, 0, 0)), "b.png")
        result = compare.compare_files(a, b, 0.2, 0.002)
        self.assertEqual(result["verdict"], "fail")
        self.assertIn("size", result["reason"])


if __name__ == "__main__":
    unittest.main()
