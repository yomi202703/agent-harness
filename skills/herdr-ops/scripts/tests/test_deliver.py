import time
import os
import unittest
from pathlib import Path
import tempfile
import json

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
        return F.run("deliver.py", ["--target", "w1", "--text", "hello", "--timeout-ms", timeout_ms], fake.env())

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
                code, out, _, stderr = F.run("deliver.py", ["--target", "w1", "--created-file", str(ledger),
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
                code, _, _, stderr = F.run("deliver.py", ["--target", "w1", "--text", "hello",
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
            self.assertNotIn("## Prior attempt reports", brief)
            self.assertTrue((root / "trace.jsonl").exists())
            code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--text-file", str(task)], fake.env())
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
                code, out, _, stderr = F.run("deliver.py", ["--target", "w1", "--writer",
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
                code, _, _, stderr = F.run("deliver.py", ["--target", "w1", *flags,
                    "--prior-report", "/tmp/prior.md"], fake.env())
                self.assertEqual(code, 2)
                self.assertIn("--prior-report requires --writer and --task-file", stderr)
                self.assertEqual(fake.calls(), [])

    def test_task_requires_absolute_report_before_prompt(self):
        for flags in ([], ["--report", "relative.md"]):
            fake = self._fake([])
            code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--task-file", "missing", *flags], fake.env())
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
            code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--task-file", str(task),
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
            code, out, _, _ = F.run("deliver.py", ["--target", "w1", "--task-file", str(task),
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
                code, _, _, stderr = F.run('deliver.py', args, fake.env())
                self.assertEqual(code, 2)
                self.assertIn('requir', stderr)
        code, _, _, _ = F.run('deliver.py', complete + ['--writer'], fake.env())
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
            code, out, _, _ = F.run('deliver.py', ['--target', 'r1', '--reviewer', '--base', 'abc123',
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

    def _env(self, fake):
        return fake.env(CODEX_HOME=str(self.home), CODEX_OPS_STATE=str(self.dir / "codex-ops"))

    def _entry(self):
        return json.loads(self.ledger.read_text())["created"][0]

    def test_first_prompt_starts_the_agent_with_a_line_naming_the_brief_as_last_argument(self):
        self._ledger("claude")
        fake, _ = self._fake([
            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
            {"match": ["agent", "wait", "w8T:pV", "--until", "working"], "stdout": WORKING},
        ])
        code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                   "--text", "hello brief"], self._env(fake))
        self.assertEqual(code, 0, (raw, err))
        starts = [c for c in fake.calls() if c[:2] == ["agent", "start"]]
        self.assertEqual(len(starts), 1)
        brief = self.dir / "w1-a1" / "start-brief-a1.txt"
        self.assertEqual(starts[0][starts[0].index("--") + 1:], ["--flag", "v", S.bootstrap(str(brief))])
        self.assertEqual(brief.read_text(), "hello brief")
        self.assertEqual(out["result"]["brief_file"], str(brief))
        self.assertEqual([c for c in fake.calls() if c[:2] in (["agent", "prompt"], ["agent", "get"])], [])
        entry = self._entry()
        self.assertEqual((entry["spawn_state"], entry["started"]), ("running", True))
        self.assertNotIn("codex_thread", entry)

    def test_multiline_brief_reaches_the_worker_through_a_start_herdr_accepts(self):
        # f-ah-20261009-161132: herdr 0.9.0 refused a 5270-byte multi-line brief
        # as the last argument with invalid_agent_argument; fake_herdr refuses it too.
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                self._ledger(kind)
                report = self.dir / "w1-a1" / "report.md"
                brief = ("Worker attempt: a1.\nWrite your report to " + str(report) + " by writing it.\n"
                         "\tStep one; say \"it's done\" with `ls` and $HOME.\n" + "line\n" * 900)
                task = self.dir / "brief-in.txt"
                task.write_text(brief)
                fake, _ = self._fake([
                    {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
                    # the start consumes one prompt entry as its brief delivery
                    {"match": ["agent", "prompt", "w8T:pV"], "stdout": F.agent_info("idle"),
                     "publish_report": "done\n"},
                    {"match": ["agent", "wait", "w8T:pV", "--until", "working"], "stdout": WORKING},
                ])
                code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                           "--text-file", str(task)], self._env(fake))
                self.assertEqual(code, 0, (raw, err))
                start = [c for c in fake.calls() if c[:2] == ["agent", "start"]][0]
                self.assertTrue(all(S.argv_safe(arg) for arg in start), start)
                self.assertEqual((self.dir / "w1-a1" / "start-brief-a1.txt").read_text(), brief)
                self.assertEqual(report.read_text(), "done\n")
                self.assertEqual(self._entry()["spawn_state"], "running")
                report.unlink()

    def test_fake_herdr_refuses_what_herdr_refuses(self):
        # Probed on herdr 0.9.0 (f-ah-20261009-161132): any control character in
        # an agent argument is invalid_agent_argument, checked before the pane.
        fake, _ = self._fake([{"match": ["agent", "start"], "stdout": F.agent_start(), "count": -1}])
        for arg, refused in (("a\nb", True), ("a\tb", True), ("a\x1bb", True), ("a\x7fb", True),
                             ("a\x85b", True), ("say \"it's\" `ls` $HOME ; 日本語 \u2028", False),
                             ("x" * 200000, False)):
            with self.subTest(arg=arg[:20]):
                code, out, raw, _ = F.run_herdr_cli(["agent", "start", "w1", "--kind", "codex", "--pane", "w8T:pV",
                                                     "--", "--flag", arg], fake.env())
                self.assertEqual(S.argv_safe(arg), not refused)
                if refused:
                    self.assertEqual((code, out["error"]["code"]), (1, "invalid_agent_argument"), raw)
                else:
                    self.assertEqual(code, 0, raw)

    def test_started_agent_already_idle_is_never_prompted_again(self):
        # Live claude smoke 2026-10-09: herdr returned from the start after the
        # whole turn, the wait saw idle, and the brief was typed a second time.
        for kind in ("claude", "codex"):
            with self.subTest(kind=kind):
                self._ledger(kind)
                fake, _ = self._fake([
                    {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
                    {"match": ["agent", "wait"], "stderr": WAIT_TIMEOUT, "exit": 1, "count": -1},
                    {"match": ["agent", "get"], "stdout": F.agent_info("idle"), "count": -1},
                    {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": -1},
                ])
                code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                           "--text", "hello"], self._env(fake))
                self.assertEqual(code, 0, (raw, err))
                self.assertEqual((out["result"]["prompts"], out["result"]["confirmed_by"]), (1, "agent_start"))
                self.assertEqual(len(F.deliveries(fake.calls(), "w8T:pV")), 1, fake.calls())

    SESSION = "c6c4fa65-7ee4-4012-b813-45e33e690e30"

    def _seen(self, status, kind="claude"):
        """`agent get <pane>` showing a `kind` agent whose session is SESSION."""
        return json.dumps({"id": "cli:agent:get", "result": {"type": "agent_info", "agent": {
            "agent": kind, "agent_status": status, "pane_id": "w8T:pV", "tab_id": "w8T:tR", "workspace_id": "w8T",
            "agent_session": {"agent": kind, "kind": "id", "source": f"herdr:{kind}", "value": self.SESSION}}}})

    def _transcript(self, fake, text, age_s=0):
        path = Path(fake.dir) / "claude-home" / "projects" / "-tmp-w" / f"{self.SESSION}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"type": "user", "message": {"content": text}}) + "\n")
        if age_s:
            os.utime(path, (time.time() - age_s, time.time() - age_s))
        return path

    def _timed_out_start(self, kind, observed, setup=lambda fake: None, publish=None):
        self._ledger(kind)
        get = {"match": ["agent", "get", "w8T:pV"], "stdout": observed, "exit": 0 if "result" in observed else 1}
        if publish:
            get.update(publish_report=publish, report=str(self.dir / "w1-a1" / "report.md"))
        fake, _ = self._fake([
            {"match": ["agent", "start", "w1"], "stdout": F.err("timeout", "timed out waiting for agent startup"),
             "exit": 1},
            get,
            {"match": ["agent", "wait", "w8T:pV", "--until", "working"], "stdout": WORKING},
        ])
        setup(fake)
        code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                   "--text", "hello"], self._env(fake))
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "start"]]), 1)
        return code, out, raw, err

    def _assert_start_failed(self, code, out, raw, err):
        self.assertEqual(code, 1, (raw, err))
        self.assertEqual((out["error"]["code"], out["error"]["recoverable"]), ("agent_start_failed", True))
        self.assertFalse(out["error"]["prompt_sent"])
        self.assertEqual(self._entry()["spawn_state"], "deferred")

    def test_start_that_times_out_with_the_agent_working_is_a_started_delivery(self):
        # herdr waits for idle readiness; a brief's turn outlasts it and the start
        # ends in `timeout` while the agent works. herdr's view of the pane decides,
        # with this launch's transcript tying the agent to the start.
        brief = str(self.dir / "w1-a1" / "start-brief-a1.txt")
        for observed, started in ((self._seen("working"), True), (self._seen("done"), True),
                                  (self._seen("blocked"), False), (F.err("agent_not_found"), False)):
            with self.subTest(observed=observed[:60]):
                code, out, raw, err = self._timed_out_start(
                    "claude", observed, lambda fake: self._transcript(fake, S.bootstrap(brief)))
                if started:
                    self.assertEqual(code, 0, (raw, err))
                    self.assertTrue(out["result"]["start_timed_out"])
                    self.assertEqual(out["result"]["start_tied_by"], "claude_transcript")
                    self.assertEqual(self._entry()["spawn_state"], "running")
                else:
                    self._assert_start_failed(code, out, raw, err)

    def test_timed_out_start_with_an_unrelated_same_kind_agent_in_the_pane_is_not_delivered(self):
        # Review of fbb17261: a same-kind idle agent from an older session in the
        # pane is not this launch, so the timeout stays a recoverable failure.
        brief = str(self.dir / "w1-a1" / "start-brief-a1.txt")
        for kind in ("claude", "codex"):
            for label, setup in (("no transcript", lambda fake: None),
                                 ("older session", lambda fake: self._transcript(fake, S.bootstrap(brief), 3600)),
                                 ("other brief", lambda fake: self._transcript(fake, "Read the file `/x/start-brief-a0.txt`"))):
                with self.subTest(kind=kind, case=label):
                    self._assert_start_failed(*self._timed_out_start(kind, self._seen("idle", kind), setup))

    def test_timed_out_start_is_tied_by_attempt_files_or_the_codex_thread(self):
        code, out, raw, err = self._timed_out_start("claude", self._seen("idle"), publish="done\n")
        self.assertEqual(code, 0, (raw, err))
        self.assertEqual(out["result"]["start_tied_by"], "attempt_files")

        def rollout(fake):
            day = self.home / "sessions" / "2026" / "10" / "09"
            day.mkdir(parents=True, exist_ok=True)
            (day / "rollout-2026-10-09T11-55-38-01a11e96-71c6-73b0-9c74-59d8cb290244.jsonl").write_text(
                json.dumps({"type": "response_item",
                            "text": S.bootstrap(str(self.dir / "w1-a1" / "start-brief-a1.txt"))}) + "\n")
        code, out, raw, err = self._timed_out_start("codex", self._seen("working", "codex"), rollout)
        self.assertEqual(code, 0, (raw, err))
        self.assertEqual(out["result"]["start_tied_by"], "codex_thread")
        self.assertEqual(self._entry()["codex_thread"], "01a11e96-71c6-73b0-9c74-59d8cb290244")

    def test_failed_start_keeps_the_entry_deferred(self):
        self._ledger("claude")
        fake, _ = self._fake([{"match": ["agent", "start", "w1"], "stdout": F.err("start_failed"), "exit": 1}])
        code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                   "--text", "hello"], self._env(fake))
        self.assertEqual(code, 1, (raw, err))
        self.assertEqual(out["error"]["code"], "agent_start_failed")
        self.assertTrue(out["error"]["recoverable"])
        self.assertEqual(self._entry()["spawn_state"], "deferred")

    def test_refused_start_keeps_herdrs_verdict_on_the_brief(self):
        # The start carries the brief: a refusal is terminal and a named cause
        # survives, as they would for a typed prompt.
        for error, code, exit_code, recoverable in (("invalid_request", "agent_start_failed", 2, False),
                                                    ("agent_not_ready", "agent_not_ready", 1, True)):
            with self.subTest(error=error):
                self._ledger("claude")
                fake, _ = self._fake([{"match": ["agent", "start", "w1"], "stdout": F.err(error), "exit": 1}])
                code_, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                            "--text", "hello"], self._env(fake))
                self.assertEqual(code_, exit_code, (raw, err))
                self.assertEqual((out["error"]["code"], out["error"]["recoverable"]), (code, recoverable))
                self.assertFalse(out["error"]["prompt_sent"])
                self.assertEqual(self._entry()["spawn_state"], "deferred")

    def test_busy_start_whose_pane_is_gone_reports_the_worker_gone(self):
        self._ledger("claude")
        fake, _ = self._fake([
            {"match": ["agent", "start", "w1"], "stdout": F.err("agent_pane_busy"), "exit": 1},
            {"match": ["pane", "process-info"], "stdout": F.err("pane_not_found"), "exit": 1},
        ])
        code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                   "--text", "hello"], self._env(fake))
        self.assertIsNotNone(out, (raw, err))
        self.assertEqual(code, 1, (raw, err))
        self.assertEqual((out["error"]["failure_event"], out["error"]["recoverable"]), ("WORKER_GONE", True))
        self.assertFalse(out["error"]["prompt_sent"])
        self.assertEqual(self._entry()["spawn_state"], "deferred")

    def test_codex_thread_is_recorded_and_later_prompts_are_queued_not_typed(self):
        self._ledger("codex")
        day = self.home / "sessions" / "2026" / "10" / "09"
        day.mkdir(parents=True)
        thread = "01a11e96-71c6-73b0-9c74-59d8cb290244"
        (day / f"rollout-2026-10-09T11-55-38-{thread}.jsonl").write_text(
            json.dumps({"type": "response_item", "text": S.bootstrap(str(self.dir / "w1-a1" / "start-brief-a1.txt"))}) + "\n")
        fake, log = self._fake([
            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
            {"match": ["agent", "wait", "w8T:pV", "--until", "working"], "stdout": WORKING, "count": -1},
            {"match": ["agent", "get"], "stdout": F.agent_info("done"), "count": 1},
        ])
        code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                   "--text", "unique codex brief"], self._env(fake))
        self.assertEqual(code, 0, (raw, err))
        self.assertEqual(out["result"]["codex_thread"], thread)
        self.assertEqual(self._entry()["codex_thread"], thread)
        code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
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
                code_, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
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
        import signal
        import subprocess
        import sys
        import time
        self._ledger("codex")
        fake, _ = self._fake([
            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()},
            {"match": ["agent", "get"], "stdout": F.agent_info("idle"), "count": 1},
            # the start consumes one prompt entry as its brief delivery
            {"match": ["agent", "prompt"], "stdout": F.agent_info("idle"), "count": 2},
            {"match": ["agent", "wait"], "stdout": WORKING, "count": -1},
        ])
        env = self._env(fake)
        env["HERDR_OPS_CODEX_THREAD_DEADLINE_S"] = "60"
        proc = subprocess.Popen([sys.executable, str(F.SCRIPTS / "deliver.py"), "--target", "w1",
                                 "--created-file", str(self.ledger), "--text", "brief no rollout"],
                                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: proc.poll() is None and proc.kill())
        end = time.monotonic() + 15
        while time.monotonic() < end and self._entry()["spawn_state"] == "deferred":
            time.sleep(0.1)
        self.assertIsNone(proc.poll(), "deliver left the thread lookup early")
        proc.send_signal(signal.SIGINT)
        proc.wait(10)
        entry = self._entry()
        self.assertEqual((entry["spawn_state"], entry["started"]), ("running", True))
        code, out, raw, err = F.run("deliver.py", ["--target", "w1", "--created-file", str(self.ledger),
                                                   "--text", "second prompt"], self._env(fake))
        self.assertEqual(code, 0, (raw, err))
        self.assertEqual(len([c for c in fake.calls() if c[:2] == ["agent", "start"]]), 1)
