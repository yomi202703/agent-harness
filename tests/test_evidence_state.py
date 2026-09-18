"""Adversarial fixtures for the blind-sweep evidence state machine.

These are the fixtures `_dev/plan/rika-chan-parallel-blind-sweep.md` phase 5
names, written against the six guards the 2026-07-20 prototype was quarantined
for. Each test attacks one guard directly: the point is not that the happy path
works, it is that the dishonest path is refused.
"""

import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "evidence_state.py"
SPEC = importlib.util.spec_from_file_location("evidence_state", MODULE_PATH)
evidence_state = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
sys.modules[SPEC.name] = evidence_state
SPEC.loader.exec_module(evidence_state)

CorruptStateError = evidence_state.CorruptStateError
DagViolation = evidence_state.DagViolation
EvidenceError = evidence_state.EvidenceError
LockError = evidence_state.LockError
RunState = evidence_state.RunState
SnapshotUnstable = evidence_state.SnapshotUnstable


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.target = root / "target"
        self.target.mkdir()
        (self.target / "a.txt").write_text("alpha\n")
        (self.target / "sub").mkdir()
        (self.target / "sub" / "b.txt").write_text("beta\n")
        self.state_root = root / "state"
        self.addCleanup(self._tmp.cleanup)

    def new_run(self, run_id="r1"):
        return RunState.create(self.state_root, run_id, self.target)

    def full_dag(self, run):
        run.put("catalog", "catalog", {"files": ["a.txt"]})
        run.put("lane-1", "report", {"assigned": ["a.txt"], "findings": []})
        run.put("synth", "synthesis", {"classes": []})
        run.put("zc-1", "zero_check", {"passed": True, "query": "rg dead_symbol"})
        run.put("close-1", "closure", {"class": "fix", "state": "closed"})


class SnapshotStability(Base):
    """G2: a double-sided snapshot, so stability is a claim and not a hope."""

    def test_stable_tree_snapshots_identically(self):
        first = evidence_state.snapshot(self.target)
        second = evidence_state.snapshot(self.target)
        self.assertEqual(first["manifest_hash"], second["manifest_hash"])
        self.assertEqual(first["entry_count"], 3)

    def test_content_race_is_an_error_not_a_retry(self):
        """A file rewritten between the two walks must not produce a manifest."""
        real_walk = evidence_state._walk
        calls = []

        def racing_walk(target):
            out = real_walk(target)
            calls.append(1)
            if len(calls) == 1:
                (self.target / "a.txt").write_text("mutated mid-scan\n")
            return out

        setattr(evidence_state, "_walk", racing_walk)
        try:
            with self.assertRaises(SnapshotUnstable):
                evidence_state.snapshot(self.target)
        finally:
            setattr(evidence_state, "_walk", real_walk)

    def test_untracked_and_mode_and_symlink_are_in_the_manifest(self):
        before = evidence_state.snapshot(self.target)["manifest_hash"]
        (self.target / "untracked.txt").write_text("x\n")
        self.assertNotEqual(before, evidence_state.snapshot(self.target)["manifest_hash"])

        mid = evidence_state.snapshot(self.target)["manifest_hash"]
        os.chmod(self.target / "untracked.txt", 0o700)
        self.assertNotEqual(mid, evidence_state.snapshot(self.target)["manifest_hash"])

        mid2 = evidence_state.snapshot(self.target)["manifest_hash"]
        (self.target / "link").symlink_to("a.txt")
        self.assertNotEqual(mid2, evidence_state.snapshot(self.target)["manifest_hash"])


class LockLiveness(Base):
    """G1: host and PID aware, with tombs reaped only when provably dead."""

    def test_live_owner_blocks_a_second_run(self):
        run = self.new_run()
        self.addCleanup(run.release)
        with self.assertRaises(LockError):
            RunState.open(self.state_root, "r1")

    def test_dead_owner_tomb_is_reaped(self):
        run = self.new_run()
        lock = run.dir / "lock.json"
        held = json.loads(lock.read_text())
        held["owner"]["pid"] = self._dead_pid()
        lock.write_text(json.dumps(held))
        reopened = RunState.open(self.state_root, "r1")
        self.addCleanup(reopened.release)
        self.assertEqual(reopened.run_id, "r1")

    def test_foreign_host_lock_is_never_reaped(self):
        """We cannot see another host's process table, so we must not guess."""
        run = self.new_run()
        lock = run.dir / "lock.json"
        held = json.loads(lock.read_text())
        held["owner"]["host"] = "some-other-machine"
        held["owner"]["pid"] = self._dead_pid()
        lock.write_text(json.dumps(held))
        with self.assertRaises(LockError):
            RunState.open(self.state_root, "r1")

    def test_recycled_pid_after_reboot_is_reaped(self):
        """A live PID from a previous boot is not our owner."""
        run = self.new_run()
        lock = run.dir / "lock.json"
        held = json.loads(lock.read_text())
        held["owner"]["boot_id"] = "a-previous-boot"
        held["owner"]["pid"] = os.getpid()  # alive, but from another boot
        lock.write_text(json.dumps(held))
        reopened = RunState.open(self.state_root, "r1")
        self.addCleanup(reopened.release)
        self.assertEqual(reopened.run_id, "r1")

    def test_corrupt_lock_fails_closed(self):
        run = self.new_run()
        (run.dir / "lock.json").write_text("{not json")
        with self.assertRaises(CorruptStateError):
            RunState.open(self.state_root, "r1")

    @staticmethod
    def _dead_pid():
        pid = os.fork()
        if pid == 0:  # pragma: no cover - child exits immediately
            os._exit(0)
        os.waitpid(pid, 0)
        return pid


class Revalidation(Base):
    """G3: the whole package is re-read on load and on every transition."""

    def test_corrupt_state_is_refused_not_repaired(self):
        run = self.new_run()
        run.release()
        (self.state_root / "r1" / "run.json").write_text("{ truncated")
        with self.assertRaises(CorruptStateError):
            RunState.open(self.state_root, "r1")

    def test_out_of_band_node_tampering_surfaces_on_next_transition(self):
        run = self.new_run()
        self.addCleanup(run.release)
        run.put("catalog", "catalog", {"files": []})
        doc = json.loads((run.dir / "run.json").read_text())
        doc["nodes"]["catalog"]["snapshot_hash"] = "forged"
        (run.dir / "run.json").write_text(json.dumps(doc))
        with self.assertRaises(DagViolation):
            run.put("lane-1", "report", {"assigned": []})

    def test_malformed_nested_node_is_refused(self):
        run = self.new_run()
        self.addCleanup(run.release)
        run.put("catalog", "catalog", {"files": []})
        doc = json.loads((run.dir / "run.json").read_text())
        doc["nodes"]["catalog"].pop("payload")
        (run.dir / "run.json").write_text(json.dumps(doc))
        with self.assertRaises(CorruptStateError):
            run.nodes()

    def test_unknown_schema_is_refused(self):
        run = self.new_run()
        run.release()
        doc = json.loads((self.state_root / "r1" / "run.json").read_text())
        doc["schema"] = 999
        (self.state_root / "r1" / "run.json").write_text(json.dumps(doc))
        with self.assertRaises(CorruptStateError):
            RunState.open(self.state_root, "r1")


class ZeroCheckPersistence(Base):
    """G4: only a passing zero-check may become trusted state."""

    def test_failed_zero_check_is_refused_at_the_door(self):
        """Refused before persistence, not merely refused on the way back out."""
        run = self.new_run()
        self.addCleanup(run.release)
        run.put("catalog", "catalog", {"files": []})
        run.put("lane-1", "report", {"assigned": []})
        run.put("synth", "synthesis", {"classes": []})
        with self.assertRaises(DagViolation):
            run.put("zc-1", "zero_check", {"passed": False, "residue": ["x.py:3"]})
        # The distinguishing assertion: a door that only rejects on read would
        # still have written the node. Nothing failed may reach disk at all.
        on_disk = json.loads((run.dir / "run.json").read_text())
        self.assertNotIn("zc-1", on_disk["nodes"])

    def test_failed_zero_check_written_out_of_band_is_caught_on_load(self):
        """Every earlier kind is present, so only the G4 rule can be the cause.

        Without the preceding kinds this test passes for the wrong reason: the
        DAG-order rule fires first and the zero-check rule is never exercised.
        """
        run = self.new_run()
        self.addCleanup(run.release)
        run.put("catalog", "catalog", {"files": []})
        run.put("lane-1", "report", {"assigned": []})
        run.put("synth", "synthesis", {"classes": []})
        doc = json.loads((run.dir / "run.json").read_text())
        doc["nodes"]["zc-1"] = {
            "kind": "zero_check",
            "snapshot_hash": doc["snapshot"]["manifest_hash"],
            "payload": {"passed": False},
        }
        (run.dir / "run.json").write_text(json.dumps(doc))
        with self.assertRaises(DagViolation) as ctx:
            run.nodes()
        self.assertIn("without passing", str(ctx.exception))


class DagOrder(Base):
    """Phase 2: later evidence cannot exist without the evidence it rests on."""

    def test_report_without_catalog_is_refused(self):
        run = self.new_run()
        self.addCleanup(run.release)
        with self.assertRaises(DagViolation):
            run.put("lane-1", "report", {"assigned": []})

    def test_evidence_is_append_only(self):
        run = self.new_run()
        self.addCleanup(run.release)
        run.put("catalog", "catalog", {"files": ["a.txt"]})
        with self.assertRaises(DagViolation):
            run.put("catalog", "catalog", {"files": ["swapped.txt"]})


class Finalization(Base):
    """G5 and G6: clean is produced in exactly one place, against live evidence."""

    def test_finalize_requires_every_kind(self):
        run = self.new_run()
        self.addCleanup(run.release)
        run.put("catalog", "catalog", {"files": []})
        run.put("lane-1", "report", {"assigned": []})
        with self.assertRaises(DagViolation) as ctx:
            run.finalize()
        self.assertIn("synthesis", str(ctx.exception))

    def test_finalize_binds_all_nodes(self):
        run = self.new_run()
        self.addCleanup(run.release)
        self.full_dag(run)
        verdict = run.finalize()
        self.assertTrue(verdict["clean"])
        self.assertEqual(
            verdict["bound_nodes"], ["catalog", "close-1", "lane-1", "synth", "zc-1"]
        )

    def test_target_edited_after_observation_blocks_clean(self):
        """A dirty re-edit invalidates the whole package, dismissals included."""
        run = self.new_run()
        self.addCleanup(run.release)
        self.full_dag(run)
        (self.target / "a.txt").write_text("edited after every lane reported\n")
        with self.assertRaises(DagViolation) as ctx:
            run.finalize()
        self.assertIn("rechecked", str(ctx.exception))

    def test_untracked_file_appearing_after_observation_blocks_clean(self):
        run = self.new_run()
        self.addCleanup(run.release)
        self.full_dag(run)
        (self.target / "dropped-in.txt").write_text("appeared mid-run\n")
        with self.assertRaises(DagViolation):
            run.finalize()

    def test_no_evidence_may_be_added_after_finalization(self):
        run = self.new_run()
        self.addCleanup(run.release)
        self.full_dag(run)
        run.finalize()
        with self.assertRaises(DagViolation):
            run.put("late", "report", {"assigned": []})

    def test_finalize_is_not_repeatable(self):
        run = self.new_run()
        self.addCleanup(run.release)
        self.full_dag(run)
        run.finalize()
        with self.assertRaises(DagViolation):
            run.finalize()


class StateLocation(Base):
    """State never lives inside the thing it observes."""

    def test_state_root_inside_target_is_refused(self):
        with self.assertRaises(EvidenceError):
            RunState.create(self.target / "state", "r1", self.target)

    def test_duplicate_run_id_is_refused(self):
        run = self.new_run()
        self.addCleanup(run.release)
        with self.assertRaises(EvidenceError):
            RunState.create(self.state_root, "r1", self.target)

    def test_interrupted_run_can_be_resumed_after_release(self):
        """Mid-stop: the package survives and reopens with its evidence intact."""
        run = self.new_run()
        run.put("catalog", "catalog", {"files": ["a.txt"]})
        run.release()

        resumed = RunState.open(self.state_root, "r1")
        self.addCleanup(resumed.release)
        self.assertEqual(list(resumed.nodes("catalog")), ["catalog"])


if __name__ == "__main__":
    unittest.main()


class AClosureWithNothingToCheck(Base):
    """A run whose promoted classes are all present produces no zero-check.

    The check persists only when it passes, a pass needs the defect gone, and
    the vacuous check is refused while promoted classes exist. Requiring one
    before a closure made the ordinary productive run - the one that found real
    work and could not fix it under a frozen target - unable to record what
    stayed open and why.
    """

    def test_closure_records_without_a_zero_check(self):
        run = self.new_run()
        run.put("catalog", "catalog", {"files": ["a.txt"]})
        run.put("lane-1", "report", {"assigned": ["a.txt"], "findings": []})
        run.put("synth", "synthesis", {"classes": []})
        run.put("close-1", "closure", {"open": ["still-present"]})
        self.assertIn("close-1", run.nodes("closure"))

    def test_the_earlier_stages_are_still_mandatory(self):
        run = self.new_run()
        run.put("catalog", "catalog", {"files": ["a.txt"]})
        with self.assertRaises(DagViolation) as caught:
            run.put("close-1", "closure", {"open": []})
        self.assertIn("report", str(caught.exception))

    def test_finalization_still_demands_every_kind(self):
        run = self.new_run()
        run.put("catalog", "catalog", {"files": ["a.txt"]})
        run.put("lane-1", "report", {"assigned": ["a.txt"], "findings": []})
        run.put("synth", "synthesis", {"classes": []})
        run.put("close-1", "closure", {"open": []})
        with self.assertRaises(DagViolation) as caught:
            run.finalize()
        self.assertIn("zero_check", str(caught.exception))

    def test_all_present_run_finalizes_and_names_open_classes(self):
        run = self.new_run()
        run.put("catalog", "catalog", {"files": ["a.txt"]})
        run.put("lane-1", "report", {"assigned": ["a.txt"], "findings": []})
        run.put("synth", "synthesis", {"classes": []})
        run.put(
            "close-1",
            "closure",
            {
                "open": ["C1", "C2"],
                "resolutions": {
                    "C1": {"resolution": "present", "reason": "still there"},
                    "C2": {"resolution": "preserve", "reason": "load-bearing"},
                },
            },
        )
        verdict = run.finalize()
        text = json.dumps(verdict)
        self.assertIn("C1", text)
        self.assertIn("present", text)
        self.assertIn("C2", text)
        self.assertIn("preserve", text)

    def test_mixed_fixed_present_without_zero_check_raises(self):
        run = self.new_run()
        run.put("catalog", "catalog", {"files": ["a.txt"]})
        run.put("lane-1", "report", {"assigned": ["a.txt"], "findings": []})
        run.put("synth", "synthesis", {"classes": []})
        run.put(
            "close-1",
            "closure",
            {
                "open": ["C2"],
                "resolutions": {
                    "C1": {"resolution": "fixed", "reason": "removed"},
                    "C2": {"resolution": "present", "reason": "still there"},
                },
            },
        )
        with self.assertRaises(DagViolation) as caught:
            run.finalize()
        self.assertIn("zero_check", str(caught.exception))

    def test_unresolved_open_class_still_raises(self):
        run = self.new_run()
        run.put("catalog", "catalog", {"files": ["a.txt"]})
        run.put("lane-1", "report", {"assigned": ["a.txt"], "findings": []})
        run.put("synth", "synthesis", {"classes": []})
        run.put("close-1", "closure", {"open": ["C1"]})
        with self.assertRaises(DagViolation) as caught:
            run.finalize()
        self.assertIn("no resolution", str(caught.exception))


class StateRootTest(unittest.TestCase):
    """Run state must not be born inside a repository.

    The older guard asked only that the root not sit inside the TARGET, which a
    relative root satisfies for free whenever the caller stands elsewhere. `.`
    then resolves to the caller's own repository, the run directory appears
    there untracked, and the next commit -- often a parallel session's -- takes
    it. Measured four times before the guard was widened.
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.target = self.root / "target"
        self.target.mkdir()
        (self.target / "a.txt").write_text("a\n")
        self.caller = self.root / "caller-repo"
        (self.caller / ".git").mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_root_inside_a_repository_is_refused(self):
        with self.assertRaises(EvidenceError) as caught:
            RunState.create(self.caller / "run-state", "r1", self.target)
        self.assertIn("inside a repository", str(caught.exception))

    def test_relative_dot_from_inside_a_repository_is_refused(self):
        # The measured spelling: `blind_sweep.py init . <run> <target>` issued
        # while standing in a repository that is not the target.
        cwd = os.getcwd()
        os.chdir(self.caller)
        try:
            with self.assertRaises(EvidenceError) as caught:
                RunState.create(Path("."), "r1", self.target)
            self.assertIn("inside a repository", str(caught.exception))
        finally:
            os.chdir(cwd)

    def test_the_repository_root_itself_is_refused(self):
        with self.assertRaises(EvidenceError) as caught:
            RunState.create(self.caller, "r1", self.target)
        self.assertIn("inside a repository", str(caught.exception))

    def test_a_root_outside_any_repository_is_accepted(self):
        # The false-positive floor: the ordinary state location still works.
        run = RunState.create(self.root / "state", "r1", self.target)
        try:
            self.assertTrue((self.root / "state" / "r1" / "run.json").exists())
        finally:
            run.release()

    def test_message_names_the_state_directory(self):
        with self.assertRaises(EvidenceError) as caught:
            RunState.create(self.caller, "r1", self.target)
        self.assertIn(".local/state/agent-harness", str(caught.exception))
