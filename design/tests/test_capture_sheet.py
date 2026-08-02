import pathlib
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
        img = Image.open(out[0])
        self.assertEqual(img.width, sheet.COLS * (sheet.TILE_W + sheet.PAD) + sheet.PAD)

    def test_a_dead_state_is_drawn_red(self):
        # Sampled clear of the wrapped reason text and clear of the label bar.
        out = sheet.build(self._tiles(1, error_at=(0,)), self.tmp)
        img = Image.open(out[0]).convert("RGB")
        r, g, b = img.getpixel((sheet.PAD + 400, sheet.PAD + 200))
        self.assertGreater(r, g + 40)
        self.assertGreater(r, b + 40)

    def test_a_live_state_is_not_drawn_red(self):
        out = sheet.build(self._tiles(1), self.tmp)
        img = Image.open(out[0]).convert("RGB")
        r, g, b = img.getpixel((sheet.PAD + 400, sheet.PAD + 200))
        self.assertLess(r, 120)

    def test_an_empty_tile_list_writes_nothing(self):
        self.assertEqual(sheet.build([], self.tmp), [])


if __name__ == "__main__":
    unittest.main()
