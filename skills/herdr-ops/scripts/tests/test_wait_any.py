"""Run waiter recovery and interleavings, using fake herdr only."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import _run_state as R
import wait_any as A
from tests import fake_herdr as F


def launch_fault(script, args, fake, setup):
    """Inject a fault in a child CLI while keeping real calls on fake herdr."""
    launcher = "import sys, os\nsys.path.insert(0,sys.argv[1])\nimport " + script + " as cli\n" + setup + "\ncli.main(sys.argv[2:])\n"
    proc = subprocess.run([sys.executable, "-c", launcher, str(F.SCRIPTS), *map(str, args)],
                          env=fake.env(), capture_output=True, text=True)
    if not proc.stdout:
        raise AssertionError(proc.stderr)
    out = json.loads(proc.stdout)
    if out.get("detail_path"):
        out = json.loads(Path(out["detail_path"]).read_text())
    return proc.returncode, out, proc.stderr


class RunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ho-multi-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ledger_path = self.root / "ledger.json"
        self.entries = []
        self.worker("w1")
        self.fake = F.FakeHerdr([{"match": ["agent", "get"], "stdout": F.agent_info("working"), "count": -1}])
        self.addCleanup(self.fake.close)

    def worker(self, name):
        report = self.root / f"{name}-attempt" / "report.md"
        report.parent.mkdir(exist_ok=True)
        entry = {"name": name, "worker_id": name, "attempt_id": name + "-a", "run_id": "r",
                 "pane_id": name + "-pane", "tab_id": name + "-tab", "report": str(report),
                 "status_file": str(report) + ".status", "started": True}
        self.entries.append(entry)
        self.save_ledger()
        return entry

    def save_ledger(self, **extra):
        self.ledger = {"run_id": "r", "created": self.entries, **extra}
        self.ledger_path.write_text(json.dumps(self.ledger))

    def status(self, line, worker=0):
        with Path(self.entries[worker]["status_file"]).open("a") as fh:
            fh.write(line + "\n")

    def report(self, worker=0):
        path = Path(self.entries[worker]["report"])
        path.with_suffix(".md.tmp").write_text("done\n")
        path.with_suffix(".md.tmp").replace(path)

    def run_cli(self, script, args, fake=None):
        code, out, stdout, stderr = F.run(script, args, (fake or self.fake).env())
        self.assertEqual(code, 0, (out, stderr))
        self.assertLessEqual(len(stdout.encode()), 1024)
        pointer = out.get("detail_path") or out.get("result", {}).get("detail_path")
        if pointer:
            out = json.loads(Path(pointer).read_text())
        return out["result"]

    def wait(self, *extra):
        return self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path),
            "--timeout-ms", "120", "--poll-ms", "10", *map(str, extra)])

    def ack(self, seq):
        return self.wait("--ack-through", seq)

    def pending(self):
        return self.run_cli("pending.py", ["--created-file", str(self.ledger_path), "--root", str(self.root / "absent")])["runs"][0]

    def state(self):
        return R.read_json(self.root / "wait-state.json")

    def test_pre_lifecycle_started_false_keeps_original_death_reading(self):
        self.entries[0]["started"] = False
        self.save_ledger()
        fake = F.FakeHerdr([{"match": ["agent", "get"], "stdout": F.err("agent_not_found"), "exit": 1}])
        self.addCleanup(fake.close)
        out = self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path)], fake)
        self.assertEqual([e["kind"] for e in out["events"]], ["died"])
        self.assertEqual(out["active_workers"], [])

    def test_abandoned_start_expires_after_created_at(self):
        from datetime import datetime, timezone
        self.entries[0].update(started=False, spawn_state="starting",
            created_at=datetime.fromtimestamp(time.time() - A.START_DEADLINE_S - 1, timezone.utc).isoformat())
        self.save_ledger()
        out = self.wait()
        self.assertEqual([e["kind"] for e in out["events"]], ["failed"])
        self.assertEqual(out["active_workers"], [])
        self.assertEqual(self.fake.calls(), [])

    def test_starting_not_found_then_running_report(self):
        self.entries = []
        self.save_ledger()
        fake = F.FakeHerdr([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start"], "stdout": F.agent_start("w2"), "sleep": 2},
            {"match": ["agent", "get"], "stdout": F.err("agent_not_found"), "exit": 1},
            {"match": ["agent", "get"], "stdout": F.agent_info("working"), "count": -1},
        ])
        self.addCleanup(fake.close)
        report = self.root / "new-report.md"
        proc = subprocess.Popen([sys.executable, str(F.SCRIPTS / "spawn.py"), "--name", "w2",
            "--created-file", str(self.ledger_path), "--cwd", str(self.root), "--report", str(report)],
            env=fake.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                ledger = json.loads(self.ledger_path.read_text())
                if ledger["created"]:
                    break
                time.sleep(0.01)
            self.assertEqual(ledger["created"][0]["spawn_state"], "starting")
            first = self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path),
                "--timeout-ms", "0"], fake)
            self.assertEqual(first["events"], [])
            self.assertEqual(first["active_workers"], ["w2"])
            stdout, stderr = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, 0, (stdout, stderr))
            self.assertEqual(json.loads(self.ledger_path.read_text())["created"][0]["spawn_state"], "running")
            report.with_suffix(".tmp").write_text("done\n")
            report.with_suffix(".tmp").replace(report)
            final = self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path)], fake)
            self.assertEqual([e["kind"] for e in final["events"]], ["result"])
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.communicate()

    def test_running_agent_disappears(self):
        self.entries[0]["spawn_state"] = "running"
        self.save_ledger()
        fake = F.FakeHerdr([
            {"match": ["agent", "get"], "stdout": F.agent_info("working")},
            {"match": ["agent", "get"], "stdout": F.err("agent_not_found"), "exit": 1},
        ])
        self.addCleanup(fake.close)
        result = self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path),
            "--poll-ms", "10", "--timeout-ms", "2000"], fake)
        self.assertEqual([e["kind"] for e in result["events"]], ["died"])

    def test_failed_spawn_emits_once_and_completes(self):
        self.entries[0].update(started=False, spawn_state="failed")
        self.save_ledger()
        result = self.wait()
        self.assertEqual([e["kind"] for e in result["events"]], ["failed"])
        self.ack(result["last_seq"])
        self.assertEqual(self.wait()["kind"], "run_complete")
        self.assertEqual(self.fake.calls(), [])

    def test_legacy_second_ledger_refuses_without_recovering_journal(self):
        self.status("needs-decision: [key=choice] choose")
        self.wait()
        state = self.state()
        R.atomic_json(self.root / "wait-journal.json", {"state": state, "events": []})
        other = self.root / "reviewer-ledger.json"
        other.write_text(json.dumps({"run_id": "review", "created": []}))
        paths = [self.root / name for name in ("wait-state.json", "events.jsonl", "wait-journal.json")]
        before = [p.read_bytes() for p in paths]
        for extra in ([], ["--ack-through", "1"], ["--close-key", "w1-a:choice", "--question-event", "old"]):
            code, out, _, _ = F.run("wait_any.py", ["--created-file", str(other), *extra], self.fake.env())
            self.assertEqual((code, out["error"]["code"]), (2, "run_identity_mismatch"))
            self.assertIn("separate directory", out["error"]["next"])
            self.assertEqual([p.read_bytes() for p in paths], before)
        self.assertEqual(len(self.wait()["events"]), 1)  # rightful owner still replays

    def test_identity_mismatch_is_usage_in_spawn_wait_and_deliver(self):
        R.atomic_json(self.root / "wait-state.json", R.initial_state("r"))
        other = self.root / "other-ledger.json"
        other.write_text(json.dumps({"run_id": "other", "created": self.entries}))
        commands = [
            ("spawn.py", ["--name", "r1"]),
            ("wait_any.py", []),
            ("deliver.py", ["--target", "w1", "--text", "answer", "--resolve-key", "choice"]),
        ]
        saved = (self.root / "wait-state.json").read_bytes()
        for script, args in commands:
            with self.subTest(script=script):
                code, out, _, stderr = F.run(script, ["--created-file", str(other), *args], self.fake.env())
                self.assertEqual((code, out["error"]["code"]), (2, "run_identity_mismatch"), stderr)
                self.assertEqual((self.root / "wait-state.json").read_bytes(), saved)
        self.assertEqual(self.fake.calls(), [])

    def test_missing_corrupt_and_unsupported_state_are_local_failures(self):
        missing = self.root / "missing.json"
        code, out, _, _ = F.run("wait_any.py", ["--created-file", str(missing)], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (1, "ledger_missing"))
        for content in ("broken", json.dumps({**R.initial_state("r"), "version": 2})):
            (self.root / "wait-state.json").write_text(content)
            code, out, _, _ = F.run("wait_any.py", ["--created-file", str(self.ledger_path)], self.fake.env())
            self.assertEqual((code, out["error"]["code"]), (1, "local_state_failed"))
            self.assertNotIn("herdr call failed", out["error"]["next"])
        self.assertEqual(self.fake.calls(), [])

    def test_pane_observation_oserror_is_herdr_error(self):
        # A non-executable fake binary raises PermissionError in subprocess.run.
        os.chmod(self.fake.bin, 0)
        code, out, _, stderr = F.run("wait_any.py", ["--created-file", str(self.ledger_path)], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (1, "error"), stderr)
        self.assertIn("herdr agent get failed", out["error"]["message"])
        self.assertEqual(self.fake.calls(), [])
        self.assertFalse((self.root / "events.jsonl").exists())
        self.assertNotIn("Local run files", out["error"]["next"])

    def test_two_reports_one_batch(self):
        self.worker("w2")
        self.report(0)
        self.report(1)
        result = self.wait()
        self.assertEqual([e["worker"] for e in result["events"]], ["w1", "w2"])
        self.assertEqual([e["kind"] for e in result["events"]], ["result", "result"])
        self.assertEqual([e["seq"] for e in result["events"]], [1, 2])
        self.assertEqual(self.fake.calls(), [])

    def test_event_during_handling_replays_old_and_new_ack_only_old(self):
        self.worker("w2")
        self.status("needs-decision: [key=choice] choose")
        first = self.wait()
        cutoff = first["last_seq"]
        self.report(1)  # arrives while first batch is being handled
        successor = self.wait("--after-seq", cutoff)
        self.assertEqual([e["worker"] for e in successor["events"]], ["w2"])
        replay = self.wait()
        self.assertEqual([e["seq"] for e in replay["events"]], [1, 2])
        self.ack(cutoff)
        self.assertEqual([e["seq"] for e in self.wait()["events"]], [2])
        self.assertEqual(len(self.pending()["open_questions"]), 1)

    def test_compaction_fresh_process_replays_questions_after_ack_and_report(self):
        self.status("needs-decision: [key=choice] choose")
        first = self.wait()
        self.ack(first["last_seq"])
        self.report()
        final = self.wait()  # every call is a new process
        self.assertEqual(final["events"][0]["kind"], "result")
        self.assertEqual(final["open_questions"][0]["key"], "choice")
        replay = self.wait()
        self.assertEqual(final["events"], replay["events"])
        self.ack(final["last_seq"])
        complete = self.wait()
        self.assertEqual(complete["kind"], "run_complete")
        self.assertEqual(len(complete["open_questions"]), 1)
        self.assertEqual(len(self.pending()["open_questions"]), 1)

    def test_acked_open_question_is_immediately_reconciled_without_timeout(self):
        self.status("needs-decision: [key=choice] choose")
        self.wait()
        self.ack(1)
        result = self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path)])
        self.assertEqual(result["kind"], "questions")
        self.assertEqual(result["events"], [])
        self.assertEqual(result["open_questions"][0]["key"], "choice")

    def test_report_precedes_status_and_never_drops_question(self):
        self.status("blocked: [key=db] database")
        self.report()
        result = self.wait()
        self.assertEqual([e["kind"] for e in result["events"]], ["result", "worker_blocked"])
        self.assertEqual(result["open_questions"][0]["key"], "db")

    def test_new_status_precedes_pane_gone(self):
        dead = F.FakeHerdr([{"match": ["agent", "get"], "stdout": F.err("agent_not_found"), "exit": 1, "count": -1}])
        self.addCleanup(dead.close)
        self.status("needs-decision: help")
        result = self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path)], dead)
        self.assertEqual([e["kind"] for e in result["events"]], ["needs_decision"])
        self.assertEqual(dead.calls(), [])
        self.ack(1)
        died = self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path)], dead)
        self.assertEqual(died["events"][0]["kind"], "died")

    def test_stall_nonterminal_once_per_episode_then_report(self):
        done = F.FakeHerdr([{"match": ["agent", "get"], "stdout": F.agent_info("done"), "count": -1}])
        self.addCleanup(done.close)
        args = ["--created-file", str(self.ledger_path), "--grace-ms", "0", "--timeout-ms", "80", "--poll-ms", "10"]
        stalled = self.run_cli("wait_any.py", args, done)
        self.assertEqual(stalled["events"][0]["kind"], "stalled_suspect")
        self.assertEqual(stalled["active_workers"], ["w1"])
        self.ack(1)
        timed = self.run_cli("wait_any.py", args, done)
        self.assertEqual(timed["kind"], "wait_timeout")
        self.assertNotIn("terminal", self.state()["workers"]["w1-a"])
        self.report()
        result = self.run_cli("wait_any.py", args, done)
        self.assertEqual(result["events"][0]["kind"], "result")

    def test_paused_suppresses_stall_until_activity(self):
        done = F.FakeHerdr([{"match": ["agent", "get"], "stdout": F.agent_info("done"), "count": -1}])
        self.addCleanup(done.close)
        self.status("paused: build until CI exits")
        self.wait()
        self.ack(1)
        args = ["--created-file", str(self.ledger_path), "--grace-ms", "0", "--timeout-ms", "80", "--poll-ms", "10"]
        self.assertEqual(self.run_cli("wait_any.py", args, done)["kind"], "wait_timeout")
        self.status("working: checking logs")
        self.wait()
        self.ack(2)
        self.assertEqual(self.run_cli("wait_any.py", args, done)["events"][0]["kind"], "stalled_suspect")

    def test_pause_clears_on_positive_working(self):
        self.status("paused: build until exit")
        self.wait()
        self.ack(1)
        self.wait()  # fake working clears pause
        self.assertFalse(self.state()["workers"]["w1-a"]["paused"])

    def test_partial_utf8_lines_and_replacement_cursor(self):
        path = Path(self.entries[0]["status_file"])
        path.write_bytes("needs-decision: 日本".encode()[:-1])
        self.assertEqual(self.wait()["kind"], "wait_timeout")
        with path.open("ab") as fh:
            fh.write("本".encode()[-1:] + b"\n")
        first = self.wait()["events"][0]
        self.assertEqual(first["payload"]["line"], "needs-decision: 日本")
        self.ack(1)
        path.with_suffix(".replacement").write_text("needs-decision: second\n")
        path.with_suffix(".replacement").replace(path)
        second = self.wait()["events"][0]
        self.assertNotEqual(first["event_id"], second["event_id"])
        self.assertEqual(len(self.pending()["open_questions"]), 2)
        self.assertEqual(self.state()["workers"]["w1-a"]["cursor"]["offset"], path.stat().st_size)

    def test_shrink_restarts_cursor_and_unkeyed_lines_have_distinct_keys(self):
        self.status("needs-decision: first long question")
        self.status("needs-decision: second long question")
        first = self.wait()
        self.assertEqual(len({q["question_key"] for q in first["open_questions"]}), 2)
        self.ack(2)
        Path(self.entries[0]["status_file"]).write_text("blocked: x\n")
        self.assertEqual(self.wait()["events"][0]["kind"], "worker_blocked")
        self.assertEqual(len(self.pending()["open_questions"]), 3)

    def test_singleton_kill_reclaims_and_keeps_unacked_event(self):
        self.status("needs-decision: [key=choice] choose")
        self.wait()
        proc = subprocess.Popen([sys.executable, str(F.SCRIPTS / "wait_any.py"),
            "--created-file", str(self.ledger_path), "--after-seq", "1", "--poll-ms", "20"],
            env=self.fake.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not R.waiter_info(self.root)["held"]:
            time.sleep(.01)
        self.assertTrue(R.waiter_info(self.root)["held"])
        code, out, _, _ = F.run("wait_any.py", ["--created-file", str(self.ledger_path)], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (1, "waiter_exists"))
        proc.kill()
        proc.communicate(timeout=5)
        self.assertFalse(R.waiter_info(self.root)["held"])
        replay = self.wait()
        self.assertEqual([e["seq"] for e in replay["events"]], [1])
        self.assertEqual(len(replay["open_questions"]), 1)

    def test_journal_crash_recovery_at_each_publication_boundary(self):
        # Real subprocess dies after journal publication, partial append, complete
        # append, and state replacement. Fresh waiter must replay exactly one id.
        for boundary in ("journal", "partial", "events", "state"):
            with self.subTest(boundary=boundary):
                for name in ("events.jsonl", "wait-state.json", "wait-journal.json"):
                    (self.root / name).unlink(missing_ok=True)
                Path(self.entries[0]["status_file"]).write_text("needs-decision: [key=crash] recover\n")
                launcher = '''import sys,os,json
sys.path.insert(0,sys.argv[1])
import _run_state as R, wait_any as A
from pathlib import Path
root=Path(sys.argv[2]); boundary=sys.argv[3]
ledger=json.loads((root/'ledger.json').read_text())
state,events=A.scan(ledger,R.initial_state('r'),10000)
R.atomic_json(root/'wait-journal.json',{'state':state,'events':events})
if boundary=='partial':
    (root/'events.jsonl').write_bytes(b'{"seq":1,')
if boundary in ('events','state'):
    (root/'events.jsonl').write_text(json.dumps(events[0])+'\\n')
if boundary=='state': R.atomic_json(root/'wait-state.json',state)
os._exit(9)
'''
                done = subprocess.run([sys.executable, "-c", launcher, str(F.SCRIPTS), str(self.root), boundary], env=self.fake.env())
                self.assertEqual(done.returncode, 9)
                result = self.wait()
                self.assertEqual([e["seq"] for e in result["events"]], [1])
                self.assertEqual(len(R.event_log(self.root)), 1)
                self.assertEqual(len(result["open_questions"]), 1)
                self.assertFalse((self.root / "wait-journal.json").exists())

    def test_overflow_retains_all_events_and_detail_not_overwritten(self):
        for i in range(20):
            self.status(f"needs-decision: [key=q{i}] " + "long " * 100)
        code, out, stdout, _ = F.run("wait_any.py", ["--created-file", str(self.ledger_path)], self.fake.env())
        self.assertEqual(code, 0)
        self.assertLessEqual(len(stdout.encode()), 1024)
        self.assertTrue(out["result"]["overflow"])
        path = Path(out["result"]["detail_path"])
        original = path.read_bytes()
        full = json.loads(original)["result"]
        self.assertEqual(len(full["events"]), 20)
        self.assertEqual(len(full["open_questions"]), 20)
        self.assertEqual(out["result"]["event_count"], 20)
        self.wait()
        self.assertEqual(path.read_bytes(), original)

    def test_failed_overflow_keeps_events_unacked(self):
        self.status("needs-decision: " + "x" * 2000)
        with patch.object(R, "atomic_json", side_effect=OSError("full")):
            with self.assertRaises(OSError):
                R.emit_batch("wait_any", {"events": [{"payload": "x" * 2000}]}, self.root)
        self.assertEqual(len(self.wait()["events"]), 1)
        self.assertEqual(self.state()["ack_seq"], 0)

    def test_bad_ack_cannot_consume_future_events(self):
        self.report()
        self.wait()
        code, out, _, _ = F.run("wait_any.py", ["--created-file", str(self.ledger_path), "--ack-through", "2"], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (2, "bad_ack"))
        self.assertEqual([e["seq"] for e in self.wait()["events"]], [1])

    def test_backend_error_does_not_hide_other_worker(self):
        self.worker("w2")
        self.report(1)
        broken = F.FakeHerdr([{"match": ["agent", "get"], "stdout": F.err("socket_error"), "exit": 1, "count": -1}])
        self.addCleanup(broken.close)
        result = self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path)], broken)
        self.assertEqual([e["kind"] for e in result["events"]], ["worker_error", "result"])
        self.assertEqual(result["active_workers"], ["w1"])

    def test_pending_disk_only_includes_cleaned_open_work_and_live_lock(self):
        self.status("needs-decision: [key=choice] choose")
        self.wait()
        self.save_ledger(cleaned_at="now")
        with R.lock(self.root / "wait.lock", owner={"pid": os.getpid()}):
            view = self.pending()
        self.assertTrue(view["waiter"]["held"])
        self.assertEqual(view["active_workers"], [])
        self.assertEqual(len(view["open_questions"]), 1)
        self.assertEqual(len(view["unacked_events"]), 1)
        self.assertEqual(self.fake.calls(), [])

    def test_resolve_key_closes_only_one_and_ack_is_independent(self):
        self.status("needs-decision: [key=one] choose one")
        self.status("blocked: [key=two] choose two")
        self.wait()
        answer = F.FakeHerdr([
            {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "wait"], "stdout": F.agent_info("working")},
        ])
        self.addCleanup(answer.close)
        result = self.run_cli("deliver.py", ["--target", "w1", "--text", "owner answer", "--created-file", str(self.ledger_path), "--resolve-key", "one"], answer)
        self.assertEqual(result["resolved_key"], "w1-a:one")
        self.assertTrue(Path(result["receipt"]).exists())
        self.assertEqual([q["key"] for q in self.pending()["open_questions"]], ["two"])
        self.assertEqual(len(self.wait()["events"]), 2)  # answering is not queue ack

    def test_rejected_answer_leaves_question_open_without_receipt(self):
        self.status("needs-decision: [key=one] choose")
        self.wait()
        answer = F.FakeHerdr([
            {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "prompt"], "stdout": F.err("agent_blocked"), "exit": 1},
        ])
        self.addCleanup(answer.close)
        code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--text", "answer",
            "--created-file", str(self.ledger_path), "--resolve-key", "one"], answer.env())
        self.assertEqual((code, out["error"]["code"]), (1, "blocked"))
        self.assertEqual(len(self.pending()["open_questions"]), 1)
        self.assertEqual(list(self.root.glob("delivery-*.json")), [])

    def test_resolve_key_reconciles_status_before_first_wait(self):
        self.status("needs-decision: [key=one] choose")
        answer = F.FakeHerdr([
            {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "wait"], "stdout": F.agent_info("working")},
        ])
        self.addCleanup(answer.close)
        result = self.run_cli("deliver.py", ["--target", "w1", "--text", "answer", "--created-file", str(self.ledger_path), "--resolve-key", "one"], answer)
        self.assertEqual(result["resolved_key"], "w1-a:one")
        self.assertEqual(self.pending()["open_questions"], [])
        self.assertEqual(len(self.pending()["unacked_events"]), 1)

    def test_invalid_key_refused_before_send_and_newer_revision_not_closed(self):
        self.status("needs-decision: [key=one] first")
        first = self.wait()["open_questions"][0]
        empty = F.FakeHerdr([])
        self.addCleanup(empty.close)
        code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--text", "answer", "--created-file", str(self.ledger_path), "--resolve-key", "absent"], empty.env())
        self.assertEqual((code, out["error"]["code"]), (2, "question_not_found"))
        self.assertEqual(empty.calls(), [])
        self.status("needs-decision: [key=one] revision")
        self.wait()
        with self.assertRaisesRegex(ValueError, "newer question"):
            R.close_question(self.root, "r", first["question_key"], first["event_id"])
        self.assertEqual(len(self.pending()["open_questions"]), 1)

    def test_accepted_answer_survives_confirmation_refusals(self):
        cases = []
        timeout = {"match": ["agent", "wait"], "stdout": F.err("timeout"), "exit": 1}
        for status in ("blocked", "starting", "done", "absent"):
            observed = ({"stdout": F.err("agent_not_found"), "exit": 1} if status == "absent"
                        else {"stdout": F.agent_info(status)})
            cases.append(("get-" + status, "done" if status == "done" else "idle", [timeout,
                          {"match": ["agent", "get"], **observed}]))
        for code in ("agent_blocked", "agent_not_ready", "timeout", "socket_error", "invalid_target"):
            cases.append(("reprompt-" + code, "idle", [timeout,
                {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
                {"match": ["agent", "prompt"], "stdout": F.err(code), "exit": 1}]))
        cases.append(("stalled", "idle", [timeout,
            {"match": ["agent", "get"], "stdout": F.agent_info("idle"), "count": 2},
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")}, timeout]))
        for name, prior, tail in cases:
            with self.subTest(site=name):
                self.status("needs-decision: [key=answer] choose")
                question = self.wait()["open_questions"][0]
                fake = F.FakeHerdr([
                    {"match": ["agent", "get"], "stdout": F.agent_info(prior)},
                    {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")}, *tail])
                self.addCleanup(fake.close)
                code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--text", "  exact\n答え\n",
                    "--created-file", str(self.ledger_path), "--resolve-key", "answer"], fake.env())
                if out.get("detail_path"):
                    out = R.read_json(out["detail_path"])
                self.assertNotEqual(code, 0, out)
                self.assertTrue(out["error"]["prompt_sent"])
                self.assertFalse(out["error"]["resend"])
                self.assert_accepted_answer(question, "  exact\n答え\n")

    def assert_accepted_answer(self, question, text):
        # Recovery must finish a receipt published before question-state work.
        state, _ = R.load(self.root, "r")
        receipts = [R.read_json(p) for p in self.root.glob("delivery-*.json")]
        matching = [r for r in receipts if r["question_event"] == question["event_id"]]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0]["answer"], text)
        self.assertTrue(matching[0]["prompt_sent"])
        self.assertFalse(matching[0]["delivery_confirmed"])
        self.assertNotIn(question["question_key"], state["open_questions"])

    def test_accepted_answer_survives_confirmation_exceptions(self):
        faults = {
            "wait_transport": "cli.wait_working=lambda *a: (_ for _ in ()).throw(cli.C.HerdrCallError('lost wait'))",
            "get_transport": """original=cli.C.run_herdr
gets=0
def get(*a):
    global gets
    if a[0][:2]==['agent','get']:
        gets+=1
        if gets==2: raise cli.C.HerdrCallError('lost get')
    return original(*a)
cli.C.run_herdr=get""",
            "reprompt_transport": """original=cli.send_prompt
prompts=0
def send(*a):
    global prompts
    prompts+=1
    if prompts==2: raise cli.C.HerdrCallError('lost second prompt')
    return original(*a)
cli.send_prompt=send""",
            "evidence_read": """original=cli.C.read_status
reads=0
def read(*a):
    global reads
    reads+=1
    if reads==2: raise OSError('lost evidence')
    return original(*a)
cli.C.read_status=read""",
            "question_close": "cli.R.close_question=lambda *a: (_ for _ in ()).throw(OSError('lost close'))",
            "question_state": """original=cli.R.load
from pathlib import Path
root=cli.R.run_dir(sys.argv[sys.argv.index('--created-file')+1])
prior=set(root.glob('delivery-*.json'))
def load(*a):
    if set(root.glob('delivery-*.json'))-prior: raise OSError('lost state after acceptance')
    return original(*a)
cli.R.load=load""",
            "confirmation_receipt": """original=cli.R.atomic_json
def write(path,value):
    if cli.os.path.basename(path).startswith('delivery-') and value.get('delivery_confirmed'):
        raise OSError('confirmation write failed')
    return original(path,value)
cli.R.atomic_json=write""",
            "result_output": "cli.C.emit_result=lambda *a: (_ for _ in ()).throw(OSError('lost stdout'))",
            "prompt_trace": """original=cli.C.trace
def trace(event,**fields):
    if event=='prompt_send': raise OSError('trace failed')
    return original(event,**fields)
cli.C.trace=trace""",
        }
        for name, setup in faults.items():
            with self.subTest(site=name):
                self.status("needs-decision: [key=answer] choose")
                question = self.wait()["open_questions"][0]
                working = name in ("confirmation_receipt", "result_output")
                fake = F.FakeHerdr([
                    {"match": ["agent", "get"], "stdout": F.agent_info("idle"), "count": -1},
                    {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": -1},
                    {"match": ["agent", "wait"], "stdout": F.agent_info("working") if working else F.err("timeout"),
                     "exit": 0 if working else 1, "count": -1}])
                self.addCleanup(fake.close)
                args = ["--target", "w1", "--text", "exact answer", "--created-file", str(self.ledger_path),
                        "--resolve-key", "answer"]
                if name == "evidence_read":
                    task = self.root / "answer.txt"
                    task.write_text("exact task answer")
                    args[2:4] = ["--task-file", str(task)]
                code, out, _ = launch_fault("deliver", args, fake, setup)
                self.assertNotEqual(code, 0, out)
                self.assertTrue(out["error"]["prompt_sent"])
                self.assertFalse(out["error"]["resend"])
                sent = next(c[3] for c in fake.calls() if c[:2] == ["agent", "prompt"])
                if name == "result_output":
                    receipt = R.read_json(out["error"]["receipt"])
                    self.assertTrue(receipt["delivery_confirmed"])
                    self.assertEqual(receipt["answer"], sent)
                    self.assertNotIn(question["question_key"], self.state()["open_questions"])
                else:
                    self.assert_accepted_answer(question, sent)

    def test_accepted_answer_and_closure_recover_after_controller_death(self):
        for boundary in ("journal", "receipt", "state", "wait"):
            with self.subTest(boundary=boundary):
                self.status("needs-decision: [key=answer] choose")
                question = self.wait()["open_questions"][0]
                fake = F.FakeHerdr([
                    {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
                    {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")}])
                self.addCleanup(fake.close)
                setup = """original=cli.R.atomic_json
boundary=sys.argv.pop(2)
def write(path,value):
    original(path,value)
    name=cli.os.path.basename(path)
    if ((boundary=='journal' and name=='wait-journal.json' and not value['state']['open_questions'])
        or (boundary=='receipt' and name.startswith('delivery-'))
        or (boundary=='state' and name=='wait-state.json' and not value['open_questions'])):
        os._exit(9)
cli.R.atomic_json=write
cli.wait_working=lambda *a: os._exit(9)
"""
                launcher = "import sys,os\nsys.path.insert(0,sys.argv[1])\nimport deliver as cli\n" + setup + "\ncli.main(sys.argv[2:])"
                proc = subprocess.run([sys.executable, "-c", launcher, str(F.SCRIPTS), boundary,
                    "--target", "w1", "--text", "  accepted\n答え\n", "--created-file", str(self.ledger_path),
                    "--resolve-key", "answer"], env=fake.env(), capture_output=True, text=True)
                self.assertEqual(proc.returncode, 9, proc.stderr)
                # A fresh waiter recovers the transaction without resending.
                self.wait()
                self.assert_accepted_answer(question, "  accepted\n答え\n")
                self.assertFalse((self.root / "wait-journal.json").exists())
                self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "prompt"]]), 1)

    def test_accepted_answer_is_kept_when_a_new_question_revision_wins(self):
        self.status("needs-decision: [key=one] choose")
        question = self.wait()["open_questions"][0]
        fake = F.FakeHerdr([
            {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")}])
        self.addCleanup(fake.close)
        setup = """original=cli.send_prompt
def send(*a):
    result=original(*a)
    from pathlib import Path
    ledger=cli.C.load_ledger(sys.argv[sys.argv.index('--created-file')+1])
    Path(ledger['created'][0]['status_file']).open('a').write('needs-decision: [key=one] newer question\\n')
    root=cli.R.run_dir(sys.argv[sys.argv.index('--created-file')+1])
    with cli.R.lock(root/'state.lock'):
        state,_=cli.R.load(root,ledger['run_id'])
        state,events=cli.A.scan(ledger,state,0,observe_panes=False)
        cli.R.commit(root,state,events)
    return result
cli.send_prompt=send"""
        code, out, _ = launch_fault("deliver", ["--target", "w1", "--text", "old answer",
            "--created-file", str(self.ledger_path), "--resolve-key", "one"], fake, setup)
        self.assertEqual((code, out["error"]["code"]), (1, "delivery_close_failed"))
        receipts = list(self.root.glob("delivery-*.json"))
        self.assertEqual(len(receipts), 1)
        receipt = R.read_json(receipts[0])
        self.assertEqual((receipt["answer"], receipt["question_event"]), ("old answer", question["event_id"]))
        newer = self.pending()["open_questions"][0]
        self.assertNotEqual(newer["event_id"], question["event_id"])
        self.assertFalse(out["error"]["resend"])


class AllocationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ho-allocate-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ledger = self.root / "ledger.json"
        self.fake = F.FakeHerdr([
            {"match": ["tab", "create"], "stdout": F.tab_create(), "count": -1},
            {"match": ["agent", "start"], "stdout": F.agent_start(), "count": -1}])
        self.addCleanup(self.fake.close)

    def spawn(self, *extra):
        return F.run("spawn.py", ["--name", "w1", "--created-file", str(self.ledger), "--cwd", str(self.root), *map(str, extra)], self.fake.env())

    def test_tab_launch_oserror_is_herdr_error(self):
        os.chmod(self.fake.bin, 0)
        code, out, _, stderr = self.spawn()
        self.assertEqual((code, out["error"]["code"]), (1, "error"), stderr)
        self.assertIn("herdr tab create failed", out["error"]["message"])
        self.assertEqual(self.fake.calls(), [])

    def test_start_launch_oserror_keeps_created_pane_and_writer(self):
        setup = '''import _common as C, _worktree as W
from pathlib import Path
writer = {"worktree": str(Path(sys.argv[3]).parent / "kept"), "branch": "lane/kept"}
Path(writer["worktree"]).mkdir(parents=True)
W.prepare_writer = lambda *a: writer
real = C._run_herdr
def fail_start(argv, timeout):
    call = real(argv, timeout)
    if argv[:2] == ["tab", "create"]: os.chmod(C.HERDR_BIN, 0)
    return call
C._run_herdr = fail_start
'''
        code, out, stderr = launch_fault("spawn", ["--created-file", self.ledger, "--name", "w1",
            "--cwd", self.root, "--write"], self.fake, setup)
        self.assertEqual((code, out["error"]["code"]), (1, "error"), stderr)
        entry = json.loads(self.ledger.read_text())["created"][0]
        error = out["error"]
        for key in ("tab_id", "pane_id", "writer"):
            self.assertEqual(error[key], entry[key])
        self.assertIn(entry["pane_id"], error["next"])
        self.assertIn(entry["writer"]["worktree"], error["next"])
        self.assertEqual([c[:2] for c in self.fake.calls()], [["tab", "create"]])
        self.assertTrue(Path(error["writer"]["worktree"]).exists())

    def test_local_failures_after_creation_keep_resources(self):
        for phase in ("writer", "tab"):
            for exception in ("OSError", "ValueError"):
                with self.subTest(phase=phase, exception=exception):
                    ledger = self.root / (phase + exception) / "ledger.json"
                    setup = '''import _common as C, _worktree as W, _run_state as R
from pathlib import Path
writer = {"worktree": str(Path(sys.argv[3]).parent / "kept"), "branch": "lane/kept"}
Path(writer["worktree"]).mkdir(parents=True)
W.prepare_writer = lambda *a: writer
'''
                    setup += f"def fail(*a, **kw): raise {exception}('injected disk failure')\n"
                    setup += "R.atomic_json = fail" if phase == "writer" else "C.write_ledger = fail"
                    code, out, stderr = launch_fault("spawn", ["--created-file", ledger, "--name", "w1",
                        "--cwd", self.root, "--write"], self.fake, setup)
                    error = out["error"]
                    self.assertEqual((code, error["code"]), (1, "local_state_failed"), stderr)
                    self.assertTrue(Path(error["writer"]["worktree"]).exists())
                    self.assertIn(error["writer"]["worktree"], error["next"])
                    if phase == "tab":
                        self.assertIn(error["pane_id"], error["next"])
                        self.assertIn(error["tab_id"], error["next"])
                    else:
                        self.assertNotIn("pane_id", error)

    def test_admission_skips_unrelated_unreadable_and_large_files(self):
        ledger = {"run_id": "r", "created": []}
        self.ledger.write_text(json.dumps(ledger))
        report = self.root / "report.md"
        report.write_text("report " * 10000)
        brief = self.root / "brief.json"
        brief.write_text(json.dumps({"brief": "x" * 10000}))
        unreadable = self.root / "unreadable.md"
        unreadable.write_text("unrelated")
        real_open = Path.open
        real_read = R.read_json
        def open_file(path, *a, **kw):
            if path == unreadable:
                raise PermissionError("unreadable unrelated file")
            return real_open(path, *a, **kw)
        with patch.object(Path, "open", open_file), patch.object(R, "read_json", wraps=real_read) as read:
            R.admit_ledger(self.ledger, ledger, claim=True)
        parsed = [Path(call.args[0]) for call in read.call_args_list]
        for path in (report, brief, unreadable):
            self.assertNotIn(path, parsed)
        self.assertEqual(self.spawn()[0], 0)

    def test_legacy_marker_discovery_and_unreadable_named_ledger(self):
        old = self.root / "arbitrary-name"
        old.write_text(json.dumps({"run_id": "old", "created": []}))
        code, out, _, _ = self.spawn()
        self.assertEqual((code, out["error"]["code"]), (2, "run_identity_mismatch"))
        self.assertEqual(self.fake.calls(), [])
        old.unlink()
        sibling = self.root / "other.ledger"
        sibling.write_text("{}")
        real_open = Path.open
        def open_file(path, *a, **kw):
            if path == sibling: raise PermissionError("unreadable ledger")
            return real_open(path, *a, **kw)
        with patch.object(Path, "open", open_file), self.assertRaises(PermissionError) as refused:
            R.admit_ledger(self.ledger, None)
        self.assertIn(str(sibling), str(refused.exception))

    def test_marker_brief_invalid_utf8_and_wrong_shape_do_not_veto_spawn(self):
        (self.root / "task.txt").write_text(
            'This brief quotes "run_id" and "created"; it is not ledger JSON.\n')
        (self.root / "report.md").write_bytes(b'"run_id" "created" \xff')
        (self.root / "brief.json").write_text(json.dumps({"run_id": "quoted", "created": "example"}))
        (self.root / "quoted.json").write_text('["run_id", "created"]')
        code, out, _, stderr = self.spawn()
        self.assertEqual(code, 0, (out, stderr))
        self.assertEqual(len(self.fake.calls()), 2)

    def test_marker_only_full_read_failure_is_skipped(self):
        brief = self.root / "task.txt"
        brief.write_text('"run_id" "created"')
        real_read = R.read_json
        def read(path, *a, **kw):
            if path == brief:
                raise PermissionError("cannot read full file")
            return real_read(path, *a, **kw)
        with patch.object(R, "read_json", side_effect=read):
            R.admit_ledger(self.ledger, None)

    def test_authoritative_admission_failures_name_path(self):
        cases = {"other.ledger": ['brief "run_id" "created"', '{}'],
                 "run-owner.json": ['broken', '{}', '{"run_id": "r"}'],
                 "wait-state.json": ['broken', '{"version": 9}'],
                 "wait-journal.json": ['broken', '{}'],
                 "ledger.json": ['broken', '[]']}
        for name, contents in cases.items():
            for content in contents:
                with self.subTest(name=name, content=content):
                    path = self.root / name
                    path.write_text(content)
                    code, out, _, stderr = self.spawn()
                    self.assertEqual((code, out["error"]["code"]), (1, "local_state_failed"), stderr)
                    self.assertIn(str(path), out["error"]["message"])
                    self.assertEqual(self.fake.calls(), [])
                    path.unlink()

    def test_git_launch_failure_in_writer_and_reader_is_git_failed(self):
        for writer in (False, True):
            with self.subTest(writer=writer):
                setup = """import _worktree as W
def fail(*a, **kw): raise OSError('git executable unavailable')
W.subprocess.run = fail
"""
                args = ["--created-file", self.ledger, "--name", "w1", "--cwd", self.root]
                code, out, stderr = launch_fault("spawn", args + (["--write"] if writer else []), self.fake, setup)
                self.assertEqual((code, out["error"]["code"]), (1, "git_failed"), stderr)
                self.assertIn("rev-parse", out["error"]["message"])
                self.assertIn("repository", out["error"]["next"])
                self.assertEqual(self.fake.calls(), [])

    def test_git_failure_after_worktree_creation_keeps_writer(self):
        setup = """import _worktree as W
from pathlib import Path
writer = {"worktree": str(Path(sys.argv[3]).parent / "kept"), "branch": "deleg/kept"}
Path(writer["worktree"]).mkdir(parents=True)
W.repo_root = lambda *a: Path(writer["worktree"])
W.main_root = lambda p: p
W.is_farm = lambda p: False
W.cut = lambda *a: writer
def fail(*a, **kw): raise OSError('git unavailable after cut')
W.subprocess.run = fail
"""
        code, out, stderr = launch_fault("spawn", ["--created-file", self.ledger, "--name", "w1",
            "--cwd", self.root, "--write"], self.fake, setup)
        error = out["error"]
        self.assertEqual((code, error["code"]), (1, "git_failed"), stderr)
        self.assertEqual(error["writer"]["branch"], "deleg/kept")
        self.assertTrue(Path(error["writer"]["worktree"]).exists())
        self.assertIn(error["writer"]["worktree"], error["next"])
        self.assertEqual(self.fake.calls(), [])

    def test_writer_wait_ack_then_reviewer_ledger_refused_at_spawn(self):
        # Explicit argv avoids client updates; all worker operations use fake herdr.
        code, out, _, _ = self.spawn("--kind", "codex", "--", "codex")
        self.assertEqual(code, 0, out)
        writer = json.loads(self.ledger.read_text())["created"][0]
        Path(writer["report"]).write_text("writer done")
        code, out, _, _ = F.run("wait_any.py", ["--created-file", str(self.ledger)], self.fake.env())
        self.assertEqual(code, 0, out)
        cutoff = out["result"]["last_seq"]
        code, out, _, _ = F.run("wait_any.py", ["--created-file", str(self.ledger), "--ack-through", str(cutoff)], self.fake.env())
        self.assertEqual(code, 0, out)
        saved = (self.root / "wait-state.json").read_bytes()
        calls = self.fake.calls()
        reviewer = self.root / "reviewer-ledger.json"
        code, out, _, _ = F.run("spawn.py", ["--kind", "claude", "--name", "r1",
            "--created-file", str(reviewer), "--report", str(self.root / "review.md")], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (2, "run_identity_mismatch"))
        self.assertIn("separate directory", out["error"]["next"])
        self.assertEqual(self.fake.calls(), calls)
        self.assertFalse(reviewer.exists())
        self.assertEqual((self.root / "wait-state.json").read_bytes(), saved)
        # A reviewer in its own directory succeeds; the writer still completes.
        reviewer = self.root / "reviewer" / "ledger.json"
        code, out, _, _ = F.run("spawn.py", ["--name", "r1", "--created-file", str(reviewer),
            "--cwd", str(self.root)], self.fake.env())
        self.assertEqual(code, 0, out)
        code, out, _, _ = F.run("wait_any.py", ["--created-file", str(self.ledger)], self.fake.env())
        self.assertEqual(out["result"]["kind"], "run_complete")

    def test_second_ledger_refused_before_wait_and_legacy_directory_adopted(self):
        self.assertEqual(self.spawn()[0], 0)
        (self.root / "run-owner.json").unlink()  # pre-fix directory, no wait state
        calls = self.fake.calls()
        code, out, _, _ = F.run("spawn.py", ["--name", "r1", "--created-file",
            str(self.root / "reviewer-ledger.json")], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (2, "run_identity_mismatch"))
        self.assertEqual(self.fake.calls(), calls)
        self.assertEqual(self.spawn()[0], 0)  # same legacy ledger remains usable
        self.assertTrue((self.root / "run-owner.json").exists())

    def test_owner_record_protects_non_json_ledger_names(self):
        self.ledger = self.root / "workers.ledger"
        self.assertEqual(self.spawn()[0], 0)
        (self.root / "run-owner.json").unlink()  # discover legacy names by content
        calls = self.fake.calls()
        code, out, _, _ = F.run("spawn.py", ["--name", "r1", "--created-file",
            str(self.root / "reviewers.ledger")], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (2, "run_identity_mismatch"))
        self.assertEqual(self.fake.calls(), calls)

    def test_failed_tab_allocation_can_retry_with_reserved_ledger(self):
        failed = F.FakeHerdr([{"match": ["tab", "create"],
            "stdout": F.err("failed"), "exit": 1}])
        self.addCleanup(failed.close)
        code, out, _, _ = F.run("spawn.py", ["--name", "w1", "--created-file", str(self.ledger),
            "--cwd", str(self.root)], failed.env())
        self.assertEqual((code, out["error"]["code"]), (1, "error"))
        reserved = json.loads(self.ledger.read_text())["run_id"]
        self.assertEqual(self.spawn()[0], 0)
        self.assertEqual(json.loads(self.ledger.read_text())["run_id"], reserved)

    def test_allocates_unique_attempt_report_status_and_brief_identity(self):
        self.assertEqual(self.spawn()[0], 0)
        self.assertEqual(self.spawn()[0], 0)
        ledger = json.loads(self.ledger.read_text())
        one, two = ledger["created"]
        self.assertNotEqual(one["attempt_id"], two["attempt_id"])
        self.assertEqual(one["report"], str((self.root / f"w1-{one['attempt_id']}" / "report.md").resolve()))
        self.assertEqual(one["status_file"], one["report"] + ".status")
        self.assertEqual(one["run_id"], ledger["run_id"])
        task = self.root / "task.txt"
        task.write_text("Task")
        fake = F.FakeHerdr([
            {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "wait"], "stdout": F.agent_info("working")}])
        self.addCleanup(fake.close)
        code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
            "--attempt-id", one["attempt_id"], "--task-file", str(task)], fake.env())
        self.assertEqual(code, 0, out)
        brief = Path(one["report"]).parent.joinpath("brief.txt").read_text()
        self.assertIn(one["attempt_id"], brief)
        self.assertIn("paused: <job> until <condition>", brief)

    def test_shared_report_and_cross_channel_alias_refused_before_tab(self):
        report = self.root / "report.md"
        self.assertEqual(self.spawn("--report", report)[0], 0)
        calls = self.fake.calls()
        for collision in (report, Path(str(report) + ".status")):
            code, out, _, _ = self.spawn("--report", collision)
            self.assertEqual((code, out["error"]["code"]), (2, "report_in_use"))
            self.assertEqual(self.fake.calls(), calls)
        alias = self.root / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        self.assertEqual(self.spawn("--report", alias / "report.md")[0], 2)

    def test_existing_final_report_refused_even_without_ledger(self):
        report = self.root / "report.md"
        report.write_text("old final")
        code, out, _, _ = self.spawn("--report", report)
        self.assertEqual((code, out["error"]["code"]), (2, "report_in_use"))
        self.assertEqual(self.fake.calls(), [])
        self.assertEqual(report.read_text(), "old final")
