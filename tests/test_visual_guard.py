"""The house-style guard, which outlived the design/ unit it was written inside.

Moved here from design/tests/ on 2026-08-06 when the design skill and design/ were
retired (d-ah-20260806-009). Two things changed with the move and both are
pinned below: the guard reads its rule ids from the one surviving ledger,
harness/global/reference/visual-design.md, and the raised-surface finding is
named by its house id rather than by the retired slop test's `gate-59`, while
still saying "gate 59" in the message so an older record stays followable.
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "harness" / "design-guard"))
from visual_guard import scan, house_ids  # noqa: E402
from visual_guard import (  # noqa: E402
    RAISED_SURFACE_RULE as RAISED,
    BODY_TEXT_RULE as BODY,
    CJK_RULE as CJK,
)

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
        # (registers.css, d-ah-20260731-012, superseded by d-ah-20260731-013). Declaring one must not satisfy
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
        self.assertIn(RAISED, [rule for rule, _ in found])

    def test_the_two_contrast_findings_are_told_apart(self):
        # They were both `gate-59` under the slop test, which meant one
        # suppression silenced the raised-surface check and the body-text floor
        # together. They are separate house lines now.
        ids = [rule for rule, _ in scan(KARTE, "karte.html")]
        self.assertIn(RAISED, ids)
        self.assertIn(BODY, ids)
        self.assertNotEqual(RAISED, BODY)

    def test_every_id_the_guard_emits_resolves_in_the_house_ledger(self):
        # The retirement's one real hazard: the guard used to name ids in files
        # that are now gone, and a finding whose id resolves to nothing reads as
        # a rule while pointing at nothing.
        known = house_ids()
        self.assertTrue(known, "no house markers were read at all")
        for rule in (RAISED, BODY, CJK):
            self.assertIn(rule, known)

    def test_the_raised_surface_message_still_names_gate_59(self):
        joined = "\n".join(m for rule, m in scan(KARTE, "karte.html") if rule == RAISED)
        self.assertIn("gate 59", joined)


class TestSuppression(unittest.TestCase):
    def write(self, body):
        f = tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False, encoding="utf-8")
        f.write(body)
        f.close()
        return pathlib.Path(f.name)

    def test_a_matching_entry_drops_the_finding(self):
        path = self.write(
            '[[suppress]]\n'
            f'rule = "{RAISED}"\n'
            'paths = ["karte.html"]\n'
            'created = "2026-08-02"\n'
            'reason = "the container has no colours of its own"\n'
        )
        found = scan(KARTE, "karte.html")
        kept, dropped = apply_suppressions(found, "karte.html", load_suppressions(path))
        # One id, one finding. Suppressing the raised-surface line must leave the
        # body-text floor standing: they were the same id until 2026-08-06 and
        # this record would have silenced both.
        self.assertEqual([r for r, _ in dropped], [RAISED])
        self.assertIn(BODY, [r for r, _ in kept])

    def test_a_non_matching_path_keeps_the_finding(self):
        path = self.write(
            '[[suppress]]\n'
            f'rule = "{RAISED}"\n'
            'paths = ["other.html"]\n'
            'created = "2026-08-02"\n'
            'reason = "elsewhere"\n'
        )
        found = scan(KARTE, "karte.html")
        kept, dropped = apply_suppressions(found, "karte.html", load_suppressions(path))
        self.assertEqual(dropped, [])

    def test_an_empty_reason_is_refused(self):
        path = self.write(
            f'[[suppress]]\nrule = "{RAISED}"\npaths = ["x"]\n'
            'created = "2026-08-02"\nreason = ""\n'
        )
        with self.assertRaises(ValueError) as ctx:
            load_suppressions(path)
        self.assertIn("reason", str(ctx.exception))

    def test_an_unknown_rule_id_is_refused(self):
        path = self.write(
            '[[suppress]]\nrule = "house-no-such-rule"\npaths = ["x"]\n'
            'created = "2026-08-02"\nreason = "no such gate"\n'
        )
        with self.assertRaises(ValueError) as ctx:
            load_suppressions(path)
        self.assertIn("house-no-such-rule", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
