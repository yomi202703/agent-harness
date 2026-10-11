#!/usr/bin/env python3
"""The pure core: the state machine, and the seed -> events generator.

Two things are load-bearing here and everything else is detail. One, the
generator is reproducible ── a counterexample the runner reports as "seed 34"
is worthless if seed 34 means something different tomorrow. Two, each of
integrate.py's six checks stops a merge on its own, because a check that only
fires alongside another check is not a check.
"""
from __future__ import annotations

import ast
import dataclasses
import re
import unittest
from pathlib import Path

from harness.farm.sim import faults, model

OWNED = ("harness/farm/**", "tests/**")
ROOT = Path(__file__).resolve().parent.parent


def healthy(head: str | None = None) -> model.World:
    """A lane that passes all six checks, one step short of integrating."""
    world = model.initial()
    world = model.step(world, model.OpenLane(
        name="alpha", acceptance=("unit",), contract_sha="c0001", owned=OWNED))
    world = model.step(world, model.Work(
        name="alpha", tree="t0001", head=head or model.synthetic_commit(1),
        touched=("harness/farm/alpha.py",), dirty=False))
    world = model.step(world, model.WriteReceipt(
        name="alpha", acceptance_name="unit", exit=0, tree="t0001",
        complete=True))
    return world


def lane_of(world: model.World, name: str = "alpha") -> model.Lane:
    return world.lanes[name]


class GeneratorTest(unittest.TestCase):
    def test_same_seed_same_sequence(self):
        for seed in (0, 1, 7, 34, 1009):
            with self.subTest(seed=seed):
                self.assertEqual(faults.events(seed), faults.events(seed))

    def test_seeds_differ(self):
        sequences = {tuple(map(repr, faults.events(seed))) for seed in range(20)}
        self.assertGreater(len(sequences), 1)

    def test_length_is_the_requested_step_count(self):
        for steps in (1, 5, 40, 90):
            with self.subTest(steps=steps):
                self.assertEqual(len(faults.events(3, steps=steps)), steps)

    def test_step_never_raises_on_generated_events(self):
        for seed in range(120):
            world = model.initial()
            for index, event in enumerate(faults.events(seed)):
                with self.subTest(seed=seed, index=index):
                    world = model.step(world, event)
            self.assertIsInstance(world, model.World)

    def test_at_most_two_lanes(self):
        for seed in range(120):
            world = model.initial()
            for event in faults.events(seed):
                world = model.step(world, event)
                self.assertLessEqual(len(world.lanes), 2, msg=f"seed {seed}")

    def test_every_fault_kind_is_reachable_somewhere_in_the_seed_space(self):
        # The plan asks for reachability across the seed space, not for one
        # seed carrying all five. A kind that no seed produces is a fault the
        # simulator can never find.
        kinds = {
            "process death": lambda e: isinstance(e, model.Crash),
            "half-written receipt":
                lambda e: isinstance(e, model.WriteReceipt) and not e.complete,
            "contract rewritten": lambda e: isinstance(e, model.RewriteContract),
            "crash between mint and merge":
                lambda e: isinstance(e, model.Integrate)
                and e.crash_after == "mint",
            "clock skew": lambda e: isinstance(e, model.AdvanceClock)
                and e.mint_delta != e.consume_delta,
        }
        seen = {name: False for name in kinds}
        for seed in range(120):
            for event in faults.events(seed):
                for name, predicate in kinds.items():
                    if not seen[name] and predicate(event):
                        seen[name] = True
        missing = sorted(name for name, hit in seen.items() if not hit)
        self.assertEqual(missing, [], msg=f"unreachable fault kinds: {missing}")

    def test_two_lanes_open_with_one_merged_is_reachable(self):
        # d-ah-20260805-012 (superseded by d-ah-20260805-013) left this path unverified: lane A's attestation is
        # live while lane B exists. The generator has to be able to reach it.
        for seed in range(200):
            world = model.initial()
            for event in faults.events(seed):
                world = model.step(world, event)
                if len(world.lanes) == 2 and world.merged:
                    return
        self.fail("no seed under 200 opened two lanes and merged one")


class PurityTest(unittest.TestCase):
    def test_world_is_frozen(self):
        world = model.initial()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            world.merged = ("x",)

    def test_lane_and_receipt_are_frozen(self):
        lane = lane_of(healthy())
        with self.assertRaises(dataclasses.FrozenInstanceError):
            lane.dirty = True
        receipt = lane.receipts[0]
        with self.assertRaises(dataclasses.FrozenInstanceError):
            receipt.exit = 1

    def test_step_does_not_mutate_its_input(self):
        before = healthy()
        snapshot = (dict(before.lanes), set(before.refs), dict(before.attest),
                    before.merged, before.consumed, before.journal,
                    before.mint_clock, before.consume_clock, before.in_flight)
        after = model.step(before, model.Integrate(name="alpha",
                                                   crash_after=None))
        self.assertIsNot(after, before)
        self.assertEqual(
            (dict(before.lanes), set(before.refs), dict(before.attest),
             before.merged, before.consumed, before.journal,
             before.mint_clock, before.consume_clock, before.in_flight),
            snapshot)
        self.assertEqual(after.merged, (lane_of(before).head,))

    def test_step_does_not_mutate_across_a_whole_generated_run(self):
        worlds = [model.initial()]
        for event in faults.events(13):
            worlds.append(model.step(worlds[-1], event))
        # Every intermediate World is still exactly as long as it was: a
        # journal appended in place would have grown all of them.
        for index in range(len(worlds) - 1):
            self.assertLessEqual(len(worlds[index].journal),
                                 len(worlds[index + 1].journal))
        self.assertEqual(len(worlds[0].journal), 0)


class ProvenanceTest(unittest.TestCase):
    """The sim says where each copied rule comes from. A line number drifts
    the moment the original is edited; a symbol name either still resolves or
    this test names the one that does not.

    Each file is scanned as one text, not line by line, so a reference that
    wraps (`model` / `.py:56`, or `integrate.` / `land`) across a line break,
    its indentation and a leading `#` is still seen, and is reported at the
    line it starts on."""

    FARM_MODULES = ("integrate", "receipts", "scope", "fixgate", "attest",
                    "hookcheck", "registry", "contract")
    SIM_MODULES = ("model", "differential", "faults", "invariants", "runner")

    # A line break, the next line's indentation and an optional comment marker.
    BREAK = r"[ \t]*\n[ \t]*(?:#[ \t]*)?"

    def _files(self) -> list[Path]:
        return (sorted((ROOT / "harness" / "farm" / "sim").glob("*.py"))
                + sorted((ROOT / "tests").glob("test_farm_sim_*.py")))

    def _source(self, module: str) -> Path:
        if module in self.SIM_MODULES:
            return ROOT / "harness" / "farm" / "sim" / f"{module}.py"
        return ROOT / "harness" / "farm" / f"{module}.py"

    def _top_level_names(self, module: str) -> set[str]:
        tree = ast.parse(self._source(module).read_text(encoding="utf-8"))
        names: set[str] = set()
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Assign):
                names.update(t.id for t in node.targets
                             if isinstance(t, ast.Name))
            elif (isinstance(node, ast.AnnAssign)
                  and isinstance(node.target, ast.Name)):
                names.add(node.target.id)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update((a.asname or a.name).split(".")[0]
                             for a in node.names)
        return names

    def line_references(self, text: str) -> list[tuple[int, str]]:
        b = self.BREAK
        line_ref = re.compile(
            rf"\b[a-z_]+(?:{b})?\.(?:{b})?(?:py|sh)(?:{b})?:(?:{b})?\d+")
        return [(text.count("\n", 0, m.start()) + 1,
                 re.sub(b, "", m.group()))
                for m in line_ref.finditer(text)]

    def missing_symbols(self, text: str,
                        names: dict[str, set[str]]) -> list[tuple[int, str]]:
        b = self.BREAK
        ref = re.compile(r"\b(%s)(\.|%s\.|\.%s)([A-Za-z_]\w*)(\s?)"
                         % ("|".join(names), b, b))
        missing = []
        for m in ref.finditer(text):
            module, joint, symbol, after = m.groups()
            if symbol in ("py", "sh") or symbol in names[module]:
                continue
            # A break after the dot is also where a sentence ending in a
            # module's name ("... the model.") meets the next one, which
            # starts with a capitalised word or another module's reference.
            if joint.startswith(".") and joint != "." and (
                    symbol in names
                    or (symbol[0].isupper() and symbol[1:].islower()
                        and after)):
                continue
            missing.append((text.count("\n", 0, m.start()) + 1,
                            f"{module}.{symbol}"))
        return missing

    def _names(self) -> dict[str, set[str]]:
        return {m: self._top_level_names(m)
                for m in self.FARM_MODULES + self.SIM_MODULES}

    def test_no_line_number_references(self):
        found = [f"{path.relative_to(ROOT)}:{number}: {hit}"
                 for path in self._files()
                 for number, hit in self.line_references(
                     path.read_text(encoding="utf-8"))]
        self.assertEqual(found, [])

    def test_every_named_symbol_exists(self):
        names = self._names()
        missing = [f"{path.relative_to(ROOT)}:{number}: {hit}"
                   for path in self._files()
                   for number, hit in self.missing_symbols(
                       path.read_text(encoding="utf-8"), names)]
        self.assertEqual(missing, [])

    # The fixtures below write "@" for "." so that this file, which the scan
    # itself reads, does not hold the stale references they plant.
    def test_wrapped_references_are_caught(self):
        names = self._names()
        text = ("x = 1\n"
                "    # the shape the model describes (model\n"
                "    # @py:56), and integrate@py:\n"
                "    # 105 too\n"
                '    """see integrate@\n'
                "    nosuch and model\n"
                "    @vanished, and fixgate@\n"
                '    # gone_too"""\n').replace("@", ".")
        self.assertEqual(
            self.line_references(text),
            [(2, "model@py:56".replace("@", ".")),
             (3, "integrate@py:105".replace("@", "."))])
        self.assertEqual(
            self.missing_symbols(text, names),
            [(5, "integrate@nosuch".replace("@", ".")),
             (6, "model@vanished".replace("@", ".")),
             (7, "fixgate@gone_too".replace("@", "."))])

    def test_ordinary_prose_does_not_trip_it(self):
        names = self._names()
        text = ("# A receipt names the contract@ The lane is the model@\n"
                "# The model@ Then the runner@\n"
                "# Then integrate@land runs, as the model@\n"
                "# integrate@gather_issues says, and model@Lane is frozen@\n"
                '"""Each model@py file, see differential@py\'s stub and\n'
                "integrate@sh, at model@step and\n"
                'faults@events@"""\n').replace("@", ".")
        self.assertEqual(self.line_references(text), [])
        self.assertEqual(self.missing_symbols(text, names), [])


class ChecksTest(unittest.TestCase):
    """integrate.gather_issues, one check at a time."""

    def test_healthy_lane_has_no_issues_and_merges(self):
        world = healthy()
        self.assertEqual(model.gather_issues(lane_of(world)), [])
        after = model.step(world, model.Integrate(name="alpha",
                                                  crash_after=None))
        self.assertEqual(after.merged, (lane_of(world).head,))
        self.assertEqual(after.consumed, (lane_of(world).head,))
        self.assertEqual(dict(after.attest), {})

    def _assert_only(self, world: model.World, letter: str) -> list[str]:
        issues = model.gather_issues(lane_of(world))
        self.assertTrue(issues, msg=f"check ({letter}) did not fire")
        for issue in issues:
            self.assertTrue(issue.startswith(f"({letter})"),
                            msg=f"unexpected issue alongside ({letter}): {issue}")
        after = model.step(world, model.Integrate(name="alpha",
                                                  crash_after=None))
        self.assertEqual(after.merged, (), msg=f"({letter}) did not stop the merge")
        self.assertEqual(dict(after.attest), {},
                         msg=f"({letter}) minted an attestation anyway")
        return issues

    def test_a_dirty_worktree_alone_blocks(self):
        world = healthy()
        world = model.step(world, model.Work(
            name="alpha", tree="t0001", head=lane_of(world).head,
            touched=("harness/farm/alpha.py",), dirty=True))
        self._assert_only(world, "a")

    def test_b_rewritten_contract_alone_blocks(self):
        world = healthy()
        world = model.step(world, model.RewriteContract(name="alpha",
                                                        new_sha="c9999"))
        self._assert_only(world, "b")

    def test_c_path_outside_owned_alone_blocks(self):
        world = healthy()
        world = model.step(world, model.Work(
            name="alpha", tree="t0001", head=lane_of(world).head,
            touched=("docs/notes.md",), dirty=False))
        issues = self._assert_only(world, "c")
        self.assertIn("outside owned_paths", issues[0])

    def test_d_failing_receipt_alone_blocks(self):
        world = healthy()
        world = model.step(world, model.WriteReceipt(
            name="alpha", acceptance_name="unit", exit=1, tree="t0001",
            complete=True))
        issues = self._assert_only(world, "d")
        self.assertIn("exit 1", issues[0])

    def test_d_half_written_receipt_alone_blocks(self):
        world = healthy()
        world = model.step(world, model.WriteReceipt(
            name="alpha", acceptance_name="unit", exit=0, tree="t0001",
            complete=False))
        issues = self._assert_only(world, "d")
        self.assertIn("not json", issues[0])

    def test_d_missing_receipt_alone_blocks(self):
        world = model.initial()
        world = model.step(world, model.OpenLane(
            name="alpha", acceptance=("unit",), contract_sha="c0001",
            owned=OWNED))
        world = model.step(world, model.Work(
            name="alpha", tree="t0001", head=model.synthetic_commit(1),
            touched=("harness/farm/alpha.py",), dirty=False))
        issues = self._assert_only(world, "d")
        self.assertIn("no receipt", issues[0])

    def test_d_receipt_certifying_another_tree_alone_blocks(self):
        world = healthy()
        world = model.step(world, model.WriteReceipt(
            name="alpha", acceptance_name="unit", exit=0, tree="t0002",
            complete=True))
        issues = self._assert_only(world, "d")
        self.assertIn("does not certify", issues[0])

    def test_d_argv_mismatch_blocks(self):
        # Only reachable by hand: WriteReceipt has no argv field, so the
        # generator always writes the contract's own command.
        world = healthy()
        lane = lane_of(world)
        wrong = dataclasses.replace(lane.receipts[0], argv=("run", "something"))
        world = dataclasses.replace(
            world, lanes={"alpha": dataclasses.replace(lane, receipts=(wrong,))})
        issues = self._assert_only(world, "d")
        self.assertIn("is not the contract's", issues[0])

    def test_e_short_head_alone_blocks(self):
        world = healthy(head="abc1234")
        issues = self._assert_only(world, "e")
        self.assertIn("not a commit object id", issues[0])

    def test_e_returns_early_and_hides_the_later_checks(self):
        # integrate.gather_issues returns at (e) instead of appending, so (c), (d) and (f)
        # are never evaluated for a head that is not a commit id. The model
        # copies that, including the part that looks like a bug.
        world = model.initial()
        world = model.step(world, model.OpenLane(
            name="alpha", acceptance=("unit",), contract_sha="c0001",
            owned=("harness/farm/**",)))
        world = model.step(world, model.Work(
            name="alpha", tree="t0001", head="abc1234",
            touched=("docs/notes.md",), dirty=False))
        issues = model.gather_issues(lane_of(world))
        self.assertEqual(len(issues), 1)
        self.assertTrue(issues[0].startswith("(e)"))

    def test_f_fix_commit_without_a_test_change_alone_blocks(self):
        world = healthy(head=model.synthetic_commit(2, fix=True))
        issues = self._assert_only(world, "f")
        self.assertIn("no test file change", issues[0])

    def test_f_passes_when_the_fix_touches_a_test(self):
        world = model.initial()
        world = model.step(world, model.OpenLane(
            name="alpha", acceptance=("unit",), contract_sha="c0001",
            owned=OWNED))
        world = model.step(world, model.Work(
            name="alpha", tree="t0001",
            head=model.synthetic_commit(2, fix=True),
            touched=("harness/farm/alpha.py", "tests/test_alpha.py"),
            dirty=False))
        world = model.step(world, model.WriteReceipt(
            name="alpha", acceptance_name="unit", exit=0, tree="t0001",
            complete=True))
        self.assertEqual(model.gather_issues(lane_of(world)), [])

    def test_every_failing_check_is_reported_not_just_the_first(self):
        world = healthy(head=model.synthetic_commit(3, fix=True))
        world = model.step(world, model.RewriteContract(name="alpha",
                                                        new_sha="c9999"))
        world = model.step(world, model.Work(
            name="alpha", tree="t0001",
            head=model.synthetic_commit(3, fix=True),
            touched=("docs/notes.md",), dirty=True))
        world = model.step(world, model.WriteReceipt(
            name="alpha", acceptance_name="unit", exit=1, tree="t0001",
            complete=True))
        letters = {issue[1] for issue in model.gather_issues(lane_of(world))}
        self.assertEqual(letters, {"a", "b", "c", "d", "f"})


class TransitionTest(unittest.TestCase):
    def test_a_second_open_of_one_name_is_refused(self):
        world = healthy()
        after = model.step(world, model.OpenLane(
            name="alpha", acceptance=("unit",), contract_sha="c0002",
            owned=OWNED))
        self.assertEqual(lane_of(after).anchor_sha, "c0001")
        self.assertTrue(any("already registered" in line
                            for line in after.journal))

    def test_events_for_an_unknown_lane_are_journal_lines_not_exceptions(self):
        world = model.initial()
        for event in (model.Work(name="ghost", tree="t", head="h",
                                 touched=(), dirty=False),
                      model.WriteReceipt(name="ghost", acceptance_name="unit",
                                         exit=0, tree="t", complete=True),
                      model.RewriteContract(name="ghost", new_sha="c"),
                      model.Integrate(name="ghost", crash_after=None)):
            world = model.step(world, event)
        self.assertEqual(world.lanes, {})
        self.assertEqual(world.merged, ())

    def test_bare_merge_of_lane_work_without_an_attestation_is_refused(self):
        world = healthy()
        after = model.step(world, model.BareMerge(commit=lane_of(world).head))
        self.assertEqual(after.merged, ())
        self.assertTrue(any(line.startswith("merge-refused")
                            for line in after.journal))

    def test_bare_merge_of_a_commit_on_no_lane_is_ungated(self):
        # hookcheck._is_lane_work only gates what it recognises as lane work. A commit
        # that is nobody's lane head is not lane work, so it merges. The model
        # copies that rather than tightening it.
        world = healthy()
        stray = model.synthetic_commit(99)
        after = model.step(world, model.BareMerge(commit=stray))
        self.assertEqual(after.merged, (stray,))
        self.assertTrue(any("gated=no" in line for line in after.journal))

    def test_crash_after_mint_leaves_the_attestation_behind(self):
        world = healthy()
        after = model.step(world, model.Integrate(name="alpha",
                                                  crash_after="mint"))
        self.assertEqual(after.in_flight, "minted")
        self.assertEqual(sorted(after.attest), [lane_of(world).head])
        self.assertEqual(after.merged, ())

    def test_restart_rebuilds_the_lane_set_from_the_refs_and_keeps_attest(self):
        world = healthy()
        world = model.step(world, model.Integrate(name="alpha",
                                                  crash_after="mint"))
        world = model.step(world, model.Crash())
        after = model.step(world, model.Restart())
        self.assertEqual(sorted(after.lanes), ["alpha"])
        self.assertEqual(lane_of(after).receipts, ())
        self.assertFalse(lane_of(after).dirty)
        self.assertIsNone(after.in_flight)
        # The attestation is a file under _dev/farm/attest: a restart does not
        # touch it. This is the state I6 is looking for.
        self.assertEqual(sorted(after.attest), [lane_of(world).head])

    def test_the_orphan_attestation_lets_a_bare_merge_through(self):
        # The suspected hole in integrate.main: mint, then merge. Die in
        # between and the token outlives the run that earned it.
        world = healthy()
        head = lane_of(world).head
        world = model.step(world, model.Integrate(name="alpha",
                                                  crash_after="mint"))
        world = model.step(world, model.Crash())
        world = model.step(world, model.Restart())
        after = model.step(world, model.BareMerge(commit=head))
        self.assertEqual(after.merged, (head,))
        self.assertEqual(after.consumed, (head,))

    def test_a_stale_attestation_is_refused(self):
        world = healthy()
        world = model.step(world, model.Integrate(name="alpha",
                                                  crash_after="mint"))
        world = model.step(world, model.Restart())
        world = model.step(world, model.AdvanceClock(
            mint_delta=0.0, consume_delta=model.TTL_SECONDS + 1))
        after = model.step(world, model.BareMerge(commit=lane_of(world).head))
        self.assertEqual(after.merged, ())
        self.assertTrue(any("stale" in line for line in after.journal))

    def test_a_future_minted_attestation_never_goes_stale(self):
        # attest.consume subtracts, and the subtraction goes negative when the
        # minting clock ran ahead. Copied, not repaired.
        world = healthy()
        head = lane_of(world).head
        world = model.step(world, model.AdvanceClock(mint_delta=100000.0,
                                                     consume_delta=0.0))
        world = model.step(world, model.Integrate(name="alpha",
                                                  crash_after="mint"))
        world = model.step(world, model.Restart())
        world = model.step(world, model.AdvanceClock(
            mint_delta=0.0, consume_delta=99999.0))
        after = model.step(world, model.BareMerge(commit=head))
        self.assertEqual(after.merged, (head,),
                         msg="the model repaired the TTL hole; it must not")

    def test_re_merging_a_commit_main_already_has_is_a_no_op(self):
        world = healthy()
        head = lane_of(world).head
        world = model.step(world, model.Integrate(name="alpha",
                                                  crash_after=None))
        after = model.step(world, model.BareMerge(commit=head))
        self.assertEqual(after.merged, (head,))
        self.assertTrue(any("first=no" in line for line in after.journal))

    def test_re_integrating_a_landed_head_lands_and_mints_nothing(self):
        world = healthy()
        world = model.step(world, model.Integrate(name="alpha",
                                                  crash_after=None))
        after = model.step(world, model.Integrate(name="alpha",
                                                  crash_after=None))
        self.assertEqual(after.merged, world.merged)
        self.assertEqual(after.main, world.main)
        self.assertEqual(dict(after.attest), {})
        self.assertTrue(after.journal[-1].startswith("landed lane=alpha"))
        self.assertEqual(model.check_only(after, "alpha"), 0)

    def test_clocks_move_independently(self):
        world = model.step(model.initial(),
                           model.AdvanceClock(mint_delta=7.0,
                                              consume_delta=2.0))
        self.assertEqual(world.mint_clock, 7.0)
        self.assertEqual(world.consume_clock, 2.0)


def two_ready_lanes(alpha=("breaks-unit/alpha.txt",),
                    beta=("breaks-unit/beta.txt",)) -> model.World:
    """Two lanes cut from one main, each ready on its own tree."""
    owned = OWNED + ("breaks-unit/**",)
    world = model.initial()
    for name in ("alpha", "beta"):
        world = model.step(world, model.OpenLane(
            name=name, acceptance=("unit",), contract_sha=f"c-{name}",
            owned=owned))
    for index, (name, touched) in enumerate((("alpha", alpha),
                                             ("beta", beta)), start=1):
        world = model.step(world, model.Work(
            name=name, tree=f"t{index:04d}", head=model.synthetic_commit(index),
            touched=touched, dirty=False))
        world = model.step(world, model.WriteReceipt(
            name=name, acceptance_name="unit", exit=0, tree=f"t{index:04d}",
            complete=True))
    return world


class LandingTest(unittest.TestCase):
    """Ready is relative to a main sha (d-ah-20261006-162028)."""

    def test_opening_a_second_lane_moves_main_under_the_first(self):
        world = two_ready_lanes()
        self.assertEqual(model.check_only(world, "alpha"), 3)
        self.assertEqual(model.check_only(world, "beta"), 0)

    def test_landing_names_the_ready_lane_it_left_stale(self):
        world = two_ready_lanes(beta=("harness/farm/beta.py",))
        world = model.step(world, model.Integrate(name="beta", crash_after=None))
        self.assertEqual(world.merged, (lane_of(world, "beta").head,))
        self.assertIn(f"stale lane=alpha main={world.main}", world.journal)
        self.assertEqual(model.check_only(world, "alpha"), 3)

    def test_a_stale_lane_whose_candidate_is_red_is_refused(self):
        """Each lane is green on its own tree; the merge of the two is red."""
        world = two_ready_lanes()
        world = model.step(world, model.Integrate(name="beta", crash_after=None))
        main = world.main
        after = model.step(world, model.Integrate(name="alpha",
                                                  crash_after=None))
        self.assertEqual(after.merged, world.merged)
        self.assertEqual(after.main, main)
        self.assertEqual(dict(after.attest), {})
        self.assertIn("stale=yes result=red failed=unit", after.journal[-1])

    def test_a_stale_lane_whose_candidate_is_green_lands(self):
        world = two_ready_lanes(alpha=("harness/farm/alpha.py",))
        world = model.step(world, model.Integrate(name="beta", crash_after=None))
        after = model.step(world, model.Integrate(name="alpha",
                                                  crash_after=None))
        alpha = lane_of(after, "alpha").head
        self.assertEqual(after.merged[-1], alpha)
        self.assertEqual(after.main, world.main + 1)
        self.assertTrue(any("stale=yes result=green" in line
                            for line in after.journal))
        self.assertEqual(dict(after.main_tree)["harness/farm/alpha.py"], alpha)

    def test_a_conflicting_candidate_is_refused_and_mints_nothing(self):
        both = ("harness/farm/alpha.py",)
        world = two_ready_lanes(alpha=both, beta=both)
        world = model.step(world, model.Integrate(name="beta", crash_after=None))
        after = model.step(world, model.Integrate(name="alpha",
                                                  crash_after=None))
        self.assertEqual(after.merged, world.merged)
        self.assertEqual(dict(after.attest), {})
        self.assertIn("result=conflict", after.journal[-1])

    def test_one_breaking_path_alone_is_green(self):
        self.assertEqual(model.acceptance_exit("unit", ["breaks-unit/a"]), 0)
        self.assertEqual(model.acceptance_exit(
            "unit", ["breaks-unit/a", "breaks-unit/b"]), 1)
        self.assertEqual(model.acceptance_exit(
            "lint", ["breaks-unit/a", "breaks-unit/b"]), 0)


if __name__ == "__main__":
    unittest.main()
