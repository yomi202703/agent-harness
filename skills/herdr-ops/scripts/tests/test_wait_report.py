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

    def _subagent_ledger(self):
        ledger = os.path.join(self.dir, "ledger.json")
        with open(ledger, "w", encoding="utf-8") as fh:
            json.dump({"run_id": "r", "started_at": "2026-09-09T00:00:00+00:00", "workspace": "w8T",
                       "created": [{"tab_id": "w8T:tR", "pane_id": "w8T:pV", "name": "w1", "kind": "grok",
                                    "subagents": True, "started": True, "created_at": "2026-09-09T00:00:00+00:00"}]}, fh)
        return ledger

    def test_wait_report_subagents_outlast_the_short_hold(self):
        """A fan-out worker whose pane reads `done` is not failed at --hold-ms."""
        ledger = self._subagent_ledger()
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("done"), "count": -1}])
        self._write_later(0.8)
        code, out, _, _ = self._wait(fake, ["--created-file", ledger], timeout_ms="5000")
        self.assertEqual(code, 0, out)
        self.assertGreater(out["result"]["waited_ms"], 300)

    def test_wait_report_subagent_hold_still_ends_in_protocol_violation(self):
        """The settled check is held for a fan-out worker, not skipped: it still fires."""
        ledger = self._subagent_ledger()
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("done"), "count": -1}])
        code, out, _, _ = self._wait(fake, ["--created-file", ledger, "--subagent-hold-ms", "700"],
                                     timeout_ms="5000")
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "protocol_violation")
        self.assertIn("--subagent-hold-ms", out["error"]["message"])

    def test_wait_report_subagents_no_deadline_is_not_an_unbounded_wait(self):
        """The mode the upgrade recipe prescribes -- fan-out, no --timeout-ms -- still terminates."""
        ledger = self._subagent_ledger()
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": F.agent_info("done"), "count": -1}])
        code, out, _, _ = F.run("wait_report.py", ["--target", "w1", "--report", self.report,
                                                   "--created-file", ledger, "--hold-ms", "300",
                                                   "--subagent-hold-ms", "700", "--poll-ms", "100"],
                                fake.env(), timeout=10)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "protocol_violation")

    def test_wait_report_other_get_error(self):
        fake = self._fake([{"match": ["agent", "get", "w1"], "stdout": "",
                            "stderr": F.err("some_other_code", "x", "cli:agent:get"), "exit": 1, "count": -1}])
        code, out, _, _ = self._wait(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "error")
        self.assertIn("some_other_code", out["error"]["message"])
