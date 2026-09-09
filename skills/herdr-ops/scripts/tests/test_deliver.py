import unittest

from tests import fake_herdr as F

WORKING = F.agent_info("working", cmd_id="cli:agent:wait")
WAIT_TIMEOUT = F.err("timeout", "timed out", "cli:agent:wait")


class DeliverTests(unittest.TestCase):
    def _fake(self, entries):
        fake = F.FakeHerdr(entries)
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
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "agent_prompt_stalled")
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "prompt"]]), 2)

    def test_deliver_never_passes_wait_flag(self):
        fake = self._fake([
            {"match": ["agent", "prompt", "w1"], "stdout": F.agent_info("idle", cmd_id="cli:agent:prompt"), "count": -1},
            {"match": ["agent", "wait", "w1"], "stdout": "", "stderr": WAIT_TIMEOUT, "exit": 1, "count": -1},
        ])
        self._deliver(fake)
        for call in fake.calls():
            self.assertNotIn("--wait", call)
