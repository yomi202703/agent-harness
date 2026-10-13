"""Worker observations share a normalizer and one persisted recovery policy."""
import ast
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import _common as C
import _worker_failure as P
import round as Q
from tests import fake_herdr as F
from tests import test_round as fixtures


class FailureRoundTests(unittest.TestCase):
    setUp = fixtures.RoundTests.setUp
    write_queue = fixtures.RoundTests.write_queue
    commit = fixtures.RoundTests.commit
    writer_round = fixtures.RoundTests.writer_round
    git = fixtures.RoundTests.git
    fake = fixtures.RoundTests.fake
    run_round = fixtures.RoundTests.run_round
    record = fixtures.RoundTests.record
    add_retry_cleanup = fixtures.RoundTests.add_retry_cleanup
    answered_round = fixtures.RoundTests.answered_round

    def inject(self, fake, role, site):
        entries = json.loads(Path(fake.script).read_text())
        pane = "w8T:p11" if role == "writer" else "w8T:p12"
        role_index = int(role == "reviewer")
        missing = {"stdout": F.err("pane_not_found"), "exit": 1}
        get = next(e for e in entries if e["match"] == ["agent", "get", pane])
        prompt = next(e for e in entries if e["match"] == ["agent", "prompt", pane])
        wait = next(e for e in entries if e["match"] == ["agent", "wait", pane])
        info = ["pane", "process-info", "--pane", pane]
        # The first deliver launches the agent with its brief (d-ah-20261009-190153):
        # the idle-shell check is the pane's first contact, then `pane run`,
        # whose brief the prompt entry stands for, then `agent get`.
        if site == "prior_get":
            entries.insert(0, {"match": info, **missing})
        elif site == "blocked":
            prompt.pop("publish_report", None)
            get.update(stdout=F.agent_info("blocked"))
        elif site == "prompt":
            prompt.pop("publish_report", None)
            prompt.update(missing)
        elif site in ("wait", "confirm_get", "wait_any_dead", "deadline"):
            prompt.pop("publish_report", None)
            get["count"] = 0
            if site == "wait":
                # Gone once the launch is confirmed, while the round waits.
                entries.insert(entries.index(get) + 1, {"match": ["agent", "get", pane], **missing, "count": -1})
                entries.insert(entries.index(get) + 1, {"match": ["agent", "get", pane],
                                                        "stdout": F.agent_info("idle"), "as_launched": True})
            elif site == "deadline":
                get.update(stdout=F.agent_info("working"), count=-1)
            else:
                observed = {"match": ["agent", "get", pane], **missing}
                if site == "wait_any_dead":
                    observed.update(stdout=F.agent_info("dead"), exit=0)
                entries.insert(entries.index(get) + 1, observed)
        elif site == "busy_process":
            entries[:0] = [{"match": info, "stdout": F.process_info([F.PROC_CLAUDE], pane)},
                           {"match": info, **missing}]
        elif site == "tab_create":
            [e for e in entries if e["match"] == ["tab", "create"]][role_index].update(missing)
        Path(fake.script).write_text(json.dumps(entries))

    def test_disappearance_at_every_round_pane_entry_and_replacement(self):
        # "start" and "wait_any_get" are gone: "start" refused the same `pane run`
        # submission that "prompt" refuses, and "wait_any_get" injected the same
        # launch-confirmation `agent get` as "confirm_get" (audit of 2026-10-10;
        # tests/SCENARIOS.md). Waiter loss itself is the "wait" site.
        for site in ("prior_get", "prompt", "wait", "confirm_get", "wait_any_dead",
                     "busy_process", "tab_create", "deadline", "blocked"):
            for role in ("writer", "reviewer"):
                with self.subTest(site=site, role=role):
                    self.run_dir = self.root / f"{site}-{role}"
                    expected_event = {"deadline": P.TRANSIENT_FAILURE, "blocked": P.WORKER_BLOCKED}.get(site, P.WORKER_GONE)
                    timeout = "300" if site == "deadline" else "5000"
                    first = self.fake()
                    self.inject(first, role, site)
                    code, out = self.run_round(first, "--timeout-ms", timeout)
                    self.assertEqual((code, out["error"]["stop_state"]), (2, "died"), out)
                    record = self.record(1)
                    self.assertEqual(record["error"]["failure_event"], expected_event)
                    self.assertEqual(record["retry_count"], 0)
                    denied = self.fake()
                    code, out = self.run_round(denied, "--resume")
                    self.assertEqual(code, 2, out)
                    self.assertEqual(denied.calls(), [])
                    recovery = self.fake()
                    # The replacement is the first spawn of this new fake, for either role.
                    if role == "reviewer":
                        entries = json.loads(Path(recovery.script).read_text())
                        for e in entries:
                            if e["match"] == ["agent", "prompt", "w8T:p11"]:
                                e["publish_report"] = "verdict: ok\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n"
                        Path(recovery.script).write_text(json.dumps(entries))
                    self.inject(recovery, "writer", site)
                    entries = json.loads(Path(recovery.script).read_text())
                    if record[role].get("pane_id"):
                        entries.insert(0, {"match": ["agent", "get", record[role]["pane_id"]],
                                          "stdout": F.err("agent_not_found"), "exit": 1})
                    Path(recovery.script).write_text(json.dumps(entries))
                    tabs = ["w8T:t11"] if role == "writer" else ["w8T:t11", "w8T:t12"]
                    self.add_retry_cleanup(recovery, tabs)
                    code, out = self.run_round(recovery, "--retry", "--timeout-ms", timeout)
                    self.assertEqual((code, out["error"]["stop_state"]), (2, "exhausted"), out)
                    record = self.record(1)
                    self.assertEqual(record["error"]["cause"]["failure_event"], expected_event)
                    self.assertEqual(record["retry_count"], 1)
                    self.assertFalse((self.run_dir / "round-2.json").exists())
                    for flag in ("--retry", "--resume"):
                        code, out = self.run_round(denied, flag)
                        self.assertEqual((code, out["error"]["stop_state"]), (2, "exhausted"))
                        self.assertEqual(denied.calls(), [])

    def test_recorded_answer_replacement_disappears_before_brief_for_both_roles(self):
        for role in ("writer", "reviewer"):
            with self.subTest(role=role):
                self.run_dir = self.root / f"recorded-{role}"
                fake, before, answer = self.answered_round(role)
                entries = json.loads(Path(fake.script).read_text())
                entries.insert(0, {"match": ["agent", "get", before[role]["pane_id"]],
                                  "stdout": F.err("agent_not_found"), "exit": 1})
                Path(fake.script).write_text(json.dumps(entries))
                code, out = self.run_round(fake, "--resume")
                self.assertEqual((code, out["error"]["stop_state"]), (2, "died"))
                recovery = self.fake()
                self.inject(recovery, "writer", "prior_get")
                entries = json.loads(Path(recovery.script).read_text())
                entries.insert(0, {"match": ["agent", "get", before[role]["pane_id"]],
                                  "stdout": F.err("agent_not_found"), "exit": 1})
                Path(recovery.script).write_text(json.dumps(entries))
                self.add_retry_cleanup(recovery, ["w8T:t11", "w8T:t12"])
                code, out = self.run_round(recovery, "--retry")
                self.assertEqual((code, out["error"]["stop_state"]), (2, "exhausted"), out)
                self.assertFalse(any(c[:2] == ["agent", "prompt"] for c in recovery.calls()))
                self.assertEqual(self.record(1)["retry_count"], 1)
                self.assertEqual(Q.R.answers(Path(before["paths"]["directory"]), answer["run_id"])[0], answer)


class NormalizationTests(unittest.TestCase):
    def test_caller_bad_target_and_owned_worker_are_distinct(self):
        fake = F.FakeHerdr([{"match": ["agent", "get"], "stdout": F.err("agent_not_found"), "exit": 1}])
        self.addCleanup(fake.close)
        code, out, _, _ = F.call("deliver.py", ["--target", "typo", "--text", "hello"], fake.env())
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["failure_event"], P.TERMINAL_REFUSAL)
        self.assertEqual(out["error"]["code"], "invalid_target")
        self.assertFalse(any(c[:2] == ["agent", "prompt"] for c in fake.calls()))

    def test_no_other_module_classifies_low_level_pane_failures_or_owns_stop_policy(self):
        for path in F.SCRIPTS.glob("*.py"):
            if path.name in ("_worker_failure.py", "measure.py"):
                # measure only counts raw trace codes; it cannot decide recovery.
                continue
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Compare):
                    # Low-level pane-loss vocabularies belong only to the adapter.
                    constants = [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                    self.assertFalse(set(constants) & P.GONE_CODES, (path, node.lineno))
                    if any(isinstance(n, ast.Name) and n.id in ("status", "prior_status") for n in ast.walk(node)):
                        self.assertFalse(set(constants) & P.DEAD_STATUSES, (path, node.lineno))
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "policy":
                    self.fail(f"{path}:{node.lineno}: recovery policy escaped shared module")
            self.assertNotIn('state = "exhausted"', path.read_text())

    def test_transport_and_process_exit_normalize_before_policy(self):
        for response in ({"exit": -9, "json": {}}, {"exit": None, "json": {"error": {"code": "timeout"}}}):
            with self.subTest(response=response), patch.object(C, "_run_herdr", return_value=response):
                result = C.run_herdr(["agent", "get", "recorded-pane"], 1)
                self.assertEqual(result["failure_event"], P.TRANSIENT_FAILURE)
                for count, expected in ((0, "died"), (1, "exhausted")):
                    record = {"retry_count": count}
                    P.persist_stop(record, {"code": "error", "message": "child exited"}, result["failure_event"])
                    self.assertEqual(record["stop_state"], expected)


class AuxiliaryFailureTests(unittest.TestCase):
    def assert_policy(self, out, event=P.WORKER_GONE):
        if out.get("detail_path"):
            out = json.loads(Path(out["detail_path"]).read_text())
        error = out["error"]
        self.assertEqual(error["failure_event"], event, error)
        for role in ("writer", "reviewer"):
            for count, expected in ((0, "died"), (1, "exhausted")):
                with self.subTest(role=role, retry_count=count):
                    record = {"retry_count": count, role: {"kind": "claude"}}
                    refusal = Q.Refusal(error, P.child_event(error))
                    Q.stop(record, refusal)
                    self.assertEqual((record["stop_state"], record["exit_code"]), (expected, 2))
                    self.assertEqual(record["error"]["failure_event"], event)

    def test_environment_send_and_read_disappearance_use_round_policy(self):
        import tempfile
        for site in ("run", "read"):
            with self.subTest(site=site), tempfile.TemporaryDirectory() as directory:
                entries = [{"match": ["tab", "create"], "stdout": F.tab_create()}]
                if site == "read":
                    entries.append({"match": ["pane", "run"], "stdout": F.ok({"type": "ok"})})
                entries.append({"match": ["pane", site], "stdout": F.err("pane_not_found"), "exit": 1})
                fake = F.FakeHerdr(entries)
                self.addCleanup(fake.close)
                code, out, _, _ = F.call("spawn.py", ["--kind", "claude", "--name", "worker",
                    "--created-file", str(Path(directory) / "ledger.json"), "--env", "WORKER_LABEL=test"], fake.env())
                self.assertEqual(code, 1, out)
                self.assert_policy(out)
                self.assertFalse(any(c[:2] == ["agent", "start"] for c in fake.calls()))

    def test_cleanup_failure_sites_preserve_normalized_observation(self):
        import tempfile
        for site in ("list_before", "close", "list_after"):
            with self.subTest(site=site), tempfile.TemporaryDirectory() as directory:
                ledger = Path(directory) / "ledger.json"
                ledger.write_text(json.dumps({"run_id": "test", "created": [{"tab_id": "w8T:tR"}]}))
                failed = {"stdout": F.err("tab_not_found"), "exit": 1}
                entries = [{"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tR"])},
                           {"match": ["tab", "close"], "stdout": F.TAB_CLOSE_OK},
                           {"match": ["tab", "list"], "stdout": F.tab_list([])}]
                entries[("list_before", "close", "list_after").index(site)].update(failed)
                fake = F.FakeHerdr(entries)
                self.addCleanup(fake.close)
                code, out, _, _ = F.call("cleanup.py", ["--created-file", str(ledger)], fake.env())
                self.assertEqual(code, 1, out)
                self.assert_policy(out)

    def test_diagnostic_get_disappearance_and_dead_status_share_normalization(self):
        import tempfile
        for response in (F.err("agent_not_found"), F.agent_info("dead")):
            with self.subTest(response=response), tempfile.TemporaryDirectory() as directory:
                fake = F.FakeHerdr([{"match": ["agent", "get"], "stdout": response,
                                     "exit": int("error" in json.loads(response))}])
                self.addCleanup(fake.close)
                code, out, _, _ = F.call("wait_report.py", ["--target", "worker", "--report",
                    str(Path(directory) / "report.md")], fake.env())
                self.assertEqual(code, 1, out)
                self.assert_policy(out)

    def test_failed_start_and_start_deadline_events_share_policy(self):
        import tempfile
        for lifecycle in ("failed", "starting"):
            with self.subTest(lifecycle=lifecycle), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                ledger = root / "ledger.json"
                ledger.write_text(json.dumps({"run_id": "test", "created": [{"name": "worker", "pane_id": "w8T:pV",
                    "attempt_id": "attempt", "report": str(root / "report.md"), "spawn_state": lifecycle,
                    "created_at": "2020-01-01T00:00:00Z"}]}))
                fake = F.FakeHerdr([])
                self.addCleanup(fake.close)
                code, out, _, _ = F.call("wait_any.py", ["--created-file", str(ledger), "--timeout-ms", "0"], fake.env())
                self.assertEqual(code, 0, out)
                event, = out["result"]["events"]
                self.assert_policy({"error": {"code": event["kind"], "message": "failed startup", **event["payload"]}})
                self.assertEqual(fake.calls(), [])
