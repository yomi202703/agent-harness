import time
import os
import unittest
from pathlib import Path
import tempfile
import json
import shlex

from tests import fake_herdr as F
import codex_client
import _start as S

WORKING = F.agent_info("working", cmd_id="cli:agent:wait")
WAIT_TIMEOUT = F.err("timeout", "timed out", "cli:agent:wait")


class DeliverTests(unittest.TestCase):
    def _fake(self, entries, prior_status="idle"):
        fake = F.FakeHerdr([{ "match": ["agent", "get"], "stdout": F.agent_info(prior_status)}, *entries])
        self.addCleanup(fake.close)
        return fake

    def _deliver(self, fake, timeout_ms="500"):
        return F.call("deliver.py", ["--target", "w1", "--text", "hello", "--timeout-ms", timeout_ms], fake.env())

    def test_deliver_blocked(self):
        fake = self._fake([
            {"match": ["agent", "prompt", "w1"], "stdout": "", "stderr": F.err("agent_blocked", "", "cli:agent:prompt"), "exit": 1},
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "blocked")
        self.assertEqual([c for c in fake.calls() if c[:2] == ["agent", "wait"]], [])

    def test_terminal_ledger_refusals_are_marked_nonrecoverable_before_send(self):
        for cause in ("missing", "corrupt", "shape", "entries", "identity"):
            with self.subTest(cause=cause), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                ledger = root / "ledger.json"
                if cause == "corrupt":
                    ledger.write_text("{broken")
                elif cause == "shape":
                    ledger.write_text("[]")
                elif cause == "entries":
                    ledger.write_text(json.dumps({"run_id": "test", "created": [42]}))
                elif cause == "identity":
                    ledger.write_text(json.dumps({"run_id": "test", "created": []}))
                    (root / "wait-state.json").write_text(json.dumps({"version": 1, "run_id": "other"}))
                fake = self._fake([])
                code, out, _, stderr = F.call("deliver.py", ["--target", "w1", "--created-file", str(ledger),
                    "--text", "hello"], fake.env())
                self.assertEqual(code, 2, (out, stderr))
                self.assertFalse(out["error"]["recoverable"])
                if cause == "identity":
                    self.assertEqual(out["error"]["code"], "run_identity_mismatch")
                self.assertEqual(fake.calls(), [])

    def test_prompt_refusal_recoverability_is_declared_by_delivery(self):
        for cause, recoverable in (("agent_not_ready", True), ("agent_blocked", True),
                                    ("timeout", True), ("socket_error", True), ("invalid_request", False)):
            with self.subTest(cause=cause):
                fake = self._fake([{"match": ["agent", "prompt"], "stdout": F.err(cause), "exit": 1}])
                code, out, _, _ = self._deliver(fake)
                self.assertEqual(code, 1 if recoverable else 2, out)
                self.assertEqual(out["error"]["recoverable"], recoverable)
                self.assertEqual([c[:2] for c in fake.calls()], [["agent", "get"], ["agent", "prompt"]])

    def test_deliver_ok_single_prompt(self):
        fake = self._fake([
            {"match": ["agent", "prompt", "w1", "hello"], "stdout": F.agent_info("idle", cmd_id="cli:agent:prompt")},
            {"match": ["agent", "wait", "w1", "--until", "working"], "stdout": WORKING},
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["prompts"], 1)
        self.assertEqual(out["result"]["prompt_exit"], 0)

    def test_prompt_timeout_default_and_measurement(self):
        fake = self._fake([
            {"match": ["agent", "prompt", "w1", "hello"], "stdout": F.agent_info("idle", cmd_id="cli:agent:prompt")},
            {"match": ["agent", "wait", "w1", "--until", "working"], "stdout": WORKING},
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["result"]["prompt_timeout_ms"], 30000)
        self.assertEqual(out["result"]["brief_bytes"], len("hello"))
        self.assertGreaterEqual(out["result"]["prompt_s"], 0)

    def test_prompt_timeout_bounds_the_prompt_call_only(self):
        fake = self._fake([
            {"match": ["agent", "prompt", "w1"], "stdout": F.agent_info("idle", cmd_id="cli:agent:prompt"), "sleep": 3},
        ])
        # Process: the herdr call is a real process, killed at the prompt timeout.
        code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--text", "hello", "--timeout-ms", "60000",
                                               "--prompt-timeout-ms", "300"], fake.env())
        self.assertEqual(code, 1, out)
        self.assertIn("timeout", out["error"]["message"])
        self.assertEqual(out["error"]["prompt_timeout_ms"], 300)
        self.assertLess(out["error"]["prompt_s"], 3)
        self.assertEqual([c for c in fake.calls() if c[:2] == ["agent", "wait"]], [])

    def test_prompt_timeout_refuses_non_positive(self):
        fake = F.FakeHerdr([])
        self.addCleanup(fake.close)
        for value in ("0", "-5"):
            with self.subTest(value=value):
                code, _, _, stderr = F.call("deliver.py", ["--target", "w1", "--text", "hello",
                                                          "--prompt-timeout-ms", value], fake.env())
                self.assertEqual(code, 2)
                self.assertIn("--prompt-timeout-ms must be positive", stderr)
        self.assertEqual(fake.calls(), [])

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
            code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--task-file", str(task),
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
            self.assertNotIn("## Prior attempt reports", brief)
            self.assertTrue((root / "trace.jsonl").exists())
            code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--text-file", str(task)], fake.env())
            self.assertEqual(code, 0, out)
            self.assertEqual(fake.calls()[4][-1], task.read_text())

    def test_writer_prior_reports_are_saved_and_sent_in_order(self):
        for count in (1, 2):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                task = root / "task.txt"
                task.write_text("Revise the assigned task.\n")
                report = root / "report.md"
                paths = [str(root / "first attempt.md"), str(root / "second-attempt.md")][:count]
                flags = [arg for path in paths for arg in ("--prior-report", path)]
                fake = self._fake([
                    # the start consumes one prompt entry as its brief delivery
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": 2},
                    {"match": ["agent", "wait"], "stdout": WORKING},
                ])
                code, out, _, stderr = F.call("deliver.py", ["--target", "w1", "--writer",
                    "--task-file", str(task), "--report", str(report), *flags], fake.env())
                self.assertEqual(code, 0, (out, stderr))
                brief = (root / "brief.txt").read_text()
                self.assertEqual(fake.calls()[1][-1], brief)
                section = ("## Prior attempt reports\n"
                           "Read these reports before choosing an approach; they record what earlier "
                           "attempts tried and reverted.\n" +
                           "\n".join(f"- {path}" for path in paths) + "\n\n")
                self.assertIn(section, brief)
                self.assertTrue(brief.endswith(section + task.read_text()))
                self.assertIn("Commit your work before writing the report", brief)

    def test_prior_reports_require_writer_task_before_any_herdr_call(self):
        for flags in (["--text", "hello"], ["--writer", "--text", "hello"],
                      ["--task-file", "missing", "--report", "/tmp/report.md"],
                      ["--reviewer", "--task-file", "missing", "--report", "/tmp/report.md",
                       "--base", "abc123", "--branch", "lane/example"]):
            with self.subTest(flags=flags):
                fake = self._fake([])
                code, _, _, stderr = F.call("deliver.py", ["--target", "w1", *flags,
                    "--prior-report", "/tmp/prior.md"], fake.env())
                self.assertEqual(code, 2)
                self.assertIn("--prior-report requires --writer and --task-file", stderr)
                self.assertEqual(fake.calls(), [])

    def test_task_requires_absolute_report_before_prompt(self):
        for flags in ([], ["--report", "relative.md"]):
            fake = self._fake([])
            code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--task-file", "missing", *flags], fake.env())
            self.assertEqual(code, 2)
            self.assertEqual(out["error"]["code"], "report_not_absolute")
            self.assertEqual(fake.calls(), [])

    def test_wait_done_confirms_delivery(self):
        fake = self._fake([
            # the start consumes one prompt entry as its brief delivery
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": 2},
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
                    # the start consumes one prompt entry as its brief delivery
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": 2},
                    {"match": ["agent", "wait"], "stderr": WAIT_TIMEOUT, "exit": 1},
                    {"match": ["agent", "get"], "stdout": F.agent_info(status)},
                ])
                trace = Path(directory) / "trace.jsonl"
                code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--text", "hi"],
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
            # the start consumes one prompt entry as its brief delivery
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": 2},
            {"match": ["agent", "wait"], "stderr": WAIT_TIMEOUT, "exit": 1},
            {"match": ["agent", "get"], "stderr": F.err("agent_not_found"), "exit": 1},
        ])
        code, out, _, _ = self._deliver(fake)
        self.assertEqual(code, 1)
        self.assertEqual(out["error"]["code"], "died")
        self.assertEqual(out["error"]["failure_event"], "WORKER_GONE")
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
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["code"], "invalid_target")
        self.assertFalse(out["error"]["recoverable"])
        self.assertEqual([c[:2] for c in fake.calls()], [["agent", "get"]])


    def test_finished_pane_confirms_new_attempt_status_without_leaving_done(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "report.md"
            task = root / "task.txt"
            task.write_text("Next attempt")
            fake = self._fake([
                {"match": ["agent", "prompt"], "stdout": F.agent_info("done"),
                 "append_status": "activity: started new attempt"},
                {"match": ["agent", "wait"], "stdout": F.agent_info("done")},
            ], prior_status="done")
            code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--task-file", str(task),
                "--report", str(report), "--attempt-id", "fresh-attempt"], fake.env())
            self.assertEqual(code, 0, out)
            self.assertEqual(out["result"]["confirmed_by"], "attempt_files")
            self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "prompt"]]), 1)

    def test_finished_pane_old_status_cannot_confirm_delivery(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "report.md"
            Path(str(report) + ".status").write_text("activity: prior attempt\n")
            task = root / "task.txt"
            task.write_text("Next attempt")
            fake = self._fake([
                {"match": ["agent", "prompt"], "stdout": F.agent_info("done")},
                {"match": ["agent", "wait"], "stdout": F.agent_info("done")},
                {"match": ["agent", "get"], "stdout": F.agent_info("done")},
            ], prior_status="done")
            code, out, _, _ = F.call("deliver.py", ["--target", "w1", "--task-file", str(task),
                "--report", str(report)], fake.env())
            self.assertEqual((code, out["error"]["code"]), (1, "delivery_unconfirmed"))


class ReviewerDeliveryTests(unittest.TestCase):
    def test_brief(self):
        import _common as C
        brief = C.compose_reviewer_brief('/tmp/report.md', 'Fix empty input; run unit.', 'abc123', 'lane/example')
        self.assertIn('Worker attempt: legacy-report-', brief)
        self.assertIn('git diff abc123..lane/example', brief)
        self.assertIn('commit messages', brief)
        self.assertIn('do not edit, commit, stage, checkout, reset, merge, push or rebase; do not touch herdr.', brief)
        self.assertIn('1500 bytes', brief)
        for part in ('verdict: <ok, changes-needed or blocking>',
                     'checks: <one or more name=pass or name=fail tokens', 'checks: none named',
                     'diffstat: <files> files, +<added> -<deleted>',
                     'at most 5 finding lines', '- [<blocking or minor>] <path>:<line> <one sentence>',
                     'No diff hunks, no test output, no code blocks.',
                     '/tmp/report.md.tmp', '/tmp/report.md.status', 'needs-decision:', 'blocked:'):
            self.assertIn(part, brief)
        self.assertTrue(brief.endswith('Fix empty input; run unit.'))

    def test_argument_rules(self):
        complete = ['--target', 'r1', '--reviewer', '--base', 'abc123', '--branch', 'lane/example',
                    '--task-file', '/tmp/task.txt', '--report', '/tmp/report.md']
        fake = F.FakeHerdr([])
        self.addCleanup(fake.close)
        for flag in ('--base', '--branch', '--task-file', '--report'):
            args = complete.copy()
            index = args.index(flag)
            del args[index:index + 2]
            with self.subTest(flag=flag):
                code, _, _, stderr = F.call('deliver.py', args, fake.env())
                self.assertEqual(code, 2)
                self.assertIn('requir', stderr)
        code, _, _, _ = F.call('deliver.py', complete + ['--writer'], fake.env())
        self.assertEqual(code, 2)
        self.assertEqual(fake.calls(), [])

    def test_delivers_reviewer_task(self):
        import _common as C
        with tempfile.TemporaryDirectory() as directory:
            task = Path(directory) / 'task.txt'
            task.write_text('Fix empty input; run unit.')
            report = str(Path(directory) / 'report.md')
            brief = C.compose_reviewer_brief(report, task.read_text(), 'abc123', 'lane/example')
            fake = F.FakeHerdr([
                {'match': ['agent', 'get'], 'stdout': F.agent_info('idle')},
                {'match': ['agent', 'prompt', 'r1', brief], 'stdout': F.agent_info('idle')},
                {'match': ['agent', 'wait'], 'stdout': WORKING},
            ])
            self.addCleanup(fake.close)
            code, out, _, _ = F.call('deliver.py', ['--target', 'r1', '--reviewer', '--base', 'abc123',
                '--branch', 'lane/example', '--task-file', str(task), '--report', report], fake.env())
            self.assertEqual(code, 0, out)
            self.assertEqual((Path(directory) / 'brief.txt').read_text(), brief)
            self.assertEqual(fake.calls()[1][3], brief)

class DeferredStartTests(unittest.TestCase):
    """d-ah-20261009-120938: the first prompt starts the agent on its command line."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="ho-deferred-"))
        self.ledger = self.dir / "ledger.json"
        self.home = self.dir / "codex-home"
        # Direct calls by default; a test that crosses a process boundary sets F.run.
        self.runner = F.call
        # Launch observation polls only the fake: an injected clock, not real waits.
        self.enterContext(F.virtual_clock())

    def tearDown(self):
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)

    def _ledger(self, kind):
        entry = {"name": "w1", "pane_id": "w8T:pV", "tab_id": "w8T:tR", "kind": kind,
                 "spawn_state": "deferred", "started": False, "agent_argv": ["--flag", "v"],
                 "start_timeout_ms": 1000, "attempt_id": "a1",
                 "report": str(self.dir / "w1-a1" / "report.md")}
        self.ledger.write_text(json.dumps({"run_id": "r1", "created": [entry]}))

    def _fake(self, entries, queue_exit=0):
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        log = self.dir / "codex.log"
        path = os.path.join(fake.dir, "codex")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\n"
                     f"if [ \"$1\" = --version ]; then echo 'codex-cli {codex_client.TESTED_VERSION}'; exit 0; fi\n"
                     f"printf '%s\\n' \"$@\" >> {log}\n"
                     + (f"echo 'queue: connection refused' >&2; exit {queue_exit}\n" if queue_exit else "echo queued\n"))
        os.chmod(path, 0o755)
        return fake, log

    def _env(self, fake, **extra):
        # A launch with no process is watched for 2 s, not the live 60.
        return fake.env(CODEX_HOME=str(self.home), CODEX_OPS_STATE=str(self.dir / "codex-ops"),
                        **{"HERDR_OPS_LAUNCH_OBSERVE_S": "2", **extra})

    def _entry(self):
        return json.loads(self.ledger.read_text())["created"][0]

    SESSION = "c6c4fa65-7ee4-4012-b813-45e33e690e30"
    PANE = "w8T:pV"

    def _brief(self):
        return self.dir / "w1-a1" / "start-brief-a1.txt"

    def _script(self):
        return self.dir / "w1-a1" / "start-a1.sh"

    def _line(self):
        return S.bootstrap(str(self._brief()))

    def _seen(self, status, kind="claude", pane="w8T:pV", name=None):
        """`agent get` showing a `kind` agent in `pane`, as herdr 0.9.0 does for a launched agent."""
        return json.dumps({"id": "cli:agent:get", "result": {"type": "agent_info", "agent": {
            "agent": kind, "agent_status": status, "pane_id": pane, "tab_id": "w8T:tR", "workspace_id": "w8T",
            **({"name": name} if name else {}),
            "agent_session": {"agent": kind, "kind": "id", "source": f"herdr:{kind}", "value": self.SESSION}}}})

    def _launch(self, kind, entries=(), text="hello", **env):
        """One deliver of a fresh deferred entry; returns its outcome."""
        self._ledger(kind)
        fake, _ = self._fake(list(entries))
        self.fake = fake
        return self._again(text=text, **env)

    def _again(self, text="hello", **env):
        code, out, raw, err = self.runner("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                       "--text", text], self._env(self.fake, **env))
        self.calls = self.fake.calls()
        return code, out, raw, err

    def _runs(self):
        return [c for c in self.calls if c[:2] == ["pane", "run"]]

    def _assert_not_confirmed(self, out, raw, err, code, state):
        self.assertIsNotNone(out, (raw, err))
        self.assertEqual((out["error"]["code"], out["error"]["recoverable"]), (code, True), raw)
        entry = self._entry()
        self.assertEqual((entry["spawn_state"], entry["launch_state"]), ("submitted", state))
        self.assertFalse(entry["started"])
        self.assertEqual(len(self._runs()), 1, self.calls)
        self.assertNotIn(["agent", "start"], [c[:2] for c in self.calls])
        self.assertNotIn(["agent", "prompt"], [c[:2] for c in self.calls])

    def test_launch_runs_a_private_script_and_is_confirmed_by_its_process(self):
        # Process: the fake herdr is the external binary that reads the launch script
        # deliver wrote, shlex-parses its `exec` line without running it, and answers
        # process-info with that argv.
        self.runner = F.run
        # d-ah-20261009-190153: no `agent start`; a 0600 script execs the pinned
        # argv with the line naming the brief last, run by /bin/sh in the pane.
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                code, out, raw, err = self._launch(kind, text="hello brief")
                self.assertEqual(code, 0, (raw, err))
                self.assertEqual(self._brief().read_text(), "hello brief")
                self.assertEqual(self._script().read_text(), "#!/bin/sh\nexec " + " ".join(
                    shlex.quote(a) for a in [kind, "--flag", "v", self._line()]) + "\n")
                self.assertEqual(self._script().stat().st_mode & 0o777, 0o600)
                self.assertEqual(self._runs(), [["pane", "run", self.PANE, "/bin/sh " + shlex.quote(str(self._script()))]])
                self.assertNotIn(["agent", "start"], [c[:2] for c in self.calls])
                self.assertNotIn(["agent", "prompt"], [c[:2] for c in self.calls])
                result = out["result"]
                self.assertEqual((result["confirmed_by"], result["start_pid"], result["prompts"]),
                                 ("process_argv", 4242, 1))
                self.assertEqual(result["brief_file"], str(self._brief()))
                self.assertIn(["agent", "rename", self.PANE, "w1"], self.calls)
                entry = self._entry()
                self.assertEqual((entry["spawn_state"], entry["started"], entry["launch_state"]),
                                 ("running", True, "confirmed"))
                self.assertEqual((entry["launch_script"], entry["launch_line"]), (str(self._script()), self._line()))
                self.assertEqual(entry.get("codex_thread", "absent"), None if kind == "codex" else "absent")
                import shutil
                shutil.rmtree(self.dir / "w1-a1")

    def test_intent_is_recorded_before_the_launch_is_typed(self):
        self._ledger("claude")
        fake, _ = self._fake([{"match": ["pane", "run"], "stdout": "", "exit": 3}])
        self.fake = fake
        code, out, raw, err = self._again()
        self.assertEqual(code, 1, (raw, err))
        entry = self._entry()
        self.assertEqual((entry["spawn_state"], entry["launch_state"]), ("submitted", "launch_unconfirmed"))
        self.assertEqual(entry["launch_script"], str(self._script()))
        self.assertTrue(self._script().exists())

    def test_multiline_brief_reaches_the_worker_through_a_launch_line_herdr_accepts(self):
        # f-ah-20261009-161132: herdr 0.9.0 refused a 5270-byte multi-line brief
        # as the last argument with invalid_agent_argument.
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                report = self.dir / "w1-a1" / "report.md"
                brief = ("Worker attempt: a1.\nWrite your report to " + str(report) + " by writing it.\n"
                         "\tStep one; say \"it's done\" with `ls` and $HOME.\n" + "line\n" * 900)
                task = self.dir / "brief-in.txt"
                task.write_text(brief)
                self._ledger(kind)
                fake, _ = self._fake([
                    # the launch consumes one prompt entry as its brief delivery
                    {"match": ["agent", "prompt", "w8T:pV"], "stdout": F.agent_info("idle"),
                     "publish_report": "done\n"},
                ])
                code, out, raw, err = F.call("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                           "--text-file", str(task)], self._env(fake))
                self.assertEqual(code, 0, (raw, err))
                run = [c for c in fake.calls() if c[:2] == ["pane", "run"]][0]
                self.assertTrue(all(S.argv_safe(arg) for arg in run), run)
                self.assertEqual(self._brief().read_text(), brief)
                self.assertEqual(report.read_text(), "done\n")
                self.assertEqual(self._entry()["spawn_state"], "running")
                import shutil
                shutil.rmtree(self.dir / "w1-a1")

    def test_fake_herdr_refuses_what_herdr_refuses(self):
        # Probed on herdr 0.9.0 (f-ah-20261009-161132): any control character in
        # an agent argument is invalid_agent_argument, checked before the pane.
        fake, _ = self._fake([{"match": ["agent", "start"], "stdout": F.agent_start(), "count": -1}])
        for arg, refused in (("a\nb", True), ("a\tb", True), ("a\x1bb", True), ("a\x7fb", True),
                             ("a\x85b", True), ("say \"it's\" `ls` $HOME ; 日本語 \u2028", False),
                             ("x" * 200000, False)):
            with self.subTest(arg=arg[:20]):
                code, out, raw, _ = F.call_herdr(["agent", "start", "w1", "--kind", "codex", "--pane", "w8T:pV",
                                                     "--", "--flag", arg], fake.env())
                self.assertEqual(S.argv_safe(arg), not refused)
                if refused:
                    self.assertEqual((code, out["error"]["code"]), (1, "invalid_agent_argument"), raw)
                else:
                    self.assertEqual(code, 0, raw)

    def test_script_quotes_every_element_and_refuses_nul(self):
        import subprocess
        import sys
        argv = [sys.executable, "-c", "import sys, json; print(json.dumps(sys.argv[1:]))",
                "it's", "$HOME `ls` ; a", "two\nlines", "*", self._line()]
        path = self.dir / "start-x.sh"
        S.write_script(str(path), argv)
        out = subprocess.run(["/bin/sh", str(path)], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), argv[3:])
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(FileExistsError):
            S.write_script(str(path), ["claude"])
        with self.assertRaises(ValueError):
            S.write_script(str(self.dir / "start-y.sh"), ["claude", "a\0b"])
        self.assertFalse((self.dir / "start-y.sh").exists())
        self.assertEqual(S.launch_command("/tmp/a b/s.sh"), "/bin/sh '/tmp/a b/s.sh'")

    def test_launched_agent_already_idle_is_never_prompted_again(self):
        # Live claude smoke 2026-10-09: an agent idle after its first turn has
        # done it, not missed it.
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                code, out, raw, err = self._launch(kind, [
                    {"match": ["agent", "get", self.PANE], "stdout": self._seen("idle", kind), "count": -1}])
                self.assertEqual(code, 0, (raw, err))
                self.assertEqual((out["result"]["prompts"], out["result"]["confirmed_by"]), (1, "process_argv"))
                self.assertEqual(len(F.deliveries(self.calls, self.PANE)), 1, self.calls)
                import shutil
                shutil.rmtree(self.dir / "w1-a1")

    def test_blocked_launch_is_reported_blocked_and_not_renamed(self):
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                code, out, raw, err = self._launch(kind, [
                    {"match": ["agent", "get", self.PANE], "stdout": self._seen("blocked", kind), "count": -1}])
                self.assertEqual(code, 1, (raw, err))
                self.assertEqual((out["error"]["code"], out["error"]["failure_event"]), ("blocked", "WORKER_BLOCKED"))
                self.assertTrue(out["error"]["prompt_sent"])
                self.assertEqual(self._entry()["launch_state"], "blocked")
                self.assertNotIn("rename", [c[1] for c in self.calls])
                import shutil
                shutil.rmtree(self.dir / "w1-a1")

    def test_launch_herdr_does_not_recognise_is_launched_unregistered(self):
        for kind in ("claude", "codex"):
            for label, entries in (
                    ("unknown status", [{"match": ["agent", "get", self.PANE], "stdout": self._seen("unknown", kind),
                                         "count": -1}]),
                    ("another kind", [{"match": ["agent", "get", self.PANE], "count": -1, "stdout": self._seen(
                        "working", "codex" if kind == "claude" else "claude")}]),
                    ("not found", [{"match": ["agent", "get", self.PANE], "stdout": F.err("agent_not_found"),
                                    "exit": 1, "count": -1}])):
                with self.subTest(kind=kind, case=label):
                    code, out, raw, err = self._launch(kind, entries)
                    self.assertEqual(code, 1, (raw, err))
                    self._assert_not_confirmed(out, raw, err, "launched_unregistered", "launched_unregistered")
                    self.assertTrue(out["error"]["prompt_sent"])
                    self.assertEqual(out["error"]["start_pid"], 4242)
                    self.assertNotIn("rename", [c[1] for c in self.calls])
                    import shutil
                    shutil.rmtree(self.dir / "w1-a1")

    def _identity(self, kind, pid_after=41, rename=None, named=None):
        """herdr's answers to a launch whose process holds the line, renamed and checked again."""
        return [
            {"match": ["pane", "process-info", "--pane", self.PANE], "launched": 41},
            {"match": ["agent", "get", self.PANE], "stdout": self._seen("working", kind)},
            {"match": ["agent", "rename", self.PANE, "w1"],
             **({"stdout": rename, "exit": 1} if rename else {"stdout": F.ok({"type": "ok"}, "cli:agent:rename")})},
            {"match": ["agent", "get", "w1"], "stdout": named or self._seen("working", kind, name="w1")},
            {"match": ["pane", "process-info", "--pane", self.PANE], "launched": pid_after},
        ]

    def test_launch_whose_identity_changes_across_the_rename_is_launched_unregistered(self):
        # The pid must survive the rename, the name must not collide, and the
        # name must resolve to this pane and kind.
        for kind in ("claude", "codex"):
            for label, identity in (
                    ("pid differs", self._identity(kind, pid_after=42)),
                    ("name collision", self._identity(kind, rename=F.err("agent_name_taken", "w1 is in use"))),
                    ("name on another pane", self._identity(kind, named=self._seen("working", kind, "w8T:pX", "w1"))),
                    ("name of another kind", self._identity(kind, named=self._seen(
                        "working", "codex" if kind == "claude" else "claude", name="w1")))):
                with self.subTest(kind=kind, case=label):
                    code, out, raw, err = self._launch(kind, identity)
                    self.assertEqual(code, 1, (raw, err))
                    self._assert_not_confirmed(out, raw, err, "launched_unregistered", "launched_unregistered")
                    self.assertNotIn("codex_thread", self._entry())
                    import shutil
                    shutil.rmtree(self.dir / "w1-a1")
        # The same answers with the pid kept confirm it.
        code, out, raw, err = self._launch("claude", self._identity("claude"))
        self.assertEqual(code, 0, (raw, err))
        self.assertEqual((out["result"]["confirmed_by"], out["result"]["start_pid"]), ("process_argv", 41))

    def test_rerun_after_a_rejected_identity_never_launches_again(self):
        # Process: each rerun is a fresh deliver process that knows only the ledger on disk.
        self.runner = F.run
        # Review of a85b7ed4: a rejected identity left the attempt deferred, so a
        # rerun started a second worker. A submitted launch is only observed again.
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                code, out, raw, err = self._launch(kind, self._identity(kind, pid_after=42))
                self.assertEqual(out["error"]["code"], "launched_unregistered", raw)
                code, out, raw, err = self._again()
                self.assertEqual(code, 0, (raw, err))
                self.assertEqual((out["result"]["confirmed_by"], out["result"]["prompts"]), ("process_argv", 0))
                self.assertFalse(out["result"]["resubmitted"])
                self.assertEqual(len(self._runs()), 1, self.calls)
                self.assertNotIn(["agent", "start"], [c[:2] for c in self.calls])
                self.assertNotIn(["agent", "prompt"], [c[:2] for c in self.calls])
                self.assertEqual(self._entry()["spawn_state"], "running")
                import shutil
                shutil.rmtree(self.dir / "w1-a1")

    def test_rerun_after_submitted_never_runs_the_launch_again(self):
        # Process: each rerun is a fresh deliver process that knows only the ledger on disk.
        self.runner = F.run
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                # Nothing ever appears, so the verdict holds at any bound; these
                # real processes watch for 0.5 s rather than 2.
                quick = {"HERDR_OPS_LAUNCH_OBSERVE_S": "0.5"}
                code, out, raw, err = self._launch(kind, [{"match": ["pane", "run"], "launch": False}], **quick)
                self._assert_not_confirmed(out, raw, err, "launch_unconfirmed", "launch_unconfirmed")
                for _ in range(2):
                    code, out, raw, err = self._again(text="a different text", **quick)
                    self._assert_not_confirmed(out, raw, err, "launch_unconfirmed", "launch_unconfirmed")
                    self.assertFalse(out["error"]["prompt_sent"])
                import shutil
                shutil.rmtree(self.dir / "w1-a1")

    def test_older_same_kind_agent_is_not_this_launch(self):
        # Reviews of fbb17261 and 383805e2: an older agent of the same kind is
        # not this launch; only its own argv can say so.
        other = "Read the file `/x/w1-a0/start-brief-a0.txt` now, all of it."
        for kind in ("claude", "codex"):
            for label, argv in (("another attempt's line", [kind, "--flag", "v", other]),
                                ("no argument", [kind]),
                                ("line as a substring only", [kind, self._line() + " "])):
                with self.subTest(kind=kind, case=label):
                    proc = {"argv": argv, "argv0": kind, "cmdline": " ".join(argv), "cwd": "/tmp",
                            "name": kind, "pid": 7}
                    code, out, raw, err = self._launch(kind, [
                        {"match": ["pane", "process-info"], "stdout": F.process_info([F.PROC_ZSH])},
                        {"match": ["pane", "run"], "launch": False},
                        {"match": ["pane", "process-info"], "stdout": F.process_info([proc]), "count": -1},
                        {"match": ["agent", "get"], "stdout": self._seen("idle", kind), "count": -1}])
                    self._assert_not_confirmed(out, raw, err, "launch_unconfirmed", "launch_unconfirmed")
                    self.assertNotIn("rename", [c[1] for c in self.calls])
                    import shutil
                    shutil.rmtree(self.dir / "w1-a1")
        # An agent already in the pane at the idle check: nothing is submitted.
        proc = {"argv": ["claude"], "argv0": "claude", "cmdline": "claude", "cwd": "/tmp", "name": "2.1.295", "pid": 7}
        code, out, raw, err = self._launch("claude", [
            {"match": ["pane", "process-info"], "stdout": F.process_info([proc]), "count": -1}])
        self.assertEqual((code, out["error"]["code"], out["error"]["recoverable"]), (1, "occupied", True), raw)
        self.assertEqual(self._entry()["spawn_state"], "deferred")
        self.assertEqual(self._runs(), [])

    def _old_report(self, body="old report\n"):
        report = self.dir / "w1-a1" / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(body)
        os.utime(report, ns=(1_000_000_000, 1_000_000_000))
        return report

    def test_status_only_change_with_an_old_report_is_refused(self):
        # Review of a85b7ed4: a status-only append changed evidence(), so an
        # unchanged old non-empty report was accepted as completion.
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                self._ledger(kind)
                report = self._old_report()
                fake, _ = self._fake([
                    {"match": ["pane", "run"], "launch": False},
                    {"match": ["agent", "prompt", self.PANE], "append_status": "activity: reading",
                     "report": str(report)}])
                self.fake = fake
                code, out, raw, err = self._again()
                self.assertEqual(code, 1, (raw, err))
                self._assert_not_confirmed(out, raw, err, "launch_unconfirmed", "launch_unconfirmed")
                self.assertTrue(Path(str(report) + ".status").read_text())
                self.assertEqual(report.read_text(), "old report\n")
                import shutil
                shutil.rmtree(self.dir / "w1-a1")

    def test_report_written_since_the_launch_confirms_it_without_a_process(self):
        # The worker finished and left before the check: no process holds the
        # line, and its own report, changed since the launch, is the completion.
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                self._ledger(kind)
                report = self._old_report()
                fake, _ = self._fake([
                    {"match": ["pane", "run"], "launch": False},
                    {"match": ["agent", "prompt", self.PANE], "publish_report": "done\n", "report": str(report)}])
                self.fake = fake
                code, out, raw, err = self._again()
                self.assertEqual(code, 0, (raw, err))
                self.assertEqual(out["result"]["confirmed_by"], "attempt_files")
                self.assertNotIn("start_pid", out["result"])
                entry = self._entry()
                self.assertEqual((entry["spawn_state"], entry["confirmed_by"]), ("running", "attempt_files"))
                self.assertNotIn("codex_thread", entry)
                self.assertNotIn("rename", [c[1] for c in self.calls])
                import shutil
                shutil.rmtree(self.dir / "w1-a1")
        # An empty report is not one.
        self._ledger("claude")
        report = self.dir / "w1-a1" / "report.md"
        fake, _ = self._fake([
            {"match": ["pane", "run"], "launch": False},
            {"match": ["agent", "prompt", self.PANE], "publish_report": "", "report": str(report)}])
        self.fake = fake
        code, out, raw, err = self._again()
        self._assert_not_confirmed(out, raw, err, "launch_unconfirmed", "launch_unconfirmed")

    def _report_cases(self):
        """A report written by the launched worker (fresh), one left by an
        earlier run (stale), and none at all: only the fresh one confirms."""
        report = self.dir / "w1-a1" / "report.md"
        return (("fresh", [{"match": ["agent", "prompt", self.PANE], "publish_report": "done\n",
                            "report": str(report)}], None),
                ("stale", [], self._old_report),
                ("empty", [{"match": ["agent", "prompt", self.PANE], "publish_report": "",
                            "report": str(report)}], None))

    def _assert_reported(self, out, raw, err, code):
        self.assertEqual(code, 0, (raw, err))
        self.assertEqual((out["result"]["confirmed_by"], out["result"]["launch_state"]),
                         ("attempt_files", "confirmed"), raw)
        entry = self._entry()
        self.assertEqual((entry["spawn_state"], entry["started"], entry["confirmed_by"]),
                         ("running", True, "attempt_files"))
        self.assertNotIn("codex_thread", entry)
        self.assertEqual(len(self._runs()), 1, self.calls)
        self.assertNotIn(["agent", "start"], [c[:2] for c in self.calls])
        self.assertNotIn(["agent", "prompt"], [c[:2] for c in self.calls])

    def _case(self, kind, report_entries, old_report, entries):
        import shutil
        shutil.rmtree(self.dir / "w1-a1", ignore_errors=True)  # a failed subtest leaves its attempt behind
        self._ledger(kind)
        if old_report:
            old_report()
        fake, _ = self._fake([*entries, *report_entries])
        self.fake = fake
        return self._again()

    GONE_PANE = {"match": ["pane", "process-info"], "stdout": F.err("pane_not_found"), "exit": 1, "count": -1}
    IDLE_SHELL = {"match": ["pane", "process-info"], "stdout": F.process_info([F.PROC_ZSH])}

    def test_gone_pane_with_a_fresh_report_confirms_the_launch_by_its_report(self):
        # Review round 4 of 2863decd: a pane gone after the launch made
        # process-info fail, and a failed process-info refused the fresh report.
        for kind in ("claude", "codex"):
            for label, report_entries, old_report in self._report_cases():
                with self.subTest(kind=kind, report=label):
                    code, out, raw, err = self._case(kind, report_entries, old_report, [
                        self.IDLE_SHELL, {"match": ["pane", "run"], "launch": False}, self.GONE_PANE])
                    if label == "fresh":
                        self._assert_reported(out, raw, err, code)
                    else:
                        self._assert_not_confirmed(out, raw, err, "launch_unconfirmed", "launch_unconfirmed")
                    import shutil
                    shutil.rmtree(self.dir / "w1-a1")

    def test_rerun_on_a_submitted_entry_in_a_gone_pane_is_confirmed_by_a_fresh_report(self):
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                code, out, raw, err = self._launch(kind, [
                    self.IDLE_SHELL, {"match": ["pane", "run"], "launch": False}, self.GONE_PANE])
                self._assert_not_confirmed(out, raw, err, "launch_unconfirmed", "launch_unconfirmed")
                code, out, raw, err = self._again()
                self._assert_not_confirmed(out, raw, err, "launch_unconfirmed", "launch_unconfirmed")
                report = self.dir / "w1-a1" / "report.md"
                report.write_text("done\n")
                code, out, raw, err = self._again()
                self._assert_reported(out, raw, err, code)
                self.assertFalse(out["result"]["resubmitted"])
                self.assertEqual(out["result"]["prompts"], 0)
                import shutil
                shutil.rmtree(self.dir / "w1-a1")

    def test_launch_whose_pane_goes_away_is_confirmed_by_a_fresh_report_and_died_without_one(self):
        # The process held the line, then `agent get` found the pane gone.
        for kind in ("claude", "codex"):
            for label, report_entries, old_report in self._report_cases():
                with self.subTest(kind=kind, report=label):
                    code, out, raw, err = self._case(kind, report_entries, old_report, [
                        {"match": ["agent", "get", self.PANE], "stdout": F.err("pane_not_found"), "exit": 1,
                         "count": -1}])
                    if label == "fresh":
                        self._assert_reported(out, raw, err, code)
                    else:
                        self.assertEqual(code, 1, (raw, err))
                        self.assertEqual((out["error"]["code"], out["error"]["failure_event"]),
                                         ("died", "WORKER_GONE"), raw)
                        self.assertEqual(self._entry()["launch_state"], "gone")
                        self.assertEqual(len(self._runs()), 1, self.calls)
                    import shutil
                    shutil.rmtree(self.dir / "w1-a1")

    def test_unregistered_launch_whose_process_is_gone_is_confirmed_by_a_fresh_report(self):
        # herdr never named the agent, and by the end of the watch the pane
        # was gone; with its process still holding the line it stays unregistered.
        for kind in ("claude", "codex"):
            for label, report_entries, old_report in self._report_cases():
                with self.subTest(kind=kind, report=label):
                    code, out, raw, err = self._case(kind, report_entries, old_report, [
                        self.IDLE_SHELL,
                        {"match": ["pane", "process-info", "--pane", self.PANE], "launched": 41},
                        {"match": ["agent", "get", self.PANE], "stdout": F.err("agent_not_found"), "exit": 1,
                         "count": -1},
                        self.GONE_PANE])
                    if label == "fresh":
                        self._assert_reported(out, raw, err, code)
                    else:
                        self._assert_not_confirmed(out, raw, err, "launched_unregistered", "launched_unregistered")
                    import shutil
                    shutil.rmtree(self.dir / "w1-a1")
        # The process still there: a fresh report does not override what herdr shows.
        code, out, raw, err = self._case("claude", self._report_cases()[0][1], None, [
            {"match": ["agent", "get", self.PANE], "stdout": F.err("agent_not_found"), "exit": 1, "count": -1}])
        self._assert_not_confirmed(out, raw, err, "launched_unregistered", "launched_unregistered")

    def test_identity_lost_across_the_rename_is_confirmed_by_a_fresh_report(self):
        for kind in ("claude", "codex"):
            for case, identity in (("pid differs", self._identity(kind, pid_after=42)),
                                   ("pane gone at rename", [self.IDLE_SHELL, *self._identity(
                                       kind, rename=F.err("pane_not_found"))[:3], self.GONE_PANE])):
                for label, report_entries, old_report in self._report_cases():
                    with self.subTest(kind=kind, case=case, report=label):
                        code, out, raw, err = self._case(kind, report_entries, old_report,
                                                         identity)
                        if label == "fresh":
                            self._assert_reported(out, raw, err, code)
                            self.assertIn("rename", [c[1] for c in self.calls])
                        else:
                            self._assert_not_confirmed(out, raw, err, "launched_unregistered",
                                                       "launched_unregistered")
                        import shutil
                        shutil.rmtree(self.dir / "w1-a1")

    def test_blocked_launch_stays_blocked_with_a_fresh_report(self):
        code, out, raw, err = self._case("claude", self._report_cases()[0][1], None, [
            {"match": ["agent", "get", self.PANE], "stdout": self._seen("blocked"), "count": -1}])
        self.assertEqual((code, out["error"]["code"]), (1, "blocked"), raw)
        self.assertEqual(self._entry()["launch_state"], "blocked")

    def test_herdr_transport_failure_after_the_launch_yields_to_a_fresh_report(self):
        # process-info, agent get or rename raising (herdr unreachable) is a
        # failed observation, not a crash past the report.
        from unittest import mock
        line = "the line"
        proc = {"argv": ["claude", line], "argv0": "claude", "name": "claude", "pid": 9}
        def herdr(answers):
            def run(argv, timeout):
                answer = answers.pop(0)
                if isinstance(answer, Exception):
                    raise answer
                return answer
            return run
        found = {"exit": 0, "json": {"result": {"process_info": {"foreground_processes": [proc]}}}}
        broken = S.C.HerdrCallError("herdr pane failed: socket")
        for fresh in (True, False):
            for label, answers in (("process-info", [broken] * 2),
                                   ("agent get", [found, broken, broken])):
                with self.subTest(fresh=fresh, failing=label), \
                        mock.patch.object(S.C, "run_herdr", side_effect=herdr(list(answers))), \
                        mock.patch.object(S.C, "sleep"):
                    seen = S.observe("p", "claude", "w1", line, lambda: fresh, bound_s=0)
                    if fresh:
                        self.assertEqual(seen, {"state": "confirmed", "confirmed_by": "attempt_files"})
                    elif label == "process-info":
                        self.assertEqual(seen, {"state": "launch_unconfirmed"})
                    else:
                        self.assertEqual((seen["state"], seen["start_pid"]), ("launched_unregistered", 9))

    def test_refused_pane_run_keeps_herdrs_verdict_and_is_never_sent_again(self):
        self._ledger("claude")
        fake, _ = self._fake([{"match": ["pane", "run"], "stdout": F.err("pane_not_found"), "exit": 1}])
        self.fake = fake
        code, out, raw, err = self._again()
        self.assertEqual(code, 1, (raw, err))
        self.assertEqual((out["error"]["failure_event"], out["error"]["recoverable"]), ("WORKER_GONE", True))
        self.assertEqual(self._entry()["spawn_state"], "submitted")
        self._again()
        self.assertEqual(len(self._runs()), 1)

    def test_launch_into_a_gone_pane_reports_the_worker_gone(self):
        self._ledger("claude")
        fake, _ = self._fake([{"match": ["pane", "process-info"], "stdout": F.err("pane_not_found"), "exit": 1}])
        self.fake = fake
        code, out, raw, err = self._again()
        self.assertIsNotNone(out, (raw, err))
        self.assertEqual(code, 1, (raw, err))
        self.assertEqual((out["error"]["failure_event"], out["error"]["recoverable"]), ("WORKER_GONE", True))
        self.assertFalse(out["error"]["prompt_sent"])
        self.assertEqual(self._entry()["spawn_state"], "deferred")
        self.assertEqual(self._runs(), [])

    def test_an_existing_launch_script_is_never_overwritten(self):
        self._ledger("claude")
        self._script().parent.mkdir(parents=True)
        self._script().write_text("#!/bin/sh\nexit 0\n")
        fake, _ = self._fake([])
        self.fake = fake
        code, out, raw, err = self._again()
        self.assertEqual((code, out["error"]["code"]), (2, "launch_script_exists"), raw)
        self.assertEqual(self._script().read_text(), "#!/bin/sh\nexit 0\n")
        self.assertEqual(self._entry()["spawn_state"], "deferred")
        self.assertEqual(self._runs(), [])

    def test_codex_thread_is_recorded_and_later_prompts_are_queued_not_typed(self):
        self._ledger("codex")
        day = self.home / "sessions" / "2026" / "10" / "09"
        day.mkdir(parents=True)
        thread = "01a11e96-71c6-73b0-9c74-59d8cb290244"
        (day / f"rollout-2026-10-09T11-55-38-{thread}.jsonl").write_text(
            json.dumps({"type": "response_item", "text": S.bootstrap(str(self.dir / "w1-a1" / "start-brief-a1.txt"))}) + "\n")
        fake, log = self._fake([
            {"match": ["agent", "wait", "w8T:pV", "--until", "working"], "stdout": WORKING, "count": -1},
        ])
        code, out, raw, err = F.call("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                   "--text", "unique codex brief"], self._env(fake))
        self.assertEqual(code, 0, (raw, err))
        self.assertEqual(out["result"]["codex_thread"], thread)
        self.assertEqual(self._entry()["codex_thread"], thread)
        code, out, raw, err = F.call("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                   "--text", "second prompt"], self._env(fake))
        self.assertEqual(code, 0, (raw, err))
        self.assertEqual(log.read_text().split("\n")[:5],
                         ["queue", "--thread", thread, "--message", "second prompt"])
        self.assertEqual([c for c in fake.calls() if c[:2] == ["agent", "prompt"]], [])


    def _running_codex(self):
        self._ledger("codex")
        ledger = json.loads(self.ledger.read_text())
        ledger["created"][0].update(spawn_state="running", started=True,
                                    codex_thread="01a11e96-71c6-73b0-9c74-59d8cb290244")
        self.ledger.write_text(json.dumps(ledger))

    def test_failed_codex_queue_keeps_the_counted_recovery_path(self):
        # A queue failure that cannot be told apart is recoverable; one whose
        # pane is gone or blocked is classified as a refused `agent prompt` would be.
        for observed, event, code in ((F.agent_info("idle"), "TRANSIENT_FAILURE", "error"),
                                      (F.err("pane_not_found"), "WORKER_GONE", "died"),
                                      (F.agent_info("blocked"), "WORKER_BLOCKED", "blocked")):
            with self.subTest(event=event):
                self._running_codex()
                fake, _ = self._fake([
                    {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
                    {"match": ["agent", "get"], "stdout": observed, "exit": 0 if "result" in observed else 1},
                ], queue_exit=3)
                code_, out, raw, err = F.call("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                            "--text", "second prompt"], self._env(fake))
                self.assertEqual(code_, 1, (raw, err))
                self.assertEqual((out["error"]["failure_event"], out["error"]["recoverable"], out["error"]["code"]),
                                 (event, True, code), raw)
                self.assertFalse(out["error"]["prompt_sent"])
                self.assertEqual([c for c in fake.calls() if c[:2] == ["agent", "prompt"]], [])

    def test_codex_queue_launch_oserror_is_transient(self):
        import _start as S
        from unittest import mock
        with mock.patch.object(codex_client, "queue_argv", return_value=["codex", "queue"]), \
                mock.patch.object(S.subprocess, "run", side_effect=FileNotFoundError("codex")):
            call = S.queue("t1", "hello", 1000)
        self.assertEqual(call["failure_event"], "TRANSIENT_FAILURE")
        self.assertIsNone(call["exit"])

    def test_codex_start_is_recorded_before_the_thread_lookup(self):
        # An interrupted lookup must leave the started entry for wait_any to
        # watch, and a rerun must not start the worker a second time.
        # Process: a real SIGINT to a deliver process, then a fresh process.
        import signal
        import subprocess
        import sys
        import time
        self._ledger("codex")
        fake, _ = self._fake([
            # the launch consumes one prompt entry as its brief delivery
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": 2},
            {"match": ["agent", "wait"], "stdout": WORKING, "count": -1},
        ])
        env = self._env(fake)
        env["HERDR_OPS_CODEX_THREAD_DEADLINE_S"] = "60"
        proc = subprocess.Popen([sys.executable, str(F.SCRIPTS / "deliver.py"), "--target", "w1",
                                 "--created-file", str(self.ledger), "--text", "brief no rollout"],
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: proc.poll() is None and (proc.kill(), proc.communicate()))
        end = time.monotonic() + 15
        while time.monotonic() < end and self._entry()["spawn_state"] != "running":
            time.sleep(0.1)
        self.assertIsNone(proc.poll(), "deliver left the thread lookup early")
        proc.send_signal(signal.SIGINT)
        proc.wait(10)
        entry = self._entry()
        self.assertEqual((entry["spawn_state"], entry["started"]), ("running", True))
        code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                   "--text", "second prompt"], self._env(fake))
        self.assertEqual(code, 0, (raw, err))
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["pane", "run"]]), 1)
        self.assertEqual([c for c in fake.calls() if c[:2] == ["agent", "start"]], [])
