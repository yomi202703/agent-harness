#!/usr/bin/env python3
"""The differential replay: three verdicts, and no fourth one.

`replay` exists so a finding is not just the model disagreeing with itself, and
that only holds if it refuses loudly. So the refusals get as much attention here
as the agreements: a clock move, a head no git could carry, a merge of an object
that was never created, and a machine with no git at all must each come back as
`cannot-replay` naming the step ── never as a skipped test, and never quietly
approximated into `reproduced`.

The tests that build a real repository drive the real `integrate.py`,
`attest.py`, `receipts.py` and the real `reference-transaction` hook, in a fresh
repository under the system temp directory. They cost a few seconds each.
That is the whole point: they are the only thing here that is evidence about the
code rather than about the copy of it in `model.py`.
"""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from harness.farm.sim import differential, model

REPO = Path(__file__).resolve().parents[1]
OWNED = ("harness/farm/**", "tests/**")


def open_and_work(head=None, tree="t0001", touched=("harness/farm/alpha.py",),
                  dirty=False) -> list:
    return [
        model.OpenLane(name="alpha", acceptance=("unit",),
                       contract_sha="c0001", owned=OWNED),
        model.Work(name="alpha", tree=tree,
                   head=head or model.synthetic_commit(1),
                   touched=touched, dirty=dirty),
    ]


def receipt() -> model.WriteReceipt:
    return model.WriteReceipt(name="alpha", acceptance_name="unit", exit=0,
                              tree="t0001", complete=True)


class UnreplayableTest(unittest.TestCase):
    """Scanned before anything is built, so nothing half-real is left behind."""

    def test_a_realisable_sequence_scans_clean(self):
        events = open_and_work() + [receipt(),
                                    model.Integrate(name="alpha",
                                                    crash_after=None)]
        self.assertIsNone(differential.unreplayable(events))

    def test_a_clock_move_names_the_event_and_says_why(self):
        events = open_and_work() + [
            model.AdvanceClock(mint_delta=600.0, consume_delta=0.0)]
        reason = differential.unreplayable(events)
        self.assertIsNotNone(reason)
        self.assertIn("event 2 AdvanceClock", reason)
        self.assertIn("time.time()", reason)

    def test_a_clock_that_does_not_move_is_replayable(self):
        events = open_and_work() + [
            model.AdvanceClock(mint_delta=0.0, consume_delta=0.0)]
        self.assertIsNone(differential.unreplayable(events))

    def test_a_head_that_is_not_forty_hex_has_no_realisation(self):
        events = open_and_work(head="0000009")
        reason = differential.unreplayable(events)
        self.assertIsNotNone(reason)
        self.assertIn("event 1 Work", reason)
        self.assertIn("0000009", reason)

    def test_merging_a_commit_no_work_created_names_the_commit(self):
        events = open_and_work() + [model.BareMerge(commit="not-a-commit")]
        reason = differential.unreplayable(events)
        self.assertIsNotNone(reason)
        self.assertIn("event 2 BareMerge", reason)
        self.assertIn("not-a-commit", reason)

    def test_merging_a_commit_some_work_created_is_replayable(self):
        head = model.synthetic_commit(1)
        events = open_and_work(head=head) + [model.BareMerge(commit=head)]
        self.assertIsNone(differential.unreplayable(events))

    def test_a_lane_name_git_cannot_carry_is_refused(self):
        events = [model.OpenLane(name="../escape", acceptance=("unit",),
                                 contract_sha="c0001", owned=OWNED)]
        reason = differential.unreplayable(events)
        self.assertIsNotNone(reason)
        self.assertIn("event 0 OpenLane", reason)

    def test_a_touched_path_git_cannot_carry_is_refused(self):
        events = open_and_work(touched=("../outside.py",))
        reason = differential.unreplayable(events)
        self.assertIsNotNone(reason)
        self.assertIn("event 1 Work", reason)


class RefusalTest(unittest.TestCase):
    """Every one of these must be a verdict. None of them may be a skip."""

    def test_no_git_on_path_is_a_verdict_not_a_skipped_test(self):
        events = open_and_work()
        with mock.patch.dict(os.environ, {"PATH": ""}, clear=False):
            self.assertIsNone(shutil.which("git"))
            verdict = differential.replay(events, REPO)
        self.assertTrue(verdict.startswith("cannot-replay: "), verdict)
        self.assertIn("git", verdict)

    def test_clock_skew_is_refused_before_a_repository_is_built(self):
        events = open_and_work() + [
            model.AdvanceClock(mint_delta=600.0, consume_delta=0.0)]
        before = set(Path(tempfile.gettempdir()).glob("farm-replay-*"))
        verdict = differential.replay(events, REPO)
        self.assertTrue(verdict.startswith("cannot-replay: "), verdict)
        self.assertIn("AdvanceClock", verdict)
        self.assertEqual(
            set(Path(tempfile.gettempdir()).glob("farm-replay-*")), before)

    def test_a_source_tree_with_no_farm_modules_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            verdict = differential.replay(open_and_work(), Path(tmp))
        self.assertTrue(verdict.startswith("cannot-replay: "), verdict)
        self.assertIn("harness/farm/", verdict)


class RealRepositoryTest(unittest.TestCase):
    """Slow on purpose: these run the real gate in a real git repository."""

    def test_a_completed_integration_leaves_nothing_to_report(self):
        events = open_and_work() + [receipt(),
                                    model.Integrate(name="alpha",
                                                    crash_after=None)]
        verdict = differential.replay(events, REPO)
        self.assertTrue(verdict.startswith("not-reproduced: "), verdict)
        # Not "the repository went somewhere else": the two agreed, and the
        # state they agreed on breaks nothing.
        self.assertIn("no invariant is violated", verdict)

    def test_the_mint_then_merge_hole_reproduces_against_the_real_code(self):
        events = open_and_work() + [
            receipt(),
            model.Integrate(name="alpha", crash_after="mint"),
            model.Crash(),
            model.Restart(),
        ]
        verdict = differential.replay(events, REPO)
        self.assertTrue(verdict.startswith("reproduced: "), verdict)
        self.assertIn("I6", verdict)
        # The claim is specifically that a token outlived the run that minted
        # it, so the real repository has to still be holding one.
        self.assertIn("live attestations=[", verdict)
        self.assertNotIn("live attestations=[]", verdict)


def two_lanes(alpha=("breaks-unit/alpha.txt",),
              beta=("breaks-unit/beta.txt",)) -> list:
    """Two lanes cut from one main, each ready on its own tree; beta lands."""
    owned = OWNED + ("breaks-unit/**",)
    events = [model.OpenLane(name=name, acceptance=("unit",),
                             contract_sha=f"c-{name}", owned=owned)
              for name in ("alpha", "beta")]
    for index, (name, touched) in enumerate((("alpha", alpha),
                                             ("beta", beta)), start=1):
        events += [
            model.Work(name=name, tree=f"t{index:04d}",
                       head=model.synthetic_commit(index), touched=touched,
                       dirty=False),
            model.WriteReceipt(name=name, acceptance_name="unit", exit=0,
                               tree=f"t{index:04d}", complete=True)]
    return events + [model.Integrate(name="beta", crash_after=None)]


class LandingReplayTest(unittest.TestCase):
    """The candidate landing, model and real code side by side.

    "not-reproduced ... no invariant is violated" is the agreement verdict: the
    merged list, the live tokens and every lane's --check-only exit matched.
    """

    def assert_agrees(self, events):
        verdict = differential.replay(events, REPO)
        self.assertTrue(verdict.startswith("not-reproduced: "), verdict)
        self.assertIn("no invariant is violated", verdict)

    def test_a_stale_lane_with_a_red_candidate_is_refused_by_both(self):
        self.assert_agrees(two_lanes() + [
            model.Integrate(name="alpha", crash_after=None)])

    def test_a_stale_lane_with_a_green_candidate_lands_in_both(self):
        self.assert_agrees(two_lanes(alpha=("harness/farm/alpha.py",)) + [
            model.Integrate(name="alpha", crash_after=None)])

    def test_a_conflicting_candidate_is_refused_by_both(self):
        both = ("harness/farm/alpha.py",)
        self.assert_agrees(two_lanes(alpha=both, beta=both) + [
            model.Integrate(name="alpha", crash_after=None)])

    def test_re_landing_a_landed_lane_lands_nothing_in_both(self):
        self.assert_agrees(two_lanes() + [
            model.Integrate(name="beta", crash_after=None)])


if __name__ == "__main__":
    unittest.main()
