import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from visual_guard import scan

# fill は 1.25 で床を割るが、identification が 3.15 で通る。gate 59 は満たす。
# muted は 6.00。auto-phrase あり。したがって違反ゼロ。
CLEAN = """
<style>
:root { --bg:#e2e6ec; --surface:#ffffff; --border:#8a929c; --muted:#5a6472; }
body { word-break: auto-phrase; }
</style>
<p>日本語の本文です</p>
"""

# 2026-08-01 に owner へ出した版のトークン。fill 1.13、identification を担う
# 名前が一つも宣言されていない、muted 3.99、auto-phrase なし。
KARTE = """
<style>
:root { --bg:#eef1f7; --card:#ffffff; --line:#e7ebf3; --mut:#71809b; }
</style>
<p>日本語の本文です</p>
"""


class VisualGuardTest(unittest.TestCase):
    def test_a_clean_japanese_page_reports_nothing(self):
        self.assertEqual(scan(CLEAN, "clean.html"), [])

    def test_the_karte_tokens_reproduce_their_gate_59_failure(self):
        joined = "\n".join(m for _, m in scan(KARTE, "karte.html"))
        self.assertIn("1.13", joined)
        self.assertIn("gate 59", joined)

    def test_the_karte_tokens_reproduce_their_muted_text_failure(self):
        joined = "\n".join(m for _, m in scan(KARTE, "karte.html"))
        self.assertIn("3.99", joined)

    def test_a_japanese_page_without_auto_phrase_is_reported(self):
        self.assertTrue(any("auto-phrase" in m for _, m in scan(KARTE, "karte.html")))

    def test_a_page_with_no_cjk_is_not_asked_for_auto_phrase(self):
        source = ("<style>:root{--bg:#000000;--surface:#ffffff;"
                  "--border:#333333;--muted:#444444;}</style><p>English only</p>")
        self.assertFalse(any("auto-phrase" in m for _, m in scan(source, "en.html")))

    def test_a_quiet_hairline_is_not_treated_as_identification(self):
        # --line is the grouping hairline and is not required to clear 3:1
        # (registers.css, d-ah-20260731-012). Declaring one must not satisfy
        # gate 59 on its own.
        source = ("<style>:root{--bg:#eef1f7;--surface:#ffffff;--line:#e7ebf3;"
                  "--muted:#5a6472;}</style><p>English</p>")
        self.assertTrue(any("gate 59" in m for _, m in scan(source, "quiet.html")))

    def test_three_digit_hex_does_not_raise(self):
        source = "<style>:root{--bg:#000;--surface:#fff;}</style><p>English</p>"
        self.assertEqual(scan(source, "short.html"), [])

    def test_a_file_that_is_not_a_visual_surface_is_skipped(self):
        self.assertEqual(scan("print('hello')", "script.py"), [])


import tempfile  # noqa: E402
from visual_guard import load_suppressions, apply_suppressions  # noqa: E402


class TestRuleIds(unittest.TestCase):
    def test_each_problem_carries_its_rule_id(self):
        found = scan(KARTE, "karte.html")
        self.assertTrue(all(isinstance(f, tuple) and len(f) == 2 for f in found))
        self.assertIn("gate-59", [rule for rule, _ in found])


class TestSuppression(unittest.TestCase):
    def write(self, body):
        f = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8")
        f.write(body)
        f.close()
        return pathlib.Path(f.name)

    def test_a_matching_entry_drops_the_finding(self):
        path = self.write(
            '[[suppress]]\n'
            'rule = "gate-59"\n'
            'paths = ["karte.html"]\n'
            'created = "2026-08-02"\n'
            'reason = "the container has no colours of its own"\n'
        )
        found = scan(KARTE, "karte.html")
        kept, dropped = apply_suppressions(found, "karte.html", load_suppressions(path))
        # KARTE fires gate-59 twice (identification channel + body-text floor);
        # step 7 of the brief expects suppressed 2: gate-59 for the same reason.
        self.assertEqual([r for r, _ in dropped], ["gate-59", "gate-59"])
        self.assertNotIn("gate-59", [r for r, _ in kept])

    def test_a_non_matching_path_keeps_the_finding(self):
        path = self.write(
            '[[suppress]]\n'
            'rule = "gate-59"\n'
            'paths = ["other.html"]\n'
            'created = "2026-08-02"\n'
            'reason = "elsewhere"\n'
        )
        found = scan(KARTE, "karte.html")
        kept, dropped = apply_suppressions(found, "karte.html", load_suppressions(path))
        self.assertEqual(dropped, [])

    def test_an_empty_reason_is_refused(self):
        path = self.write(
            '[[suppress]]\nrule = "gate-59"\npaths = ["x"]\ncreated = "2026-08-02"\nreason = ""\n'
        )
        with self.assertRaises(ValueError) as ctx:
            load_suppressions(path)
        self.assertIn("reason", str(ctx.exception))

    def test_an_unknown_rule_id_is_refused(self):
        path = self.write(
            '[[suppress]]\nrule = "gate-9999"\npaths = ["x"]\n'
            'created = "2026-08-02"\nreason = "no such gate"\n'
        )
        with self.assertRaises(ValueError) as ctx:
            load_suppressions(path)
        self.assertIn("gate-9999", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
