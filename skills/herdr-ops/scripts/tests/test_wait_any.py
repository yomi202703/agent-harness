"""Run waiter recovery and interleavings, using fake herdr only."""
import json
import shlex
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import _run_state as R
import _worktree as W
import _start as S
import wait_any as A
from tests import fake_herdr as F


def launch_fault(script, args, fake, setup):
    """Run a CLI as a process with a fault injected by `setup`, its herdr calls
    going to the fake binary; for faults that only a process can show."""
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
        # Direct calls by default; a test that needs fresh processes sets F.run.
        self.runner = F.call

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

    def run_cli(self, script, args, fake=None, run=None):
        code, out, stdout, stderr = (run or self.runner)(script, args, (fake or self.fake).env())
        self.assertEqual(code, 0, (out, stderr))
        self.assertLessEqual(len(stdout.encode()), 1024)
        pointer = out.get("detail_path") or out.get("result", {}).get("detail_path")
        if pointer:
            out = json.loads(Path(pointer).read_text())
        return out["result"]

    def wait(self, *extra, run=None):
        return self.run_cli("wait_any.py", ["--created-file", str(self.ledger_path),
            "--timeout-ms", "120", "--poll-ms", "10", *map(str, extra)], run=run)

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
        # Process: spawn runs as its own process while the waiter reads the
        # starting entry it published, so the visibility is across processes.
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
        # The starting lifecycle belongs to an immediate start; a deferred
        # entry has no agent until deliver starts it (d-ah-20261009-120938).
        proc = subprocess.Popen([sys.executable, str(F.SCRIPTS / "spawn.py"), "--name", "w2",
            "--created-file", str(self.ledger_path), "--cwd", str(self.root), "--report", str(report),
            "--start-now"],
            env=fake.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: proc.poll() is None and (proc.kill(), proc.communicate()))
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
            code, out, _, _ = F.call("wait_any.py", ["--created-file", str(other), *extra], self.fake.env())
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
                code, out, _, stderr = F.call(script, ["--created-file", str(other), *args], self.fake.env())
                self.assertEqual((code, out["error"]["code"]), (2, "run_identity_mismatch"), stderr)
                self.assertEqual((self.root / "wait-state.json").read_bytes(), saved)
        self.assertEqual(self.fake.calls(), [])

    def test_missing_corrupt_and_unsupported_state_are_local_failures(self):
        missing = self.root / "missing.json"
        code, out, _, _ = F.call("wait_any.py", ["--created-file", str(missing)], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (1, "ledger_missing"))
        for content in ("broken", json.dumps({**R.initial_state("r"), "version": 2})):
            (self.root / "wait-state.json").write_text(content)
            code, out, _, _ = F.call("wait_any.py", ["--created-file", str(self.ledger_path)], self.fake.env())
            self.assertEqual((code, out["error"]["code"]), (1, "local_state_failed"))
            self.assertNotIn("herdr call failed", out["error"]["next"])
        self.assertEqual(self.fake.calls(), [])

    def test_pane_observation_oserror_is_herdr_error(self):
        # Process: a non-executable fake binary makes the exec in subprocess.run fail.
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
        # Process: every wait is a fresh process holding nothing but the files.
        self.runner = F.run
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
        self.addCleanup(lambda: proc.poll() is None and (proc.kill(), proc.communicate()))
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not R.waiter_info(self.root)["held"]:
            time.sleep(.01)
        self.assertTrue(R.waiter_info(self.root)["held"])
        # Process: the lock is held by another live process; its kill releases it.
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
                result = self.wait(run=F.run)  # Process: a fresh waiter holding nothing but the files
                self.assertEqual([e["seq"] for e in result["events"]], [1])
                self.assertEqual(len(R.event_log(self.root)), 1)
                self.assertEqual(len(result["open_questions"]), 1)
                self.assertFalse((self.root / "wait-journal.json").exists())

    def test_overflow_retains_all_events_and_detail_not_overwritten(self):
        for i in range(20):
            self.status(f"needs-decision: [key=q{i}] " + "long " * 100)
        code, out, stdout, _ = F.call("wait_any.py", ["--created-file", str(self.ledger_path)], self.fake.env())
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
        code, out, _, _ = F.call("wait_any.py", ["--created-file", str(self.ledger_path), "--ack-through", "2"], self.fake.env())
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

    def test_rejected_send_still_leaves_durable_answer(self):
        self.status("needs-decision: [key=one] choose")
        self.wait()
        answer = F.FakeHerdr([
            {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "prompt"], "stdout": F.err("agent_blocked"), "exit": 1},
        ])
        self.addCleanup(answer.close)
        code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--text", "answer",
            "--created-file", str(self.ledger_path), "--resolve-key", "one"], answer.env())
        self.assertEqual((code, out["error"]["code"]), (1, "blocked"))
        self.assertEqual(self.pending()["open_questions"], [])
        self.assertEqual(len(R.answers(self.root, "r")), 1)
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
        code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--text", "answer", "--created-file", str(self.ledger_path), "--resolve-key", "absent"], empty.env())
        self.assertEqual((code, out["error"]["code"]), (2, "question_not_found"))
        self.assertEqual(empty.calls(), [])
        self.status("needs-decision: [key=one] revision")
        self.wait()
        with self.assertRaisesRegex(ValueError, "newer question"):
            R.close_question(self.root, "r", first["question_key"], first["event_id"])
        self.assertEqual(len(self.pending()["open_questions"]), 1)

    def answer_fake(self):
        fake = F.FakeHerdr([
            {"match": ["agent", "get"], "stdout": F.agent_info("idle"), "count": -1},
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": -1, "apply_answer": True},
            {"match": ["agent", "wait"], "stdout": F.agent_info("working"), "count": -1}])
        self.addCleanup(fake.close)
        return fake

    def answer_args(self):
        return ["--target", "w1", "--text", "  exact\n答え\n", "--created-file", str(self.ledger_path),
                "--resolve-key", "answer"]

    def test_record_write_failure_sends_nothing(self):
        self.status("needs-decision: [key=answer] choose")
        self.wait()
        fake = self.answer_fake()
        original = R.atomic_json

        def write(path, value):
            if os.path.basename(path).startswith("answer-"):
                raise OSError("answer disk full")
            return original(path, value)
        with patch.object(R, "atomic_json", write):
            code, out, _, _ = F.call("deliver.py", self.answer_args(), fake.env())
        self.assertEqual((code, out["error"]["code"]), (2, "answer_record_failed"))
        self.assertFalse(out["error"]["recoverable"])
        self.assertEqual(fake.calls(), [])
        self.assertEqual(R.answers(self.root, "r"), [])
        self.assertEqual(len(self.pending()["open_questions"]), 1)

    def test_controller_death_before_send_or_before_receipt_recovers_with_zero_receipts(self):
        for boundary in ("record", "send"):
            with self.subTest(boundary=boundary):
                self.status("needs-decision: [key=answer] choose " + boundary)
                question = self.wait()["open_questions"][0]
                fake = self.answer_fake()
                setup = ("""original=cli.R.atomic_json
def write(path,value):
    original(path,value)
    if cli.os.path.basename(path).startswith('answer-'): os._exit(9)
cli.R.atomic_json=write""" if boundary == "record" else """original=cli.C.run_herdr
def call(*a):
    value=original(*a)
    if a[0][:2]==['agent','prompt']: os._exit(9)
    return value
cli.C.run_herdr=call""")
                launcher = "import sys,os\nsys.path.insert(0,sys.argv[1])\nimport deliver as cli\n" + setup + "\ncli.main(sys.argv[2:])"
                proc = subprocess.run([sys.executable, "-c", launcher, str(F.SCRIPTS), *self.answer_args()],
                                      env=fake.env(), capture_output=True, text=True)
                self.assertEqual(proc.returncode, 9, proc.stderr)
                self.assertEqual(list(self.root.glob("delivery-*.json")), [])
                prompts = [c for c in fake.calls() if c[:2] == ["agent", "prompt"]]
                self.assertEqual(len(prompts), 0 if boundary == "record" else 1)
                self.assertEqual(self.pending()["open_questions"], [])
                value = next(a for a in R.answers(self.root, "r") if a["question_event"] == question["event_id"])
                # Process: the recovering deliver knows only what the dead controller left on disk.
                replay = self.run_cli("deliver.py", ["--target", "w1", "--created-file", str(self.ledger_path),
                                                    "--answer-id", value["answer_id"]], fake, run=F.run)
                self.assertEqual(replay["answer_id"], value["answer_id"])
                self.assertEqual(value["answer"], "  exact\n答え\n")
                self.assertEqual(fake.calls()[-2][-1], R.answer_prompt(value))
                if prompts:
                    self.assertEqual(prompts[0][-1], fake.calls()[-2][-1])
                for path in self.root.glob("delivery-*.json"):
                    path.unlink()

    def test_receipt_write_failure_once_or_forever_never_reopens_answer(self):
        for forever in (False, True):
            with self.subTest(forever=forever):
                self.status("needs-decision: [key=answer] choose " + str(forever))
                question = self.wait()["open_questions"][0]
                fake = self.answer_fake()
                original, failed = R.atomic_json, []

                def write(path, value):
                    if os.path.basename(path).startswith("delivery-") and (forever or not failed):
                        failed.append(path)
                        raise OSError("receipt disk full")
                    return original(path, value)
                with patch.object(R, "atomic_json", write):
                    code, out, _, _ = F.call("deliver.py", self.answer_args(), fake.env())
                self.assertEqual(code, 0, out)
                self.assertEqual(self.pending()["open_questions"], [])
                self.assertTrue(any(a["question_event"] == question["event_id"] for a in R.answers(self.root, "r")))
                if forever:
                    self.assertEqual(list(self.root.glob("delivery-*.json")), [])
                for path in self.root.glob("delivery-*.json"):
                    path.unlink()

    def test_replay_keeps_id_and_exact_text_and_worker_acknowledges_once(self):
        self.status("needs-decision: [key=answer] choose")
        self.wait()
        fake = self.answer_fake()
        first = self.run_cli("deliver.py", self.answer_args(), fake)
        second = self.run_cli("deliver.py", self.answer_args(), fake)
        self.assertEqual(first["answer_id"], second["answer_id"])
        prompts = [c[-1] for c in fake.calls() if c[:2] == ["agent", "prompt"]]
        self.assertEqual(prompts[0], prompts[1])
        self.assertTrue(prompts[0].endswith("  exact\n答え\n"))
        applied = R.read_json(Path(fake.script + ".answers.json"))
        self.assertEqual(applied, {"applied": [first["answer_id"]], "acknowledged": [first["answer_id"]]})
        self.assertEqual(len(R.answers(self.root, "r")), 1)
        changed = self.answer_args()
        changed[changed.index("--text") + 1] = "different text"
        code, out, _, _ = F.call("deliver.py", changed, fake.env())
        self.assertEqual((code, out["error"]["code"]), (2, "answer_conflict"))
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "prompt"]]), 2)

    def test_old_answer_does_not_close_new_question_revision(self):
        self.status("needs-decision: [key=answer] choose")
        first = self.wait()["open_questions"][0]
        self.run_cli("deliver.py", self.answer_args(), self.answer_fake())
        self.status("needs-decision: [key=answer] newer question")
        newer = self.wait()["open_questions"][0]
        self.assertNotEqual(first["event_id"], newer["event_id"])
        self.assertEqual(len(self.pending()["open_questions"]), 1)

    def test_same_second_revisions_use_sequence_and_latest_text_is_idempotent(self):
        fake = self.answer_fake()
        results = []
        for text, answer_id in (("first", "f" * 32), ("latest", "0" * 32)):
            self.status("needs-decision: [key=answer] choose " + text)
            self.wait()
            args = self.answer_args()
            args[args.index("--text") + 1] = text
            original = R.record_answer

            def record(*a, answer_id=answer_id):
                with patch.object(R.uuid, "uuid4", return_value=SimpleNamespace(hex=answer_id)):
                    return original(*a)
            with patch.object(R.C, "now_iso", lambda: "2026-10-07T15:00:00Z"), \
                    patch.object(R, "record_answer", record):
                code, out, _, _ = F.call("deliver.py", args, fake.env())
            self.assertEqual(code, 0, out)
            results.append(out["result"])
        records = R.answers(self.root, "r")
        self.assertEqual([a["sequence"] for a in records], [1, 2])
        self.assertEqual([a["recorded_at"] for a in records], ["2026-10-07T15:00:00Z"] * 2)
        self.assertEqual([a["answer_id"] for a in records], ["f" * 32, "0" * 32])
        repeated = self.run_cli("deliver.py", args, fake)
        self.assertEqual(repeated["answer_id"], results[-1]["answer_id"])
        self.assertEqual(len(R.answers(self.root, "r")), 2)
        prompts = [c[-1] for c in fake.calls() if c[:2] == ["agent", "prompt"]]
        self.assertEqual(prompts[-1], prompts[-2])
        args[args.index("--text") + 1] = "first"
        code, out, _, _ = F.call("deliver.py", args, fake.env())
        self.assertEqual((code, out["error"]["code"]), (2, "answer_conflict"))

    def test_replay_with_completed_report_never_observes_or_prompts_pane(self):
        self.status("needs-decision: [key=answer] choose")
        question = self.wait()["open_questions"][0]
        with R.lock(self.root / "state.lock"):
            answer = R.record_answer(self.root, "r", question, "accepted")
        self.report()
        fake = F.FakeHerdr([])
        self.addCleanup(fake.close)
        result = self.run_cli("deliver.py", ["--target", "w1", "--created-file", str(self.ledger_path),
                                             "--answer-id", answer["answer_id"]], fake)
        self.assertEqual((result["prompts"], result["confirmed_by"]), (0, "worker_report"))
        self.assertEqual(fake.calls(), [])
        args = self.answer_args()
        args[args.index("--text") + 1] = "accepted"
        repeated = self.run_cli("deliver.py", args, fake)
        self.assertEqual(repeated["answer_id"], answer["answer_id"])
        self.assertEqual(fake.calls(), [])

    def test_replay_worker_reporting_during_get_or_send_finishes_without_confirmation_wait(self):
        for boundary in ("get", "prompt"):
            with self.subTest(boundary=boundary):
                self.status("needs-decision: [key=answer] choose " + boundary)
                question = self.wait()["open_questions"][0]
                with R.lock(self.root / "state.lock"):
                    answer = R.record_answer(self.root, "r", question, "accepted")
                calls = [] if boundary == "get" else [
                    {"match": ["agent", "get"], "stdout": F.agent_info("done")}]
                fake = F.FakeHerdr([*calls, {"match": ["agent", boundary], "stdout": F.agent_info("done"),
                    "report": self.entries[0]["report"], "publish_report": "finished"}])
                self.addCleanup(fake.close)
                result = self.run_cli("deliver.py", ["--target", "w1", "--created-file", str(self.ledger_path),
                    "--answer-id", answer["answer_id"]], fake)
                self.assertEqual(result["confirmed_by"], "worker_report")
                self.assertEqual(result["prompts"], int(boundary == "prompt"))
                self.assertFalse(any(c[:2] == ["agent", "wait"] for c in fake.calls()))
                Path(self.entries[0]["report"]).unlink()

    def test_replay_worker_disappearing_before_or_during_send_is_recoverable(self):
        self.status("needs-decision: [key=answer] choose")
        question = self.wait()["open_questions"][0]
        with R.lock(self.root / "state.lock"):
            answer = R.record_answer(self.root, "r", question, "accepted")
        for boundary in ("get", "prompt"):
            with self.subTest(boundary=boundary):
                calls = [] if boundary == "get" else [
                    {"match": ["agent", "get"], "stdout": F.agent_info("idle")}]
                fake = F.FakeHerdr([*calls, {"match": ["agent", boundary],
                                           "stdout": F.err("agent_not_found"), "exit": 1}])
                self.addCleanup(fake.close)
                code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--created-file", str(self.ledger_path),
                    "--answer-id", answer["answer_id"]], fake.env())
                self.assertEqual(code, 1, out)
                self.assertTrue(out["error"]["recoverable"])
                self.assertEqual(self.pending()["open_questions"], [])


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
        return F.call("spawn.py", ["--name", "w1", "--created-file", str(self.ledger), "--cwd", str(self.root), *map(str, extra)], self.fake.env())

    def test_tab_launch_oserror_is_herdr_error(self):
        # Process: a non-executable fake binary makes the exec in subprocess.run fail.
        os.chmod(self.fake.bin, 0)
        code, out, _, stderr = F.run("spawn.py", ["--name", "w1", "--created-file", str(self.ledger),
                                                  "--cwd", str(self.root)], self.fake.env())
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
        # Only an immediate start launches herdr from spawn.py.
        # Process: the fake binary loses its execute bit between two real execs.
        code, out, stderr = launch_fault("spawn", ["--created-file", self.ledger, "--name", "w1",
            "--cwd", self.root, "--write", "--start-now"], self.fake, setup)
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
                    writer = {"worktree": str(ledger.parent / "kept"), "branch": "lane/kept"}
                    Path(writer["worktree"]).mkdir(parents=True)
                    error_type = {"OSError": OSError, "ValueError": ValueError}[exception]

                    def fail(*a, error_type=error_type, **kw):
                        raise error_type("injected disk failure")
                    target = (R, "atomic_json") if phase == "writer" else (R.C, "write_ledger")
                    with patch.object(W, "prepare_writer", lambda *a, writer=writer: writer), \
                            patch.object(*target, fail):
                        code, out, _, stderr = F.call("spawn.py", ["--created-file", str(ledger), "--name", "w1",
                            "--cwd", str(self.root), "--write"], self.fake.env())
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
        # A whole default spawn: its tab, and the entry left for deliver to start.
        self.assertEqual([c[:2] for c in self.fake.calls()], [["tab", "create"]])
        self.assertEqual(json.loads(self.ledger.read_text())["created"][0]["spawn_state"], "deferred")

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
                args = ["--created-file", str(self.ledger), "--name", "w1", "--cwd", str(self.root)]
                with patch.object(W.subprocess, "run", side_effect=OSError("git executable unavailable")):
                    code, out, _, stderr = F.call("spawn.py", args + (["--write"] if writer else []),
                                                  self.fake.env())
                self.assertEqual((code, out["error"]["code"]), (1, "git_failed"), stderr)
                self.assertIn("rev-parse", out["error"]["message"])
                self.assertIn("repository", out["error"]["next"])
                self.assertEqual(self.fake.calls(), [])

    def test_git_failure_after_worktree_creation_keeps_writer(self):
        writer = {"worktree": str(self.root / "kept"), "branch": "deleg/kept"}
        Path(writer["worktree"]).mkdir(parents=True)
        with patch.object(W, "repo_root", lambda *a: Path(writer["worktree"])), \
                patch.object(W, "main_root", lambda p: p), patch.object(W, "is_farm", lambda p: False), \
                patch.object(W, "cut", lambda *a: writer), \
                patch.object(W.subprocess, "run", side_effect=OSError("git unavailable after cut")):
            code, out, _, stderr = F.call("spawn.py", ["--created-file", str(self.ledger), "--name", "w1",
                "--cwd", str(self.root), "--write"], self.fake.env())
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
        code, out, _, _ = F.call("wait_any.py", ["--created-file", str(self.ledger)], self.fake.env())
        self.assertEqual(code, 0, out)
        cutoff = out["result"]["last_seq"]
        code, out, _, _ = F.call("wait_any.py", ["--created-file", str(self.ledger), "--ack-through", str(cutoff)], self.fake.env())
        self.assertEqual(code, 0, out)
        saved = (self.root / "wait-state.json").read_bytes()
        calls = self.fake.calls()
        reviewer = self.root / "reviewer-ledger.json"
        code, out, _, _ = F.call("spawn.py", ["--kind", "claude", "--name", "r1",
            "--created-file", str(reviewer), "--report", str(self.root / "review.md")], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (2, "run_identity_mismatch"))
        self.assertIn("separate directory", out["error"]["next"])
        self.assertEqual(self.fake.calls(), calls)
        self.assertFalse(reviewer.exists())
        self.assertEqual((self.root / "wait-state.json").read_bytes(), saved)
        # A reviewer in its own directory succeeds; the writer still completes.
        reviewer = self.root / "reviewer" / "ledger.json"
        code, out, _, _ = F.call("spawn.py", ["--name", "r1", "--created-file", str(reviewer),
            "--cwd", str(self.root)], self.fake.env())
        self.assertEqual(code, 0, out)
        code, out, _, _ = F.call("wait_any.py", ["--created-file", str(self.ledger)], self.fake.env())
        self.assertEqual(out["result"]["kind"], "run_complete")

    def test_second_ledger_refused_before_wait_and_legacy_directory_adopted(self):
        self.assertEqual(self.spawn()[0], 0)
        (self.root / "run-owner.json").unlink()  # pre-fix directory, no wait state
        calls = self.fake.calls()
        code, out, _, _ = F.call("spawn.py", ["--name", "r1", "--created-file",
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
        code, out, _, _ = F.call("spawn.py", ["--name", "r1", "--created-file",
            str(self.root / "reviewers.ledger")], self.fake.env())
        self.assertEqual((code, out["error"]["code"]), (2, "run_identity_mismatch"))
        self.assertEqual(self.fake.calls(), calls)

    def test_failed_tab_allocation_can_retry_with_reserved_ledger(self):
        failed = F.FakeHerdr([{"match": ["tab", "create"],
            "stdout": F.err("failed"), "exit": 1}])
        self.addCleanup(failed.close)
        code, out, _, _ = F.call("spawn.py", ["--name", "w1", "--created-file", str(self.ledger),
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
        fake = F.FakeHerdr([])
        self.addCleanup(fake.close)
        code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
            "--attempt-id", one["attempt_id"], "--task-file", str(task)], fake.env())
        self.assertEqual(code, 0, out)
        brief = Path(one["report"]).parent.joinpath("brief.txt").read_text()
        # The launch names the file holding the brief (f-ah-20261009-161132),
        # from a script beside it (d-ah-20261009-190153).
        started = Path(one["report"]).parent / f"start-brief-{one['attempt_id']}.txt"
        script = Path(one["report"]).parent / f"start-{one['attempt_id']}.sh"
        self.assertEqual([c[-1] for c in F.deliveries(fake.calls())], [S.launch_command(str(script))])
        self.assertTrue(script.read_text().rstrip("\n").endswith(shlex.quote(S.bootstrap(str(started)))))
        self.assertEqual(started.read_text(), brief)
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
