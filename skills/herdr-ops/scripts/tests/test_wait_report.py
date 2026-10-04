import json
import os
import subprocess
import tempfile
import threading
import unittest

from tests import fake_herdr as F

NOT_FOUND = F.err("agent_not_found", "agent target w1 not found", "cli:agent:get")


class WaitReportTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ho-wait-")
        self.report = os.path.join(self.dir, "report.md")

    def _fake(self, entries):
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        return fake

    def _wait(self, fake, extra=(), timeout_ms="1500"):
        return F.run("wait_report.py", ["--target", "w1", "--report", self.report, "--timeout-ms", timeout_ms,
                                        "--hold-ms", "300", "--poll-ms", "100", *extra], fake.env())

    def _write_later(self, delay_s: float, text: str = "HOSMOKE_1_OK w8T:pV\n"):
        def write():
            with open(self.report + ".tmp", "w", encoding="utf-8") as fh:
                fh.write(text)
            os.replace(self.report + ".tmp", self.report)
        t = threading.Timer(delay_s, write)
        t.start()
        self.addCleanup(t.cancel)

    def _status(self, *lines):
        with open(self.report + ".status", "a", encoding="utf-8") as fh:
            fh.writelines(line + "\n" for line in lines)

    def test_wait_report_needs_decision_before_violation(self):
        """A worker that asked and ended its turn is needs_decision, not protocol_violation."""
        self._status("paused: reading the schema", "needs-decision: keep the old column or drop it?")
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("idle"), "count": -1}])
        code, out, _, _ = self._wait(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "needs_decision")
        self.assertEqual(out["error"]["line"], "needs-decision: keep the old column or drop it?")
        self.assertEqual(out["error"]["status_lines"], 2)
        self.assertEqual(out["error"]["status_file"], self.report + ".status")

    def test_wait_report_status_from_skips_answered(self):
        self._status("needs-decision: which branch?")
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("working"), "count": -1}])
        self._write_later(0.3)
        code, out, _, _ = self._wait(fake, extra=("--status-from", "1"), timeout_ms="5000")
        self.assertEqual(code, 0, out)

    def test_wait_report_worker_blocked_line(self):
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("working"), "count": -1}])
        threading.Timer(0.3, self._status, args=("blocked: tests need a database that is not running",)).start()
        code, out, _, _ = self._wait(fake, timeout_ms="5000")
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "worker_blocked")
        self.assertEqual(out["error"]["status_lines"], 1)

    def test_wait_report_paused_only_is_still_violation(self):
        self._status("paused: waiting on nothing")
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("done"), "count": -1}])
        code, out, _, _ = self._wait(fake)
        self.assertEqual(out["error"]["code"], "protocol_violation")

    def test_wait_report_report_wins_over_status(self):
        self._status("needs-decision: stale question")
        with open(self.report, "w", encoding="utf-8") as fh:
            fh.write("done\n")
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("working"), "count": -1}])
        code, out, _, _ = self._wait(fake)
        self.assertEqual(code, 0, out)

    def test_wait_report_relative_path_rejected(self):
        fake = self._fake([])
        code, out, _, _ = F.run("wait_report.py", ["--target", "w1", "--report", "rel/report.md"], fake.env())
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["code"], "report_not_absolute")
        self.assertEqual(fake.calls(), [])

    def test_wait_report_tmp_only_times_out(self):
        with open(self.report + ".tmp", "w", encoding="utf-8") as fh:
            fh.write("partial")
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("working"), "count": -1}])
        code, out, _, _ = self._wait(fake, timeout_ms="600")
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "timeout")

    def test_wait_report_file_appears(self):
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("working"), "count": -1}])
        self._write_later(0.4)
        code, out, _, _ = self._wait(fake, timeout_ms="5000")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["report"], self.report)
        self.assertEqual(out["result"]["bytes"], os.path.getsize(self.report))

    def test_wait_report_no_deadline_keeps_waiting(self):
        """With no --timeout-ms the wait has no wall clock: a working worker is never failed."""
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("working"), "count": -1}])
        with self.assertRaises(subprocess.TimeoutExpired):
            F.run("wait_report.py", ["--target", "w1", "--report", self.report,
                                     "--hold-ms", "300", "--poll-ms", "100"], fake.env(), timeout=2)

    def test_wait_report_no_deadline_still_returns_on_file(self):
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("working"), "count": -1}])
        self._write_later(0.4)
        code, out, _, _ = F.run("wait_report.py", ["--target", "w1", "--report", self.report,
                                                   "--hold-ms", "300", "--poll-ms", "100"], fake.env(), timeout=10)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["report"], self.report)

    def test_wait_report_blocked(self):
        fake = self._fake([
            {"match": ["agent", "get", "w1"], "stdout": F.agent_info("blocked"), "count": -1},
            {"match": ["agent", "explain", "w1"], "stdout": json.dumps({"why": "permission prompt"}) + "\n"},
        ])
        code, out, _, _ = self._wait(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "blocked")
        self.assertIn("permission prompt", out["error"]["message"])

    def test_wait_report_died(self):
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": "", "stderr": NOT_FOUND, "exit": 1, "count": -1}])
        code, out, _, _ = self._wait(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "died")

    def test_wait_report_done_held_is_protocol_violation(self):
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("done"), "count": -1}])
        code, out, _, _ = self._wait(fake, timeout_ms="5000")
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "protocol_violation")

    def test_wait_report_protocol_violation_names_the_hold(self):
        """There is one hold and the message names it; no ledger flag selects a longer one."""
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("done"), "count": -1}])
        code, out, _, _ = self._wait(fake, timeout_ms="5000")
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "protocol_violation")
        self.assertIn("300 ms (--hold-ms)", out["error"]["message"])

    def test_wait_report_created_file_is_unknown(self):
        """--created-file went with the subagent hold: argparse rejects it, usage on stderr, empty stdout."""
        fake = self._fake([])
        code, out, _, err = F.run("wait_report.py", ["--target", "w1", "--report", self.report,
                                                     "--created-file", os.path.join(self.dir, "l.json")], fake.env())
        self.assertEqual(code, 2)
        self.assertIsNone(out)
        self.assertIn("unrecognized arguments", err)

    def test_wait_report_other_get_error(self):
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": "",
                            "stderr": F.err("some_other_code", "x", "cli:agent:get"), "exit": 1, "count": -1}])
        code, out, _, _ = self._wait(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "error")
        self.assertIn("some_other_code", out["error"]["message"])


    def test_large_blocked_explain_saved_outside_stdout(self):
        fake = self._fake([
            {"match": ["agent", "get", "w1"], "stdout": F.agent_info("blocked")},
            {"match": ["agent", "explain", "w1"], "stdout": F.ok({"explain": "x" * 7005})},
        ])
        code, out, stdout, _ = self._wait(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "blocked")
        self.assertLessEqual(len(stdout.encode()), 1024)
        self.assertEqual(os.path.dirname(out["detail_path"]), self.dir)
        with open(out["detail_path"], encoding="utf-8") as fh:
            full = json.load(fh)
        self.assertIn("x" * 7005, full["error"]["message"])
