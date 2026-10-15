"""scratch.py: a run's scratch goes, its records stay (d-ah-20261013-205244).

Every run here lives under a throwaway runs root (HERDR_OPS_RUNS_ROOT), and the
fake herdr answers every tab call; the real runs root is never read.
"""
import datetime as _dt
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import _common as C
import _run_state as R
import wait_any as A
from tests import fake_herdr as F

OLD = "2026-10-01T00:00:00+00:00"


class SweepTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="ho-scratch-")).resolve()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.runs = self.root / "runs"

    def run_dir(self, name, tab, cleaned_at=OLD, status=None, lane=None):
        """A run with one attempt: report, status, a scratch tree and a declared /tmp path."""
        directory = self.runs / name
        attempt = directory / "w1-a"
        (attempt / "scratch").mkdir(parents=True)
        (attempt / "scratch" / "build.log").write_text("big\n")
        report = attempt / "report.md"
        report.write_text("done\n")
        (attempt / "report.md.status").write_text(status or "paused: build until done\n")
        outside = self.root / f"tmp-{name}"
        outside.mkdir()
        (attempt / "report.md.scratch").write_text(f"{outside}\n")
        entry = {"tab_id": tab, "pane_id": tab.replace(":t", ":p"), "name": "w1", "report": str(report),
                 "status_file": str(report) + ".status", "attempt_id": "a"}
        if lane:
            entry["lane"] = lane
        ledger = {"run_id": name, "workspace": "w8T", "created": [entry]}
        if cleaned_at:
            ledger["cleaned_at"] = cleaned_at
        (directory / "ledger.json").write_text(json.dumps(ledger))
        (directory / "trace.jsonl").write_text("{}\n")
        (directory / "events.jsonl").write_text("")
        return directory, outside

    def sweep(self, live_tabs):
        fake = F.FakeHerdr([{"match": ["tab", "list"], "stdout": F.tab_list(live_tabs), "count": -1}])
        self.addCleanup(fake.close)
        code, out, raw, err = F.call("scratch.py", ["sweep"], fake.env(HERDR_OPS_RUNS_ROOT=str(self.runs)))
        self.assertEqual(code, 0, (raw, err))
        return out["result"]

    def assert_untouched(self, directory, outside):
        self.assertTrue((directory / "w1-a" / "scratch" / "build.log").is_file())
        self.assertTrue(outside.is_dir())
        self.assertNotIn("scratch_removed_at", json.loads((directory / "ledger.json").read_text()))

    def test_the_age_sweep_spares_a_live_run_and_a_run_with_an_open_question(self):
        read, read_tmp = self.run_dir("read", "w8T:tA")
        live, live_tmp = self.run_dir("live", "w8T:tB")
        asked, asked_tmp = self.run_dir("asked", "w8T:tC", status="needs-decision: [key=k] which one?\n")
        result = self.sweep(["w8T:t1", "w8T:tB"])

        self.assertEqual([s["run"] for s in result["swept"]], [str(read)])
        self.assertEqual({k["run"]: k["reason"].split(" ")[0] for k in result["kept"]},
                         {str(live): "worker", str(asked): "open"})
        self.assert_untouched(live, live_tmp)
        self.assert_untouched(asked, asked_tmp)
        self.assertFalse((read / "w1-a" / "scratch").exists())
        self.assertFalse(read_tmp.exists())
        for kept in ("ledger.json", "trace.jsonl", "events.jsonl", "w1-a/report.md", "w1-a/report.md.status"):
            self.assertTrue((read / kept).is_file(), kept)
        self.assertIn("scratch_removed_at", json.loads((read / "ledger.json").read_text()))

    def test_the_sweep_waits_seven_days_and_leaves_lane_runs_to_their_close(self):
        recent = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=6)).isoformat()
        fresh, fresh_tmp = self.run_dir("fresh", "w8T:tA", cleaned_at=recent)
        unread, unread_tmp = self.run_dir("unread", "w8T:tB", cleaned_at=None)
        laned, laned_tmp = self.run_dir("laned", "w8T:tC", lane={"name": "x", "repo": str(self.root)})
        result = self.sweep(["w8T:t1"])
        self.assertEqual(result, {"swept": [], "kept": []})
        for directory, outside in ((fresh, fresh_tmp), (unread, unread_tmp), (laned, laned_tmp)):
            self.assert_untouched(directory, outside)

    def test_questions_appended_after_a_saved_snapshot_keep_the_run(self):
        for saved in ("wait-state.json", "wait-journal.json"):
            for kind in ("needs-decision", "blocked"):
                with self.subTest(saved=saved, kind=kind):
                    name = f"{saved}-{kind}"
                    directory, outside = self.run_dir(name, "w8T:tA")
                    ledger = json.loads((directory / "ledger.json").read_text())
                    entry = ledger["created"][0]
                    state = R.initial_state(name)
                    worker = state["workers"].setdefault("a", {"terminal": "result"})
                    with Path(entry["status_file"]).open("a") as fh:
                        fh.write("needs-decision: [key=new] earlier question\n")
                    position, _ = A.status_lines(entry["status_file"], worker)[-1]
                    R.record_answer(directory, name, {
                        "question_key": "a:new", "event_id": f"a:status:{position}",
                        "attempt_id": "a", "kind": "needs_decision"}, "accepted")
                    value = {"state": state, "events": []} if saved == "wait-journal.json" else state
                    (directory / saved).write_text(json.dumps(value))
                    with Path(entry["status_file"]).open("a") as fh:
                        fh.write(f"{kind}: [key=new] which?\nactivity: collecting context\n")
                    result = self.sweep([])
                    self.assertIn(str(directory), [r["run"] for r in result["kept"]])
                    self.assert_untouched(directory, outside)

    def test_the_sweep_keeps_attempt_traces_beside_reports(self):
        directory, outside = self.run_dir("trace", "w8T:tA")
        trace = directory / "w1-a" / "trace.jsonl"
        trace.write_text('{"stage":"deliver"}\n')
        result = self.sweep([])
        self.assertEqual([r["run"] for r in result["swept"]], [str(directory)])
        self.assertTrue(trace.is_file(), "attempt trace was pruned")
        self.assertEqual(trace.read_text(), '{"stage":"deliver"}\n')
        self.assertFalse((directory / "w1-a" / "scratch").exists())
        self.assertFalse(outside.exists())


class BriefTests(unittest.TestCase):
    def test_the_brief_puts_scratch_under_the_run_directory_and_asks_for_tmp_paths(self):
        report = "/runs/r1/w1-a/report.md"
        for brief in (C.compose_brief(report, "task", writer=True),
                      C.compose_reviewer_brief(report, "task", "abc", "lane/x")):
            self.assertIn("under /runs/r1/w1-a/scratch;", brief)
            self.assertIn(f"one line to {report}.scratch", brief)


if __name__ == "__main__":
    unittest.main()
