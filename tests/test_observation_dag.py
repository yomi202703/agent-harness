"""Adversarial fixtures for the blind-sweep observation DAG (plan phase 2).

Each test attacks one clause of the relational contract: full-inventory
catalog, exact lane assignment, total stale assessment, per-file disclosure,
occurrence conservation, implicated-entry routing, and the clean-word ban.
The point is not that the happy path works; it is that the dishonest path is
refused and that a refused run can never reach finalization.
"""

import importlib.util
import sys
import tempfile
import unicodedata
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

RunState = evidence_state.RunState
DagViolation = evidence_state.DagViolation
ObservationError = observation_dag.ObservationError


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "target"
        self.target.mkdir()
        (self.target / "a.py").write_text("import gone\n")
        (self.target / "b.py").write_text("print('b')\n")
        (self.target / "c.md").write_text("doc\n")
        self.state = RunState.create(root / "state", "run-1", self.target)
        self.files = observation_dag.inventory_files(self.state)

    def tearDown(self):
        self.state.release()
        self._tmp.cleanup()

    # -- fixtures ----------------------------------------------------------

    def entries(self):
        return [{"id": "S1", "path": "a.py", "evidence": "import gone: no module 'gone'"}]

    def plan(self, **over):
        p = {"lanes": {"docs": ["c.md"], "code": ["a.py", "b.py"]}, "skipped": {}}
        p.update(over)
        return p

    def put_catalog(self, entries=None, plan=None):
        return observation_dag.record_catalog(
            self.state, self.entries() if entries is None else entries,
            self.plan() if plan is None else plan)

    def assessments(self, verdict="implicated"):
        return {"S1": {"verdict": verdict, "reason": "the import is referenced nowhere else"}}

    def put_report(self, lane="code", claimed=None, h=None, findings=None,
                   assessments=None, failed=None):
        cat = self.state.nodes("catalog")["catalog"]["payload"]
        observation_dag.record_report(
            self.state, lane,
            cat["plan"]["lanes"][lane] if claimed is None else claimed,
            cat["catalog_hash"] if h is None else h,
            [{"finding_id": "F1", "occurrences": [{"path": "a.py", "evidence": "line 1"}]}]
            if findings is None else findings,
            self.assessments() if assessments is None else assessments,
            failed)

    def full_reports(self):
        self.put_report("code")
        self.put_report("docs", findings=[], assessments=self.assessments("not_implicated"))

    def classes(self):
        return [{"class_id": "C1", "disposition": "promoted",
                 "mechanism": "dead import family",
                 "occurrences": [{"lane": "code", "finding_id": "F1", "index": 0}],
                 "stale_refs": ["S1"]}]

    # -- catalog -----------------------------------------------------------

    def test_happy_path_reaches_synthesis(self):
        self.put_catalog()
        self.full_reports()
        observation_dag.record_synthesis(self.state, self.classes())
        cov = observation_dag.coverage(self.state)
        self.assertEqual(cov["unassigned"], [])
        self.assertEqual(cov["lanes_planned"], cov["lanes_reported"])

    def test_catalog_entry_outside_inventory_refused(self):
        with self.assertRaises(ObservationError):
            self.put_catalog(entries=[{"id": "S1", "path": "ghost.py", "evidence": "x"}])

    def test_duplicate_catalog_ids_refused(self):
        es = [{"id": "S1", "path": "a.py", "evidence": "x"},
              {"id": "S1", "path": "b.py", "evidence": "y"}]
        with self.assertRaises(ObservationError):
            self.put_catalog(entries=es)

    def test_plan_may_not_contain_stale_lane(self):
        with self.assertRaises(ObservationError):
            self.put_catalog(plan={"lanes": {observation_dag.STALE_LANE: ["a.py"]}, "skipped": {}})

    def test_skipped_without_reason_refused(self):
        with self.assertRaises(ObservationError):
            self.put_catalog(plan=self.plan(skipped={"c.md": "  "}))

    def test_report_before_catalog_refused(self):
        with self.assertRaises((ObservationError, DagViolation)):
            observation_dag.record_report(
                self.state, "code", ["a.py", "b.py"], "nohash",
                [], self.assessments())

    # -- lane reports ------------------------------------------------------

    def test_wrong_catalog_hash_refused(self):
        self.put_catalog()
        with self.assertRaises(ObservationError):
            self.put_report("code", h="deadbeef")

    def test_claimed_files_must_match_assignment_exactly(self):
        self.put_catalog()
        with self.assertRaises(ObservationError):
            self.put_report("code", claimed=["a.py"])  # subset is not exact

    def test_unplanned_lane_refused(self):
        self.put_catalog()
        with self.assertRaises(ObservationError):
            self.put_report("rogue", claimed=["a.py"])

    def test_occurrence_outside_assignment_refused(self):
        self.put_catalog()
        bad = [{"finding_id": "F1", "occurrences": [{"path": "c.md", "evidence": "x"}]}]
        with self.assertRaises(ObservationError):
            self.put_report("code", findings=bad)

    def test_finding_without_occurrence_refused(self):
        self.put_catalog()
        with self.assertRaises(ObservationError):
            self.put_report("code", findings=[{"finding_id": "F1", "occurrences": []}])

    def test_missing_stale_assessment_refused(self):
        self.put_catalog()
        with self.assertRaises(ObservationError):
            self.put_report("code", assessments={})

    def test_hollow_assessment_refused(self):
        self.put_catalog()
        with self.assertRaises(ObservationError):
            self.put_report("code", assessments={"S1": {"verdict": "implicated", "reason": ""}})

    def test_lane_may_not_say_clean(self):
        self.put_catalog()
        with self.assertRaises(ObservationError):
            self.put_report("code", assessments={
                "S1": {"verdict": "not_implicated", "reason": "this file is clean"}})

    # -- synthesis: coverage -----------------------------------------------

    def test_missing_lane_blocks_synthesis(self):
        self.put_catalog()
        self.put_report("code")
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, self.classes())

    def test_unassigned_file_blocks_synthesis(self):
        self.put_catalog(plan={"lanes": {"code": ["a.py", "b.py"]}, "skipped": {}})
        self.put_report("code")
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, self.classes())

    def test_failed_file_blocks_synthesis(self):
        self.put_catalog()
        self.put_report("code", failed={"b.py": "parser crashed"})
        self.put_report("docs", findings=[], assessments=self.assessments("not_implicated"))
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, self.classes())

    # -- synthesis: conservation -------------------------------------------

    def test_dropped_occurrence_refused(self):
        self.put_catalog()
        self.full_reports()
        cs = self.classes()
        cs[0]["occurrences"] = [{"lane": "code", "finding_id": "F1", "index": 0}]
        extra = [{"finding_id": "F2",
                  "occurrences": [{"path": "b.py", "evidence": "x"},
                                  {"path": "b.py", "evidence": "y"}]}]
        # re-run with a second finding whose occurrences synthesis then drops
        self.state.release()
        self.setUpSecond(extra)
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, cs)

    def setUpSecond(self, extra_findings):
        root = Path(self._tmp.name)
        self.state = RunState.create(root / "state2", "run-2", self.target)
        self.put_catalog()
        cat = self.state.nodes("catalog")["catalog"]["payload"]
        observation_dag.record_report(
            self.state, "code", cat["plan"]["lanes"]["code"], cat["catalog_hash"],
            [{"finding_id": "F1", "occurrences": [{"path": "a.py", "evidence": "line 1"}]}]
            + extra_findings,
            self.assessments())
        self.put_report("docs", findings=[], assessments=self.assessments("not_implicated"))

    def test_double_claimed_occurrence_refused(self):
        self.put_catalog()
        self.full_reports()
        cs = self.classes() + [{"class_id": "C2", "disposition": "dismissed",
                                "mechanism": "duplicate claim",
                                "occurrences": [{"lane": "code", "finding_id": "F1", "index": 0}],
                                "stale_refs": []}]
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, cs)

    def test_invented_occurrence_refused(self):
        self.put_catalog()
        self.full_reports()
        cs = self.classes()
        cs[0]["occurrences"].append({"lane": "code", "finding_id": "F9", "index": 0})
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, cs)

    def test_implicated_entry_must_be_routed(self):
        self.put_catalog()
        self.full_reports()
        cs = self.classes()
        cs[0]["stale_refs"] = []
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, cs)

    def test_entry_routed_twice_refused(self):
        self.put_catalog()
        self.full_reports()
        cs = self.classes() + [{"class_id": "C2", "disposition": "dismissed",
                                "mechanism": "second routing",
                                "occurrences": [{"lane": "docs", "finding_id": "FX", "index": 0}],
                                "stale_refs": ["S1"]}]
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, cs)

    def test_unimplicated_entry_may_not_be_referenced(self):
        self.put_catalog()
        self.put_report("code", assessments=self.assessments("not_implicated"))
        self.put_report("docs", findings=[], assessments=self.assessments("not_implicated"))
        cs = self.classes()
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, cs)

    def test_synthesis_may_not_say_clean(self):
        self.put_catalog()
        self.full_reports()
        cs = self.classes()
        cs[0]["mechanism"] = "clean after fix"
        with self.assertRaises(ObservationError):
            observation_dag.record_synthesis(self.state, cs)

    # -- transitivity into finalization ------------------------------------

    def test_no_synthesis_means_no_finalization(self):
        self.put_catalog()
        self.put_report("code")  # docs lane never reports; synthesis impossible
        with self.assertRaises(DagViolation):
            self.state.finalize()


class CleanPathTest(unittest.TestCase):
    """A repo may vendor a file whose PATH holds the reserved word (setuptools'
    `.../command/clean.py`, where `.` is a `\\b`). The path is data the primitive
    injects into `scanned`/`plan`, not an authored verdict, so it must not block
    the catalog -- while an authored 'clean' in a skip reason next to it still
    must. The two tests are a mutation pair: revert the path-blanking and the
    first fails; disable the guard entirely and the second fails."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "target"
        (self.target / "vendor").mkdir(parents=True)
        (self.target / "keep.py").write_text("import gone\n")
        (self.target / "vendor" / "clean.py").write_text("# vendored\n")
        # A file whose whole relative path IS the reserved word: the case a
        # blob-wide substring strip would mishandle by cancelling an authored
        # 'clean' elsewhere in the payload.
        (self.target / "clean").write_text("#!/bin/sh\nrm -rf build\n")
        self.state = RunState.create(root / "state", "run-cp", self.target)

    def tearDown(self):
        self.state.release()
        self._tmp.cleanup()

    def _entries(self):
        return [{"id": "S1", "path": "keep.py",
                 "evidence": "keep.py imports a missing module"}]

    def test_clean_paths_do_not_block_catalog(self):
        # Both a vendored `.../clean.py` and a bare `clean` file are skipped as
        # data; with no authored 'clean' anywhere, the catalog records.
        plan = {"lanes": {"code": ["keep.py"]},
                "skipped": {"vendor/clean.py": "vendored dependency",
                            "clean": "a build script, not authored evidence"}}
        h = observation_dag.record_catalog(self.state, self._entries(), plan)
        self.assertTrue(h)

    def test_authored_clean_beside_a_clean_path_still_refused(self):
        # The reviewer's case: a bare `clean` file coincident with an authored
        # 'clean' verdict in a skip reason. Field-based exclusion skips the path
        # but keeps the reason, so the guard still fails -- a substring strip
        # would have deleted both and admitted the verdict.
        plan = {"lanes": {"code": ["keep.py"]},
                "skipped": {"vendor/clean.py": "vendored dependency",
                            "clean": "this arm is clean now"}}
        with self.assertRaises(ObservationError):
            observation_dag.record_catalog(self.state, self._entries(), plan)


class NormalizationTransportTest(unittest.TestCase):
    """A lane reports the spelling its own tools produced.

    On this filesystem `ls` and `grep` hand a lane NFD for a name the
    repository holds as NFC, so a lane that read exactly the right file still
    failed the string comparison and had its report refused as "outside the
    assignment". Measured on three runs before the transport layer existed.
    The fixtures below take whichever form the filesystem actually stored and
    feed the primitive the opposite one, so they hold on either normalization
    behaviour rather than assuming this machine's.
    """

    NAME = "\u30ac\u30a4\u30c9.md"          # ガイド.md, NFC

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "target"
        self.target.mkdir()
        (self.target / self.NAME).write_text("doc\n", encoding="utf-8")
        (self.target / "a.py").write_text("import gone\n")
        self.state = RunState.create(root / "state", "run-nfc", self.target)
        files = observation_dag.inventory_files(self.state)
        self.stored = next(f for f in files if f.endswith(".md"))
        self.other = unicodedata.normalize(
            "NFD" if self.stored == unicodedata.normalize("NFC", self.stored)
            else "NFC", self.stored)

    def tearDown(self):
        self.state.release()
        self._tmp.cleanup()

    def test_the_two_forms_really_differ(self):
        # Without this the rest of the class would pass vacuously.
        self.assertNotEqual(self.stored, self.other)
        self.assertEqual(unicodedata.normalize("NFC", self.stored),
                         unicodedata.normalize("NFC", self.other))

    def _catalog_in_other_form(self):
        return observation_dag.record_catalog(
            self.state,
            [{"id": "S1", "path": self.other, "evidence": "points at a dead anchor"}],
            {"lanes": {"docs": [self.other], "code": ["a.py"]}, "skipped": {}})

    def test_catalog_accepts_the_other_form_and_stores_the_inventory_spelling(self):
        self._catalog_in_other_form()
        cat = self.state.nodes("catalog")["catalog"]["payload"]
        self.assertEqual(cat["entries"][0]["path"], self.stored)
        self.assertEqual(cat["plan"]["lanes"]["docs"], [self.stored])
        self.assertEqual(cat["unassigned"], [])

    def test_skipped_key_in_the_other_form_is_disclosed_not_unassigned(self):
        observation_dag.record_catalog(
            self.state,
            [{"id": "S1", "path": "a.py", "evidence": "import gone"}],
            {"lanes": {"code": ["a.py"]}, "skipped": {self.other: "prose, not code"}})
        cat = self.state.nodes("catalog")["catalog"]["payload"]
        self.assertEqual(cat["unassigned"], [])
        self.assertIn(self.stored, cat["plan"]["skipped"])

    def test_lane_report_in_the_other_form_is_accepted(self):
        h = self._catalog_in_other_form()
        observation_dag.record_report(
            self.state, "docs", [self.other], h,
            [{"finding_id": "F1",
              "occurrences": [{"path": self.other, "evidence": "line 1"}]}],
            {"S1": {"verdict": "implicated", "reason": "the anchor is gone"}})
        rep = self.state.nodes("report")["report:docs"]["payload"]
        self.assertEqual(rep["claimed_files"], [self.stored])
        self.assertEqual(rep["findings"][0]["occurrences"][0]["path"], self.stored)

    def test_failed_file_in_the_other_form_is_recorded(self):
        h = self._catalog_in_other_form()
        observation_dag.record_report(
            self.state, "docs", [self.other], h, [],
            {"S1": {"verdict": "not_implicated", "reason": "unrelated"}},
            {self.other: "binary, unreadable"})
        rep = self.state.nodes("report")["report:docs"]["payload"]
        self.assertEqual(list(rep["failed_files"]), [self.stored])

    def test_evidence_text_is_not_normalized(self):
        # The layer transports path fields only. A quoted line of evidence is
        # what the lane observed and is recorded as written, decomposed or not.
        quoted = "\u30ac\u30a4\u30c9 " + unicodedata.normalize("NFD", "\u30ac")
        h = observation_dag.record_catalog(
            self.state,
            [{"id": "S1", "path": self.other, "evidence": quoted}],
            {"lanes": {"docs": [self.other], "code": ["a.py"]}, "skipped": {}})
        self.assertTrue(h)
        cat = self.state.nodes("catalog")["catalog"]["payload"]
        self.assertEqual(cat["entries"][0]["evidence"], quoted)

    def test_a_genuinely_outside_path_is_still_refused(self):
        # Alignment must not launder a path that is not in the inventory at all.
        with self.assertRaises(ObservationError):
            observation_dag.record_catalog(
                self.state,
                [{"id": "S1", "path": "\u30ac\u30a4\u30c92.md", "evidence": "x"}],
                {"lanes": {"code": ["a.py"]}, "skipped": {}})

    def test_ambiguous_inventory_is_refused_rather_than_guessed(self):
        # Two inventory paths agreeing only after normalization cannot be
        # aligned onto one spelling without choosing for the author.
        both = [self.stored, self.other]
        with self.assertRaises(ObservationError):
            observation_dag._spelling_index(both)


if __name__ == "__main__":
    unittest.main()
