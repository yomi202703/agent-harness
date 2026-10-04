import unittest
from pathlib import Path
import tempfile
import json

from tests import fake_herdr as F

WORKING = F.agent_info("working", cmd_id="cli:agent:wait")
WAIT_TIMEOUT = F.err("timeout", "timed out", "cli:agent:wait")


class DeliverTests(unittest.TestCase):
    def _fake(self, entries, prior_status="idle"):
        fake = F.FakeHerdr([{ "match": ["agent", "get"], "stdout": F.agent_info(prior_status)}, *entries])
        self.addCleanup(fake.close)
        return fake

    def _deliver(self, fake, timeout_ms="500"):
        return F.run("deliver.py", ["--target", "w1", "--text", "hello", "--timeout-ms", timeout_ms], fake.env())

    def test_deliver_blocked(self):
        fake = self._fake([
            {"match": ["agent", "prompt", "w1"], "stdout": "", "stderr": F.err("agent_blocked", "", "cli:agent:prompt"), "exit": 1},
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "blocked")
        self.assertEqual([c for c in fake.calls() if c[:2] == ["agent", "wait"]], [])

    def test_deliver_ok_single_prompt(self):
        fake = self._fake([
            {"match": ["agent", "prompt", "w1", "hello"], "stdout": F.agent_info("idle", cmd_id="cli:agent:prompt")},
            {"match": ["agent", "wait", "w1", "--until", "working"], "stdout": WORKING},
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["prompts"], 1)
        self.assertEqual(out["result"]["prompt_exit"], 0)

    def test_deliver_stalled_after_two_prompts(self):
        fake = self._fake([
            {"match": ["agent", "prompt", "w1"], "stdout": F.agent_info("idle", cmd_id="cli:agent:prompt"), "count": -1},
            {"match": ["agent", "wait", "w1"], "stdout": "", "stderr": WAIT_TIMEOUT, "exit": 1, "count": -1},
            {"match": ["agent", "get", "w1"], "stdout": F.agent_info("idle"), "count": -1},
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "agent_prompt_stalled")
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "prompt"]]), 2)

    def test_deliver_never_passes_wait_flag(self):
        fake = self._fake([
            {"match": ["agent", "prompt", "w1"], "stdout": F.agent_info("idle", cmd_id="cli:agent:prompt"), "count": -1},
            {"match": ["agent", "wait", "w1"], "stdout": "", "stderr": WAIT_TIMEOUT, "exit": 1, "count": -1},
            {"match": ["agent", "get", "w1"], "stdout": F.agent_info("idle"), "count": -1},
        ])
        self._deliver(fake)
        for call in fake.calls():
            self.assertNotIn("--wait", call)


    def test_task_envelope_and_raw_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            task = root / "task.txt"
            task.write_text("Do the assigned task.\n")
            report = root / "report.md"
            fake = self._fake([
                {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": -1},
                {"match": ["agent", "wait"], "stdout": F.agent_info("done"), "count": -1},
                {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
            ])
            code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--task-file", str(task),
                         "--report", str(report), "--writer"], fake.env())
            self.assertEqual(code, 0, out)
            brief = (root / "brief.txt").read_text()
            self.assertEqual(fake.calls()[1][-1], brief)
            for token in (str(report), str(report) + ".tmp", str(report) + ".status",
                          "herdr server stop", "herdr update", "herdr machine", "herdr --machine",
                          "any herdr leaf with no arguments", "close nothing you did not create",
                          "needs-decision: <question>", "blocked: <why>", "do not push, merge or rebase"):
                self.assertIn(token, brief)
            self.assertTrue(brief.endswith(task.read_text()))
            self.assertTrue((root / "trace.jsonl").exists())
            code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--text-file", str(task)], fake.env())
            self.assertEqual(code, 0, out)
            self.assertEqual(fake.calls()[4][-1], task.read_text())

    def test_task_requires_absolute_report_before_prompt(self):
        for flags in ([], ["--report", "relative.md"]):
            fake = self._fake([])
            code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--task-file", "missing", *flags], fake.env())
            self.assertEqual(code, 2)
            self.assertEqual(out["error"]["code"], "report_not_absolute")
            self.assertEqual(fake.calls(), [])

    def test_wait_done_confirms_delivery(self):
        fake = self._fake([
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "wait", "w1", "--until", "working", "--until", "done"],
             "stdout": F.agent_info("done")},
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["prompts"], 1)
        self.assertEqual(out["result"]["prior_status"], "idle")

    def test_get_branches_never_duplicate_an_active_task(self):
        for status in ("working", "done", "blocked", "starting", None):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as directory:
                fake = self._fake([
                    {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")},
                    {"match": ["agent", "wait"], "stderr": WAIT_TIMEOUT, "exit": 1},
                    {"match": ["agent", "get"], "stdout": F.agent_info(status)},
                ])
                trace = Path(directory) / "trace.jsonl"
                code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--text", "hi"],
                                       fake.env(HERDR_OPS_TRACE=str(trace)))
                if status in ("working", "done"):
                    self.assertEqual(code, 0, out)
                    self.assertEqual(out["result"]["confirmed_by"], "agent_get")
                else:
                    self.assertEqual(code, 1)
                    self.assertEqual(out["error"]["code"], "blocked" if status == "blocked" else "delivery_unconfirmed")
                self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "prompt"]]), 1)
                self.assertNotIn("reprompt", [json.loads(x)["event"] for x in trace.read_text().splitlines()])

    def test_get_failure_does_not_resend(self):
        fake = self._fake([
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")},
            {"match": ["agent", "wait"], "stderr": WAIT_TIMEOUT, "exit": 1},
            {"match": ["agent", "get"], "stderr": F.err("agent_not_found"), "exit": 1},
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "delivery_unconfirmed")
        self.assertEqual(len(fake.calls()), 4)

    def test_idle_or_ready_allows_one_resend(self):
        for status in ("idle", "ready"):
            fake = self._fake([
                {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": -1},
                {"match": ["agent", "wait"], "stderr": WAIT_TIMEOUT, "exit": 1},
                {"match": ["agent", "get"], "stdout": F.agent_info(status)},
                {"match": ["agent", "wait"], "stdout": WORKING},
            ])
            code, out, _, _ = self._deliver(fake)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["result"]["prompts"], 2)
            self.assertEqual([c[:2] for c in fake.calls()], [
                ["agent", "get"], ["agent", "prompt"], ["agent", "wait"], ["agent", "get"],
                ["agent", "prompt"], ["agent", "wait"]])


    def test_prior_done_still_done_is_unconfirmed_without_resend(self):
        fake = self._fake([
            {"match": ["agent", "prompt"], "stdout": F.agent_info("done")},
            {"match": ["agent", "wait"], "stdout": F.agent_info("done")},
            {"match": ["agent", "get"], "stdout": F.agent_info("done")},
        ], prior_status="done")
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "delivery_unconfirmed")
        self.assertEqual([c[:2] for c in fake.calls()], [
            ["agent", "get"], ["agent", "prompt"], ["agent", "wait"], ["agent", "get"]])

    def test_prior_done_then_working_is_delivered(self):
        fake = self._fake([
            {"match": ["agent", "prompt"], "stdout": F.agent_info("done")},
            {"match": ["agent", "wait"], "stdout": WORKING},
        ], prior_status="done")
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["prior_status"], "done")
        self.assertEqual(out["result"]["prompts"], 1)

    def test_prior_done_get_observes_status_change(self):
        for status in ("working", "idle", "ready", "starting"):
            fake = self._fake([
                {"match": ["agent", "prompt"], "stdout": F.agent_info("done")},
                {"match": ["agent", "wait"], "stdout": F.agent_info("done")},
                {"match": ["agent", "get"], "stdout": F.agent_info(status)},
            ], prior_status="done")
            code, out, _, _ = self._deliver(fake)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["result"]["prior_status"], "done")
            self.assertEqual(out["result"]["confirmed_by"], "agent_get")
            self.assertEqual(out["result"]["prompts"], 1)

    def test_prior_get_failure_sends_nothing(self):
        fake = F.FakeHerdr([{"match": ["agent", "get"], "stderr": F.err("agent_not_found"), "exit": 1}])
        self.addCleanup(fake.close)
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "delivery_unconfirmed")
        self.assertEqual([c[:2] for c in fake.calls()], [["agent", "get"]])
