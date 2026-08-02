import pathlib
import shutil
import sys
import tempfile
import unittest

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design" / "capture"))
import sheet  # noqa: E402


class SheetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.png = self.tmp / "shot.png"
        Image.new("RGB", (960, 600), (30, 40, 60)).save(self.png)

    def _tiles(self, count, error_at=(), warn_at=()):
        return [{"name": f"s{i}",
                 "png": None if i in error_at else self.png,
                 "error": "selector not found: #nope" if i in error_at else None,
                 "warnings": ["not settled"] if i in warn_at else []}
                for i in range(count)]

    def test_one_sheet_for_up_to_sixteen_tiles(self):
        out = sheet.build(self._tiles(16), self.tmp)
        self.assertEqual([p.name for p in out], ["contact-sheet-1.png"])

    def test_seventeen_tiles_split_into_two_sheets(self):
        out = sheet.build(self._tiles(17), self.tmp)
        self.assertEqual([p.name for p in out],
                         ["contact-sheet-1.png", "contact-sheet-2.png"])
        self.assertTrue(all(p.is_file() for p in out))

    def test_the_grid_is_four_wide(self):
        out = sheet.build(self._tiles(4), self.tmp)
        with Image.open(out[0]) as img:
            self.assertEqual(
                img.width,
                sheet.COLS * (sheet.TILE_W + sheet.PAD) + sheet.PAD,
            )

    def test_a_dead_state_is_drawn_red(self):
        # Sampled clear of the wrapped reason text and clear of the label bar.
        out = sheet.build(self._tiles(1, error_at=(0,)), self.tmp)
        with Image.open(out[0]) as img:
            r, g, b = img.convert("RGB").getpixel(
                (sheet.PAD + 400, sheet.PAD + 200)
            )
        self.assertGreater(r, g + 40)
        self.assertGreater(r, b + 40)

    def test_a_live_state_is_not_drawn_red(self):
        out = sheet.build(self._tiles(1), self.tmp)
        with Image.open(out[0]) as img:
            r, g, b = img.convert("RGB").getpixel(
                (sheet.PAD + 400, sheet.PAD + 200)
            )
        self.assertLess(r, 120)

    def test_a_warned_live_tile_draws_a_distinct_label(self):
        # Two live tiles side by side: clean then warned. Sample ink inside
        # each label bar; warning path uses WARN_FG, clean uses LABEL_FG.
        out = sheet.build(self._tiles(2, warn_at=(1,)), self.tmp)
        with Image.open(out[0]) as img:
            rgb = img.convert("RGB")

            def label_ink(col):
                x0 = sheet.PAD + col * (sheet.TILE_W + sheet.PAD)
                y0 = sheet.PAD + sheet.TILE_H - sheet.LABEL_H
                for dy in range(sheet.LABEL_H):
                    for dx in range(6, 100):
                        px = rgb.getpixel((x0 + dx, y0 + dy))
                        # Skip the black bar and near-black antialias fringe.
                        if min(px) > 40:
                            return px
                self.fail(f"no ink found in label bar for column {col}")

            clean = label_ink(0)
            warn = label_ink(1)
        self.assertNotEqual(clean, warn)

    def test_an_empty_tile_list_writes_nothing(self):
        self.assertEqual(sheet.build([], self.tmp), [])
        self.assertEqual(list(self.tmp.glob("contact-sheet-*.png")), [])

    def test_a_tile_with_png_and_error_is_marked_on_the_label(self):
        # Capture writes the PNG before probes; a late raise leaves both file
        # and error set. The sheet must still mark the error on the label.
        tile = {"name": "half", "png": self.png,
                "error": "probe blew up", "warnings": []}
        label, warned = sheet._tile_label(tile)
        self.assertTrue(warned)
        self.assertIn("probe blew up", label)
        self.assertTrue(label.startswith("! "))
        # Image is still drawn (not a dead red tile): sample the body.
        out = sheet.build([tile], self.tmp)
        with Image.open(out[0]) as img:
            r, g, b = img.convert("RGB").getpixel(
                (sheet.PAD + 400, sheet.PAD + 200)
            )
        self.assertLess(r, 120)


if __name__ == "__main__":
    unittest.main()
