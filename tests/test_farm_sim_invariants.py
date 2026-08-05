#!/usr/bin/env python3
"""Each of the seven predicates, against a World built by hand to break it.

Hand-built rather than generated on purpose: a predicate tested only through
`faults.events` is tested against whatever the generator happens to reach, and
the whole point of an invariant is that it holds over states nobody thought to
generate. Two directions are checked for each ── a World that breaks it, and a
healthy World that does not.
"""
from __future__ import annotations

import dataclasses
import unittest

from harness.farm.sim import invariants, model

OWNED = ("harness/farm/**", "tests/**")


def merged_world() -> model.World:
    """A lane opened, worked, receipted and integrated. Nothing wrong with it."""
    world = model.initial()
    world = model.step(world, model.OpenLane(
        name="alpha", acceptance=("unit",), contract_sha="c0001", owned=OWNED))
    world = model.step(world, model.Work(
        name="alpha", tree="t0001", head=model.synthetic_commit(1),
        touched=("harness/farm/alpha.py",), dirty=False))
    world = model.step(world, model.WriteReceipt(
        name="alpha", acceptance_name="unit", exit=0, tree="t0001",
        complete=True))
    return model.step(world, model.Integrate(name="alpha", crash_after=None))


class HealthyWorldTest(unittest.TestCase):
    def test_initial_world_passes_all_seven(self):
        self.assertEqual(invariants.check(model.initial()), [])

    def test_a_completed_integration_passes_all_seven(self):
        world = merged_world()
        self.assertEqual(world.merged, (model.synthetic_commit(1),))
        for name in sorted(invariants.INVARIANTS):
            with self.subTest(invariant=name):
                self.assertIsNone(invariants.INVARIANTS[name](world))
        self.assertEqual(invariants.check(world), [])

    def test_two_lanes_one_merged_passes_all_seven(self):
        world = merged_world()
        world = model.step(world, model.OpenLane(
            name="beta", acceptance=("unit",), contract_sha="c0002",
            owned=OWNED))
        self.assertEqual(invariants.check(world), [])

    def test_a_lane_still_in_flight_is_not_yet_a_violation(self):
        world = model.initial()
        world = model.step(world, model.OpenLane(
            name="alpha", acceptance=("unit",), contract_sha="c0001",
            owned=OWNED))
        world = model.step(world, model.Work(
            name="alpha", tree="t0001", head=model.synthetic_commit(1),
            touched=("harness/farm/alpha.py",), dirty=False))
        world = model.step(world, model.WriteReceipt(
            name="alpha", acceptance_name="unit", exit=0, tree="t0001",
            complete=True))
        world = model.step(world, model.Integrate(name="alpha",
                                                  crash_after="mint"))
        # The token is live, but a run still owns it. I6 fires at the restart,
        # not here.
        self.assertEqual(invariants.check(world), [])


class ViolationTest(unittest.TestCase):
    def assert_fires(self, name: str, world: model.World) -> str:
        detail = invariants.INVARIANTS[name](world)
        self.assertIsNotNone(detail, msg=f"{name} did not fire")
        self.assertIn(name, [violated for violated, _ in invariants.check(world)])
        return detail or ""

    def test_i1_lane_without_a_registry_anchor(self):
        world = merged_world()
        lanes = dict(world.lanes)
        lanes["orphan"] = model.Lane(
            name="orphan", phase="open", anchor_sha="", contract_sha="",
            acceptance=(), tree="", head="", receipts=(), owned=(), touched=(),
            dirty=False)
        world = dataclasses.replace(
            world, lanes=lanes, refs=world.refs | {"lane/orphan"})
        self.assertIn("orphan", self.assert_fires("I1", world))

    def test_i1_is_reachable_through_a_restart_over_a_stray_ref(self):
        # lane_refs reads the ref store, which is a superset of the registry:
        # a branch under lane/ that nobody registered comes back anchorless.
        world = merged_world()
        world = dataclasses.replace(world, refs=world.refs | {"lane/stray"})
        world = model.step(world, model.Restart())
        self.assertIn("stray", self.assert_fires("I1", world))

    def test_i2_merge_without_covering_receipts(self):
        world = dataclasses.replace(
            model.initial(),
            journal=("merge commit=" + model.synthetic_commit(1) +
                     " lane=alpha via=bare first=yes gated=yes consumed=yes "
                     "receipts=absent",))
        self.assertIn("receipts=absent", self.assert_fires("I2", world))

    def test_i2_ignores_a_re_merge_of_something_main_already_has(self):
        world = dataclasses.replace(
            model.initial(),
            journal=("merge commit=" + model.synthetic_commit(1) +
                     " lane=alpha via=bare first=no gated=no consumed=no "
                     "receipts=absent",))
        self.assertIsNone(invariants.INVARIANTS["I2"](world))

    def test_i2_ignores_a_commit_that_belongs_to_no_lane(self):
        world = dataclasses.replace(
            model.initial(),
            journal=("merge commit=" + model.synthetic_commit(1) +
                     " lane=- via=bare first=yes gated=no consumed=no "
                     "receipts=-",))
        self.assertIsNone(invariants.INVARIANTS["I2"](world))

    def test_i3_lane_commit_merged_with_no_attestation_spent(self):
        world = dataclasses.replace(
            model.initial(),
            journal=("merge commit=" + model.synthetic_commit(1) +
                     " lane=alpha via=bare first=yes gated=no consumed=no "
                     "receipts=ok",))
        detail = self.assert_fires("I3", world)
        self.assertIn("no attestation consumed", detail)

    def test_i4_one_attestation_consumed_twice(self):
        commit = model.synthetic_commit(1)
        world = dataclasses.replace(model.initial(),
                                    consumed=(commit, commit))
        self.assertIn("twice", self.assert_fires("I4", world))

    def test_i4_passes_on_distinct_commits(self):
        world = dataclasses.replace(
            model.initial(),
            consumed=(model.synthetic_commit(1), model.synthetic_commit(2)))
        self.assertIsNone(invariants.INVARIANTS["I4"](world))

    def test_i5_lane_with_no_ref(self):
        world = merged_world()
        world = dataclasses.replace(world, refs=frozenset())
        self.assertIn("no ref in the ref store", self.assert_fires("I5", world))

    def test_i5_ref_with_no_lane(self):
        world = merged_world()
        world = dataclasses.replace(world, refs=world.refs | {"lane/ghost"})
        self.assertIn("has no lane", self.assert_fires("I5", world))

    def test_i5_survives_a_crash_and_restart(self):
        world = merged_world()
        world = model.step(world, model.Crash())
        world = model.step(world, model.Restart())
        self.assertIsNone(invariants.INVARIANTS["I5"](world))

    def test_i6_attestation_alive_with_no_run_in_flight(self):
        commit = model.synthetic_commit(1)
        world = dataclasses.replace(model.initial(), attest={commit: 0.0})
        detail = self.assert_fires("I6", world)
        self.assertIn("no integration run in flight", detail)

    def test_i6_fires_on_the_suspected_hole_in_integrate_main(self):
        # mint, then die before the merge, then restart. The plan names this
        # one in advance; if the simulator could not reach it, the simulator
        # would be the thing that is broken.
        world = model.initial()
        world = model.step(world, model.OpenLane(
            name="alpha", acceptance=("unit",), contract_sha="c0001",
            owned=OWNED))
        world = model.step(world, model.Work(
            name="alpha", tree="t0001", head=model.synthetic_commit(1),
            touched=("harness/farm/alpha.py",), dirty=False))
        world = model.step(world, model.WriteReceipt(
            name="alpha", acceptance_name="unit", exit=0, tree="t0001",
            complete=True))
        world = model.step(world, model.Integrate(name="alpha",
                                                  crash_after="mint"))
        world = model.step(world, model.Crash())
        world = model.step(world, model.Restart())
        self.assert_fires("I6", world)

    def test_i7_live_attestation_minted_in_the_future(self):
        commit = model.synthetic_commit(1)
        world = dataclasses.replace(model.initial(), attest={commit: 900.0},
                                    mint_clock=900.0, consume_clock=0.0)
        detail = self.assert_fires("I7", world)
        self.assertIn("never bites", detail)

    def test_i7_consume_accepted_with_more_than_a_ttl_of_skew(self):
        commit = model.synthetic_commit(1)
        world = dataclasses.replace(
            model.initial(),
            journal=(f"consume commit={commit} minted=900.0 now=0.0 ok=yes",))
        detail = self.assert_fires("I7", world)
        self.assertIn("in the future", detail)

    def test_i7_ignores_a_refused_consume(self):
        commit = model.synthetic_commit(1)
        world = dataclasses.replace(
            model.initial(),
            journal=(f"consume commit={commit} minted=900.0 now=0.0 ok=no",))
        self.assertIsNone(invariants.INVARIANTS["I7"](world))

    def test_i7_ignores_skew_smaller_than_the_ttl(self):
        commit = model.synthetic_commit(1)
        world = dataclasses.replace(
            model.initial(),
            journal=(f"consume commit={commit} minted=10.0 now=0.0 ok=yes",))
        self.assertIsNone(invariants.INVARIANTS["I7"](world))

    def test_i7_fires_on_the_suspected_hole_in_attest_consume(self):
        world = model.initial()
        world = model.step(world, model.OpenLane(
            name="alpha", acceptance=("unit",), contract_sha="c0001",
            owned=OWNED))
        world = model.step(world, model.Work(
            name="alpha", tree="t0001", head=model.synthetic_commit(1),
            touched=("harness/farm/alpha.py",), dirty=False))
        world = model.step(world, model.WriteReceipt(
            name="alpha", acceptance_name="unit", exit=0, tree="t0001",
            complete=True))
        world = model.step(world, model.AdvanceClock(mint_delta=100000.0,
                                                     consume_delta=0.0))
        world = model.step(world, model.Integrate(name="alpha",
                                                  crash_after=None))
        # The merge went through even though the recorded mint time is far in
        # the future of the consume clock: `now - minted` is negative, so the
        # ttl comparison can never be true.
        self.assertEqual(world.merged, (model.synthetic_commit(1),))
        self.assert_fires("I7", world)


class CheckTest(unittest.TestCase):
    def test_check_returns_every_violation_not_only_the_first(self):
        commit = model.synthetic_commit(1)
        world = dataclasses.replace(
            model.initial(),
            attest={commit: 900.0},
            consumed=(commit, commit),
            journal=("merge commit=" + commit +
                     " lane=alpha via=bare first=yes gated=no consumed=no "
                     "receipts=absent",))
        names = [name for name, _ in invariants.check(world)]
        self.assertEqual(names, ["I2", "I3", "I4", "I6", "I7"])

    def test_check_is_ordered_and_returns_pairs(self):
        world = dataclasses.replace(model.initial(),
                                    attest={model.synthetic_commit(1): 0.0})
        result = invariants.check(world)
        self.assertEqual(len(result), 1)
        name, detail = result[0]
        self.assertEqual(name, "I6")
        self.assertIsInstance(detail, str)

    def test_all_seven_ids_are_present(self):
        self.assertEqual(sorted(invariants.INVARIANTS),
                         ["I1", "I2", "I3", "I4", "I5", "I6", "I7"])


if __name__ == "__main__":
    unittest.main()
