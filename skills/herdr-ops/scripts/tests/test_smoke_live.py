import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import smoke_live as S  # noqa: E402


def git(cwd, *argv):
    return subprocess.run(["git", "-C", cwd, *argv], capture_output=True, text=True, check=True).stdout.strip()


class CheckWriterTests(unittest.TestCase):
    """The writer stage's verdict over a real scratch repository, no herdr."""

    def setUp(self):
        self.repo = S.make_repo(os.path.join(tempfile.mkdtemp(prefix="ho-smoke-"), "repo"))
        self.head = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "branch", "deleg/w-1")
        self.wt = tempfile.mkdtemp(prefix="ho-wt-") + "/wt"
        git(self.repo, "worktree", "add", "-q", self.wt, "deleg/w-1")
        self.spawned = {"writer": {"linked": ["data/input.txt"], "branch": "deleg/w-1"}}

    def commit(self, body):
        with open(os.path.join(self.wt, "smoke-1.txt"), "w", encoding="utf-8") as fh:
            fh.write(body)
        git(self.wt, "add", "smoke-1.txt")
        git(self.wt, "-c", "user.name=t", "-c", "user.email=t@users.noreply.github.com", "commit", "-q", "-m", "smoke 1")

    def cleaned(self, commits, uncommitted=()):
        return {"writers": [{"branch": "deleg/w-1", "commits": commits, "uncommitted": list(uncommitted)}]}

    def test_base_repo_ignores_data(self):
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertTrue(os.path.isfile(os.path.join(self.repo, "data", "input.txt")))

    def test_committed_input_passes(self):
        self.commit(S.SMOKE_INPUT + "\n")
        self.assertEqual(S.check_writer(self.repo, 1, self.head, self.spawned, self.cleaned(1)), [])

    def test_no_commit_fails(self):
        problems = S.check_writer(self.repo, 1, self.head, self.spawned, self.cleaned(0))
        self.assertTrue(any("no commit" in p for p in problems))
        self.assertTrue(any("does not carry" in p for p in problems))

    def test_wrong_content_and_missing_link_fail(self):
        self.commit("something else\n")
        spawned = {"writer": {"linked": []}}
        problems = S.check_writer(self.repo, 1, self.head, spawned, self.cleaned(1))
        self.assertTrue(any("data not linked" in p for p in problems))
        self.assertTrue(any("does not carry" in p for p in problems))

    def test_main_tree_touched_fails(self):
        self.commit(S.SMOKE_INPUT + "\n")
        with open(os.path.join(self.repo, "stray.txt"), "w", encoding="utf-8") as fh:
            fh.write("x")
        problems = S.check_writer(self.repo, 1, self.head, self.spawned, self.cleaned(1, ["?? x"]))
        self.assertTrue(any("main tree dirty" in p for p in problems))
        self.assertTrue(any("uncommitted in worktree" in p for p in problems))


if __name__ == "__main__":
    unittest.main()
