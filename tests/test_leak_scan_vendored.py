"""Regression tests for the leak gate's vendored-donor exemption.

A tree redistributed byte-identical cannot be edited by one byte, so the two escapes the gate
already had were both unavailable to it: an inline `leak-ok` marker is an edit to the donor and
makes the package's `NOTICE.md` claim of "Modifications: none" false, and `.leak-denyexempt`
only lifts denylist words. The case that forced this was a vendored Cloudflare Workers type stub
whose `URLPatternResult` password field declaration reads as an unquoted secret assignment; the
only ways past the gate were to edit the donor or to bypass the gate, and a gate whose documented
remedy is to bypass it stops being read.

The exemption is keyed to a declaration rather than to a path. `skills/<pkg>/vendor/` is exempt
only while `skills/<pkg>/NOTICE.md` exists, because that file is what records the source, the
commit and the licence, and its presence is the statement that the tree belongs to someone else.
`vendor` must also be the first component inside the package, which is the same narrow predicate
`skillctl` was given for nested SKILL.md files in d-ah-20260809-001, so a directory that merely
happens to be named vendor deeper down is not covered.

These tests pin both directions. The exemption removing the gate's power to stop a commit is only
safe while the absence of a declaration removes the exemption.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "leak-check" / "leak_scan.sh"

# A line the SECRET detector reads as an unquoted secret assignment. It is the shape of the real
# vendored type declaration that forced this mechanism, not a credential.
SECRET_SHAPED = "    password: URLPatternComponentResultLongEnough;"  # leak-ok: fixture for this detector's own test


def scan_tree(files, target):
    """Write `files` (repo-relative path -> text) into a temp tree and scan `target` from its root.

    The path must be handed to the script repo-relative: the exemption is computed from the
    leading path components, so an absolute path would never match and the test would pass for
    the wrong reason.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for rel, text in files.items():
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        proc = subprocess.run(
            ["sh", str(SCRIPT), target],
            capture_output=True, text=True, cwd=tmp,
        )
    return proc


def categories(stdout):
    return {line[1:].partition("]")[0] for line in stdout.splitlines() if line.startswith("[")}


class DeclaredVendorTreeIsExempt(unittest.TestCase):
    def test_a_donor_hit_under_a_declared_vendor_tree_does_not_stop_the_commit(self):
        proc = scan_tree(
            {"skills/pkg/NOTICE.md": "- Modifications: none\n",
             "skills/pkg/vendor/donor/types.d.ts": SECRET_SHAPED + "\n"},
            "skills/pkg/vendor/donor/types.d.ts",
        )
        cats = categories(proc.stdout)
        self.assertIn("VENDORED", cats, proc.stdout)
        self.assertNotIn("SECRET", cats, proc.stdout)
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_the_exempted_hit_is_still_reported_with_the_tree_that_declared_it(self):
        """Removing the gate's power to stop a commit must not remove the report.

        A secret inside a donor tree is not the owner's secret, which is not the same as not being
        a secret. The count and the file name stay on the surface so a human can rule on it.
        """
        proc = scan_tree(
            {"skills/pkg/NOTICE.md": "- Modifications: none\n",
             "skills/pkg/vendor/donor/types.d.ts": SECRET_SHAPED + "\n"},
            "skills/pkg/vendor/donor/types.d.ts",
        )
        self.assertIn("types.d.ts", proc.stdout)
        self.assertIn("skills/pkg/vendor/", proc.stdout)


class UndeclaredVendorTreeIsNotExempt(unittest.TestCase):
    def test_a_vendor_directory_without_a_notice_still_stops_the_commit(self):
        """Fail closed. Without the declaration there is nothing saying the tree is not ours."""
        proc = scan_tree(
            {"skills/pkg/vendor/donor/types.d.ts": SECRET_SHAPED + "\n"},
            "skills/pkg/vendor/donor/types.d.ts",
        )
        cats = categories(proc.stdout)
        self.assertIn("SECRET", cats, proc.stdout)
        self.assertNotIn("VENDORED", cats, proc.stdout)
        self.assertEqual(proc.returncode, 1, proc.stdout)

    def test_a_nested_directory_named_vendor_is_not_a_vendoring_root(self):
        """`vendor` has to be the first component inside the package.

        A deeper directory that happens to carry the name is an ordinary part of the package, and
        widening the predicate to any component called vendor would exempt it. This is the same
        boundary d-ah-20260809-001 drew for skillctl, for the same reason: the evidence is about a
        donor tree copied in at the package root and nothing was measured about deeper ones.
        """
        proc = scan_tree(
            {"skills/pkg/NOTICE.md": "- Modifications: none\n",
             "skills/pkg/internal/vendor/types.d.ts": SECRET_SHAPED + "\n"},
            "skills/pkg/internal/vendor/types.d.ts",
        )
        cats = categories(proc.stdout)
        self.assertIn("SECRET", cats, proc.stdout)
        self.assertNotIn("VENDORED", cats, proc.stdout)
        self.assertEqual(proc.returncode, 1, proc.stdout)

    def test_a_vendor_tree_outside_skills_is_not_exempt(self):
        """The declaration this reads is a skill package's NOTICE.md, so the rule is scoped there.

        Another top-level directory could grow its own vendoring convention later; until it has one
        that says where the tree came from, the gate has nothing to key on and keeps its power.
        """
        proc = scan_tree(
            {"harness/pkg/NOTICE.md": "- Modifications: none\n",
             "harness/pkg/vendor/donor/types.d.ts": SECRET_SHAPED + "\n"},
            "harness/pkg/vendor/donor/types.d.ts",
        )
        cats = categories(proc.stdout)
        self.assertIn("SECRET", cats, proc.stdout)
        self.assertNotIn("VENDORED", cats, proc.stdout)
        self.assertEqual(proc.returncode, 1, proc.stdout)


if __name__ == "__main__":
    unittest.main()
