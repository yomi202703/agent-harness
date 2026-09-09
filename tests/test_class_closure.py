"""Adversarial fixtures for class closure and the global-clean separation (plan phase 3).

The clauses under attack: a failed zero-check is raised and never persisted; a
subset scan proves nothing; fixed demands the class's own passing check;
present/preserve stay open and the verdict names them; dismissals never survive a
target change on their own authority; and no local status or payload says
clean below finalization.
"""

import importlib.util
import json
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
ObservationError = observation_dag.ObservationError
ZeroCheckFailed = class_closure.ZeroCheckFailed


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "target"
        self.target.mkdir()
        (self.target / "a.py").write_text("import gone\n")
        (self.target / "b.py").write_text("print('b')\n")
        self.state = RunState.create(root / "state", "run-1", self.target)
        self.inv = observation_dag.inventory_files(self.state)

    def tearDown(self):
        self.state.release()
        self._tmp.cleanup()

    def observe(self, disposition="promoted", second_class=None):
        observation_dag.record_catalog(
            self.state,
            [{"id": "S1", "path": "a.py", "evidence": "import gone unresolved"}],
            {"lanes": {"code": ["a.py", "b.py"]}, "skipped": {}})
        cat = self.state.nodes("catalog")["catalog"]["payload"]
        observation_dag.record_report(
            self.state, "code", ["a.py", "b.py"], cat["catalog_hash"],
            [{"finding_id": "F1", "occurrences": [{"path": "a.py", "evidence": "line 1"}]}],
            {"S1": {"verdict": "implicated", "reason": "referenced nowhere"}})
        classes = [{"class_id": "C1", "disposition": disposition,
                    "mechanism": "dead import family",
                    "occurrences": [{"lane": "code", "finding_id": "F1", "index": 0}],
                    "stale_refs": ["S1"]}]
        if second_class:
            classes.append(second_class)
        observation_dag.record_synthesis(self.state, classes)

    def pass_check(self, cid="C1"):
        class_closure.record_zero_check(self.state, cid, "grep -rn 'import gone'",
                                        self.inv, [])

    # -- zero-check ---------------------------------------------------------

    def test_failed_zero_check_raises_and_persists_nothing(self):
        self.observe()
        with self.assertRaises(ZeroCheckFailed):
            class_closure.record_zero_check(
                self.state, "C1", "grep", self.inv,
                [{"path": "a.py", "evidence": "still there"}])
        self.assertEqual(self.state.nodes("zero_check"), {})

    def test_subset_scan_refused(self):
        self.observe()
        with self.assertRaises(ObservationError):
            class_closure.record_zero_check(self.state, "C1", "grep", ["a.py"], [])

    def test_queryless_check_refused(self):
        self.observe()
        with self.assertRaises(ObservationError):
            class_closure.record_zero_check(self.state, "C1", "  ", self.inv, [])

    def test_check_for_dismissed_class_refused(self):
        self.observe(disposition="dismissed")
        with self.assertRaises(ObservationError):
            self.pass_check("C1")

    def test_check_for_unknown_class_refused(self):
        self.observe()
        with self.assertRaises(ObservationError):
            self.pass_check("C9")

    def test_duplicate_check_refused(self):
        self.observe()
        self.pass_check()
        with self.assertRaises(DagViolation):
            self.pass_check()

    def test_check_before_synthesis_refused(self):
        with self.assertRaises(ObservationError):
            self.pass_check()

    # -- closure ------------------------------------------------------------

    def test_fixed_closure_reaches_global_verdict(self):
        self.observe()
        self.pass_check()
        class_closure.record_closure(
            self.state, {"C1": {"resolution": "fixed", "reason": "removed"}})
        verdict = self.state.finalize()
        self.assertTrue(verdict["clean"])

    def test_fixed_without_check_refused(self):
        self.observe()
        with self.assertRaises(ObservationError):
            class_closure.record_closure(
                self.state, {"C1": {"resolution": "fixed", "reason": "trust me"}})

    def test_resolutions_must_cover_promoted_exactly(self):
        self.observe()
        self.pass_check()
        with self.assertRaises(ObservationError):
            class_closure.record_closure(self.state, {})
        with self.assertRaises(ObservationError):
            class_closure.record_closure(
                self.state, {"C1": {"resolution": "fixed"},
                             "C9": {"resolution": "preserve", "reason": "x"}})

    def test_open_without_reason_refused(self):
        self.observe()
        with self.assertRaises(ObservationError):
            class_closure.record_closure(
                self.state, {"C1": {"resolution": "present", "reason": " "}})

    def test_closure_may_not_say_clean(self):
        self.observe()
        self.pass_check()
        with self.assertRaises(ObservationError):
            class_closure.record_closure(
                self.state, {"C1": {"resolution": "fixed", "reason": "clean now"}})

    # -- global verdict separation ------------------------------------------

    def test_all_present_run_finalizes_naming_open_classes(self):
        self.observe()
        class_closure.record_closure(
            self.state, {"C1": {"resolution": "present", "reason": "owner must see it"}})
        verdict = self.state.finalize()
        text = json.dumps(verdict)
        self.assertIn("C1", text)
        self.assertIn("present", text)

    def test_preserve_run_finalizes_naming_open_classes(self):
        self.observe()
        class_closure.record_closure(
            self.state, {"C1": {"resolution": "preserve", "reason": "load-bearing"}})
        verdict = self.state.finalize()
        text = json.dumps(verdict)
        self.assertIn("C1", text)
        self.assertIn("preserve", text)

    def test_mixed_fixed_present_without_zero_check_raises(self):
        observation_dag.record_catalog(
            self.state,
            [{"id": "S1", "path": "a.py", "evidence": "import gone unresolved"}],
            {"lanes": {"code": ["a.py", "b.py"]}, "skipped": {}})
        cat = self.state.nodes("catalog")["catalog"]["payload"]
        observation_dag.record_report(
            self.state, "code", ["a.py", "b.py"], cat["catalog_hash"],
            [{"finding_id": "F1", "occurrences": [{"path": "a.py", "evidence": "line 1"}]},
             {"finding_id": "F2", "occurrences": [{"path": "b.py", "evidence": "line 1"}]}],
            {"S1": {"verdict": "implicated", "reason": "referenced nowhere"}})
        observation_dag.record_synthesis(self.state, [
            {"class_id": "C1", "disposition": "promoted",
             "mechanism": "dead import family",
             "occurrences": [{"lane": "code", "finding_id": "F1", "index": 0}],
             "stale_refs": ["S1"]},
            {"class_id": "C2", "disposition": "promoted",
             "mechanism": "other family",
             "occurrences": [{"lane": "code", "finding_id": "F2", "index": 0}],
             "stale_refs": []}])
        with self.assertRaises(ObservationError):
            class_closure.record_closure(
                self.state,
                {"C1": {"resolution": "fixed", "reason": "removed"},
                 "C2": {"resolution": "present", "reason": "still there"}})

    def test_unresolved_class_still_raises(self):
        self.observe()
        with self.assertRaises(ObservationError):
            class_closure.record_closure(self.state, {})
        with self.assertRaises(DagViolation):
            self.state.finalize()

    def test_local_status_never_says_clean(self):
        self.observe()
        self.pass_check()
        class_closure.record_closure(
            self.state, {"C1": {"resolution": "fixed", "reason": "removed"}})
        statuses = class_closure.class_status(self.state)
        self.assertEqual(statuses["C1"], "closed_fixed")
        import json as _json
        self.assertNotIn("clean", _json.dumps(statuses).lower())

    def test_target_change_still_blocks_global_verdict(self):
        self.observe()
        self.pass_check()
        class_closure.record_closure(
            self.state, {"C1": {"resolution": "fixed", "reason": "removed"}})
        (self.target / "a.py").write_text("changed\n")
        with self.assertRaises(DagViolation):
            self.state.finalize()

    # -- cross-run recheck ---------------------------------------------------

    def test_prior_dismissal_in_skipped_file_refused(self):
        observation_dag.record_catalog(
            self.state,
            [{"id": "S1", "path": "a.py", "evidence": "x"}],
            {"lanes": {"code": ["a.py"]}, "skipped": {"b.py": "generated"}})
        with self.assertRaises(ObservationError):
            class_closure.assert_prior_dismissals_covered(self.state, ["b.py"])

    def test_prior_dismissal_reobserved_or_absent(self):
        observation_dag.record_catalog(
            self.state,
            [{"id": "S1", "path": "a.py", "evidence": "x"}],
            {"lanes": {"code": ["a.py", "b.py"]}, "skipped": {}})
        out = class_closure.assert_prior_dismissals_covered(
            self.state, ["a.py", "ghost.py"])
        self.assertEqual(out["reobserved"], ["a.py"])
        self.assertEqual(out["absent"], ["ghost.py"])


if __name__ == "__main__":
    unittest.main()
