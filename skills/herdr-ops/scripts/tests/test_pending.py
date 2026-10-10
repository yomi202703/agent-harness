import json
import os
import subprocess
import sys
import shutil
import tempfile
import unittest

from tests import fake_herdr as F
from tests.inproc import process_level


def write_ledger(root, run, entries, **extra):
    path = os.path.join(root, run, "ledger.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"run_id": run, "started_at": "2026-10-03T00:00:00+00:00", "workspace": "w8T",
                   "created": entries, **extra}, fh)
    return path


def entry(tab, name, report=None):
    e = {"tab_id": tab, "pane_id": tab.replace(":t", ":p"), "name": name, "kind": "claude", "started": True,
         "created_at": "2026-10-03T00:00:00+00:00", "write": False, "cwd": "/"}
    if report:
        e["report"] = report
    return e


class PendingTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ho-runs-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def _fake(self, entries):
        fake = F.FakeHerdr(entries)
        self.addCleanup(fake.close)
        return fake

    def test_lists_uncleaned_runs_with_status(self):
        report = os.path.join(self.root, "a", "report.md")
        write_ledger(self.root, "a", [entry("w8T:tA", "w1", report), entry("w8T:tB", "w2")])
        write_ledger(self.root, "b", [entry("w8T:tC", "w3")], cleaned_at="2026-10-03T01:00:00+00:00")
        with open(report + ".status", "w", encoding="utf-8") as fh:
            fh.write("needs-decision: drop the column?\npaused: waiting\n")
        fake = self._fake([{"match": ["tab", "list", "--workspace", "w8T"], "stdout": F.tab_list(["w8T:tA"])}])
        code, out, _, _ = F.run("pending.py", ["--root", self.root], fake.env())
        self.assertEqual(code, 0, out)
        if out.get("detail_path"):
            with open(out["detail_path"], encoding="utf-8") as fh:
                out = json.load(fh)
        runs = out["result"]["runs"]
        self.assertEqual([r["run_id"] for r in runs], ["a"])
        w1, w2 = runs[0]["workers"]
        self.assertIsNone(w1["tab_alive"])
        self.assertFalse(w1["report_exists"])
        self.assertEqual(w1["status_lines"], 2)
        self.assertEqual(w1["last_wake"], "needs-decision: drop the column?")
        self.assertIsNone(w2["tab_alive"])
        self.assertEqual(fake.calls(), [])
        self.assertEqual(len(runs[0]["open_questions"]), 1)
        self.assertNotIn("report_exists", w2)

    def test_outside_herdr_skips_tab_check(self):
        write_ledger(self.root, "a", [entry("w8T:tA", "w1")])
        env = {k: v for k, v in os.environ.items() if not k.startswith("HERDR_")}
        proc = subprocess.run([sys.executable, str(F.SCRIPTS / "pending.py"), "--root", self.root],
                              capture_output=True, text=True, env=env, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIsNone(json.loads(proc.stdout)["result"]["runs"][0]["workers"][0]["tab_alive"])

    def test_cleanup_marks_ledger_cleaned(self):
        path = write_ledger(self.root, "a", [entry("w8T:tA", "w1")])
        fake = self._fake([{"match": ["tab", "list"], "stdout": F.tab_list(["w8T:t1"]), "count": -1}])
        code, out, _, _ = F.run("cleanup.py", ["--created-file", path], fake.env())
        self.assertEqual(code, 0, out)
        with open(path, encoding="utf-8") as fh:
            self.assertIn("cleaned_at", json.load(fh))
        code, out, _, _ = F.run("pending.py", ["--root", self.root], fake.env())
        self.assertEqual(out["result"]["runs"], [])

    def test_cleanup_dry_run_leaves_no_mark(self):
        path = write_ledger(self.root, "a", [entry("w8T:tA", "w1")])
        fake = self._fake([{"match": ["tab", "list"], "stdout": F.tab_list(["w8T:tA"]), "count": -1}])
        F.run("cleanup.py", ["--created-file", path, "--dry-run"], fake.env())
        with open(path, encoding="utf-8") as fh:
            self.assertNotIn("cleaned_at", json.load(fh))


class SpawnReportTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.mkdtemp(prefix="ho-spawn-")
        self.addCleanup(shutil.rmtree, scratch, True)
        self.ledger = os.path.join(scratch, "ledger.json")

    def _spawn(self, report):
        fake = F.FakeHerdr([{"match": ["tab", "create"], "stdout": F.tab_create()},
                            {"match": ["agent", "start", "w1"], "stdout": F.agent_start()}])
        self.addCleanup(fake.close)
        return F.run("spawn.py", ["--kind", "claude", "--model", "m", "--name", "w1", "--created-file", self.ledger,
                                  "--report", report], fake.env())

    def test_report_recorded(self):
        code, out, _, _ = self._spawn("/abs/report.md")
        self.assertEqual(code, 0, out)
        with open(self.ledger, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["created"][0]["report"], "/abs/report.md")

    def test_relative_report_refused(self):
        code, out, _, _ = self._spawn("rel/report.md")
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["code"], "report_not_absolute")
        self.assertFalse(os.path.exists(self.ledger))


@process_level
class DenyDelegationTests(unittest.TestCase):
    def _hook(self, stdin):
        proc = subprocess.run([sys.executable, str(F.SCRIPTS / "deny_delegation.py")], input=stdin,
                              capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)["hookSpecificOutput"]

    def test_denies_and_names_tool(self):
        out = self._hook(json.dumps({"tool_name": "Workflow", "tool_input": {}}))
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
        self.assertIn("Workflow", out["permissionDecisionReason"])

    def test_denies_on_unreadable_input(self):
        self.assertEqual(self._hook("not json")["permissionDecision"], "deny")

    def test_skill_frontmatter_declares_the_hook(self):
        text = (F.SCRIPTS.parent / "SKILL.md").read_text(encoding="utf-8")
        head = text.split("---", 2)[1]
        self.assertIn('matcher: "Agent|Task|Workflow"', head)
        self.assertIn("deny_delegation.py", head)


if __name__ == "__main__":
    unittest.main()
