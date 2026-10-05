import json
import os
import tempfile
import unittest

import codex_client
import flags
from tests import fake_herdr as F

BUSY = F.err("agent_pane_busy", "pane is busy", "cli:agent:start")


class SpawnTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="ho-spawn-")
        self.ledger = os.path.join(self.dir, "ledger.json")

    def _fake(self, entries):
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        return fake

    def _spawn(self, fake, extra=()):
        return F.run(
            "spawn.py",
            ["--kind", "claude", "--model", "caller-model", "--name", "w1", "--created-file", self.ledger, *extra],
            fake.env(),
        )

    def _ledger(self):
        with open(self.ledger, "r", encoding="utf-8") as fh:
            return json.load(fh)

    def test_spawn_busy_twice_then_ok(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["pane", "process-info", "--pane", "w8T:pV"], "stdout": F.process_info([F.PROC_ZSH]), "count": -1},
            {"match": ["agent", "start", "w1"], "stdout": "", "stderr": BUSY, "exit": 1, "count": 2},
            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
        ])
        code, out, _, _ = self._spawn(fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["attempts"], 3)
        self.assertEqual(out["result"]["tab_id"], "w8T:tR")
        led = self._ledger()
        self.assertEqual(len(led["created"]), 1)
        self.assertTrue(led["created"][0]["started"])
        start = [c for c in fake.calls() if c[:2] == ["agent", "start"]][0]
        self.assertEqual(start[:7], ["agent", "start", "w1", "--kind", "claude", "--pane", "w8T:pV"])
        self.assertIn("--", start)
        self.assertEqual(start[start.index("--model") + 1], "caller-model")

    def test_spawn_busy_eight_times_timeout(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["pane", "process-info"], "stdout": F.process_info([F.PROC_ZSH]), "count": -1},
            {"match": ["agent", "start", "w1"], "stdout": "", "stderr": BUSY, "exit": 1, "count": -1},
        ])
        code, out, _, _ = self._spawn(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "timeout")
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "start"]]), 8)
        led = self._ledger()
        self.assertEqual(len(led["created"]), 1)
        self.assertFalse(led["created"][0]["started"])
        self.assertEqual(led["created"][0]["tab_id"], "w8T:tR")

    def test_spawn_occupied(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start", "w1"], "stdout": "", "stderr": BUSY, "exit": 1, "count": -1},
            {"match": ["pane", "process-info"], "stdout": F.process_info([F.PROC_CLAUDE]), "count": -1},
        ])
        code, out, _, _ = self._spawn(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "occupied")
        led = self._ledger()
        self.assertEqual(len(led["created"]), 1)
        self.assertFalse(led["created"][0]["started"])

    def test_spawn_shell_foreground_keeps_retrying(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start", "w1"], "stdout": "", "stderr": BUSY, "exit": 1, "count": 3},
            {"match": ["pane", "process-info"], "stdout": F.process_info([F.PROC_ZSH]), "count": -1},
            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
        ])
        code, out, _, _ = self._spawn(fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["attempts"], 4)
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["pane", "process-info"]]), 3)

    def test_spawn_focus_rejected(self):
        fake = self._fake([])
        code, _, _, _ = self._spawn(fake, ["--focus"])
        self.assertEqual(code, 2)
        self.assertEqual(fake.calls(), [])

    def test_spawn_from_pane_rejected(self):
        fake = self._fake([])
        code, _, _, _ = self._spawn(fake, ["--from-pane", "x"])
        self.assertEqual(code, 2)
        self.assertEqual(fake.calls(), [])

    def test_spawn_defaults_to_claude_without_model(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
        ])
        code, out, _, _ = F.run("spawn.py", ["--name", "w1", "--created-file", self.ledger], fake.env())
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["kind"], "claude")
        self.assertIsNone(out["result"]["model"])
        self.assertNotIn("--", fake.calls()[-1])

    def test_spawn_creates_ledger(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
        ])
        self.assertFalse(os.path.exists(self.ledger))
        code, out, _, _ = self._spawn(fake)
        self.assertEqual(code, 0, out)
        led = self._ledger()
        self.assertEqual(set(led), {"run_id", "started_at", "orchestrator_pane", "orchestrator_tab", "workspace", "created"})
        self.assertEqual(led["workspace"], "w8T")
        self.assertEqual(led["orchestrator_pane"], "w8T:p1")
        entry = led["created"][0]
        base = {"tab_id", "pane_id", "name", "kind", "model", "effort", "started", "created_at", "write", "cwd"}
        # status_before is recorded only when the reader's cwd is in a git work tree.
        self.assertTrue(base <= set(entry) <= base | {"status_before", "run_id", "worker_id", "attempt_id", "report", "status_file"}, set(entry))
        self.assertFalse(entry["write"])
        self.assertEqual(entry["model"], "caller-model")
        self.assertIsNone(entry["effort"])
        self.assertEqual((entry["tab_id"], entry["pane_id"], entry["name"], entry["kind"], entry["started"]),
                         ("w8T:tR", "w8T:pV", "w1", "claude", True))
        tab = [c for c in fake.calls() if c[:2] == ["tab", "create"]][0]
        self.assertIn("--no-focus", tab)
        self.assertNotIn("--focus", tab)

    def _fake_codex(self, fake, script):
        # A stand-in `codex` on the fake's PATH: `codex --version` is the
        # only call check_version makes. No live codex is run.
        path = os.path.join(fake.dir, "codex")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\n" + script)
        os.chmod(path, 0o755)

    def _spawn_codex(self, fake, extra=()):
        return F.run(
            "spawn.py",
            ["--kind", "codex", "--name", "w1", "--created-file", self.ledger, *extra],
            fake.env(TMPDIR=self.dir, CODEX_OPS_STATE=os.path.join(self.dir, "codex-ops")),
        )

    def test_spawn_codex_lands_on_the_pin(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
        ])
        self._fake_codex(fake, f"echo 'codex-cli {codex_client.TESTED_VERSION}'\n")
        code, out, _, err = self._spawn_codex(fake)
        self.assertEqual(code, 0, (out, err))
        self.assertEqual((out["result"]["model"], out["result"]["effort"]), (codex_client.MODEL, codex_client.EFFORT))
        start = [c for c in fake.calls() if c[:2] == ["agent", "start"]][0]
        agent = start[start.index("--") + 1:]
        self.assertEqual(agent[agent.index("-m") + 1], codex_client.MODEL)
        self.assertIn(f"model_reasoning_effort={codex_client.EFFORT}", agent)
        at = agent.index("agents.enabled=false") - 1
        self.assertEqual(agent[at:at + 6], list(codex_client.DEPTH0_ARGS))
        self.assertEqual(agent[-1], codex_client.BYPASS_FLAG)
        self.assertNotIn("--deny", agent)

    def test_spawn_codex_refusal_is_clean(self):
        fake = self._fake([{"match": ["tab", "create"], "stdout": F.tab_create()}])
        self._fake_codex(fake, "echo 'codex-cli 0.158.0'\n")
        code, out, raw, err = self._spawn_codex(fake)
        self.assertEqual(code, 2, (raw, err))
        self.assertEqual(out["error"]["code"], "codex_refused")
        self.assertIn("0.158.0", out["error"]["message"])
        self.assertNotIn("Traceback", err)
        self.assertEqual(fake.calls(), [])
        self.assertFalse(os.path.exists(self.ledger))

    def test_spawn_raw_argv_is_unchanged(self):
        for kind in ("claude", "custom"):
            with self.subTest(kind=kind):
                fake = self._fake([
                    {"match": ["tab", "create"], "stdout": F.tab_create()},
                    {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
                ])
                code, out, _, _ = F.run("spawn.py", ["--kind", kind, "--name", "w1",
                    "--created-file", self.ledger, "--", "--custom-flag", "literal"], fake.env())
                self.assertEqual(code, 0, out)
                start = fake.calls()[-1]
                self.assertEqual(start[start.index("--") + 1:], ["--custom-flag", "literal"])

    def test_spawn_argument_refusals_create_nothing(self):
        cases = [
            (["--kind", "claude", "--effort", "high"], "effort_unsupported"),
            (["--kind", "custom", "--model", "m"], "model_unsupported"),
            (["--kind", "custom", "--effort", "high"], "model_unsupported"),
            (["--model", "m", "--", "raw"], "model_and_argv"),
            (["--effort", "high", "--", "raw"], "model_and_argv"),
        ]
        for extra, expected in cases:
            with self.subTest(expected=expected, extra=extra):
                fake = self._fake([])
                code, out, _, _ = F.run("spawn.py", ["--name", "w1", "--created-file", self.ledger, *extra], fake.env())
                self.assertEqual((code, out["error"]["code"]), (2, expected))
                self.assertEqual(fake.calls(), [])
                self.assertFalse(os.path.exists(self.ledger))
