import os
import json
from pathlib import Path
from unittest.mock import patch
from tests import fake_herdr as F
import subprocess
import sys
import shutil
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import smoke_live as S  # noqa: E402
from spawn import NAME_RE  # noqa: E402
from tests.inproc import process_level  # noqa: E402


def git(cwd, *argv):
    return subprocess.run(["git", "-C", cwd, *argv], capture_output=True, text=True, check=True).stdout.strip()


class CheckWriterTests(unittest.TestCase):
    """The writer stage's verdict over a real scratch repository, no herdr."""

    def setUp(self):
        scratch = tempfile.mkdtemp(prefix="ho-smoke-")
        self.addCleanup(shutil.rmtree, scratch, True)
        self.repo = S.make_repo(os.path.join(scratch, "repo"))
        self.head = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "branch", "deleg/w-1")
        self.wt = tempfile.mkdtemp(prefix="ho-wt-") + "/wt"
        self.addCleanup(shutil.rmtree, os.path.dirname(self.wt), True)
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
    def test_trust_setup_names_are_valid_and_unique_with_uppercase_temp_suffixes(self):
        args = S.argparse.Namespace(kind="claude", model=None, effort=None)
        with patch.object(S.tempfile, "mkdtemp", side_effect=["/out/trust-setup-AbCd1234", "/out/trust-setup-XyZ_5678"]), \
                patch.object(S, "step", return_value={"exit": 0, "stdout": {"result": {}}}) as step, \
                patch.object(S.C, "load_ledger", return_value={}), \
                patch.object(S.C, "emit_result"):
            S.trust_setup("/out", "/repo", args)
            S.trust_setup("/out", "/repo", args)
        names = []
        for call in step.call_args_list:
            spawn_args = call.args[2]
            name = spawn_args[spawn_args.index("--name") + 1]
            self.assertTrue(name.startswith("hotrust"))
            self.assertIsNotNone(NAME_RE.fullmatch(name), name)
            names.append(name)
        self.assertNotEqual(*names)

    @process_level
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


class FixedSmokeRepoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ho-fixed-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def run_fake(self, entries, args, **env):
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        server = F.PingServer(F.PING_OK)
        self.addCleanup(server.close)
        result = F.run("smoke_live.py", ["--out", str(self.base / "out"), *args],
                       fake.env(HERDR_OPS_LIVE="1", HERDR_SOCKET_PATH=server.path,
                                HOME=str(self.base), **env))
        return result, fake

    def setup_entries(self, blocked=False):
        return [
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start"],
             "stdout": F.err("agent_not_ready", "blocked during startup") if blocked else F.agent_start(),
             "exit": 1 if blocked else 0},
        ]

    def test_default_created_once_and_reused(self):
        repo = self.base / ".local/state/herdr-ops/smoke-repo"
        for i in range(2):
            (code, out, _, _), fake = self.run_fake(self.setup_entries(), ["--trust-setup"])
            self.assertEqual(code, 0, out)
            self.assertEqual(out["result"]["repo"], str(repo))
            head = git(str(repo), "rev-parse", "HEAD")
            if i == 0:
                before = head
                (repo / "data/input.txt").write_text("retained input\n")
            else:
                self.assertEqual(head, before)
                self.assertEqual((repo / "data/input.txt").read_text(), "retained input\n")
            self.assertEqual(git(str(repo), "rev-list", "--count", "HEAD"), "1")
            self.assertIn(S.REPO_MARKER, git(str(repo), "ls-tree", "--name-only", "HEAD"))
            self.assertEqual(git(str(repo), "status", "--porcelain"), "")

    def test_env_override_and_flag_wins(self):
        for flag in (False, True):
            with self.subTest(flag=flag):
                env_repo = self.base / ("env-flag" if flag else "env")
                flag_repo = self.base / "flag"
                args = ["--trust-setup"] + (["--repo", str(flag_repo)] if flag else [])
                (code, out, _, _), _ = self.run_fake(self.setup_entries(), args,
                                                   HERDR_OPS_SMOKE_REPO=str(env_repo))
                self.assertEqual(code, 0, out)
                self.assertEqual(out["result"]["repo"], str(flag_repo if flag else env_repo))
                if flag:
                    self.assertFalse(env_repo.exists())

    def test_refuses_unmarked_git_root_without_touching_it(self):
        repo = self.base / "unmarked"
        repo.mkdir()
        git(str(repo), "init", "-q", "-b", "main")
        sentinel = repo / "keep.txt"
        sentinel.write_text("keep\n")
        before = git(str(repo), "status", "--porcelain")
        (code, out, _, _), fake = self.run_fake([], ["--write", "--repo", str(repo)])
        self.assertEqual(code, 2, out)
        self.assertEqual(out["error"]["code"], "smoke_repo_refused")
        self.assertEqual(fake.calls(), [])
        self.assertEqual(sentinel.read_text(), "keep\n")
        self.assertEqual(git(str(repo), "status", "--porcelain"), before)
        self.assertFalse((self.base / "out").exists())

    def test_refuses_non_git_path(self):
        repo = self.base / "plain-file"
        repo.write_text("keep")
        (code, out, _, _), fake = self.run_fake([], ["--trust-setup", "--repo", str(repo)])
        self.assertEqual(code, 2, out)
        self.assertEqual(repo.read_text(), "keep")
        self.assertEqual(fake.calls(), [])

    def test_refuses_leftover_branches_and_names_them(self):
        repo = S.make_repo(str(self.base / "repo"))
        for name in ("deleg/left-1", "deleg/left-2"):
            git(repo, "branch", name)
        (code, out, _, _), fake = self.run_fake([], ["--write", "--repo", repo])
        self.assertEqual(code, 2, out)
        for name in ("deleg/left-1", "deleg/left-2"):
            self.assertIn(name, out["error"]["message"])
            self.assertIn(name, git(repo, "branch", "--list"))
        self.assertEqual(fake.calls(), [])

    def test_refuses_repo_inside_output_before_cleanup(self):
        repo = S.make_repo(str(self.base / "out/run-1"))
        head = git(repo, "rev-parse", "HEAD")
        (code, out, _, _), fake = self.run_fake([], ["--write", "--repo", repo])
        self.assertEqual(code, 2, out)
        self.assertIn("must not overlap", out["error"]["message"])
        self.assertEqual(git(repo, "rev-parse", "HEAD"), head)
        self.assertEqual(fake.calls(), [])

    def test_requires_clean_main(self):
        for state in ("dirty", "other", "detached"):
            with self.subTest(state=state):
                repo = S.make_repo(str(self.base / state))
                if state == "dirty":
                    (Path(repo) / "stray").write_text("keep")
                elif state == "other":
                    git(repo, "checkout", "-qb", "other")
                else:
                    git(repo, "checkout", "-q", "--detach")
                before = git(repo, "status", "--porcelain")
                (code, out, _, _), fake = self.run_fake([], ["--write", "--repo", repo])
                self.assertEqual(code, 2, out)
                self.assertEqual(git(repo, "status", "--porcelain"), before)
                self.assertEqual(fake.calls(), [])

    def test_requires_root_even_with_nested_marker(self):
        repo = Path(S.make_repo(str(self.base / "repo")))
        nested = repo / "data"
        (nested / S.REPO_MARKER).write_text("marker")
        (code, out, _, _), fake = self.run_fake([], ["--write", "--repo", str(nested)])
        self.assertEqual(code, 2, out)
        self.assertEqual(fake.calls(), [])

    @process_level
    def test_trust_setup_leaves_one_reader_and_never_sends_keys(self):
        for blocked in (False, True):
            with self.subTest(blocked=blocked):
                (code, out, stdout, _), fake = self.run_fake(self.setup_entries(blocked),
                                                           ["--trust-setup", "--kind", "claude"])
                self.assertEqual(code, 0, out)
                self.assertEqual(len(stdout.splitlines()), 1)
                result = out["result"]
                self.assertEqual(result["tab_id"], "w8T:tR")
                ledger = json.loads(Path(result["created_file"]).read_text())
                self.assertEqual(len(ledger["created"]), 1)
                self.assertFalse(ledger["created"][0]["write"])
                self.assertNotIn("cleaned_at", ledger)
                self.assertIn("the owner answers the folder-trust dialog in this pane, then runs cleanup.py --created-file ", result["instruction"])
                calls = fake.calls()
                self.assertEqual([c[:2] for c in calls], [["tab", "create"], ["agent", "start"]])
                create = calls[0]
                self.assertEqual(create[create.index("--cwd") + 1], result["repo"])
                self.assertFalse(list(Path(result["created_file"]).parent.glob("brief*")))

    def test_trust_setup_requires_live_opt_in(self):
        fake = F.FakeHerdr([])
        self.addCleanup(fake.close)
        code, out, _, _ = F.run("smoke_live.py", ["--out", str(self.base / "out"), "--trust-setup"],
                               fake.env(HERDR_OPS_LIVE=None, HOME=str(self.base)))
        self.assertEqual(code, 2, out)
        self.assertEqual(out["error"]["code"], "not_live")
        self.assertEqual(fake.calls(), [])
        self.assertFalse((self.base / ".local").exists())

    def test_writer_startup_blocks_report_trust_and_clean_up(self):
        # spawn.py leaves the agent unstarted and deliver launches it with the
        # brief (d-ah-20261009-190153): a startup block shows as herdr's view
        # of the launched agent, before the brief's turn or right after it.
        for stage in ("launch", "after_launch"):
            with self.subTest(stage=stage):
                entries = [{"match": ["status", "--json"], "stdout": json.dumps(F.STATUS_OK)},
                           {"match": ["tab", "create"], "stdout": F.tab_create()}]
                if stage == "after_launch":
                    entries.append({"match": ["agent", "get", "w8T:pV"], "stdout": F.agent_info("unknown")})
                entries += [
                    {"match": ["agent", "get", "w8T:pV"], "stdout": F.agent_info("blocked")},
                    {"match": ["agent", "explain"], "stdout": F.ok({})},
                    {"match": ["agent", "read"], "stdout": "trust dialog", "count": 2},
                ]
                entries += [
                    {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tR"])},
                    {"match": ["tab", "close", "w8T:tR"], "stdout": F.TAB_CLOSE_OK},
                    {"match": ["tab", "list"], "stdout": F.tab_list([]), "count": -1},
                ]
                repo = str(self.base / stage)
                (code, out, _, _), fake = self.run_fake(entries, ["--write", "--repo", repo, "--runs", "1"])
                self.assertEqual(code, 1, out)
                summary = json.loads((self.base / "out/summary.json").read_text())
                self.assertEqual(summary["trust_needed"], {"repo": repo, "kind": "claude"})
                ledger = json.loads((self.base / "out/run-1/ledger.json").read_text())
                self.assertIn("cleaned_at", ledger)
                self.assertEqual(git(repo, "branch", "--list", "deleg/*"), "")
                self.assertEqual(git(repo, "status", "--porcelain"), "")
                self.assertIn(["tab", "close", "w8T:tR"], fake.calls())
                self.assertFalse(any(c[:2] in (["pane", "send-keys"], ["agent", "prompt"]) for c in fake.calls()))
