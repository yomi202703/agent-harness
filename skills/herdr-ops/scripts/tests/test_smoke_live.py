import os
import json
from pathlib import Path
from unittest.mock import patch
from tests import fake_herdr as F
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


class SmokeDiagnosticsTests(unittest.TestCase):
    def test_blocked_diagnostics_include_visible_when_recent_refused(self):
        fake = F.FakeHerdr([
            {"match": ["agent", "explain"], "stdout": F.ok({"reason": "approval"})},
            {"match": ["agent", "read", "w1", "--source", "recent"],
             "stderr": F.err("agent_not_idle"), "exit": 1},
            {"match": ["agent", "read", "w1", "--source", "visible"], "stdout": "Approval screen"},
        ])
        self.addCleanup(fake.close)
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, fake.env()), \
                patch.object(S.C, "HERDR_BIN", fake.env()["HERDR_BIN_PATH"]):
            S.save_diagnostics(directory, "w1", "blocked.txt")
            body = (Path(directory) / "blocked.txt").read_text()
            self.assertIn("agent_not_idle", body)
            self.assertIn("Approval screen", body)
            self.assertIn("--source visible", body)

    def test_step_sets_trace_for_deliver_and_pin_check(self):
        fake = F.FakeHerdr([
            {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "wait"], "stdout": F.agent_info("done")},
            {"match": ["status", "--json"], "stderr": F.err("offline"), "exit": 1},
        ])
        self.addCleanup(fake.close)
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, fake.env(HERDR_OPS_TRACE="/unused/trace")):
            rec = S.step(directory, "deliver", ["--target", "w1", "--text", "hello"])
            self.assertEqual(rec["exit"], 0, rec)
            S.step(directory, "pin_check", [])
            rows = [json.loads(x) for x in (Path(directory) / "trace.jsonl").read_text().splitlines()]
            self.assertTrue({"deliver", "pin_check"} <= {row["script"] for row in rows})

    def test_smoke_reads_full_overflow_record(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "detail.json"
            full = {"id": "herdr-ops:spawn", "result": {"writer": {"linked": ["data"] * 100}}}
            path.write_text(json.dumps(full))
            self.assertEqual(S.result_of({"stdout": {"detail_path": str(path), "result": {}}}), full["result"])

    def test_smoke_defaults_and_optional_model_forwarding(self):
        for extra, expected_model in (([], None), (["--model", "caller-model"], "caller-model")):
            with self.subTest(model=expected_model), tempfile.TemporaryDirectory() as directory:
                calls = []
                def step(run_dir, script, args, record_as=None):
                    calls.append((script, args))
                    if script == "wait_report":
                        report = args[args.index("--report") + 1]
                        Path(report).write_text("HOSMOKE_1_OK w8T:pV\n")
                    return {"exit": 0, "stdout": {"result": {"attempts": 1, "wait_s": 0}}}
                with patch.dict(os.environ, {"HERDR_ENV": "1", "HERDR_WORKSPACE_ID": "w8T", "HERDR_TAB_ID": "w8T:t1", "HERDR_OPS_LIVE": "1"}), \
                        patch.object(S, "step", side_effect=step), \
                        patch.object(S.C, "run_herdr", return_value={"json": {"result": {"tabs": []}}}), \
                        patch.object(S.C, "emit_result") as emit:
                    S.main(["--out", directory, "--runs", "1", *extra])
                spawn = next(args for script, args in calls if script == "spawn")
                self.assertEqual(spawn[spawn.index("--kind") + 1], "claude")
                if expected_model:
                    self.assertEqual(spawn[spawn.index("--model") + 1], expected_model)
                else:
                    self.assertNotIn("--model", spawn)
                self.assertEqual(emit.call_args.args[1]["model"], expected_model)
