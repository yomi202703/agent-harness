"""Regression tests for the gate defects a 2026-08-04 seats run measured.

Each case here is a page that a gate got wrong before the fix. They are kept
together rather than split across the per-module test files because what they
have in common is the failure shape, not the module: a gate that reported a
clean verdict on something it had not looked at, or reported a defect in
something correct.
"""

import json
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "capture"))

import check_structure  # noqa: E402
import validate_svg  # noqa: E402
from visual_guard import scan  # noqa: E402

TOKENS = ":root{--bg:#ffffff;--surface:#eeeeee;--border:#000000;--muted:#444444}"


def page(body, style="", lang="ja"):
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
            f"<style>{TOKENS}{style}</style></head><body>{body}</body></html>")


class JapaneseLineBreakRule(unittest.TestCase):
    """The rule fired on any Han character and was satisfied by the string
    "auto-phrase" appearing anywhere in the file."""

    def rules(self, source, name="p.html"):
        return [r for r, _ in scan(source, name)]

    def test_a_declared_page_passes(self):
        self.assertNotIn("house-do-not-ship-a-japanese-reading",
                         self.rules(page("<p>日本語の本文</p>", "body{word-break:auto-phrase}")))

    def test_the_declaration_commented_out_is_not_a_declaration(self):
        src = page("<!-- word-break: auto-phrase --><p>日本語の本文</p>")
        self.assertIn("house-do-not-ship-a-japanese-reading", self.rules(src))

    def test_prose_that_names_the_property_is_not_a_declaration(self):
        src = page("<p>word-break: auto-phrase について書いた日本語の記事</p>")
        self.assertIn("house-do-not-ship-a-japanese-reading", self.rules(src))

    def test_chinese_is_not_a_japanese_reading_surface(self):
        src = page("<p>这是中文页面，不是日文。</p>", lang="zh")
        self.assertNotIn("house-do-not-ship-a-japanese-reading", self.rules(src))

    def test_lang_ja_without_kana_still_counts(self):
        src = page("<p>年次報告書</p>", lang="ja")
        self.assertIn("house-do-not-ship-a-japanese-reading", self.rules(src))

    def test_a_style_attribute_carries_the_declaration(self):
        src = page('<p style="word-break:auto-phrase">日本語の本文</p>')
        self.assertNotIn("house-do-not-ship-a-japanese-reading", self.rules(src))


class HeadingLength(unittest.TestCase):
    """`len(text.split())` is whitespace counting, and Japanese has none: a
    sentence-length heading came back as 1 word."""

    def findings(self, html):
        p = check_structure.ViewParser()
        p.feed(html)
        return [f.rule for f in check_structure.check_heading_length(p)]

    def test_a_sentence_long_japanese_heading_fails(self):
        long_ja = "これは見出しとしては明らかに長すぎてスキャンの役に立たない文章をスペースを入れずに並べたもので語数検査をすり抜ける"
        self.assertIn("HEADING-LENGTH", self.findings(f"<h1>{long_ja}</h1>"))

    def test_an_ordinary_japanese_heading_passes(self):
        self.assertEqual(self.findings("<h1>資料作成ツール（グラフ付き月次・週次レポート）</h1>"), [])

    def test_english_still_uses_the_word_cap(self):
        long_en = " ".join(["word"] * 25)
        self.assertIn("HEADING-LENGTH", self.findings(f"<h1>{long_en}</h1>"))
        short_en = " ".join(["word"] * 5)
        self.assertEqual(self.findings(f"<h1>{short_en}</h1>"), [])


class InlineSvg(unittest.TestCase):
    """Handed an .html file the gate printed "No .svg files found" and exited
    0 - a clean verdict on a document it never opened."""

    def write(self, name, text):
        d = pathlib.Path(tempfile.mkdtemp())
        p = d / name
        p.write_text(text, encoding="utf-8")
        return str(p)

    def test_a_broken_inline_svg_fails(self):
        p = self.write("v.html", '<html><body><svg xmlns="http://www.w3.org/2000/svg">'
                                 "<!-- broken -- comment --><rect/></svg></body></html>")
        ok, msg = validate_svg.validate(p)
        self.assertFalse(ok)
        self.assertIn("inline svg", msg)

    def test_a_sound_inline_svg_passes_and_is_counted(self):
        p = self.write("v.html", '<html><body><svg xmlns="http://www.w3.org/2000/svg">'
                                 '<rect width="10" height="10"/></svg></body></html>')
        ok, msg = validate_svg.validate(p)
        self.assertTrue(ok)
        self.assertIn("1 inline svg", msg)

    def test_svg_assembled_inside_a_script_is_not_markup(self):
        """A generator concatenating '<svg viewBox="0 0 ' + W + ...' looks like
        markup to a regex; parsing that half-written string reported a defect in
        a page that had none."""
        p = self.write("v.html", "<html><body><script>"
                                 "var s = '<svg viewBox=\"0 0 ' + W + ' ' + H + '\">';"
                                 "s += '</svg>';</script></body></html>")
        ok, msg = validate_svg.validate(p)
        self.assertTrue(ok, msg)
        self.assertEqual(msg, "no inline svg")

    def test_html_files_are_now_collected(self):
        p = self.write("v.html", "<html></html>")
        self.assertEqual(list(validate_svg.find_svgs([p])), [p])


class DefaultStates(unittest.TestCase):
    """Without a states.json the CLI exited 2, so a session with one file to
    capture wrote its own Playwright script instead."""

    def setUp(self):
        import cli
        self.cli = cli
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.page = self.tmp / "view.html"
        self.page.write_text("<html></html>", encoding="utf-8")

    def test_it_writes_a_declaration_the_state_model_accepts(self):
        import states as state_model
        target = self.cli.default_states(str(self.page), self.tmp / "out")
        self.assertTrue(pathlib.Path(target).exists())
        model = state_model.load(str(target))
        self.assertEqual([s["name"] for s in model["states"]],
                         ["top", "middle", "foot", "top-phone"])

    def test_an_edited_declaration_is_never_overwritten(self):
        target = pathlib.Path(self.cli.default_states(str(self.page), self.tmp / "out"))
        edited = json.loads(target.read_text())
        edited["states"] = [{"name": "only", "scroll": 0.0}]
        target.write_text(json.dumps(edited), encoding="utf-8")
        again = self.cli.default_states(str(self.page), self.tmp / "out")
        self.assertEqual(json.loads(pathlib.Path(again).read_text())["states"],
                         [{"name": "only", "scroll": 0.0}])

    def test_a_missing_page_is_an_error_not_a_declaration(self):
        with self.assertRaises(OSError):
            self.cli.default_states(str(self.tmp / "nope.html"), self.tmp / "out")


class TwoLineRowCounting(unittest.TestCase):
    """Range.getClientRects() splits on font runs, so an emoji beside CJK
    returns two rects on one line. The check counts distinct row positions."""

    def test_the_query_groups_rects_by_row_not_by_count(self):
        import check_browser
        self.assertIn("rows.some", check_browser.TWO_LINE)
        self.assertNotIn("getClientRects().length", check_browser.TWO_LINE)
        self.assertGreater(check_browser.TOLERANCE, 0)

    def test_identical_frames_are_reported_as_identical(self):
        import check_browser
        self.assertIsNone(check_browser._bbox(b"same", b"same"))
        self.assertIsNotNone(check_browser._bbox(b"a", b"b"))


if __name__ == "__main__":
    unittest.main()
