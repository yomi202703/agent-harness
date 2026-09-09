"""Every check here is exercised from its FAILING side.

A gate nobody has watched fail is not known to be a gate: if a refactor turned a
check into a no-op, a suite that only ever runs it against a clean tree would
stay green and report a false all-clear. So each test plants the exact violation
the check exists to catch and asserts the non-zero exit.
"""

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "seams.py"
SPEC = importlib.util.spec_from_file_location("seams", MODULE_PATH)
seams = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = seams
SPEC.loader.exec_module(seams)


SKILL_MD = "---\nname: {name}\ndescription: Fixture skill for tests.\n---\n\n# {name}\n"


class SeamsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / "repo"
        (self.repo / "skills" / "demo").mkdir(parents=True)
        self.write("skills/demo/SKILL.md", SKILL_MD.format(name="demo"))
        self.write(
            "registry.toml",
            'version = 1\n\n[skills.demo]\nsource = "skills/demo"\ntargets = ["claude"]\n',
        )
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "test")
        self.commit_all()

    def write(self, rel: str, text: str) -> None:
        path = self.repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def git(self, *args: str) -> None:
        subprocess.run(
            ["git", "-C", str(self.repo), *args],
            check=True,
            capture_output=True,
        )

    def commit_all(self) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "fixture", "--no-verify")

    def run_seams(self) -> tuple[int, str]:
        code, lines = seams.run(self.repo.resolve())
        return code, "\n".join(lines)

    # -- the clean baseline, so a failing test below means the plant, not the fixture

    def test_clean_tree_passes(self):
        code, out = self.run_seams()
        self.assertEqual(code, seams.EXIT_PASS, out)

    # -- failing side: one plant per check

    def test_unregistered_skill_directory_fails(self):
        self.write("skills/stowaway/SKILL.md", SKILL_MD.format(name="stowaway"))
        self.commit_all()
        code, out = self.run_seams()
        self.assertEqual(code, seams.EXIT_FAIL, out)
        self.assertIn("skills/stowaway", out)
        self.assertIn("do not park", out)

    def test_untracked_directory_is_not_flagged(self):
        """Git cannot commit an empty or untracked directory, so it cannot harm
        the tree. Flagging it would be noise, and a noisy gate gets ignored."""
        (self.repo / "skills" / "local-scratch").mkdir()
        code, out = self.run_seams()
        self.assertEqual(code, seams.EXIT_PASS, out)

    def test_parked_variant_fails(self):
        self.write("skills/demo/SKILL.md.bak", "stale copy\n")
        self.commit_all()
        code, out = self.run_seams()
        self.assertEqual(code, seams.EXIT_FAIL, out)
        self.assertIn("SKILL.md.bak", out)

    def test_parked_variant_outside_skill_roots_is_ignored(self):
        self.write("docs/notes.md.bak", "unrelated\n")
        self.commit_all()
        code, out = self.run_seams()
        self.assertEqual(code, seams.EXIT_PASS, out)

    def test_registry_entry_without_skill_md_fails(self):
        self.write(
            "registry.toml",
            'version = 1\n\n[skills.demo]\nsource = "skills/demo"\n\n'
            '[skills.ghost]\nsource = "skills/ghost"\n',
        )
        self.commit_all()
        code, out = self.run_seams()
        self.assertEqual(code, seams.EXIT_FAIL, out)
        self.assertIn("ghost", out)

    # -- the third state: could-not-run must never read as pass

    def test_missing_registry_is_unevaluated_not_pass(self):
        (self.repo / "registry.toml").unlink()
        code, out = self.run_seams()
        self.assertEqual(code, seams.EXIT_UNEVALUATED, out)
        self.assertIn("unevaluated", out)

    def test_registry_without_skills_table_is_unevaluated(self):
        self.write("registry.toml", "version = 1\n")
        code, out = self.run_seams()
        self.assertEqual(code, seams.EXIT_UNEVALUATED, out)

    def test_non_git_tree_is_unevaluated_not_pass(self):
        """The filesystem-enumerating checks need git to tell tracked from local
        junk. Without it they cannot run, and must say so rather than pass."""
        subprocess.run(
            ["rm", "-rf", str(self.repo / ".git")], check=True, capture_output=True
        )
        code, out = self.run_seams()
        self.assertEqual(code, seams.EXIT_UNEVALUATED, out)

    def test_empty_git_index_is_unevaluated_not_pass(self):
        empty = Path(self.temp.name) / "empty"
        empty.mkdir()
        (empty / "registry.toml").write_text(
            'version = 1\n\n[skills.demo]\nsource = "skills/demo"\n'
            'targets = ["claude"]\n',
            encoding="utf-8",
        )
        subprocess.run(
            ["git", "init", "-q", str(empty)],
            check=True,
            capture_output=True,
        )
        code, lines = seams.run(empty.resolve())
        out = "\n".join(lines)
        self.assertEqual(code, seams.EXIT_UNEVALUATED, out)
        self.assertIn("git ls-files listed no tracked files", out)


if __name__ == "__main__":
    unittest.main()
