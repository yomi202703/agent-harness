"""Setup's contract, exercised on disposable git repositories."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_repo_shape
import check_test_evidence
import check_todo
import setup_repo


class SetupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        subprocess.run(("git", "-C", str(self.root), "init", "-q"), check=True)

    def snapshot(self) -> dict:
        return {str(p.relative_to(self.root)):
                (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in self.root.rglob("*")}

    def test_empty_repository_passes_after_one_run(self) -> None:
        self.assertEqual(setup_repo.main(["--root", str(self.root)]), 0)
        result = check_repo_shape.check_root(self.root)
        self.assertEqual(result.returncode, 0, result)
        self.assertTrue((self.root / "source").is_dir())
        self.assertEqual(check_test_evidence.check_root(self.root).returncode, 0)
        policy, error = check_todo.load_policy(self.root / "docs")
        self.assertIsNone(error)
        self.assertIsNotNone(policy)
        self.assertEqual(subprocess.run(
            ("git", "-C", str(self.root), "ls-files"),
            capture_output=True, text=True, check=True).stdout, "")
        self.assertNotEqual(subprocess.run(
            ("git", "-C", str(self.root), "rev-parse", "--verify", "HEAD"),
            capture_output=True).returncode, 0)

    def test_second_run_changes_nothing(self) -> None:
        setup_repo.setup(self.root)
        before = self.snapshot()
        setup_repo.setup(self.root)
        self.assertEqual(self.snapshot(), before)

    def test_unborn_evidence_base_survives_a_fresh_clone(self) -> None:
        setup_repo.setup(self.root)
        evidence = (self.root / "tests/EVIDENCE.jsonl").read_bytes()
        subprocess.run(("git", "-C", str(self.root), "add", "-A"), check=True)
        subprocess.run(("git", "-C", str(self.root),
                        "-c", "user.name=Setup Fixture",
                        "-c", "user.email=fixture@example.invalid",
                        "-c", "commit.gpgsign=false",
                        "-c", "core.hooksPath=/dev/null",
                        "commit", "-qm", "setup files"), check=True)
        with tempfile.TemporaryDirectory() as destination:
            clone = Path(destination).resolve() / "clone"
            # Use transport rather than local object copying: an unreferenced
            # evidence commit must not hitch a ride into the clone.
            subprocess.run(("git", "clone", "--no-local", "-q",
                            str(self.root), str(clone)), check=True)
            self.assertEqual((clone / "tests/EVIDENCE.jsonl").read_bytes(), evidence)
            result = check_test_evidence.check_root(clone)
            self.assertEqual(result.returncode, 0, result)
            setup_repo.setup(clone)
            self.assertEqual((clone / "tests/EVIDENCE.jsonl").read_bytes(), evidence)
            # The unborn base grandfathers no tests added with the setup files
            # or later, unlike a moving HEAD baseline.
            (clone / "tests/test_new.py").write_text("def test_new(): pass\n")
            result = check_test_evidence.check_root(clone)
            self.assertEqual(result.returncode, 1, result)
            self.assertTrue(any("has no line naming it" in v for v in result.violations))

    def test_existing_files_are_unchanged(self) -> None:
        files = {"README.md": b"Owner's orientation\n",
                 ".env": b"EXAMPLE=local\n",
                 "docs/TODO.policy.json": b'{"grandfathered": []}\n',
                 "tests/EVIDENCE.jsonl": b"existing evidence\n"}
        for relative, content in files.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (self.root / "src").mkdir()
        before = {relative: (self.root / relative).stat().st_mtime_ns for relative in files}
        setup_repo.setup(self.root)
        for relative, content in files.items():
            path = self.root / relative
            self.assertEqual(path.read_bytes(), content)
            self.assertEqual(path.stat().st_mtime_ns, before[relative])
        self.assertFalse((self.root / "source").exists())

    def test_existing_gitignore_lines_follow_the_block(self) -> None:
        original = b"# owner's lines\r\n/cache/\r\n/.env\r\nlast-without-newline"
        (self.root / ".gitignore").write_bytes(original)
        setup_repo.setup(self.root)
        self.assertEqual((self.root / ".gitignore").read_bytes(),
                         setup_repo.COMMON_IGNORE.read_bytes() + original)


if __name__ == "__main__":
    unittest.main()
