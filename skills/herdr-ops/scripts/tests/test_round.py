"""Exercise the whole round CLI on sacrificial git lanes and fake herdr."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import round as Q

import codex_client
from tests import fake_herdr as F


class RoundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ho-round-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "core.hooksPath=/dev/null", "commit", "-q", "--allow-empty", "-m", "Base")
        self.base = self.git("rev-parse", "HEAD")
        self.lane = (self.root / "lane").resolve()
        self.git("worktree", "add", "-q", "-b", "lane", str(self.lane))
        self.task = self.root / "task.txt"
        self.task.write_text("Fix the assigned behavior. Check unit tests.\n")
        self.run_dir = self.root / "rounds"

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def fake(self, verdict="ok", finding=None, question=None, reviewer_question=None):
        review = f"verdict: {verdict}\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n"
        if finding:
            review += finding + "\n"
        entries = [{"match": ["status", "--json"], "stdout": json.dumps(F.STATUS_OK)}]
        for index, role in enumerate(("w", "r"), 1):
            pane, tab = f"w8T:p{index+10}", f"w8T:t{index+10}"
            prompt = {"match": ["agent", "prompt", pane], "stdout": F.agent_info("idle")}
            q = question if role == "w" else reviewer_question
            prompt.update({"append_status": q} if q else {"publish_report": "writer done\n" if role == "w" else review})
            entries.extend([
                {"match": ["tab", "create"], "stdout": F.tab_create(tab, pane)},
                {"match": ["agent", "start"], "stdout": F.agent_start()},
                {"match": ["agent", "get", pane], "stdout": F.agent_info("idle"), "count": -1},
                prompt,
                {"match": ["agent", "wait", pane], "stdout": F.agent_info("working")},
            ])
        entries.extend([
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:t11", "w8T:t12", "w8T:tOther"])},
            {"match": ["tab", "close"], "stdout": F.TAB_CLOSE_OK, "count": -1},
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tOther"])},
        ])
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        codex = Path(fake.dir) / "codex"
        codex.write_text(f"#!/bin/sh\necho 'codex-cli {codex_client.TESTED_VERSION}'\n")
        codex.chmod(0o755)
        server = F.PingServer(F.PING_OK)
        self.addCleanup(server.close)
        fake.pin_socket = server.path
        return fake

    def run_round(self, fake, *extra):
        code, out, stdout, stderr = F.run("round.py", ["--lane", "lane", "--worktree", str(self.lane),
            "--branch", "lane", "--base", self.base, "--unit", "d-test", "--row", "todo-test",
            "--task-file", str(self.task), "--round-dir", str(self.run_dir), *extra],
            fake.env(TMPDIR=str(self.root), CODEX_OPS_STATE=str(self.root / "codex-state"),
                     HERDR_SOCKET_PATH=fake.pin_socket))
        self.assertIsNotNone(out, stderr)
        self.assertLessEqual(len(stdout.encode()), 1024)
        if out.get("detail_path"):
            out = json.loads(Path(out["detail_path"]).read_text())
        return code, out

    def record(self, number):
        return json.loads((self.run_dir / f"round-{number}.json").read_text())

    def test_ok_round_and_opposite_reviewer(self):
        fake = self.fake()
        code, out = self.run_round(fake)
        self.assertEqual(code, 0, out)
        record = self.record(1)
        self.assertEqual(record["verdict"], "ok")
        brief = Path(record["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertNotIn("Earlier findings (id and text):", brief)
        self.assertNotIn("same_theme_as", brief)
        self.assertEqual(out["result"], record)
        self.assertEqual(record["writer"]["model"], codex_client.MODEL)
        self.assertEqual([record[r]["kind"] for r in ("writer", "reviewer")], ["codex", "claude"])
        calls = fake.calls()
        starts = [c for c in calls if c[:2] == ["agent", "start"]]
        self.assertEqual([s[s.index("--kind") + 1] for s in starts], ["codex", "claude"])
        tabs = [c for c in calls if c[:2] == ["tab", "create"]]
        self.assertTrue(all(c[c.index("--cwd") + 1] == str(self.lane) for c in tabs))
        self.assertEqual([c[-1] for c in calls if c[:2] == ["tab", "close"]], ["w8T:t11", "w8T:t12"])
        self.assertTrue(self.lane.exists())
        ledger = json.loads(Path(record["paths"]["ledger"]).read_text())
        self.assertEqual([e["write"] for e in ledger["created"]], [True, False])
        events = [json.loads(line) for line in (Path(record["paths"]["directory"]) / "events.jsonl").read_text().splitlines()]
        self.assertEqual(len([e for e in events if e["kind"] == "result"]), 2)

    def test_changes_then_revision_task_fresh_attempts_and_prior(self):
        finding = "- [minor] src/a.py:12 Handle empty input."
        code, out = self.run_round(self.fake("changes-needed", finding))
        self.assertEqual(code, 10, out)
        code, out = self.run_round(self.fake("changes-needed", "- [minor] src/a.py:12 Handle another input."))
        self.assertEqual(code, 10, out)
        one, two = self.record(1), self.record(2)
        self.assertEqual(one["findings"][0]["prior"], [])
        self.assertEqual(two["findings"][0]["prior"], ["1:1"])
        brief = Path(two["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertIn("Earlier findings (id and text):", brief)
        self.assertIn('"id": "1:1"', brief)
        self.assertIn("same_theme_as", brief)
        task = Path(two["paths"]["task"]).read_text()
        self.assertIn(finding, task)
        for role in ("writer", "reviewer"):
            self.assertNotEqual(one[role]["attempt_id"], two[role]["attempt_id"])
            self.assertNotEqual(one[role]["report"], two[role]["report"])
            self.assertIn(task, Path(two[role]["report"]).parent.joinpath("brief.txt").read_text())
        code, out = self.run_round(self.fake("blocking", "- [blocking] src/a.py:12 Still broken."))
        self.assertEqual(code, 11, out)
        self.assertEqual(self.record(3)["findings"][0]["prior"], ["1:1", "2:1"])

    def test_claude_writer_codex_reviewer_and_no_same_family_flag(self):
        code, out = self.run_round(self.fake(), "--writer-kind", "claude")
        self.assertEqual(code, 0, out)
        record = self.record(1)
        self.assertEqual([record[r]["kind"] for r in ("writer", "reviewer")], ["claude", "codex"])
        self.assertEqual(record["reviewer"]["model"], codex_client.MODEL)

    def test_question_surfaces_without_reviewer_or_cleanup_or_answer(self):
        for question in ("needs-decision: [key=scope] Which scope?", "blocked: Missing input"):
            with self.subTest(question=question):
                self.run_dir = self.root / question.split(":")[0]
                fake = self.fake(question=question)
                code, out = self.run_round(fake)
                self.assertEqual(code, 12, out)
                self.assertEqual(out["error"]["code"], "needs_decision" if question.startswith("needs") else "worker_blocked")
                self.assertEqual(self.record(1)["exit_code"], 12)
                self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "prompt"]]), 1)
                self.assertFalse(any(c[:2] == ["tab", "close"] for c in fake.calls()))
                code, out = self.run_round(fake)
                self.assertEqual((code, out["error"]["code"]), (2, "round_incomplete"))

    def test_reviewer_question_and_malformed_review(self):
        fake = self.fake(reviewer_question="needs-decision: Which check?")
        code, out = self.run_round(fake)
        self.assertEqual(code, 12, out)
        self.assertFalse(any(c[:2] == ["tab", "close"] for c in fake.calls()))
        self.run_dir = self.root / "malformed"
        code, out = self.run_round(self.fake(verdict="invalid"))
        self.assertEqual((code, out["error"]["code"]), (2, "review_malformed"))

    def test_reviewer_kind_flag_is_refused_with_json_exit_two(self):
        fake = self.fake()
        code, out = self.run_round(fake, "--reviewer-kind", "codex")
        self.assertEqual((code, out["error"]["code"]), (2, "round_usage"))
        self.assertTrue(out["error"]["next"])
        self.assertEqual(fake.calls(), [])

    def test_branch_refusal_before_any_spawn(self):
        fake = self.fake()
        code, out = self.run_round(fake, "--branch", "wrong")
        self.assertEqual((code, out["error"]["code"]), (2, "branch_mismatch"))
        self.assertEqual(fake.calls(), [])

    def test_resume_question_reuses_attempt_and_retains_chain(self):
        for role in ("writer", "reviewer"):
            with self.subTest(role=role):
                self.run_dir = self.root / role
                options = {"question" if role == "writer" else "reviewer_question": "needs-decision: [key=scope] Which scope?"}
                fake = self.fake("changes-needed", "- [minor] a.py:1 Fix empty input.", **options)
                code, out = self.run_round(fake)
                self.assertEqual(code, 12, out)
                before = self.record(1)
                if role == "reviewer":
                    # The first implementation's paused records had no cutoff or registry.
                    before.pop("wait_seq")
                    before["writer"].pop("last_seq")
                    Path(before["paths"].pop("prior_findings")).unlink()
                    (self.run_dir / "round-1.json").write_text(json.dumps(before))
                code, out = self.run_round(fake, "--resume")
                self.assertEqual(code, 12, out)  # unresolved question cannot be silently skipped
                error = out["error"]
                question = error["questions"][0]
                entry = before[role]
                entries = json.loads(Path(fake.script).read_text())
                entries += [
                    {"match": ["agent", "prompt", entry["pane_id"]], "stdout": F.agent_info("idle")},
                    {"match": ["agent", "wait", entry["pane_id"]], "stdout": F.agent_info("working")},
                ]
                Path(fake.script).write_text(json.dumps(entries))
                code, answer, _, _ = F.run("deliver.py", ["--target", entry["pane_id"],
                    "--created-file", before["paths"]["ledger"], "--attempt-id", entry["attempt_id"],
                    "--text", "Use the original scope.", "--resolve-key", question["question_key"]], fake.env())
                self.assertEqual(code, 0, answer)
                report = Path(entry["report"])
                tmp = Path(str(report) + ".tmp")
                tmp.write_text("writer done" if role == "writer" else
                    "verdict: changes-needed\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n- [minor] a.py:1 Fix empty input.\n")
                tmp.replace(report)
                if role == "reviewer":
                    # A caller can have already observed the result before resuming.
                    code, seen, _, _ = F.run("wait_any.py", ["--created-file",
                        before["paths"]["ledger"]], fake.env())
                    self.assertEqual(code, 0, seen)
                code, out = self.run_round(fake, "--resume")
                self.assertEqual(code, 10, out)
                after = self.record(1)
                self.assertEqual(after[role]["attempt_id"], entry["attempt_id"])
                self.assertEqual(after[role]["report"], entry["report"])
                self.assertEqual(after["stage"], "complete")
                self.assertNotIn("error", after)
                self.assertFalse((self.run_dir / "round-2.json").exists())
                starts = [c for c in fake.calls() if c[:2] == ["agent", "start"]]
                self.assertEqual(len(starts), 2)
                code, out = self.run_round(self.fake())
                self.assertEqual(code, 0, out)
                self.assertIn("Fix empty input", Path(self.record(2)["paths"]["task"]).read_text())

    def test_malformed_legacy_history_is_json_refusal_before_spawn(self):
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Fix input."))
        self.assertEqual(code, 10, out)
        record = self.record(1)
        for findings in ([{"finding": "not a location", "prior": []}], ["not a location"]):
            record["findings"] = findings
            (self.run_dir / "round-1.json").write_text(json.dumps(record))
            fake = self.fake()
            code, out = self.run_round(fake)
            self.assertEqual((code, out["error"]["code"]), (2, "round_history"))
            self.assertIn("next", out["error"])
            self.assertEqual(fake.calls(), [])

    def test_reviewer_wait_uses_writer_cutoff_and_ignores_writer_terminal_event(self):
        ledger = self.root / "ledger.json"
        ledger.write_text(json.dumps({"run_id": "test", "created": []}))
        batch = {"last_seq": 12, "events": [
            {"kind": "failed", "attempt_id": "writer", "payload": {}},
            {"kind": "result", "attempt_id": "reviewer", "payload": {}}]}
        with patch.object(Q, "call", return_value=batch) as call:
            seq = Q.wait({"attempt_id": "reviewer"}, ledger, 9)
        self.assertEqual(seq, 12)
        self.assertEqual(call.call_args.args, ("wait_any.py", "--created-file", ledger, "--after-seq", 9))

    def test_semantic_repeat_at_different_location_and_all_earlier_ids(self):
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Fix empty input."))
        self.assertEqual(code, 10, out)
        code, out = self.run_round(self.fake("changes-needed", "- [minor] b.py:9 Empty input remains broken. same_theme_as: 1:1"))
        self.assertEqual(code, 10, out)
        two = self.record(2)
        self.assertEqual(two["findings"][0]["same_theme_as"], "1:1")
        self.assertEqual(two["findings"][0]["prior"], [])
        self.assertEqual(out["result"]["repeats"], 1)
        code, out = self.run_round(self.fake("ok", "- [minor] c.py:2 Empty input again. same_theme_as: 1:1"))
        self.assertEqual(code, 0, out)  # repeat count never decides an exit code
        three = self.record(3)
        brief = Path(three["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertIn('"id": "1:1"', brief)
        self.assertIn('"id": "2:1"', brief)
        self.assertIn("different paths or lines", brief)
        self.assertEqual(three["repeats"], 1)
        self.assertGreater(two["reviewer"]["last_seq"], two["writer"]["last_seq"])
        self.assertEqual(two["reviewer"]["last_seq"], two["wait_seq"])

    def test_unknown_repeat_id_refused(self):
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Fix input. same_theme_as: 9:1"))
        self.assertEqual((code, out["error"]["code"]), (2, "review_malformed"))

    def test_resume_blocked_delivery_sends_saved_task_and_finishes(self):
        for role, pane in (("writer", "w8T:p11"), ("reviewer", "w8T:p12")):
            with self.subTest(role=role):
                self.run_dir = self.root / ("delivery-" + role)
                fake = self.fake()
                entries = json.loads(Path(fake.script).read_text())
                entries.insert(0, {"match": ["agent", "get", pane], "stdout": F.agent_info("blocked")})
                Path(fake.script).write_text(json.dumps(entries))
                code, out = self.run_round(fake)
                self.assertEqual((code, out["error"]["code"]), (12, "worker_blocked"))
                before = self.record(1)
                self.assertEqual(before["stage"], "deliver_" + role)
                self.assertFalse(any(c[:3] == ["agent", "prompt", pane] for c in fake.calls()))
                self.assertFalse(Path(before[role]["report"]).exists())
                code, out = self.run_round(fake, "--resume")
                self.assertEqual(code, 0, out)
                after = self.record(1)
                self.assertEqual(after["stage"], "complete")
                self.assertEqual(after[role]["attempt_id"], before[role]["attempt_id"])
                self.assertEqual(after[role]["pane_id"], before[role]["pane_id"])
                self.assertEqual(after[role]["report"], before[role]["report"])
                prompts = [c for c in fake.calls() if c[:3] == ["agent", "prompt", pane]]
                self.assertEqual(len(prompts), 1)
                self.assertIn(self.task.read_text(), prompts[0][-1])
                self.assertIn(before[role]["attempt_id"], prompts[0][-1])
                self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "start"]]), 2)
