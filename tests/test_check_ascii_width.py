import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_ascii_width


class DisplayWidthTest(unittest.TestCase):
    def test_ascii_counts_one_per_char(self):
        self.assertEqual(check_ascii_width.display_width("abc"), 3)

    def test_fullwidth_counts_two(self):
        self.assertEqual(check_ascii_width.display_width("あい"), 4)

    def test_box_drawing_counts_one(self):
        self.assertEqual(check_ascii_width.display_width("┌──┐"), 4)


class MainTest(unittest.TestCase):
    def write(self, text):
        handle = tempfile.NamedTemporaryFile(
            "w", suffix=".md", delete=False, encoding="utf-8"
        )
        handle.write(text)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return handle.name

    def test_long_line_outside_a_block_is_ignored(self):
        path = self.write("x" * 200 + "\n")
        self.assertEqual(check_ascii_width.main([path]), 0)

    def test_long_line_inside_a_structure_block_fails(self):
        path = self.write("```structure\n" + "x" * 101 + "\n```\n")
        buffer = io.StringIO()
        with redirect_stderr(buffer):
            self.assertEqual(check_ascii_width.main([path]), 1)
        self.assertIn("width=101", buffer.getvalue())

    def test_structure_block_at_the_limit_passes(self):
        path = self.write("```structure\n" + "x" * 100 + "\n```\n")
        self.assertEqual(check_ascii_width.main([path]), 0)

    def test_unmarked_block_is_ignored(self):
        # Quoted markdown and code have their own reasons to be wide.
        path = self.write("```python\n" + "x" * 300 + "\n```\n")
        self.assertEqual(check_ascii_width.main([path]), 0)

    def test_structure_block_quoted_inside_a_longer_fence_is_checked(self):
        # A doc that quotes a reference doc wraps it in four backticks; the
        # structure block inside is still a drawing and still bound.
        path = self.write(
            "````markdown\n```structure\n" + "x" * 101 + "\n```\n````\n"
        )
        buffer = io.StringIO()
        with redirect_stderr(buffer):
            self.assertEqual(check_ascii_width.main([path]), 1)
        self.assertIn("width=101", buffer.getvalue())


if __name__ == "__main__":
    unittest.main()
