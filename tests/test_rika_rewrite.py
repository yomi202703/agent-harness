"""rewrite.py over throwaway repos: which renames are followed, and where."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "rika"))
import rewrite  # noqa: E402


class RepoCase(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.repo = Path(os.path.realpath(self._td.name))
        cfg = self.repo.parent / f"{self.repo.name}.gitconfig"
        cfg.write_text("[user]\n\tname = t\n\temail = t@example.invalid\n")
        self.addCleanup(cfg.unlink)
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": str(cfg), "GIT_CONFIG_NOSYSTEM": "1"}
        self.git("init", "-q")

    def tearDown(self) -> None:
        self._td.cleanup()

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), *args], env=self.env,
                              capture_output=True, text=True, check=True).stdout

    def write(self, files: dict[str, str]) -> None:
        for name, text in files.items():
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text(text)

    def commit(self, files: dict[str, str] | None = None, msg: str = "c") -> None:
        self.write(files or {})
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)

    def mv(self, old: str, new: str) -> None:
        (self.repo / new).parent.mkdir(parents=True, exist_ok=True)
        self.git("mv", old, new)
        self.git("commit", "-q", "-m", f"mv {old}")

    def apply(self) -> list[dict]:
        return rewrite.apply(self.repo, self.repo)

    def read(self, name: str) -> str:
        return (self.repo / name).read_text()


BODY = "def work():\n    return 1\n# " + "x" * 200 + "\n"


class Paths(RepoCase):
    def test_a_renamed_path_is_rewritten_in_current_docs_only(self):
        self.commit({"a/tool.py": BODY,
                     "README.md": "Run `a/tool.py` first.\n",
                     "_dev/plan/x-design.md": "Run a/tool.py.\n",
                     "AGENTS.md": "a/tool.py is the tool.\n",
                     "docs/guide.md": "Use a/tool.py.\n\n## History\n\nWas a/tool.py.\n"})
        self.mv("a/tool.py", "b/tool.py")
        edits = self.apply()
        self.assertEqual(self.read("README.md"), "Run `b/tool.py` first.\n")
        self.assertEqual(self.read("docs/guide.md"),
                         "Use b/tool.py.\n\n## History\n\nWas a/tool.py.\n")
        self.assertIn("a/tool.py", self.read("_dev/plan/x-design.md"))
        self.assertIn("a/tool.py", self.read("AGENTS.md"))
        self.assertEqual({e["file"] for e in edits}, {"README.md", "docs/guide.md"})

    def test_a_line_naming_both_and_a_longer_path_are_left(self):
        self.commit({"a/tool.py": BODY,
                     "README.md": "Moved a/tool.py to b/tool.py.\nSee src/a/tool.py.\n"})
        self.mv("a/tool.py", "b/tool.py")
        self.assertEqual(self.apply(), [])

    def test_a_chain_ends_at_the_path_that_exists(self):
        self.commit({"a/tool.py": BODY, "README.md": "Use a/tool.py.\n"})
        self.mv("a/tool.py", "b/tool.py")
        self.mv("b/tool.py", "c/tool.py")
        self.apply()
        self.assertEqual(self.read("README.md"), "Use c/tool.py.\n")

    def test_a_recreated_or_forked_old_path_is_not_followed(self):
        self.commit({"a/tool.py": BODY, "README.md": "Use a/tool.py.\n"})
        self.mv("a/tool.py", "b/tool.py")
        self.commit({"a/tool.py": BODY.replace("work", "other")})
        self.mv("a/tool.py", "c/tool.py")
        self.assertEqual(self.apply(), [])
        self.assertEqual(self.read("README.md"), "Use a/tool.py.\n")


class Identifiers(RepoCase):
    def test_a_pure_rename_is_rewritten_where_prose_names_it_as_code(self):
        self.commit({"lib.py": "def old_name():\n    return 1\n\n\nX = old_name()\n",
                     "README.md": "Call `old_name()` or `lib.old_name`.\n"
                                  "The old_name idea.\n"})
        self.commit({"lib.py": "def new_name():\n    return 1\n\n\nX = new_name()\n"})
        edits = self.apply()
        self.assertEqual(self.read("README.md"),
                         "Call `new_name()` or `lib.new_name`.\nThe old_name idea.\n")
        self.assertEqual([e["kind"] for e in edits], ["identifier"])

    def test_a_rename_with_a_body_edit_is_not_a_rename(self):
        self.commit({"lib.py": "def old_name():\n    return 1\n",
                     "README.md": "Call `old_name()`.\n"})
        self.commit({"lib.py": "def new_name():\n    return 2\n"})
        self.assertEqual(self.apply(), [])

    def test_an_old_name_still_in_code_is_not_followed(self):
        self.commit({"lib.py": "def old_name():\n    return 1\n",
                     "other.py": "def keep():\n    return 'old_name'\n",
                     "README.md": "Call `old_name()`.\n"})
        self.commit({"lib.py": "def new_name():\n    return 1\n"})
        self.assertEqual(self.apply(), [])


if __name__ == "__main__":
    unittest.main()
