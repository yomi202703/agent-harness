import json
import pathlib
import shutil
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

    def test_a_registry_entry_is_a_rule(self):
        self.assertEqual(
            rule_slugs("{\n  id: 'side-tab',\n  category: 'slop',\n  name: 'x',\n}"),
            ["side-tab"],
        )

    def test_a_registry_entry_needs_the_category_vocabulary(self):
        """An `id` alone is every object literal in a JavaScript file. The
        category is what makes the object one of upstream's detector rules."""
        self.assertEqual(rule_slugs("{ id: 'download-provider', kind: 'net' }"), [])
        self.assertEqual(rule_slugs("{ id: 'x', category: 'internal' }"), [])

    def test_both_forms_are_read_from_one_file(self):
        text = "<!-- rule:skill-a --> then { id: 'quality-b', category: 'quality' }"
        self.assertEqual(rule_slugs(text), ["skill-a", "quality-b"])


class TestExtract(unittest.TestCase):
    def make_repo(self, shallow=False, dirty=False):
        d = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, True)
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        (d / "skill").mkdir()
        (d / "skill" / "a.md").write_text("one <!-- rule:skill-one -->\n", encoding="utf-8")
        (d / "site").mkdir()
        (d / "site" / "index.astro").write_text("x\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
        subprocess.run(
            ["git", "-C", str(d), "-c", "user.email=t@t", "-c", "user.name=t",
             "commit", "-qm", "init"], check=True)
        if shallow:
            # A second commit makes depth-1 a real shrink, not a one-commit full history.
            (d / "skill" / "a.md").write_text(
                "two <!-- rule:skill-one -->\n", encoding="utf-8"
            )
            subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
            subprocess.run(
                ["git", "-C", str(d), "-c", "user.email=t@t", "-c", "user.name=t",
                 "commit", "-qm", "second"], check=True)
            dest = pathlib.Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, dest, True)
            clone = dest / "repo"
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", f"file://{d}", str(clone)],
                check=True,
            )
            if dirty:
                (clone / "skill" / "b.md").write_text("untracked\n", encoding="utf-8")
            return clone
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

    def test_a_shallow_clone_is_refused(self):
        d = self.make_repo(shallow=True)
        shallow = subprocess.run(
            ["git", "-C", str(d), "rev-parse", "--is-shallow-repository"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        self.assertEqual(shallow, "true")
        with self.assertRaises(ValueError) as ctx:
            extract(d, {"skill": "absorbed", "site": "rejected"})
        self.assertIn("shallow", str(ctx.exception))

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


sys.path.insert(0, str(ROOT / "design" / "absorption"))
from check_absorption import check  # noqa: E402

MANIFEST = {
    "repo": "r", "commit": "c" * 40, "clone_is_complete": True, "extracted": "2026-08-02",
    "modules": [{"path": "skill", "disposition": "absorbed"},
                {"path": "site", "disposition": "rejected"}],
    "files": [{"path": "skill/a.md", "sha256": "d", "rules": ["skill-one"]},
              {"path": "skill/b.md", "sha256": "e", "rules": []}],
}
KNOWN = {"tell-purple-gradient-hero": "design/anti-patterns.md:11"}


def ledger(rules=None, files=None, modules=None):
    return {
        "module": modules if modules is not None else [
            {"path": "skill", "disposition": "absorbed", "target": "tell-purple-gradient-hero"},
            {"path": "site", "disposition": "rejected",
             "reason_code": "outside-skill-boundary", "note": "the marketing site"},
        ],
        "rule": rules if rules is not None else [
            {"id": "skill-one", "source": "skill/a.md", "disposition": "absorbed",
             "target": "tell-purple-gradient-hero"},
        ],
        "file": files if files is not None else [
            {"path": "skill/a.md", "disposition": "absorbed",
             "target": "tell-purple-gradient-hero"},
            {"path": "skill/b.md", "disposition": "rejected",
             "reason_code": "outside-skill-boundary", "note": "an empty stub"},
        ],
    }


class TestCheck(unittest.TestCase):
    def test_a_closed_ledger_passes(self):
        self.assertEqual(check(MANIFEST, ledger(), KNOWN), [])

    def test_a_missing_rule_row_is_named(self):
        problems = check(MANIFEST, ledger(rules=[]), KNOWN)
        self.assertTrue(any("skill-one" in p for p in problems))

    def test_a_rule_row_not_in_the_manifest_is_refused(self):
        rows = ledger()["rule"] + [
            {"id": "invented", "source": "skill/a.md", "disposition": "rejected",
             "reason_code": "platform-out-of-scope", "note": "x"}]
        problems = check(MANIFEST, ledger(rules=rows), KNOWN)
        self.assertTrue(any("invented" in p for p in problems))

    def test_a_duplicate_row_is_refused(self):
        rows = ledger()["rule"] * 2
        problems = check(MANIFEST, ledger(rules=rows), KNOWN)
        self.assertTrue(any("twice" in p or "duplicate" in p for p in problems))

    def test_an_unresolvable_target_is_refused(self):
        rows = [{"id": "skill-one", "source": "skill/a.md", "disposition": "absorbed",
                 "target": "tell-does-not-exist"}]
        problems = check(MANIFEST, ledger(rules=rows), KNOWN)
        self.assertTrue(any("tell-does-not-exist" in p for p in problems))

    def test_an_empty_required_field_is_refused(self):
        rows = [{"id": "skill-one", "source": "skill/a.md", "disposition": "rejected",
                 "reason_code": "platform-out-of-scope", "note": ""}]
        problems = check(MANIFEST, ledger(rules=rows), KNOWN)
        self.assertTrue(any("note" in p for p in problems))

    def test_an_unknown_reason_code_is_refused(self):
        rows = [{"id": "skill-one", "source": "skill/a.md", "disposition": "rejected",
                 "reason_code": "because-i-said-so", "note": "x"}]
        problems = check(MANIFEST, ledger(rules=rows), KNOWN)
        self.assertTrue(any("because-i-said-so" in p for p in problems))

    def test_a_deferred_row_with_no_trigger_is_refused(self):
        rows = [{"id": "skill-one", "source": "skill/a.md", "disposition": "deferred"}]
        problems = check(MANIFEST, ledger(rules=rows), KNOWN)
        self.assertTrue(any("trigger" in p for p in problems))

    def test_an_id_less_file_row_needs_a_note(self):
        files = [{"path": "skill/a.md", "disposition": "absorbed",
                  "target": "tell-purple-gradient-hero"},
                 {"path": "skill/b.md", "disposition": "absorbed",
                  "target": "tell-purple-gradient-hero"}]
        problems = check(MANIFEST, ledger(files=files), KNOWN)
        self.assertTrue(any("skill/b.md" in p and "note" in p for p in problems))

    def test_a_file_and_its_rules_may_not_disagree(self):
        files = [{"path": "skill/a.md", "disposition": "rejected",
                  "reason_code": "outside-skill-boundary", "note": "dropped"},
                 {"path": "skill/b.md", "disposition": "rejected",
                  "reason_code": "outside-skill-boundary", "note": "an empty stub"}]
        problems = check(MANIFEST, ledger(files=files), KNOWN)
        self.assertTrue(any("skill/a.md" in p and "skill-one" in p for p in problems))

    def test_a_retained_file_may_decline_one_of_its_own_rules(self):
        """One direction only. A file is read whole and parts of it are declined
        on their own merits; that is not a disagreement about whether the file
        was retained. The reverse still fails, and the test above pins it."""
        rules = [{"id": "skill-one", "source": "skill/a.md", "disposition": "rejected",
                  "reason_code": "contradicts-house-rule", "note": "collides with house voice"}]
        problems = check(MANIFEST, ledger(rules=rules), KNOWN)
        self.assertFalse([p for p in problems if "skill-one" in p], problems)


from check_absorption import report, notice  # noqa: E402


class TestReport(unittest.TestCase):
    def test_it_names_the_rejected_modules(self):
        text = report(MANIFEST, ledger())
        self.assertIn("site", text)

    def test_it_breaks_rejections_down_by_reason(self):
        self.assertIn("outside-skill-boundary", report(MANIFEST, ledger()))

    def test_it_shows_the_audited_count(self):
        self.assertRegex(report(MANIFEST, ledger()), r"audited \d+ / \d+")

    def test_it_shows_the_age_of_the_extraction(self):
        self.assertIn("days ago", report(MANIFEST, ledger()))

    def test_a_majority_of_partials_is_not_absorbed(self):
        # Three claimed rules, two audited as partial, none as no. A threshold
        # that counts any non-empty audit would call this absorbed; only covers
        # may credit the bar.
        rules = [
            {"id": "skill-one", "source": "skill/a.md", "disposition": "absorbed",
             "target": "tell-purple-gradient-hero",
             "audit": "partial", "audit_by": "reader-a", "audit_date": "2026-08-02"},
            {"id": "skill-two", "source": "skill/a.md", "disposition": "present",
             "target": "tell-purple-gradient-hero",
             "audit": "partial", "audit_by": "reader-b", "audit_date": "2026-08-02"},
            {"id": "skill-three", "source": "skill/a.md", "disposition": "present",
             "target": "tell-purple-gradient-hero"},
        ]
        text = report(MANIFEST, ledger(rules=rules))
        self.assertIn("accounted for", text)
        self.assertNotIn("described as absorbed.", text)


class TestAuditVocabulary(unittest.TestCase):
    def test_a_junk_audit_token_is_a_checker_failure(self):
        rows = [{"id": "skill-one", "source": "skill/a.md", "disposition": "absorbed",
                 "target": "tell-purple-gradient-hero",
                 "audit": "x", "audit_by": "reader", "audit_date": "2026-08-02"}]
        problems = check(MANIFEST, ledger(rules=rows), KNOWN)
        self.assertTrue(any("skill-one" in p for p in problems))

    def test_an_audit_without_audit_by_is_a_checker_failure(self):
        rows = [{"id": "skill-one", "source": "skill/a.md", "disposition": "absorbed",
                 "target": "tell-purple-gradient-hero",
                 "audit": "covers", "audit_date": "2026-08-02"}]
        problems = check(MANIFEST, ledger(rules=rows), KNOWN)
        self.assertTrue(any("skill-one" in p for p in problems))


class TestNotice(unittest.TestCase):
    def test_it_lists_the_absorbed_rows(self):
        text = notice(MANIFEST, ledger())
        self.assertIn("skill-one", text)
        self.assertIn("Apache", text)

    def test_it_omits_the_rejected_rows(self):
        self.assertNotIn("site", notice(MANIFEST, ledger()))


if __name__ == "__main__":
    unittest.main()
