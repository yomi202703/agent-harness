"""End-to-end lifecycle of a blind sweep across two runs, through the thin CLI.

Run 1 observes a dirty target: a stale reference is cataloged, a lane finds
it, synthesis promotes it, its zero-check fails (raised, not persisted), the
class stays open as `present`, and the global verdict is refused. Main then
fixes the target outside the run. Run 2 re-observes: prior dismissed ground is
re-covered, the catalog is empty, synthesis holds no classes, the vacuous
zero-check attests the quiet, closure resolves nothing, and finalization
produces the one and only clean.
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


evidence_state = _load("evidence_state")
observation_dag = _load("observation_dag")
class_closure = _load("class_closure")

RunState = evidence_state.RunState
DagViolation = evidence_state.DagViolation


class E2E(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.target = self.root / "repo"
        self.target.mkdir()
        (self.target / "main.py").write_text("from helper_gone import x\nprint(x)\n")
        (self.target / "util.py").write_text("print('ok')\n")
        (self.target / "README.md").write_text("see docs\n")

    def tearDown(self):
        self._tmp.cleanup()

    def observe_dirty(self, run):
        entries = [{"id": "S1", "path": "main.py",
                    "evidence": "from helper_gone import x: helper_gone does not exist"}]
        plan = {"lanes": {"code": ["main.py", "util.py"], "docs": ["README.md"]},
                "skipped": {}}
        observation_dag.record_catalog(run, entries, plan)
        h = run.nodes("catalog")["catalog"]["payload"]["catalog_hash"]
        observation_dag.record_report(
            run, "code", ["main.py", "util.py"], h,
            [{"finding_id": "F1",
              "occurrences": [{"path": "main.py", "evidence": "line 1 imports helper_gone"}]}],
            {"S1": {"verdict": "implicated", "reason": "the import target is absent"}})
        observation_dag.record_report(
            run, "docs", ["README.md"], h, [],
            {"S1": {"verdict": "not_implicated", "reason": "docs never reference helper_gone"}})
        observation_dag.record_synthesis(run, [
            {"class_id": "dead-import", "disposition": "promoted",
             "mechanism": "import of a module that does not exist",
             "occurrences": [{"lane": "code", "finding_id": "F1", "index": 0}],
             "stale_refs": ["S1"]}])

    def test_full_lifecycle(self):
        # -- run 1: dirty target ------------------------------------------
        run1 = RunState.create(self.root / "state", "run-1", self.target)
        try:
            self.observe_dirty(run1)
            with self.assertRaises(class_closure.ZeroCheckFailed):
                class_closure.record_zero_check(
                    run1, "dead-import", "grep -rn helper_gone",
                    observation_dag.inventory_files(run1),
                    [{"path": "main.py", "evidence": "still imported"}])
            # the class stays open for the owner; global verdict must refuse
            with self.assertRaises(observation_dag.ObservationError):
                class_closure.record_closure(
                    run1, {"dead-import": {"resolution": "fixed", "reason": "not yet"}})
            # no zero_check node exists, so even an open closure cannot land yet;
            # record the failed state as present via a passing path is impossible.
            # Run 1 ends as partial evidence: no closure, no finalization.
            with self.assertRaises(DagViolation):
                run1.finalize()
            statuses_input = run1.nodes("synthesis")["synthesis"]["payload"]["classes"]
            self.assertEqual(statuses_input[0]["class_id"], "dead-import")
        finally:
            run1.release()

        # -- main fixes the target outside any run -------------------------
        (self.target / "main.py").write_text("print('fixed')\n")

        # -- run 2: re-observe the changed target ---------------------------
        run2 = RunState.create(self.root / "state", "run-2", self.target)
        try:
            plan = {"lanes": {"code": ["main.py", "util.py"], "docs": ["README.md"]},
                    "skipped": {}}
            observation_dag.record_catalog(run2, [], plan)
            # prior run's implicated file must be re-covered before anything stands
            out = class_closure.assert_prior_dismissals_covered(run2, ["main.py"])
            self.assertEqual(out["reobserved"], ["main.py"])
            h = run2.nodes("catalog")["catalog"]["payload"]["catalog_hash"]
            observation_dag.record_report(run2, "code", ["main.py", "util.py"], h, [], {})
            observation_dag.record_report(run2, "docs", ["README.md"], h, [], {})
            observation_dag.record_synthesis(run2, [])
            class_closure.record_vacuous_zero_check(run2)
            class_closure.record_closure(run2, {})
            verdict = run2.finalize()
            self.assertTrue(verdict["clean"])
            self.assertIn("zero_check:vacuous", verdict["bound_nodes"])
        finally:
            run2.release()

    def test_vacuous_check_refused_when_promoted_exists(self):
        run = RunState.create(self.root / "state", "run-v", self.target)
        try:
            self.observe_dirty(run)
            with self.assertRaises(observation_dag.ObservationError):
                class_closure.record_vacuous_zero_check(run)
        finally:
            run.release()

    def test_cli_smoke_quiet_run(self):
        target = self.root / "quiet"
        target.mkdir()
        (target / "a.txt").write_text("x\n")
        root = self.root / "cli-state"
        d = self.root / "payloads"
        d.mkdir()

        def cli(*args):
            r = subprocess.run(
                [sys.executable, str(SCRIPTS / "blind_sweep.py"), *args],
                capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)

        cli("init", str(root), "r1", str(target))
        (d / "entries.json").write_text("[]")
        (d / "plan.json").write_text(json.dumps(
            {"lanes": {"all": ["a.txt"]}, "skipped": {}}))
        h = cli("catalog", str(root), "r1", str(d / "entries.json"), str(d / "plan.json"))
        (d / "report.json").write_text(json.dumps(
            {"claimed_files": ["a.txt"], "catalog_hash": h["catalog_hash"],
             "findings": [], "stale_assessments": {}}))
        cli("report", str(root), "r1", "all", str(d / "report.json"))
        (d / "classes.json").write_text("[]")
        cli("synthesize", str(root), "r1", str(d / "classes.json"))
        cli("vacuous-check", str(root), "r1")
        (d / "res.json").write_text("{}")
        cli("close", str(root), "r1", str(d / "res.json"))
        verdict = cli("finalize", str(root), "r1")
        self.assertTrue(verdict["clean"])

    def test_cli_all_present_finalizes_naming_open(self):
        root = self.root / "cli-present-state"
        d = self.root / "payloads-present"
        d.mkdir()

        def cli(*args):
            r = subprocess.run(
                [sys.executable, str(SCRIPTS / "blind_sweep.py"), *args],
                capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)

        cli("init", str(root), "r1", str(self.target))
        (d / "entries.json").write_text(json.dumps([{
            "id": "S1", "path": "main.py",
            "evidence": "from helper_gone import x: helper_gone does not exist"}]))
        (d / "plan.json").write_text(json.dumps({
            "lanes": {"code": ["main.py", "util.py"], "docs": ["README.md"]},
            "skipped": {}}))
        h = cli("catalog", str(root), "r1", str(d / "entries.json"), str(d / "plan.json"))
        (d / "report-code.json").write_text(json.dumps({
            "claimed_files": ["main.py", "util.py"],
            "catalog_hash": h["catalog_hash"],
            "findings": [{"finding_id": "F1",
                          "occurrences": [{"path": "main.py",
                                           "evidence": "line 1 imports helper_gone"}]}],
            "stale_assessments": {
                "S1": {"verdict": "implicated",
                       "reason": "the import target is absent"}}}))
        cli("report", str(root), "r1", "code", str(d / "report-code.json"))
        (d / "report-docs.json").write_text(json.dumps({
            "claimed_files": ["README.md"],
            "catalog_hash": h["catalog_hash"],
            "findings": [],
            "stale_assessments": {
                "S1": {"verdict": "not_implicated",
                       "reason": "docs never reference helper_gone"}}}))
        cli("report", str(root), "r1", "docs", str(d / "report-docs.json"))
        (d / "classes.json").write_text(json.dumps([{
            "class_id": "dead-import", "disposition": "promoted",
            "mechanism": "import of a module that does not exist",
            "occurrences": [{"lane": "code", "finding_id": "F1", "index": 0}],
            "stale_refs": ["S1"]}]))
        cli("synthesize", str(root), "r1", str(d / "classes.json"))
        (d / "res.json").write_text(json.dumps({
            "dead-import": {"resolution": "present",
                            "reason": "helper_gone is still imported"}}))
        cli("close", str(root), "r1", str(d / "res.json"))
        verdict = cli("finalize", str(root), "r1")
        text = json.dumps(verdict)
        self.assertIn("dead-import", text)
        self.assertIn("present", text)


if __name__ == "__main__":
    unittest.main()
