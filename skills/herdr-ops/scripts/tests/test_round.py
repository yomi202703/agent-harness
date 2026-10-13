"""Exercise the whole round CLI on sacrificial git lanes and fake herdr.

round.main is called directly (fake_herdr.call), with its children called the
same way, except where a test says it crosses a process boundary."""
import json
import shlex
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import round as Q

import codex_client
from tests import fake_herdr as F



def launches(calls):
    """The launches round.py's deliveries ran: `pane run <pane> /bin/sh <script>` (d-ah-20261009-190153)."""
    return [c for c in calls if c[:2] == ["pane", "run"] and len(c) == 4 and c[3].startswith("/bin/sh ")]


def launched_kind(call):
    """The kind a launch script execs."""
    return Path(shlex.split(call[3])[1]).read_text().split()[2]


class RoundFixture(unittest.TestCase):
    """A sacrificial lane, its committed queue and unit, and the fake herdr and outside clients."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="ho-round-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                 "-c", "core.hooksPath=/dev/null", "commit", "-q", "--allow-empty", "-m", "Base")
        self.base = self.git("rev-parse", "HEAD")
        self.lane = (self.root / "lane").resolve()
        self.git("worktree", "add", "-q", "-b", "lane", str(self.lane))
        self.queue = self.lane / "docs/TODO.jsonl"
        self.queue.parent.mkdir()
        self.row = {"id": "todo-test", "decision": "d-test", "body": "Fix the assigned behavior.",
                    "p": 1, "status": "open", "acceptance": "python3 -c pass"}
        unit = self.lane / "docs/decisions/units/d-test.md"
        unit.parent.mkdir(parents=True)
        unit.write_text("# d-test\n\n- choice: Fix the assigned behavior.\n")
        self.write_queue(self.row)
        self.run_dir = self.root / "rounds"

    def write_queue(self, row):
        """The queue as the lane commits it: the outside check reads the row at the judged commit."""
        self.queue.write_text(json.dumps(row) + "\n")
        self.commit("Queue")

    def commit(self, message, path=None, text=None):
        if path:
            (self.lane / path).parent.mkdir(parents=True, exist_ok=True)
            (self.lane / path).write_text(text)
        subprocess.run(["git", "-C", str(self.lane), "add", "-A"], check=True)
        subprocess.run(["git", "-C", str(self.lane), "-c", "core.hooksPath=/dev/null", "-c", "user.name=Test",
                        "-c", "user.email=test@example.invalid", "commit", "-q", "--allow-empty", "-m", message],
                       check=True)
        return subprocess.check_output(["git", "-C", str(self.lane), "rev-parse", "HEAD"], text=True).strip()

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def writer_round(self):
        """Whether the next round run in self.run_dir is loop round 1, the only one with a writer."""
        def complete(path):
            try:
                return json.loads(path.read_text()).get("stage") == "complete"
            except (ValueError, AttributeError):
                return False
        return not any(complete(path) for path in self.run_dir.glob("round-*.json"))

    def fake(self, verdict="ok", finding=None, question=None, reviewer_question=None, writer=None):
        review = f"verdict: {verdict}\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n"
        if finding:
            review += finding + "\n"
        writer = self.writer_round() if writer is None else writer
        entries = [{"match": ["status", "--json"], "stdout": json.dumps(F.STATUS_OK)}]
        for index, role in enumerate(("w", "r"), 1):
            if role == "w" and not writer:
                continue
            pane, tab = f"w8T:p{index+10}", f"w8T:t{index+10}"
            prompt = {"match": ["agent", "prompt", pane], "stdout": F.agent_info("idle")}
            q = question if role == "w" else reviewer_question
            prompt.update({"append_status": q} if q else {"publish_report": "writer done\n" if role == "w" else review})
            entries.extend([
                {"match": ["tab", "create"], "stdout": F.tab_create(tab, pane)},
                {"match": ["agent", "start"], "stdout": F.agent_start()},
                {"match": ["agent", "get", pane], "stdout": F.agent_info("idle"), "count": -1,
                 "as_launched": True},
                prompt,
                {"match": ["agent", "wait", pane], "stdout": F.agent_info("working")},
            ])
        if writer:
            # The writer's pane closes before the reviewer starts (R1).
            entries.extend([
                {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:t11", "w8T:tOther"])},
                {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tOther"])},
            ])
        entries.extend([
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:t12", "w8T:tOther"])},
            {"match": ["tab", "close"], "stdout": F.TAB_CLOSE_OK, "count": -1},
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tOther"])},
        ])
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        codex = Path(fake.dir) / "codex"
        codex.write_text(f"#!/bin/sh\necho 'codex-cli {codex_client.TESTED_VERSION}'\n")
        codex.chmod(0o755)
        server = F.PingServer(F.PING_OK)
        self.addCleanup(server.close)
        fake.pin_socket = server.path
        return fake

    def run_round(self, fake, *extra, run=F.call):
        code, out, stdout, stderr = run("round.py", ["--lane", "lane", "--worktree", str(self.lane),
            "--branch", "lane", "--base", self.base, "--unit", "d-test", "--row", "todo-test",
            "--round-dir", str(self.run_dir), *extra],
            fake.env(TMPDIR=str(self.root), CODEX_OPS_STATE=str(self.root / "codex-state"),
                     HERDR_SOCKET_PATH=fake.pin_socket))
        self.assertIsNotNone(out, stderr)
        self.assertLessEqual(len(stdout.encode()), 1024)
        if out.get("detail_path"):
            out = json.loads(Path(out["detail_path"]).read_text())
        return code, out

    def record(self, number):
        return json.loads((self.run_dir / f"round-{number}.json").read_text())

    def add_retry_cleanup(self, fake, tab):
        tabs = [tab] if isinstance(tab, str) else tab
        entries = json.loads(Path(fake.script).read_text())
        Path(fake.script).write_text(json.dumps([
            {"match": ["tab", "list"], "stdout": F.tab_list([*tabs, "w8T:tOther", "w8T:t1"])},
            {"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tOther", "w8T:t1"])}, *entries]))

    def block(self, fake, pane):
        """The agent is launched with its brief, then its pane blocks before any report."""
        entries = json.loads(Path(fake.script).read_text())
        for item in entries:
            if item["match"] == ["agent", "prompt", pane]:
                item.pop("publish_report", None)
                item.pop("append_status", None)
            if item["match"] in (["agent", "wait", pane], ["agent", "get", pane]):
                item["stdout"] = F.agent_info("blocked")
        Path(fake.script).write_text(json.dumps(entries))

    def blocked_delivery(self, role="writer"):
        fake = self.fake()
        self.block(fake, "w8T:p11" if role == "writer" else "w8T:p12")
        code, out = self.run_round(fake)
        self.assertEqual((code, out["error"]["stop_state"]), (2, "died"))
        return fake



class RoundTests(RoundFixture):
    def test_died_state_refuses_resume_even_with_exit_twelve_and_counts_retry(self):
        fake = self.blocked_delivery()
        before = self.record(1)
        before["exit_code"] = 12  # state, rather than the exit code, grants recovery
        path = self.run_dir / "round-1.json"
        path.write_text(json.dumps(before))
        recovery = self.fake()
        for _ in range(2):
            code, out = self.run_round(recovery, "--resume")
            self.assertEqual((code, out["error"]["code"]), (2, "round_resume"))
            self.assertEqual(self.record(1)["retry_count"], 0)
        self.assertEqual(recovery.calls(), [])
        self.add_retry_cleanup(recovery, "w8T:t11")
        code, out = self.run_round(recovery, "--retry")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.record(1)["retry_count"], 1)
        self.assertFalse((self.run_dir / "round-2.json").exists())

    def test_interrupted_round_never_resumes_and_second_interruption_exhausts(self):
        for role in ("writer", "reviewer"):
            self.run_dir = self.root / role
            self.blocked_delivery(role)
            before = self.record(1)
            for stage in ("wait_" + role, "deliver_" + role):
                for retry_count in (0, 1):
                    with self.subTest(stage=stage, retry_count=retry_count):
                        before.update(stage=stage, retry_count=retry_count, stop_state=None)
                        before.pop("exit_code", None)
                        (self.run_dir / "round-1.json").write_text(json.dumps(before))
                        recovery = self.fake()
                        for _ in range(2):
                            code, out = self.run_round(recovery, "--resume")
                            self.assertEqual(code, 2, out)
                            self.assertEqual(self.record(1)["stop_state"], "exhausted" if retry_count else "died")
                            self.assertEqual(self.record(1)["retry_count"], retry_count)
                        self.assertEqual(recovery.calls(), [])

    def test_retry_from_spawn_closes_all_recorded_tabs_before_respawn(self):
        for role, pane in (("writer", "w8T:p11"), ("reviewer", "w8T:p12")):
            with self.subTest(role=role):
                self.run_dir = self.root / role
                fake = self.fake()
                self.block(fake, pane)
                code, out = self.run_round(fake)
                self.assertEqual(code, 2, out)
                before = self.record(1)
                ledger = json.loads(Path(before["paths"]["ledger"]).read_text())
                tabs = [entry["tab_id"] for entry in ledger["created"]]
                # spawn.py published the attempt, but the controller died
                # before saving its returned identity in the round record.
                before.update(stage="spawn_" + role)
                before[role] = {"kind": before[role]["kind"], "model": None}
                before.pop("exit_code")
                before["stop_state"] = None
                before.pop("error")
                path = self.run_dir / "round-1.json"
                path.write_text(json.dumps(before))
                recovery = self.fake()
                # Replacement tabs have distinct identities from the old run.
                script = Path(recovery.script)
                script.write_text(script.read_text().replace("w8T:p1", "w8T:p2").replace("w8T:t1", "w8T:t2"))
                if role == "reviewer":
                    entries = json.loads(script.read_text())
                    for item in entries:
                        if item["match"] == ["agent", "prompt", "w8T:p21"]:
                            item["publish_report"] = "verdict: ok\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n"
                    script.write_text(json.dumps(entries))
                self.add_retry_cleanup(recovery, tabs)
                code, out = self.run_round(recovery, "--retry")
                self.assertEqual(code, 0, out)
                after = self.record(1)
                self.assertEqual(after["retry_count"], 1)
                self.assertEqual(after["retry_cleanup"]["closed"], tabs)
                calls = recovery.calls()
                start = calls.index(launches(calls)[0])
                self.assertEqual([call[-1] for call in calls[:start] if call[:2] == ["tab", "close"]], tabs)
                self.assertFalse(any(call[:2] == ["tab", "close"] and call[-1] in ("w8T:tOther", "w8T:t1") for call in calls))
                self.assertIsNotNone(json.loads(Path(after["paths"]["ledger"]).read_text()).get("cleaned_at"))
                if role == "reviewer":
                    self.assertEqual(after["writer"], before["writer"])
                self.assertFalse((self.run_dir / "round-2.json").exists())

    def test_row_briefs_and_missing_nonopen_or_wrong_unit_refused(self):
        for change in ({"id": "other"}, {"status": "done"}, {"status": "waiting_owner"},
                       {"status": "blocked"}, {"status": None}, {"decision": "other"}):
            with self.subTest(change=change):
                self.write_queue({**self.row, **change})
                fake = self.fake()
                code, out = self.run_round(fake)
                self.assertEqual((code, out["error"]["code"]), (2, "round_row"))
                self.assertEqual(fake.calls(), [])
        self.write_queue(self.row)
        code, out = self.run_round(self.fake(), "--task-file", "caller-brief")
        self.assertEqual((code, out["error"]["code"]), (2, "round_usage"))
        code, out = self.run_round(self.fake())
        self.assertEqual(code, 0, out)
        for role in ("writer", "reviewer"):
            brief = Path(self.record(1)[role]["report"]).parent.joinpath("brief.txt").read_text()
            for token in ("todo-test", str(self.queue), str(self.queue.parent / "decisions/units"),
                          "needs_decision", "Do not edit the TODO queue"):
                self.assertIn(token, brief)

    def test_row_quotation_and_reviewer_duty_reach_both_briefs(self):
        # d-ah-20261007-111159: the reviewer raises every change whose basis is
        # not in the row's quotation, so the quotation must reach its brief.
        quote = {"file": "docs/decisions/units/d-test.md",
                 "text": "A row quotes, verbatim, the passage\nit builds."}
        self.write_queue({**self.row, "quote": quote})
        code, out = self.run_round(self.fake())
        self.assertEqual(code, 0, out)
        for role in ("writer", "reviewer"):
            brief = Path(self.record(1)[role]["report"]).parent.joinpath("brief.txt").read_text()
            self.assertIn(json.dumps(quote, ensure_ascii=False), brief)
            self.assertIn("verbatim, from docs/decisions/units/d-test.md", brief)
            self.assertIn("find every change whose basis is not in the row's quotation and every "
                          "citation too vague to decide that, and raise each as a finding", brief)
        self.write_queue(self.row)
        code, out = self.run_round(self.fake())
        self.assertEqual(code, 0, out)
        brief = Path(self.record(2)["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertNotIn("row's quotation", brief)

    def test_names_differ_across_lanes(self):
        first = self.fake()
        code, out = self.run_round(first)
        self.assertEqual(code, 0, out)
        self.run_dir = self.root / "other-rounds"
        second = self.fake()
        code, out = self.run_round(second, "--lane", "another-lane")
        self.assertEqual(code, 0, out)
        names = [[c[3] for c in fake.calls() if c[:2] == ["agent", "rename"]] for fake in (first, second)]
        self.assertTrue(all(names))
        self.assertTrue(set(names[0]).isdisjoint(names[1]))
        self.assertTrue(all(len(name) <= 32 for group in names for name in group))

    def test_process_died_at_reviewer_retries_same_record_and_retains_writer(self):
        fake = self.fake(reviewer_question="needs-decision: [key=scope] Which scope?")
        code, out = self.run_round(fake)
        self.assertEqual(code, 12, out)
        before = self.record(1)
        # Recreate a controller lost at wait_reviewer with no exit code; the
        # network-lost reviewer never published a report or question.
        status = Path(before["reviewer"]["status_file"])
        status.write_text("")
        import _run_state as R
        directory = Path(before["paths"]["directory"])
        saved = json.loads(Path(before["paths"]["ledger"]).read_text())
        with R.lock(directory / "state.lock"):
            state, _ = R.load(directory, saved["run_id"])
            state["open_questions"] = {}
            R.commit(directory, state, [])
        before.pop("exit_code")
        before["stop_state"] = None
        before.pop("error")
        (self.run_dir / "round-1.json").write_text(json.dumps(before))
        refused = self.fake()
        code, out = self.run_round(refused, "--resume", "--timeout-ms", "200")
        self.assertEqual((code, out["error"]["code"]), (2, "round_resume"))
        self.assertEqual(refused.calls(), [])
        subprocess.run(["git", "-C", str(self.lane), "-c", "core.hooksPath=/dev/null",
                        "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "--allow-empty", "-qm", "Writer progress"], check=True)
        head = subprocess.check_output(["git", "-C", str(self.lane), "rev-parse", "HEAD"])
        recovery = self.fake()
        entries = json.loads(Path(recovery.script).read_text())
        for item in entries:
            if item["match"] == ["agent", "prompt", "w8T:p11"]:
                item["publish_report"] = "verdict: ok\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n"
        Path(recovery.script).write_text(json.dumps(entries))
        self.add_retry_cleanup(recovery, "w8T:t12")
        code, out = self.run_round(recovery, "--retry")
        self.assertEqual(code, 0, out)
        after = self.record(1)
        self.assertEqual(after["retry_count"], 1)
        self.assertEqual(after["writer"]["attempt_id"], before["writer"]["attempt_id"])
        self.assertNotEqual(after["reviewer"]["attempt_id"], before["reviewer"]["attempt_id"])
        self.assertEqual(len(launches(recovery.calls())), 1)
        self.assertFalse((self.run_dir / "round-2.json").exists())
        self.assertEqual(head, subprocess.check_output(["git", "-C", str(self.lane), "rev-parse", "HEAD"]))
        after.update(stage="wait_reviewer")
        after.pop("exit_code")
        (self.run_dir / "round-1.json").write_text(json.dumps(after))
        code, out = self.run_round(recovery, "--retry")
        self.assertEqual((code, out["error"]["code"]), (2, "round_retry_exhausted"))

    def test_unconfirmed_answer_closes_question_and_reaches_next_brief(self):
        fake = self.fake(question="needs-decision: [key=scope] Which scope?")
        code, out = self.run_round(fake)
        self.assertEqual(code, 12, out)
        before = self.record(1)
        entry = before["writer"]
        key = out["error"]["questions"][0]["question_key"]
        entries = json.loads(Path(fake.script).read_text())
        entries = [
            {"match": ["agent", "get", entry["pane_id"]], "stdout": F.agent_info("done"), "count": 2},
            {"match": ["agent", "prompt", entry["pane_id"]], "stdout": F.agent_info("done")},
            {"match": ["agent", "wait", entry["pane_id"]], "stdout": F.agent_info("done")},
            *entries]
        Path(fake.script).write_text(json.dumps(entries))
        code, answer, _, _ = F.call("deliver.py", ["--target", entry["pane_id"],
            "--created-file", before["paths"]["ledger"], "--attempt-id", entry["attempt_id"],
            "--text", "Use exactly the admitted scope.", "--resolve-key", key], fake.env())
        if answer.get("detail_path"):
            answer = json.loads(Path(answer["detail_path"]).read_text())
        self.assertEqual((code, answer["error"]["code"]), (1, "delivery_unconfirmed"))
        value = json.loads(Path(answer["error"]["answer_record"]).read_text())
        self.assertEqual(value["answer"], "Use exactly the admitted scope.")
        state, _ = Q.R.load(Path(before["paths"]["directory"]), Q.C.load_ledger(before["paths"]["ledger"])["run_id"])
        self.assertFalse(state["open_questions"])
        Path(entry["report"]).write_text("writer done\n")
        self.add_answer_replay(fake, entry)
        code, out = self.run_round(fake, "--resume")
        self.assertEqual(code, 0, out)
        after = self.record(1)
        self.assertEqual(after["writer"]["attempt_id"], entry["attempt_id"])
        brief = Path(after["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertIn("Use exactly the admitted scope.", brief)
        self.assertIn(value["answer_id"], brief)

    def add_answer_replay(self, fake, entry, role="writer"):
        entries = json.loads(Path(fake.script).read_text())
        entries[:0] = [
            {"match": ["agent", "prompt", entry["pane_id"]], "stdout": F.agent_info("idle"),
             "report": entry["report"], "publish_report": "writer done\n" if role == "writer" else
                 "verdict: ok\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n"},
            {"match": ["agent", "wait", entry["pane_id"]], "stdout": F.agent_info("working")},
        ]
        Path(fake.script).write_text(json.dumps(entries))

    def answered_round(self, role):
        option = "question" if role == "writer" else "reviewer_question"
        fake = self.fake(**{option: "needs-decision: [key=scope] Which scope?"})
        code, out = self.run_round(fake)
        self.assertEqual(code, 12, out)
        record = self.record(1)
        directory = Path(record["paths"]["directory"])
        ledger = Q.C.load_ledger(record["paths"]["ledger"])
        with Q.R.lock(directory / "state.lock"):
            answer = Q.R.record_answer(directory, ledger["run_id"], record["question"], "Keep the scope.")
        return fake, record, answer

    def test_completed_worker_never_replayed_at_any_recovery_entry(self):
        for flag, stages in (("--resume", ("wait",)), ("--retry", ("spawn", "deliver", "wait"))):
            for role in ("writer", "reviewer"):
                for stage in stages:
                    for pane in ("done", "idle", "gone"):
                        with self.subTest(flag=flag, role=role, stage=stage, pane=pane):
                            self.run_dir = self.root / f"completed-{flag}-{role}-{stage}-{pane}"
                            fake, before, _ = self.answered_round(role)
                            entry = before[role]
                            report = Path(entry["report"])
                            tmp = Path(str(report) + ".tmp")
                            tmp.write_text("writer done\n" if role == "writer" else
                                           "verdict: ok\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n")
                            tmp.replace(report)
                            if flag == "--retry":
                                before.update(stage=stage + "_" + role, stop_state=None)
                                before.pop("exit_code")
                                # Completion also wins over an earlier pane death event.
                                directory = Path(before["paths"]["directory"])
                                ledger = Q.C.load_ledger(before["paths"]["ledger"])
                                with Q.R.lock(directory / "state.lock"):
                                    state, _ = Q.R.load(directory, ledger["run_id"])
                                    state["workers"][entry["attempt_id"]]["terminal"] = "died"
                                    Q.R.commit(directory, state, [])
                                (self.run_dir / "round-1.json").write_text(json.dumps(before))
                            entries = json.loads(Path(fake.script).read_text())
                            entries.insert(0, {"match": ["agent", "get", entry["pane_id"]],
                                "stdout": F.err("agent_not_found") if pane == "gone" else F.agent_info(pane),
                                "exit": 1 if pane == "gone" else 0, "count": -1})
                            Path(fake.script).write_text(json.dumps(entries))
                            start = len(fake.calls())
                            code, out = self.run_round(fake, flag)
                            self.assertEqual(code, 0, out)
                            after = self.record(1)
                            self.assertEqual(after[role]["attempt_id"], entry["attempt_id"])
                            self.assertEqual(after["retry_count"], int(flag == "--retry"))
                            self.assertFalse(any(c[:2] in (["agent", "prompt"], ["agent", "get"])
                                                 and c[2] == entry["pane_id"] for c in fake.calls()[start:]))
                            self.assertFalse((self.run_dir / "round-2.json").exists())

    def test_living_unfinished_worker_replays_from_each_retry_stage(self):
        for role in ("writer", "reviewer"):
            for stage in ("spawn", "wait", "deliver"):
                for pane in ("working", "idle", "done"):
                    with self.subTest(role=role, stage=stage, pane=pane):
                        self.run_dir = self.root / f"unfinished-{role}-{stage}-{pane}"
                        fake, before, answer = self.answered_round(role)
                        before.update(stage=stage + "_" + role, stop_state=None)
                        before.pop("exit_code")
                        (self.run_dir / "round-1.json").write_text(json.dumps(before))
                        self.add_answer_replay(fake, before[role], role)
                        entries = json.loads(Path(fake.script).read_text())
                        entries.insert(0, {"match": ["agent", "get", before[role]["pane_id"]],
                                           "stdout": F.agent_info(pane)})
                        Path(fake.script).write_text(json.dumps(entries))
                        code, out = self.run_round(fake, "--retry")
                        self.assertEqual(code, 0, out)
                        self.assertEqual(self.record(1)[role]["attempt_id"], before[role]["attempt_id"])
                        replay = [c[-1] for c in fake.calls() if c[:2] == ["agent", "prompt"]
                                  and c[-1].startswith("Answer id:")]
                        self.assertEqual(replay, [Q.R.answer_prompt(answer)])
                        self.assertEqual(self.record(1)["retry_count"], 1)

    def test_gone_unfinished_worker_dies_on_resume_then_gets_counted_replacement(self):
        for role in ("writer", "reviewer"):
            with self.subTest(role=role):
                self.run_dir = self.root / f"gone-{role}"
                fake, before, answer = self.answered_round(role)
                entry = before[role]
                entries = json.loads(Path(fake.script).read_text())
                entries.insert(0, {"match": ["agent", "get", entry["pane_id"]],
                    "stdout": F.err("agent_not_found"), "exit": 1, "count": -1})
                Path(fake.script).write_text(json.dumps(entries))
                code, out = self.run_round(fake, "--resume")
                self.assertEqual((code, out["error"]["stop_state"]), (2, "died"))
                self.assertEqual(self.record(1)["retry_count"], 0)
                code, out = self.run_round(fake, "--resume")
                self.assertEqual((code, out["error"]["code"]), (2, "round_resume"))
                recovery = self.fake()
                entries = json.loads(Path(recovery.script).read_text())
                entries.insert(0, {"match": ["agent", "get", entry["pane_id"]],
                                   "stdout": F.err("agent_not_found"), "exit": 1})
                if role == "reviewer":
                    # The replacement is the first pane created by this new fake.
                    for item in entries:
                        if item["match"] == ["agent", "prompt", "w8T:p11"]:
                            item["publish_report"] = "verdict: ok\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n"
                Path(recovery.script).write_text(json.dumps(entries))
                self.add_retry_cleanup(recovery, ["w8T:t11"] if role == "writer" else ["w8T:t11", "w8T:t12"])
                code, out = self.run_round(recovery, "--retry")
                self.assertEqual(code, 0, out)
                after = self.record(1)
                self.assertEqual(after["retry_count"], 1)
                self.assertNotEqual(after[role]["attempt_id"], entry["attempt_id"])
                brief = Path(after[role]["report"]).parent.joinpath("brief.txt").read_text()
                self.assertIn(Q.R.answer_prompt(answer), brief)

    def test_completed_review_recovery_never_replays_either_worker(self):
        for stage in ("review_summary", "cleanup"):
            with self.subTest(stage=stage):
                self.run_dir = self.root / stage
                fake, before, _ = self.answered_round("reviewer")
                Path(before["reviewer"]["report"]).write_text(
                    "verdict: ok\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n")
                before.update(stage=stage, stop_state=None)
                before.pop("exit_code")
                (self.run_dir / "round-1.json").write_text(json.dumps(before))
                start = len(fake.calls())
                code, out = self.run_round(fake, "--retry")
                self.assertEqual(code, 0, out)
                self.assertFalse(any(c[:2] in (["agent", "get"], ["agent", "prompt"])
                                     for c in fake.calls()[start:]))

    def test_recovery_reads_new_question_revision_before_replaying_old_answer(self):
        fake, before, _ = self.answered_round("writer")
        with Path(before["writer"]["status_file"]).open("a") as fh:
            fh.write("needs-decision: [key=scope] Revised question?\n")
        start = len(fake.calls())
        code, out = self.run_round(fake, "--resume")
        self.assertEqual((code, out["error"]["stop_state"]), (12, "needs_decision"))
        self.assertNotEqual(self.record(1)["question"]["event_id"], before["question"]["event_id"])
        self.assertFalse(any(c[:2] == ["agent", "prompt"] for c in fake.calls()[start:]))

    def test_answer_record_allows_resume_with_zero_receipts_at_both_crash_boundaries(self):
        import sys
        for role in ("writer", "reviewer"):
            for boundary in ("record", "send", "receipt_failure"):
                with self.subTest(role=role, boundary=boundary):
                    self.run_dir = self.root / f"{role}-{boundary}"
                    option = "question" if role == "writer" else "reviewer_question"
                    fake = self.fake(**{option: "needs-decision: [key=scope] Which scope?"})
                    code, out = self.run_round(fake)
                    self.assertEqual(code, 12, out)
                    before = self.record(1)
                    entry = before[role]
                    code, out = self.run_round(fake, "--retry")
                    self.assertEqual((code, out["error"]["code"]), (2, "round_retry_question"))
                    code, out = self.run_round(fake, "--resume")
                    self.assertEqual(code, 12, out)
                    answer_fake = F.FakeHerdr([
                        {"match": ["agent", "get"], "stdout": F.agent_info("idle")},
                        {"match": ["agent", "prompt"], "stdout": F.agent_info("idle")},
                        {"match": ["agent", "wait"], "stdout": F.agent_info("working")}])
                    self.addCleanup(answer_fake.close)
                    args = ["--target", entry["pane_id"], "--created-file", before["paths"]["ledger"],
                            "--text", "  Keep this scope.\nそのまま\n", "--resolve-key", before["question"]["question_key"]]
                    setup = ("""original=cli.R.atomic_json
def write(path,value):
    original(path,value)
    if cli.os.path.basename(path).startswith('answer-'): os._exit(9)
cli.R.atomic_json=write""" if boundary == "record" else """original=cli.C.run_herdr
def call(*a):
    result=original(*a)
    if a[0][:2]==['agent','prompt']: os._exit(9)
    return result
cli.C.run_herdr=call""" if boundary == "send" else """original=cli.R.atomic_json
def write(path,value):
    if cli.os.path.basename(path).startswith('delivery-'): raise OSError('no receipts')
    original(path,value)
cli.R.atomic_json=write""")
                    launcher = "import sys,os\nsys.path.insert(0,sys.argv[1])\nimport deliver as cli\n" + setup + "\ncli.main(sys.argv[2:])"
                    proc = subprocess.run([sys.executable, "-c", launcher, str(F.SCRIPTS), *args],
                                          env=answer_fake.env(), capture_output=True, text=True)
                    self.assertEqual(proc.returncode, 0 if boundary == "receipt_failure" else 9, proc.stderr)
                    directory = Path(before["paths"]["directory"])
                    self.assertEqual(list(directory.glob("delivery-*.json")), [])
                    answer = json.loads(next(directory.glob("answer-*.json")).read_text())
                    self.add_answer_replay(fake, entry, role)
                    # Process: the resuming round knows only what the crashed deliver left on disk.
                    code, out = self.run_round(fake, "--resume", run=F.run)
                    self.assertEqual(code, 0, out)
                    after = self.record(1)
                    self.assertEqual(after[role]["attempt_id"], entry["attempt_id"])
                    self.assertEqual(after["retry_count"], 0)
                    self.assertEqual(after["answers"][0]["answer"], "  Keep this scope.\nそのまま\n")
                    replay = [c[-1] for c in fake.calls() if c[:2] == ["agent", "prompt"]
                              and c[-1].startswith("Answer id:")][-1]
                    self.assertEqual(replay, Q.R.answer_prompt(answer))
                    self.assertFalse((self.run_dir / "round-2.json").exists())

    def test_died_round_retry_resends_recorded_answer_same_id_without_receipts(self):
        fake = self.fake(question="needs-decision: [key=scope] Which scope?")
        code, out = self.run_round(fake)
        self.assertEqual(code, 12, out)
        before = self.record(1)
        entry = before["writer"]
        directory = Path(before["paths"]["directory"])
        with Q.R.lock(directory / "state.lock"):
            saved = Q.C.load_ledger(before["paths"]["ledger"])
            answer = Q.R.record_answer(directory, saved["run_id"], before["question"], " exact answer\n")
        # Controller dies after accepting the answer but before any delivery.
        before.pop("exit_code")
        (self.run_dir / "round-1.json").write_text(json.dumps(before))
        code, out = self.run_round(fake, "--resume")
        self.assertEqual((code, out["error"]["code"]), (2, "round_resume"))
        self.assertEqual(self.record(1)["stop_state"], "died")
        self.add_answer_replay(fake, entry)
        entries = json.loads(Path(fake.script).read_text())
        entries.insert(0, {"match": ["agent", "get", entry["pane_id"]], "stdout": F.agent_info("working")})
        Path(fake.script).write_text(json.dumps(entries))
        self.assertEqual(list(directory.glob("delivery-*.json")), [])
        code, out = self.run_round(fake, "--retry")
        self.assertEqual(code, 0, out)
        after = self.record(1)
        self.assertEqual(after["retry_count"], 1)
        self.assertEqual(after["writer"]["attempt_id"], entry["attempt_id"])
        replay = [c[-1] for c in fake.calls() if c[:2] == ["agent", "prompt"] and c[-1].startswith("Answer id:")]
        self.assertEqual(replay, [Q.R.answer_prompt(answer)])
        self.assertEqual(after["answers"][0]["answer_id"], answer["answer_id"])

    def test_replacement_retry_includes_original_answer_id_and_exact_text(self):
        fake = self.fake(question="needs-decision: [key=scope] Which scope?")
        code, out = self.run_round(fake)
        self.assertEqual(code, 12, out)
        before = self.record(1)
        directory = Path(before["paths"]["directory"])
        with Q.R.lock(directory / "state.lock"):
            ledger = Q.C.load_ledger(before["paths"]["ledger"])
            answer = Q.R.record_answer(directory, ledger["run_id"], before["question"], "  exact replacement\n答え\n")
        before.pop("exit_code")
        (self.run_dir / "round-1.json").write_text(json.dumps(before))
        recovery = self.fake()
        entries = json.loads(Path(recovery.script).read_text())
        entries.insert(0, {"match": ["agent", "get", before["writer"]["pane_id"]],
                           "stdout": F.err("agent_not_found"), "exit": 1})
        Path(recovery.script).write_text(json.dumps(entries))
        self.add_retry_cleanup(recovery, "w8T:t11")
        code, out = self.run_round(recovery, "--retry")
        self.assertEqual(code, 0, out)
        after = self.record(1)
        self.assertEqual(after["retry_count"], 1)
        self.assertNotEqual(after["writer"]["attempt_id"], before["writer"]["attempt_id"])
        brief = Path(after["writer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertIn(Q.R.answer_prompt(answer), brief)
        self.assertEqual(len(list(directory.glob("answer-*.json"))), 1)

    def test_died_writer_gets_one_fresh_attempt_on_same_round(self):
        fake = self.fake()
        entries = json.loads(Path(fake.script).read_text())
        for item in entries:
            if item["match"] == ["agent", "get", "w8T:p11"]:
                item["count"] = 1
            if item["match"] == ["agent", "prompt", "w8T:p11"]:
                item.pop("publish_report")
        entries.append({"match": ["agent", "get", "w8T:p11"], "stdout": F.err("agent_not_found"), "exit": 1})
        Path(fake.script).write_text(json.dumps(entries))
        code, out = self.run_round(fake)
        self.assertEqual((code, out["error"]["code"]), (2, "died"))
        before = self.record(1)
        recovery = self.fake()
        self.add_retry_cleanup(recovery, "w8T:t11")
        code, out = self.run_round(recovery, "--retry")
        self.assertEqual(code, 0, out)
        after = self.record(1)
        self.assertNotEqual(after["writer"]["attempt_id"], before["writer"]["attempt_id"])
        self.assertEqual(after["retries"][0]["error"]["code"], "died")
        self.assertEqual(after["retry_cleanup"]["closed"], ["w8T:t11"])
        self.assertFalse((self.run_dir / "round-2.json").exists())

    def test_retry_allocated_round_before_ledger_exists(self):
        self.run_dir.mkdir()
        path = self.run_dir / "round-1.json"
        path.write_text(json.dumps({"lane": "lane", "branch": "lane", "base": self.base,
            "unit": "d-test", "row": "todo-test", "worktree": str(self.lane), "round": 1,
            "stage": "allocated", "findings": [], "writer": {"kind": "codex"},
            "reviewer": {"kind": "claude"},
            "paths": {"record": str(path), "directory": str(self.run_dir / "round-1")}}))
        code, out = self.run_round(self.fake(), "--retry")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.record(1)["retry_count"], 1)
        self.assertFalse((self.run_dir / "round-2.json").exists())

    def test_controller_lost_after_send_waits_without_redelivery(self):
        ledger = self.root / "ledger.json"
        ledger.write_text(json.dumps({"run_id": "test", "created": []}))
        record = {"stage": "deliver_writer", "paths": {"ledger": str(ledger)},
                  "writer": {"kind": "codex", "attempt_id": "w1", "pane_id": "p1", "model": None},
                  "reviewer": {"kind": "claude"}}
        observed = {"exit": 0, "json": json.loads(F.agent_info("working"))}
        with patch.object(Q.C, "run_herdr", return_value=observed), patch.object(Q, "call") as call:
            Q.prepare_retry(None, record, lambda: None)
        self.assertEqual(record["stage"], "wait_writer")
        self.assertEqual(record["retry_count"], 1)
        self.assertEqual(record["writer"]["attempt_id"], "w1")
        call.assert_not_called()

    def test_timeout_retries_once_without_spending_round(self):
        fake = self.fake()
        entries = json.loads(Path(fake.script).read_text())
        for item in entries:
            if item["match"] == ["agent", "prompt", "w8T:p11"]:
                item.pop("publish_report")
        entries.insert(0, {"match": ["agent", "get", "w8T:p11"], "stdout": F.agent_info("working"), "count": -1,
                           "as_launched": True})
        Path(fake.script).write_text(json.dumps(entries))
        code, out = self.run_round(fake, "--timeout-ms", "300")
        self.assertEqual((code, out["error"]["code"]), (2, "timeout"))
        before = self.record(1)
        recovery = self.fake()
        self.add_retry_cleanup(recovery, "w8T:t11")
        code, out = self.run_round(recovery, "--retry")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.record(1)["retry_count"], 1)
        self.assertNotEqual(self.record(1)["writer"]["attempt_id"], before["writer"]["attempt_id"])
        self.assertFalse((self.run_dir / "round-2.json").exists())

    def test_unconfirmed_brief_uses_counted_retry_without_resending(self):
        fake = self.fake()
        entries = json.loads(Path(fake.script).read_text())
        # The agent is launched with its brief, but herdr never shows it working,
        # idle or done (d-ah-20261009-190153).
        for item in entries:
            if item["match"] in (["agent", "get", "w8T:p11"], ["agent", "wait", "w8T:p11"]):
                item["stdout"] = F.agent_info("unknown")
            if item["match"] == ["agent", "prompt", "w8T:p11"]:
                item.pop("publish_report")
        Path(fake.script).write_text(json.dumps(entries))
        code, out = self.run_round(fake)
        self.assertEqual((code, out["error"]["code"]), (2, "launched_unregistered"))
        before = self.record(1)
        self.assertEqual(before["stop_state"], "died")
        self.assertEqual(before["stage"], "wait_writer")
        code, out = self.run_round(fake, "--resume")
        self.assertEqual((code, out["error"]["code"]), (2, "round_resume"))
        Path(before["writer"]["report"]).write_text("writer done\n")
        code, out = self.run_round(fake, "--retry")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(F.deliveries(fake.calls(), "w8T:p11")), 1)
        self.assertEqual(self.record(1)["retry_count"], 1)
        self.assertEqual(self.record(1)["writer"]["attempt_id"], before["writer"]["attempt_id"])

    def test_failed_retry_is_exhausted_and_accepts_neither_recovery_flag(self):
        self.blocked_delivery()
        recovery = self.fake()
        self.add_retry_cleanup(recovery, "w8T:t11")
        entries = json.loads(Path(recovery.script).read_text())
        entries.insert(0, {"match": ["agent", "prompt", "w8T:p11"],
                           "stdout": F.err("agent_not_ready"), "exit": 1})
        Path(recovery.script).write_text(json.dumps(entries))
        code, out = self.run_round(recovery, "--retry")
        self.assertEqual((code, out["error"]["stop_state"]), (2, "exhausted"))
        self.assertEqual(out["error"]["cause"]["code"], "agent_not_ready")
        self.assertIn("owner", out["error"]["message"])
        before = self.record(1)
        self.assertEqual(before["retry_count"], 1)
        for flag in ("--resume", "--retry"):
            denied = self.fake()
            code, out = self.run_round(denied, flag)
            self.assertEqual((code, out["error"]["code"]), (2, "round_retry_exhausted"))
            self.assertEqual(denied.calls(), [])
            self.assertEqual(self.record(1), before)

    def test_failure_after_answered_resume_has_the_counted_retry_path(self):
        fake = self.fake(question="needs-decision: [key=scope] Which scope?")
        code, out = self.run_round(fake)
        self.assertEqual(code, 12, out)
        before = self.record(1)
        entry = before["writer"]
        entries = json.loads(Path(fake.script).read_text())
        entries[:0] = [
            {"match": ["agent", "prompt", entry["pane_id"]], "stdout": F.agent_info("idle")},
            {"match": ["agent", "wait", entry["pane_id"]], "stdout": F.agent_info("working")},
            {"match": ["agent", "prompt", "w8T:p12"], "stdout": F.err("socket_error"), "exit": 1},
        ]
        Path(fake.script).write_text(json.dumps(entries))
        code, answer, _, _ = F.call("deliver.py", ["--target", entry["pane_id"],
            "--created-file", before["paths"]["ledger"], "--text", "Keep the original scope.",
            "--resolve-key", before["question"]["question_key"]], fake.env())
        self.assertEqual(code, 0, answer)
        Path(entry["report"]).write_text("writer done\n")
        self.add_answer_replay(fake, entry)
        code, out = self.run_round(fake, "--resume")
        self.assertEqual((code, out["error"]["stop_state"]), (2, "died"))
        self.assertEqual(self.record(1)["retry_count"], 0)
        code, out = self.run_round(fake, "--resume")
        self.assertEqual((code, out["error"]["code"]), (2, "round_resume"))
        recovery = self.fake()
        entries = json.loads(Path(recovery.script).read_text())
        for item in entries:
            if item["match"] == ["agent", "prompt", "w8T:p11"]:
                item["publish_report"] = "verdict: ok\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n"
        Path(recovery.script).write_text(json.dumps(entries))
        self.add_retry_cleanup(recovery, ["w8T:t11", "w8T:t12"])
        code, out = self.run_round(recovery, "--retry")
        self.assertEqual(code, 0, out)
        after = self.record(1)
        self.assertEqual(after["writer"]["attempt_id"], entry["attempt_id"])
        self.assertEqual(after["retry_count"], 1)
        self.assertIn("Keep the original scope.", Path(after["paths"]["task"]).read_text())

    def test_worker_blocked_question_can_retry_without_replaying_retired_questions(self):
        fake = self.fake(question="blocked: Missing input")
        code, out = self.run_round(fake)
        self.assertEqual((code, out["error"]["stop_state"]), (2, "died"))
        recovery = self.fake()
        self.add_retry_cleanup(recovery, "w8T:t11")
        code, out = self.run_round(recovery, "--retry")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.record(1)["retry_count"], 1)
        state = json.loads((Path(self.record(1)["paths"]["directory"]) / "wait-state.json").read_text())
        self.assertEqual(state["open_questions"], {})

    def assert_terminal_cannot_recover(self, cause=None):
        stopped = self.record(1)
        self.assertEqual((stopped["exit_code"], stopped["stop_state"]), (2, "terminal"))
        if cause:
            self.assertEqual(stopped["error"]["code"], cause)
        for flag in ("--resume", "--retry"):
            denied = self.fake()
            code, out = self.run_round(denied, flag)
            self.assertEqual((code, out["error"]["stop_state"]), (2, "terminal"))
            self.assertEqual(out["error"]["code"], stopped["error"]["code"])
            self.assertEqual(denied.calls(), [])
            self.assertEqual(self.record(1), stopped)

    def test_terminal_ledger_refusals_are_persisted_and_cannot_recover(self):
        for cause in ("missing", "corrupt", "identity"):
            with self.subTest(cause=cause):
                self.run_dir = self.root / cause
                self.blocked_delivery()
                before = self.record(1)
                ledger = Path(before["paths"]["ledger"])
                if cause == "missing":
                    ledger.unlink()
                elif cause == "corrupt":
                    ledger.write_text("{broken")
                else:
                    (ledger.parent / "wait-state.json").write_text(json.dumps({"version": 1, "run_id": "different"}))
                code, out = self.run_round(self.fake(), "--retry")
                self.assertEqual(code, 2, out)
                self.assert_terminal_cannot_recover()

    def test_terminal_delivery_refusals_are_not_exit_twelve(self):
        # The brief rides on the launch (d-ah-20261009-190153): its refusal is the delivery's.
        for cause, operation, error in (("agent_start_failed", "run", "invalid_request"),):
            with self.subTest(cause=cause):
                self.run_dir = self.root / operation
                fake = self.fake()
                entries = json.loads(Path(fake.script).read_text())
                entries.insert(0, {"match": ["pane", operation, "w8T:p11"],
                                   "stdout": F.err(error), "exit": 1})
                Path(fake.script).write_text(json.dumps(entries))
                code, out = self.run_round(fake)
                self.assertEqual((code, out["error"]["recoverable"]), (2, False))
                self.assert_terminal_cannot_recover(cause)
                self.assertEqual(self.record(1)["retry_count"], 0)

    def test_ok_round_and_opposite_reviewer(self):
        # The process spine: round.py, each child script and every herdr call
        # are real processes, so imports, argv, the children's JSON envelopes
        # on stdout, detail pointers and exit statuses cross real boundaries.
        fake = self.fake()
        code, out = self.run_round(fake, run=F.run)
        self.assertEqual(code, 0, out)
        record = self.record(1)
        self.assertEqual(record["verdict"], "ok")
        brief = Path(record["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertNotIn("Earlier findings (id and text):", brief)
        self.assertNotIn("same_theme_as", brief)
        self.assertEqual(out["result"], record)
        self.assertEqual(record["writer"]["model"], codex_client.MODEL)
        self.assertEqual([record[r]["kind"] for r in ("writer", "reviewer")], ["codex", "claude"])
        calls = fake.calls()
        self.assertEqual([launched_kind(c) for c in launches(calls)], ["codex", "claude"])
        self.assertEqual([c for c in calls if c[:2] == ["agent", "start"]], [])
        tabs = [c for c in calls if c[:2] == ["tab", "create"]]
        self.assertTrue(all(c[c.index("--cwd") + 1] == str(self.lane) for c in tabs))
        self.assertEqual([c[-1] for c in calls if c[:2] == ["tab", "close"]], ["w8T:t11", "w8T:t12"])
        self.assertTrue(self.lane.exists())
        ledger = json.loads(Path(record["paths"]["ledger"]).read_text())
        # Both are writers in the lane worktree: the reviewer fixes what it finds (R1).
        self.assertEqual([e["write"] for e in ledger["created"]], [True, True])
        self.assertEqual(record["writer"]["closed"]["closed"], ["w8T:t11"])
        self.assertLess(calls.index(["tab", "close", "w8T:t11"]),
                        [i for i, c in enumerate(calls) if c[:2] == ["tab", "create"]][1])
        self.assertEqual(record["outside"]["client"], "opus")
        self.assertEqual(record["outside"]["commit"], record["acceptance"]["commit"])
        self.assertEqual(record["outside"]["commit"], record["judged_commit"])
        self.assertTrue(record["done"])
        self.assertEqual([c["client"] for c in fake.outside_calls()], ["opus"])
        events = [json.loads(line) for line in (Path(record["paths"]["directory"]) / "events.jsonl").read_text().splitlines()]
        self.assertEqual(len([e for e in events if e["kind"] == "result"]), 2)

    def test_changes_then_revision_task_fresh_attempts_and_prior(self):
        finding = "- [minor] src/a.py:12 Handle empty input."
        code, out = self.run_round(self.fake("changes-needed", finding))
        self.assertEqual(code, 10, out)
        code, out = self.run_round(self.fake("changes-needed", "- [minor] src/a.py:12 Handle another input."))
        self.assertEqual(code, 10, out)
        one, two = self.record(1), self.record(2)
        self.assertEqual(one["findings"][0]["prior"], [])
        self.assertEqual(two["findings"][0]["prior"], ["1:1"])
        brief = Path(two["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertIn("Earlier findings (id and text):", brief)
        self.assertIn('"id": "1:1"', brief)
        self.assertIn("same_theme_as", brief)
        task = Path(two["paths"]["task"]).read_text()
        self.assertIn(finding, task)
        # d-ah-20261013-124703: round 2 has a fresh reviewer and no writer.
        self.assertEqual((one["roles"], two["roles"]), (["writer", "reviewer"], ["reviewer"]))
        self.assertNotIn("attempt_id", two["writer"])
        self.assertNotEqual(one["reviewer"]["attempt_id"], two["reviewer"]["attempt_id"])
        self.assertNotEqual(one["reviewer"]["report"], two["reviewer"]["report"])
        self.assertIn(task, Path(two["reviewer"]["report"]).parent.joinpath("brief.txt").read_text())
        code, out = self.run_round(self.fake("blocking", "- [blocking] src/a.py:12 Still broken."))
        self.assertEqual(code, 11, out)
        self.assertEqual(self.record(3)["findings"][0]["prior"], ["1:1", "2:1"])

    def test_claude_writer_codex_reviewer_and_no_same_family_flag(self):
        code, out = self.run_round(self.fake(), "--writer-kind", "claude")
        self.assertEqual(code, 0, out)
        record = self.record(1)
        self.assertEqual([record[r]["kind"] for r in ("writer", "reviewer")], ["claude", "codex"])
        self.assertEqual(record["reviewer"]["model"], codex_client.MODEL)

    def test_question_surfaces_without_reviewer_or_cleanup_or_answer(self):
        for question in ("needs-decision: [key=scope] Which scope?", "blocked: Missing input"):
            with self.subTest(question=question):
                self.run_dir = self.root / question.split(":")[0]
                fake = self.fake(question=question)
                code, out = self.run_round(fake)
                expected = 12 if question.startswith("needs") else 2
                self.assertEqual(code, expected, out)
                self.assertEqual(out["error"]["code"], "needs_decision" if question.startswith("needs") else "worker_blocked")
                self.assertEqual(self.record(1)["exit_code"], expected)
                self.assertEqual(len(F.deliveries(fake.calls())), 1)
                self.assertFalse(any(c[:2] == ["tab", "close"] for c in fake.calls()))
                code, out = self.run_round(fake)
                self.assertEqual((code, out["error"]["code"]), (2, "round_incomplete"))

    def test_reviewer_question_and_malformed_review(self):
        fake = self.fake(reviewer_question="needs-decision: Which check?")
        code, out = self.run_round(fake)
        self.assertEqual(code, 12, out)
        # Only the writer's pane, closed before the reviewer started.
        self.assertEqual([c for c in fake.calls() if c[:2] == ["tab", "close"]], [["tab", "close", "w8T:t11"]])
        self.run_dir = self.root / "malformed"
        code, out = self.run_round(self.fake(verdict="invalid"))
        self.assertEqual((code, out["error"]["code"]), (2, "review_malformed"))

    def test_reviewer_kind_flag_is_refused_with_json_exit_two(self):
        fake = self.fake()
        code, out = self.run_round(fake, "--reviewer-kind", "codex")
        self.assertEqual((code, out["error"]["code"]), (2, "round_usage"))
        self.assertTrue(out["error"]["next"])
        self.assertEqual(fake.calls(), [])

    def test_branch_refusal_before_any_spawn(self):
        fake = self.fake()
        code, out = self.run_round(fake, "--branch", "wrong")
        self.assertEqual((code, out["error"]["code"]), (2, "branch_mismatch"))
        self.assertEqual(fake.calls(), [])

    def test_resume_question_reuses_attempt_and_retains_chain(self):
        for role in ("writer", "reviewer"):
            with self.subTest(role=role):
                self.run_dir = self.root / role
                options = {"question" if role == "writer" else "reviewer_question": "needs-decision: [key=scope] Which scope?"}
                fake = self.fake("changes-needed", "- [minor] a.py:1 Fix empty input.", **options)
                code, out = self.run_round(fake)
                self.assertEqual(code, 12, out)
                before = self.record(1)
                if role == "reviewer":
                    # The first implementation's paused records had no cutoff or registry.
                    before.pop("wait_seq")
                    before["writer"].pop("last_seq")
                    Path(before["paths"].pop("prior_findings")).unlink()
                    (self.run_dir / "round-1.json").write_text(json.dumps(before))
                code, out = self.run_round(fake, "--resume")
                self.assertEqual(code, 12, out)  # unresolved question cannot be silently skipped
                error = out["error"]
                question = error["questions"][0]
                entry = before[role]
                entries = json.loads(Path(fake.script).read_text())
                entries += [
                    {"match": ["agent", "prompt", entry["pane_id"]], "stdout": F.agent_info("idle")},
                    {"match": ["agent", "wait", entry["pane_id"]], "stdout": F.agent_info("working")},
                ]
                Path(fake.script).write_text(json.dumps(entries))
                code, answer, _, _ = F.call("deliver.py", ["--target", entry["pane_id"],
                    "--created-file", before["paths"]["ledger"], "--attempt-id", entry["attempt_id"],
                    "--text", "Use the original scope.", "--resolve-key", question["question_key"]], fake.env())
                self.assertEqual(code, 0, answer)
                report = Path(entry["report"])
                tmp = Path(str(report) + ".tmp")
                tmp.write_text("writer done" if role == "writer" else
                    "verdict: changes-needed\nchecks: unit=pass\ndiffstat: 1 files, +1 -0\n- [minor] a.py:1 Fix empty input.\n")
                tmp.replace(report)
                if role == "reviewer":
                    # A caller can have already observed the result before resuming.
                    code, seen, _, _ = F.call("wait_any.py", ["--created-file",
                        before["paths"]["ledger"]], fake.env())
                    self.assertEqual(code, 0, seen)
                entries = json.loads(Path(fake.script).read_text())
                entries += [
                    {"match": ["agent", "prompt", entry["pane_id"]], "stdout": F.agent_info("idle")},
                    {"match": ["agent", "wait", entry["pane_id"]], "stdout": F.agent_info("working")},
                ]
                Path(fake.script).write_text(json.dumps(entries))
                code, out = self.run_round(fake, "--resume")
                self.assertEqual(code, 10, out)
                after = self.record(1)
                self.assertEqual(after[role]["attempt_id"], entry["attempt_id"])
                self.assertEqual(after[role]["report"], entry["report"])
                self.assertEqual(after["stage"], "complete")
                self.assertNotIn("error", after)
                self.assertFalse((self.run_dir / "round-2.json").exists())
                self.assertEqual(len(launches(fake.calls())), 2)
                code, out = self.run_round(self.fake())
                self.assertEqual(code, 0, out)
                self.assertIn("Fix empty input", Path(self.record(2)["paths"]["task"]).read_text())
                self.assertIn("Use the original scope.", Path(self.record(2)["paths"]["task"]).read_text())

    def test_malformed_legacy_history_is_json_refusal_before_spawn(self):
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Fix input."))
        self.assertEqual(code, 10, out)
        record = self.record(1)
        for findings in ([{"finding": "not a location", "prior": []}], ["not a location"]):
            # A legacy record keeps findings only; a current one also keeps open items.
            for items in (None, findings):
                record.pop("open_items", None)
                record["findings"] = findings
                if items is not None:
                    record["open_items"] = [{"source": "reviewer", "finding": "not a location", "id": "1:1"}]
                (self.run_dir / "round-1.json").write_text(json.dumps(record))
                (self.run_dir / "stop.json").unlink(missing_ok=True)
                fake = self.fake(writer=False)
                code, out = self.run_round(fake)
                self.assertEqual((code, out["error"]["code"]), (2, "round_history"))
                self.assertIn("next", out["error"])
                self.assertEqual(fake.calls(), [])

    def test_reviewer_wait_uses_writer_cutoff_and_ignores_writer_terminal_event(self):
        ledger = self.root / "ledger.json"
        ledger.write_text(json.dumps({"run_id": "test", "created": []}))
        batch = {"last_seq": 12, "events": [
            {"kind": "failed", "attempt_id": "writer", "payload": {}},
            {"kind": "result", "attempt_id": "reviewer", "payload": {}}]}
        with patch.object(Q, "call", return_value=batch) as call:
            seq = Q.wait({"attempt_id": "reviewer"}, ledger, 9)
        self.assertEqual(seq, 12)
        self.assertEqual(call.call_args.args, ("wait_any.py", "--created-file", ledger, "--after-seq", 9))

    def test_semantic_repeat_at_different_location_and_all_earlier_ids(self):
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Fix empty input."))
        self.assertEqual(code, 10, out)
        code, out = self.run_round(self.fake("changes-needed", "- [minor] b.py:9 Empty input remains broken. same_theme_as: 1:1 moved"))
        self.assertEqual(code, 10, out)
        two = self.record(2)
        self.assertEqual(two["findings"][0]["same_theme_as"], "1:1")
        self.assertEqual(two["findings"][0]["label"], "moved")
        self.assertEqual(two["findings"][0]["prior"], [])
        self.assertEqual(out["result"]["repeats"], 1)
        code, out = self.run_round(self.fake("ok", "- [minor] c.py:2 Empty input again. same_theme_as: 1:1 introduced"))
        # An unfixed finding is an open item whatever its label; a repeat count never decides an exit code.
        self.assertEqual(code, 10, out)
        three = self.record(3)
        writer_task = Path(three["paths"]["task"]).read_text()
        self.assertIn("Fix empty input.", writer_task)
        self.assertIn("Empty input remains broken.", writer_task)
        brief = Path(three["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertIn('"id": "1:1"', brief)
        self.assertIn('"id": "2:1"', brief)
        self.assertIn("different paths or lines", brief)
        self.assertEqual(three["repeats"], 1)
        self.assertNotIn("last_seq", two["writer"])  # no writer after loop round 1
        self.assertEqual(two["reviewer"]["last_seq"], two["wait_seq"])

    def test_unknown_repeat_id_refused(self):
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Fix input. same_theme_as: 9:1 moved"))
        self.assertEqual((code, out["error"]["code"]), (2, "review_malformed"))

    def test_unlabelled_repeat_refused(self):
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Fix empty input."))
        self.assertEqual(code, 10, out)
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Still broken. same_theme_as: 1:1"))
        self.assertEqual((code, out["error"]["code"]), (2, "review_malformed"))
        self.assertNotEqual(self.record(2).get("exit_code"), 13)

    def test_introduced_or_moved_repeat_goes_to_the_next_round(self):
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Fix empty input."))
        self.assertEqual(code, 10, out)
        for number, label in ((2, "introduced"), (3, "moved")):
            code, out = self.run_round(self.fake("changes-needed",
                f"- [minor] b.py:{number} Follow-on. same_theme_as: 1:1 {label}"))
            self.assertEqual(code, 10, out)
            record = self.record(number)
            self.assertEqual((record["stage"], record["left_behind"], record["findings"][0]["label"]),
                             ("complete", False, label))
            self.assertNotIn("next", record)
        code, out = self.run_round(self.fake())
        self.assertEqual(code, 0, out)
        self.assertNotIn("owner_continued", self.record(4))

    def test_first_left_behind_goes_to_orchestrator_second_to_owner(self):
        """R5 as amended: the session changes the approach once; the same item again is the owner's."""
        refused = self.fake()
        for flag in (["--owner-continue"], ["--approach-brief", str(self.root / "brief.txt")]):
            code, out = self.run_round(refused, *flag)
            self.assertEqual(code, 2, out)
            self.assertIn(out["error"]["code"], ("round_owner_continue", "round_approach_brief"))
        self.assertEqual(refused.calls(), [])
        code, out = self.run_round(self.fake("changes-needed", "- [minor] a.py:1 Fix empty input."))
        self.assertEqual(code, 10, out)
        code, out = self.run_round(self.fake("ok", "- [minor] a.py:1 Empty input still crashes. same_theme_as: 1:1 left_behind"))
        self.assertEqual(code, 14, out)
        two = self.record(2)
        self.assertEqual((two["stage"], two["stop_state"], two["left_behind"], two["exit_code"], two["escalation"]),
                         ("complete", None, True, 14, {"to": "orchestrator", "roots": ["1:1"]}))
        self.assertIn("--approach-brief", two["next"])
        for flag in ([], ["--owner-continue"]):
            refused = self.fake()
            code, out = self.run_round(refused, *flag)
            self.assertEqual(code, 2, out)
            self.assertEqual(refused.calls(), [])
        self.assertFalse((self.run_dir / "round-3.json").exists())
        brief = self.root / "brief.txt"
        brief.write_text("Fix empty input where the parser reads it, not at the caller.")
        code, out = self.run_round(self.fake("ok", "- [minor] b.py:7 Empty input still crashes. same_theme_as: 2:1 left_behind"),
                                   "--approach-brief", str(brief))
        self.assertEqual(code, 13, out)
        three = self.record(3)
        self.assertEqual(three["approach_change"]["text"], brief.read_text())
        self.assertEqual(three["approach_change"]["after_round"], 2)
        self.assertIn(brief.read_text(), Path(three["reviewer"]["report"]).parent.joinpath("brief.txt").read_text())
        self.assertEqual(three["roles"], ["reviewer"])
        self.assertEqual(three["escalation"], {"to": "owner", "roots": ["1:1"]})
        self.assertIn("owner", three["next"])
        refused = self.fake()
        for flag in ([], ["--approach-brief", str(brief)]):
            code, out = self.run_round(refused, *flag)
            self.assertEqual(code, 2, out)
        self.assertEqual(refused.calls(), [])
        code, out = self.run_round(self.fake(), "--owner-continue")
        self.assertEqual(code, 0, out)
        four = self.record(4)
        self.assertEqual((four["owner_continued"], four["roles"], four["done"]), (3, ["reviewer"], True))

    def test_needs_decision_requires_matching_answer_record_not_receipt_or_exit_code(self):
        fake = self.fake(question="needs-decision: [key=scope] Which scope?")
        code, out = self.run_round(fake)
        self.assertEqual(code, 12, out)
        before = self.record(1)
        self.assertEqual(before["stop_state"], "needs_decision")
        denied = self.fake()
        code, out = self.run_round(denied, "--retry")
        self.assertEqual((code, out["error"]["code"]), (2, "round_retry_question"))
        self.assertEqual(denied.calls(), [])
        # Neither manual closure nor a matching delivery receipt is an answer.
        import _run_state as R
        directory = Path(before["paths"]["directory"])
        ledger = json.loads(Path(before["paths"]["ledger"]).read_text())
        question = before["question"]
        R.close_question(directory, ledger["run_id"], question["question_key"], question["event_id"])
        (directory / "delivery-matching.json").write_text(json.dumps({
            "question_key": question["question_key"], "question_event": question["event_id"],
            "question_kind": "needs_decision", "prompt_sent": True}))
        for changes in ({}, {"question_key": "other"}, {"question_event": "other"}):
            if changes:
                answer = {"run_id": ledger["run_id"], "answer_id": "wrong", "answer": "wrong",
                          "sequence": 1,
                          "question_key": question["question_key"], "question_event": question["event_id"],
                          "question_kind": "needs_decision", "attempt_id": before["writer"]["attempt_id"], **changes}
                R.atomic_json(directory / "answer-wrong.json", answer)
            code, out = self.run_round(denied, "--resume")
            self.assertEqual((code, out["error"]["stop_state"]), (12, "needs_decision"))
            self.assertEqual(self.record(1)["retry_count"], 0)
        self.assertEqual(denied.calls(), [])

    def test_missing_or_corrupt_round_record_has_persistent_terminal_stop(self):
        for cause in ("missing", "corrupt", "shape", "attempt"):
            with self.subTest(cause=cause):
                self.run_dir = self.root / cause
                self.blocked_delivery()
                path = self.run_dir / "round-1.json"
                if cause == "missing":
                    path.unlink()
                elif cause == "attempt":
                    record = self.record(1)
                    record["writer"].pop("pane_id")
                    path.write_text(json.dumps(record))
                else:
                    path.write_text("{broken" if cause == "corrupt" else "{}")
                before = path.read_bytes() if path.exists() else None
                for flag in ("--resume", "--retry"):
                    fake = self.fake()
                    code, out = self.run_round(fake, flag)
                    self.assertEqual((code, out["error"]["stop_state"]), (2, "terminal"))
                    self.assertEqual(json.loads((self.run_dir / "stop.json").read_text())["stop_state"], "terminal")
                    self.assertEqual(fake.calls(), [])
                    self.assertEqual(path.read_bytes() if path.exists() else None, before)
                self.assertFalse((self.run_dir / "round-2.json").exists())


def opus(*findings, complete=True):
    return {"answer": {"complete": complete, "findings": [
        {"severity": severity, "path": path, "line": line, "finding": text} for severity, path, line, text in findings]}}


def chatgpt(*findings, complete=True):
    return {"reply": json.dumps(opus(*findings, complete=complete)["answer"])}


class RoundLoopTests(RoundFixture):
    """d-ah-20261010-161500 R1 to R8 as amended by d-ah-20261013-124703, through the real round.py."""

    def acceptance_file(self, text):
        """A row acceptance whose outcome the test sets: prints the file, fails unless it says pass."""
        state = self.root / "acceptance-state"
        state.write_text(text)
        self.write_queue({**self.row, "acceptance": f"python3 -c \"import pathlib,sys; t=pathlib.Path({str(state)!r})"
                          f".read_text(); print(t); sys.exit(0 if t == 'pass' else 1)\""})
        return state

    def test_no_round_after_the_first_spawns_a_writer(self):
        records, kinds = [], []
        for number in (1, 2, 3):
            fake = self.fake("changes-needed", f"- [minor] src/a.py:{number} Still open.")
            code, out = self.run_round(fake)
            self.assertEqual(code, 10, out)
            record = self.record(number)
            records.append(record)
            kinds.append([launched_kind(c) for c in launches(fake.calls())])
            ledger = json.loads(Path(record["paths"]["ledger"]).read_text())
            self.assertEqual([e["write"] for e in ledger["created"]], [True] * len(record["roles"]))
            brief = Path(record["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
            self.assertIn("You are the fixing reviewer: a writer in the lane worktree.", brief)
            self.assertNotIn("You are a reader", brief)
        self.assertEqual(kinds, [["codex", "claude"], ["claude"], ["claude"]])
        self.assertEqual([r["roles"] for r in records], [["writer", "reviewer"], ["reviewer"], ["reviewer"]])
        self.assertEqual([r["loop_round"] for r in records], [1, 2, 3])
        self.assertTrue(all("attempt_id" not in r["writer"] for r in records[1:]))
        # A controller's later directory continues the loop: no writer, the order carries on.
        self.run_dir = self.root / "offset"
        fake = self.fake(writer=False)
        code, out = self.run_round(fake, "--round-offset", "3")
        self.assertEqual(code, 0, out)
        record = self.record(1)
        self.assertEqual((record["loop_round"], record["roles"], record["outside"]["client"]), (4, ["reviewer"], "chatgpt"))
        self.assertEqual([launched_kind(c) for c in launches(fake.calls())], ["claude"])
        code, out = self.run_round(self.fake(writer=False), "--round-offset", "1")
        self.assertEqual((code, out["error"]["code"]), (2, "round_identity"))

    def test_outside_check_order_material_and_tools(self):
        (self.lane / "src").mkdir()
        (self.lane / "src/parse.py").write_text("def parse(text):\n    return text\n")
        (self.lane / "src/caller.py").write_text("from parse import parse\n\nprint(parse('x'))\n")
        (self.lane / "src/other.py").write_text("print('unrelated')\n")
        self.base = self.commit("Base with a caller")
        self.commit("Change parse", "src/parse.py", "def parse(text):\n    return text.strip()\n")
        clients = []
        for number in (1, 2, 3):
            fake = self.fake()
            code, out = self.run_round(fake)
            calls = fake.outside_calls()
            clients += [c["client"] for c in calls if c["client"] != "chatgpt-fetch"]
            prompt = calls[0]["stdin"]
            if calls[0]["client"] == "chatgpt":
                argv = calls[0]["argv"]
                prompt = (Path(argv[argv.index("--prompt-file") + 1]).read_text()
                          if "--prompt-file" in argv else argv[-1])
                self.assertEqual(prompt, calls[0]["stdin"])
            for text in ('"id": "todo-test"', "DECISION (d-test):", "- choice: Fix the assigned behavior.",
                         "DIFF ", "CHANGED FILE src/parse.py", "return text.strip()",
                         "RELATED FILE src/caller.py", "from parse import parse", "no earlier context"):
                self.assertIn(text, prompt)
            self.assertNotIn("unrelated", prompt)
            record = self.record(number)
            self.assertEqual(record["outside"]["related"], ["src/caller.py"])
            self.assertEqual(record["outside"]["commit"], record["judged_commit"])
            if calls[0]["client"] == "opus":
                argv = calls[0]["argv"]
                self.assertEqual(argv[argv.index("--tools") + 1], "WebSearch,WebFetch")
                allowed = argv[argv.index("--allowedTools") + 1:argv.index("--disallowedTools")]
                self.assertEqual(allowed, ["WebSearch", "WebFetch(domain:export.arxiv.org)"])
                denied = argv[argv.index("--disallowedTools") + 1:argv.index("--permission-mode")]
                for tool in ("Agent", "Task", "Bash", "Read", "WebFetch(domain:github.com)",
                             "WebFetch(domain:api.github.com)"):
                    self.assertIn(tool, denied)
                self.assertEqual(argv[argv.index("--permission-mode") + 1], "dontAsk")
                self.assertEqual(argv[argv.index("--model") + 1], "opus")
                self.assertIn("--strict-mcp-config", argv)
            else:
                self.assertNotIn("--effort", calls[0]["argv"])  # ChatGPT as configured: no model, no effort
                self.assertEqual([c["client"] for c in calls], ["chatgpt", "chatgpt-fetch"])
            self.assertEqual(code, 0, out)
            # The next round judges a commit this one did not.
            self.commit(f"Round {number} fix", "src/parse.py", f"def parse(text):\n    return text.strip()  # {number}\n")
        self.assertEqual(clients, ["opus", "chatgpt", "opus"])

    def test_open_items_are_handed_to_the_next_reviewer_and_repeat_as_left_behind(self):
        self.acceptance_file("FAILED tests/test_x.py::test_y - boom")
        fake = self.fake("changes-needed", "- [minor] src/a.py:3 Needs the owner's scope.")
        fake.outside("opus", [opus(("blocking", "src/b.py", 9, "Caller breaks on empty input."))])
        code, out = self.run_round(fake)
        self.assertEqual(code, 11, out)
        one = self.record(1)
        self.assertEqual([(i["id"], i["source"]) for i in one["open_items"]],
                         [("1:1", "reviewer"), ("1:2", "outside"), ("1:3", "acceptance")])
        self.assertEqual(one["open_items"][2]["test"], "tests/test_x.py::test_y")
        self.assertIn("boom", one["open_items"][2]["output"])
        self.assertFalse(one["done"])
        self.assertEqual(one["exit_code"], 11)
        # Round 2: the reviewer fixes the outside finding; the test still fails.
        fake = self.fake("ok")
        fake.outside("chatgpt", [chatgpt()])
        code, out = self.run_round(fake)
        self.assertEqual(code, 14, out)
        two = self.record(2)
        brief = Path(two["reviewer"]["report"]).parent.joinpath("brief.txt").read_text()
        self.assertIn("Open items handed to this round's reviewer", brief)
        for text in ('"id": "1:1"', '"id": "1:2"', '"id": "1:3"', "Caller breaks on empty input.",
                     "Needs the owner's scope.", "boom"):
            self.assertIn(text, brief)
        self.assertEqual(two["open_items"], [{
            "source": "acceptance", "test": "tests/test_x.py::test_y",
            "finding": f"acceptance test tests/test_x.py::test_y fails on {two['judged_commit'][:12]}",
            "output": "FAILED tests/test_x.py::test_y - boom\n", "same_theme_as": "1:3", "label": "left_behind",
            "id": "2:1"}])
        self.assertEqual(two["escalation"], {"to": "orchestrator", "roots": ["1:3"]})
        self.assertEqual(two["roles"], ["reviewer"])

    def test_incomplete_or_unreadable_outside_check_stops_without_spending_a_round(self):
        cases = [("opus exits", {"exit": 1, "stdout": ""}, "outside_incomplete"),
                 ("opus error", {"stdout": json.dumps({"type": "result", "is_error": True, "result": "x"})},
                  "outside_incomplete"),
                 ("not complete", opus(complete=False), "outside_incomplete"),
                 ("not json", {"stdout": "I reviewed it and it looks fine."}, "outside_unreadable"),
                 ("bad finding", {"answer": {"complete": True, "findings": [{"severity": "minor"}]}},
                  "outside_unreadable")]
        for name, answer, code_name in cases:
            with self.subTest(name=name):
                self.run_dir = self.root / name.replace(" ", "-")
                fake = self.fake()
                fake.outside("opus", [answer])
                code, out = self.run_round(fake)
                self.assertEqual((code, out["error"]["code"], out["error"]["stop_state"]), (2, code_name, "died"))
                record = self.record(1)
                self.assertEqual((record["stage"], record["outside"]["complete"], record.get("done")),
                                 ("outside_check", False, None))
                self.assertNotIn("open_items", record)  # never read as no findings
                self.assertNotIn("acceptance", [k for k, v in record.items() if v])
                # The counted retry resumes at the outside check: no spawn, same round.
                recovery = self.fake(writer=False)
                code, out = self.run_round(recovery, "--retry")
                self.assertEqual(code, 0, out)
                after = self.record(1)
                self.assertEqual((after["round"], after["retry_count"], len(after["outside_attempts"])), (1, 1, 2))
                self.assertEqual([c for c in recovery.calls() if c[:2] in (["tab", "create"], ["agent", "prompt"])], [])
                self.assertFalse((self.run_dir / "round-2.json").exists())
        # ChatGPT's holes in round 2 stop the same way.
        for name, answer, code_name in (("send", {"send_exit": 3}, "outside_incomplete"),
                                        ("reply", {"reply": "no json here"}, "outside_unreadable")):
            with self.subTest(client="chatgpt", name=name):
                self.run_dir = self.root / ("chatgpt-" + name)
                code, out = self.run_round(self.fake("changes-needed", "- [minor] src/a.py:1 Open."))
                self.assertEqual(code, 10, out)
                fake = self.fake()
                fake.outside("chatgpt", [answer])
                code, out = self.run_round(fake)
                self.assertEqual((code, out["error"]["code"]), (2, code_name))
                self.assertEqual(self.record(2)["outside"]["client"], "chatgpt")
                self.assertEqual(self.record(2)["stage"], "outside_check")

    def test_done_only_on_one_clean_commit_with_no_finding_and_passing_acceptance(self):
        for name in ("outside finding", "acceptance fails", "dirty worktree", "reviewer unfixed"):
            with self.subTest(name=name):
                self.run_dir = self.root / name.replace(" ", "-")
                state = self.acceptance_file("fail" if name == "acceptance fails" else "pass")
                fake = self.fake(*(("changes-needed", "- [minor] src/a.py:1 Left.") if name == "reviewer unfixed" else ()))
                if name == "outside finding":
                    fake.outside("opus", [opus(("minor", "src/a.py", 2, "Edge case."))])
                stray = self.lane / "stray.txt"
                if name == "dirty worktree":
                    stray.write_text("uncommitted")
                code, out = self.run_round(fake)
                stray.unlink(missing_ok=True)
                record = self.record(1)
                self.assertIn(code, (10, 11), out)
                self.assertFalse(record["done"])
                self.assertEqual(len(record["open_items"]), 1)
                state.write_text("pass")
        self.run_dir = self.root / "done"
        code, out = self.run_round(self.fake())
        self.assertEqual(code, 0, out)
        record = self.record(1)
        self.assertTrue(record["done"] and record["clean"] and record["acceptance"]["passed"])
        self.assertEqual(record["outside"]["findings"], [])

    def test_round_state_persists_across_a_resumed_process(self):
        code, out = self.run_round(self.fake("changes-needed", "- [minor] src/a.py:1 Open."))
        self.assertEqual(code, 10, out)
        fake = self.fake()
        fake.outside("chatgpt", [{"send_exit": 1}])
        code, out = self.run_round(fake)
        self.assertEqual((code, out["error"]["stop_state"]), (2, "died"))
        recovery = self.fake(writer=False)
        recovery.outside("chatgpt", [chatgpt(("minor", "src/a.py", 4, "Still open after the fix."))])
        # Process: the resumed controller knows only what the stopped round left on disk.
        code, out = self.run_round(recovery, "--retry", run=F.run)
        self.assertEqual(code, 10, out)
        two = self.record(2)
        self.assertEqual((two["round"], two["loop_round"], two["outside"]["client"], two["roles"]),
                         (2, 2, "chatgpt", ["reviewer"]))
        self.assertEqual([c["client"] for c in recovery.outside_calls()], ["chatgpt", "chatgpt-fetch"])
        self.assertEqual(two["open_items"][0]["finding"], "- [minor] src/a.py:4 Still open after the fix.")
        code, out = self.run_round(self.fake(), run=F.run)
        self.assertEqual(code, 0, out)
        self.assertEqual((self.record(3)["loop_round"], self.record(3)["outside"]["client"]), (3, "opus"))
