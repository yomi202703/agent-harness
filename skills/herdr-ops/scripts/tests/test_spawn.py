import json
import os
import tempfile
import unittest

import codex_client
import flags
import measure
from pathlib import Path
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

    def _name_retry_entries(self, second=None, close=None, live=True):
        entries = [
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start", "w1"], "stderr": F.err("agent_name_not_found"), "exit": 1},
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tR"] if live else [])},
        ]
        if live:
            entries.append(close or {"match": ["tab", "close", "w8T:tR"], "stdout": F.TAB_CLOSE_OK})
            entries.append({"match": ["tab", "list"], "stdout": F.tab_list([])})
        entries.extend([
            {"match": ["tab", "create"], "stdout": F.tab_create("w8T:tS", "w8T:pW")},
            second or {"match": ["agent", "start", "w1"],
                       "stdout": F.agent_start("w1", "w8T:tS", "w8T:pW")},
        ])
        return entries

    def test_environment_confirmed_before_start_and_values_never_recorded(self):
        injected = Path(self.dir) / "injected"
        value = f"odd ' quotes $(touch {injected}) `false` ; \n\x03日本語\n"
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["pane", "run"], "shell": ["CODEX_HOME", "WORKER_LABEL"], "stdout": F.ok({"type": "ok"})},
            {"match": ["pane", "read"], "pane_output": True},
            {"match": ["agent", "start"], "stdout": F.agent_start()},
        ])
        code, out, stdout, stderr = self._spawn(fake, ["--env", "CODEX_HOME=" + value,
            "--env", "WORKER_LABEL=", "--env", "WORKER_LABEL=separate"])
        self.assertEqual(code, 0, (out, stderr))
        capture = Path(fake.script + ".shell-output").read_text().splitlines()[-1]
        self.assertEqual(json.loads(capture), {"CODEX_HOME": value, "WORKER_LABEL": "separate"})
        self.assertFalse(injected.exists())
        calls = fake.calls()
        self.assertEqual([c[:2] for c in calls], [["tab", "create"], ["pane", "run"], ["pane", "read"], ["agent", "start"]])
        self.assertEqual(out["result"]["env_keys"], ["CODEX_HOME", "WORKER_LABEL"])
        self.assertEqual(self._ledger()["created"][0]["spawn_state"], "running")
        for path in Path(self.dir).glob("*"):
            if path.is_file():
                self.assertNotIn(value, path.read_text(), path)
                self.assertNotIn(json.dumps(value)[1:-1], path.read_text(), path)
        self.assertNotIn(value, stdout + stderr)

    def test_environment_refuses_credentials_and_bad_keys_before_allocation(self):
        for key in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "WORK_TOKEN",
                    "WORK_SECRET", "WORK_PASSWORD", "HERDR_ENV", "HERDR_OTHER", "1BAD", "X-Y", "X;false"):
            fake = self._fake([])
            code, out, stdout, stderr = self._spawn(fake, ["--env", key + "=private-value"])
            self.assertEqual((code, out["error"]["code"]), (2, "bad_env"))
            self.assertEqual(fake.calls(), [])
            self.assertNotIn("private-value", stdout + stderr)

    def test_unconfirmed_environment_does_not_start_and_marks_failed(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["pane", "run"], "stdout": F.err("timeout", "private-value"), "exit": 1},
        ])
        code, out, stdout, stderr = self._spawn(fake, ["--env", "CODEX_HOME=private-value"])
        self.assertEqual((code, out["error"]["code"]), (1, "env_unconfirmed"))
        self.assertFalse(any(c[:2] == ["agent", "start"] for c in fake.calls()))
        self.assertEqual(self._ledger()["created"][0]["spawn_state"], "failed")
        self.assertNotIn("private-value", stdout + stderr)

    def test_export_ack_without_marker_never_starts(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["pane", "run"], "stdout": F.ok({"type": "ok"})},
            {"match": ["pane", "read"], "stdout": F.ok({"read": {"text": "shell prompt"}}), "count": -1},
        ])
        from tests.test_wait_any import launch_fault
        code, out, _ = launch_fault("spawn", ["--name", "w1", "--created-file", self.ledger,
            "--env", "CODEX_HOME=private-value"], fake, "cli.ENV_TIMEOUT_S = 0.1")
        self.assertEqual((code, out["error"]["code"]), (1, "env_unconfirmed"))
        self.assertFalse(any(c[:2] == ["agent", "start"] for c in fake.calls()))
        self.assertEqual(self._ledger()["created"][0]["spawn_state"], "failed")

    def test_start_failure_marks_failed_for_waiter(self):
        fake = self._fake([
            {"match": ["tab", "create"], "stdout": F.tab_create()},
            {"match": ["agent", "start"], "stdout": F.err("start_failed"), "exit": 1},
        ])
        code, out, _, _ = self._spawn(fake)
        self.assertEqual(code, 1, out)
        self.assertEqual(self._ledger()["created"][0]["spawn_state"], "failed")
        code, out, _, _ = F.run("wait_any.py", ["--created-file", self.ledger, "--timeout-ms", "0"], fake.env())
        self.assertEqual(code, 0, out)
        self.assertEqual([e["kind"] for e in out["result"]["events"]], ["failed"])

    def test_name_not_found_retries_once_in_fresh_tab(self):
        fake = self._fake(self._name_retry_entries())
        code, out, _, _ = self._spawn(fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["attempts"], 2)
        self.assertEqual(out["result"]["tab_id"], "w8T:tS")
        calls = fake.calls()
        starts = [c for c in calls if c[:2] == ["agent", "start"]]
        self.assertEqual(len(starts), 2)
        self.assertEqual(starts[0][:5], starts[1][:5])
        self.assertEqual(starts[0][7:], starts[1][7:])
        self.assertEqual([c[6] for c in starts], ["w8T:pV", "w8T:pW"])
        creates = [c for c in calls if c[:2] == ["tab", "create"]]
        self.assertEqual(creates[0], creates[1])
        self.assertIn("--no-focus", creates[1])
        close_index = calls.index(["tab", "close", "w8T:tR"])
        self.assertLess(calls.index(starts[0]), close_index)
        self.assertLess(close_index, calls.index(starts[1]))
        counts = measure.aggregate([measure.read_trace(Path(self.dir))])
        self.assertEqual(counts["agent_name_not_found"], 1)
        self.assertEqual(counts["retries"]["agent_name_not_found"], 1)

    def test_second_name_not_found_is_terminal(self):
        fake = self._fake(self._name_retry_entries(second={
            "match": ["agent", "start", "w1"], "stderr": F.err("agent_name_not_found"), "exit": 1}))
        code, out, _, _ = self._spawn(fake)
        self.assertEqual((code, out["error"]["code"]), (1, "agent_name_not_found"))
        for tab_id in ("w8T:tR", "w8T:tS"):
            self.assertIn(tab_id, out["error"]["message"])
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "start"]]), 2)
        self.assertFalse(self._ledger()["created"][0]["started"])

    def test_failed_tab_retired_and_cleanup_does_not_close_it_again(self):
        fake = self._fake(self._name_retry_entries() + [
            # Even if the old id appears live, cleanup must ignore the retired entry.
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tR", "w8T:tS"])},
            {"match": ["tab", "close", "w8T:tS"], "stdout": F.TAB_CLOSE_OK},
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tR"])},
        ])
        code, out, _, _ = self._spawn(fake)
        self.assertEqual(code, 0, out)
        ledger = self._ledger()
        self.assertEqual([e["tab_id"] for e in ledger["created"]], ["w8T:tS"])
        retired, = ledger["closed"]
        self.assertEqual(retired["tab_id"], "w8T:tR")
        self.assertTrue(retired["closed_at"])
        self.assertFalse(retired["started"])
        self.assertEqual(retired["attempt_id"], ledger["created"][0]["attempt_id"])
        code, out, _, _ = F.run("cleanup.py", ["--created-file", self.ledger], fake.env())
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["closed"], ["w8T:tS"])
        self.assertEqual(fake.calls().count(["tab", "close", "w8T:tR"]), 1)

    def test_name_not_found_close_failure_stops_without_new_tab(self):
        for close in (
            {"match": ["tab", "close", "w8T:tR"], "stderr": F.err("close_failed"), "exit": 1},
            {"match": ["tab", "close", "w8T:tR"], "stdout": F.ok({"type": "unexpected"})},
        ):
            with self.subTest(close=close):
                fake = self._fake(self._name_retry_entries(close=close))
                code, out, _, _ = self._spawn(fake)
                self.assertEqual((code, out["error"]["code"]), (1, "agent_name_not_found"))
                self.assertIn("w8T:tR", out["error"]["message"])
                self.assertIn("retry tab not created", out["error"]["message"])
                self.assertEqual(len([c for c in fake.calls() if c[:2] == ["tab", "create"]]), 1)
                self.assertEqual(self._ledger()["created"][-1]["tab_id"], "w8T:tR")

    def test_name_not_found_already_absent_tab_retries(self):
        fake = self._fake(self._name_retry_entries(live=False))
        code, out, _, _ = self._spawn(fake)
        self.assertEqual(code, 0, out)
        self.assertFalse(any(c[:2] == ["tab", "close"] for c in fake.calls()))
        self.assertEqual(self._ledger()["closed"][0]["tab_id"], "w8T:tR")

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
        self.assertTrue(base <= set(entry) <= base | {"status_before", "run_id", "worker_id", "attempt_id", "report", "status_file", "spawn_state", "env_keys"}, set(entry))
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
        self.assertEqual((out["result"]["model"], out["result"]["effort"]), (codex_client.MODEL, codex_client.TUI_EFFORT))
        start = [c for c in fake.calls() if c[:2] == ["agent", "start"]][0]
        agent = start[start.index("--") + 1:]
        self.assertEqual(agent[agent.index("-m") + 1], codex_client.MODEL)
        self.assertIn(f"model_reasoning_effort={codex_client.TUI_EFFORT}", agent)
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
