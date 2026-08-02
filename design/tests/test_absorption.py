import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "design" / "absorption"))
from extract_upstream import extract, rule_slugs  # noqa: E402


class TestRuleSlugs(unittest.TestCase):
    def test_a_marker_is_a_rule(self):
        self.assertEqual(rule_slugs("x <!-- rule:skill-ban-eyebrow --> y"), ["skill-ban-eyebrow"])

    def test_two_markers_on_one_line_are_two_rules(self):
        self.assertEqual(
            rule_slugs("<!-- rule:a-b --> <!-- rule:c-d -->"), ["a-b", "c-d"]
        )

    def test_prose_saying_rule_colon_is_not_a_rule(self):
        self.assertEqual(rule_slugs("Server restart rule: start live-server.mjs again"), [])


class TestExtract(unittest.TestCase):
    def make_repo(self, shallow=False, dirty=False):
        d = pathlib.Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        (d / "skill").mkdir()
        (d / "skill" / "a.md").write_text("one <!-- rule:skill-one -->\n", encoding="utf-8")
        (d / "site").mkdir()
        (d / "site" / "index.astro").write_text("x\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
        subprocess.run(
            ["git", "-C", str(d), "-c", "user.email=t@t", "-c", "user.name=t",
             "commit", "-qm", "init"], check=True)
        if dirty:
            (d / "skill" / "b.md").write_text("untracked\n", encoding="utf-8")
        return d

    def test_a_rejected_module_contributes_no_files(self):
        d = self.make_repo()
        m = extract(d, {"skill": "absorbed", "site": "rejected"})
        self.assertEqual([f["path"] for f in m["files"]], ["skill/a.md"])

    def test_rules_come_only_from_retained_modules(self):
        d = self.make_repo()
        m = extract(d, {"skill": "absorbed", "site": "rejected"})
        self.assertEqual(m["files"][0]["rules"], ["skill-one"])

    def test_a_dirty_tree_is_refused(self):
        d = self.make_repo(dirty=True)
        with self.assertRaises(ValueError) as ctx:
            extract(d, {"skill": "absorbed", "site": "rejected"})
        self.assertIn("clean", str(ctx.exception))

    def test_an_undispositioned_module_is_refused(self):
        d = self.make_repo()
        with self.assertRaises(ValueError) as ctx:
            extract(d, {"skill": "absorbed"})
        self.assertIn("site", str(ctx.exception))

    def test_extraction_is_reproducible(self):
        d = self.make_repo()
        a = extract(d, {"skill": "absorbed", "site": "rejected"})
        b = extract(d, {"skill": "absorbed", "site": "rejected"})
        a.pop("extracted"), b.pop("extracted")
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))


if __name__ == "__main__":
    unittest.main()
