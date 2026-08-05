#!/usr/bin/env python3
"""The runner: shrink what breaks, and write it up so it can be re-run.

Two of these tests are about the issue body rather than the search, because the
body is the only part of this that leaves the machine. A counterexample whose
seed is missing cannot be reproduced by whoever reads it, and a body that
silently omits the differential section reads exactly like a body whose replay
agreed. Both are checked here, including the case where the seed was drawn at
random and exists nowhere else.

Sequences are hand-built where the property is about the runner, and generated
where the property is about the runner meeting `faults.events`. The generated
half looks the seed up rather than hard-coding one: `faults.py` is free to
change which seeds break, and a test that pins one would be asserting something
about the generator while claiming to be about the runner.
"""
from __future__ import annotations

import contextlib
import io
import random
import re
import tempfile
import unittest
from pathlib import Path

from harness.farm.sim import faults, invariants, model, runner

OWNED = ("harness/farm/**", "tests/**")
SEED_SPACE = range(1, 400)


def orphan_attestation_sequence() -> list:
    """A lane that passes its gates, mints, and dies before merging: I6."""
    return [
        model.OpenLane(name="alpha", acceptance=("unit",),
                       contract_sha="c0001", owned=OWNED),
        model.Work(name="alpha", tree="t0001", head=model.synthetic_commit(1),
                   touched=("harness/farm/alpha.py",), dirty=False),
        model.WriteReceipt(name="alpha", acceptance_name="unit", exit=0,
                           tree="t0001", complete=True),
        model.Integrate(name="alpha", crash_after="mint"),
        model.Crash(),
        model.Restart(),
    ]


def clean_sequence() -> list:
    """The same lane, integrated all the way. Nothing to report."""
    return [
        model.OpenLane(name="alpha", acceptance=("unit",),
                       contract_sha="c0001", owned=OWNED),
        model.Work(name="alpha", tree="t0001", head=model.synthetic_commit(1),
                   touched=("harness/farm/alpha.py",), dirty=False),
        model.WriteReceipt(name="alpha", acceptance_name="unit", exit=0,
                           tree="t0001", complete=True),
        model.Integrate(name="alpha", crash_after=None),
    ]


def _find_seeds() -> tuple[int, int]:
    """(a seed that breaks something, a seed that does not), looked up once."""
    broken = clean = None
    for seed in SEED_SPACE:
        found = runner.run_seed(seed)
        if found is None and clean is None:
            clean = seed
        elif found is not None and broken is None:
            broken = seed
        if broken is not None and clean is not None:
            return broken, clean
    raise AssertionError(
        f"no seed in {SEED_SPACE} produced both outcomes "
        f"(breaking={broken}, clean={clean}); the generator or the invariants "
        "changed and this file's assumptions with them")


BREAKING_SEED, CLEAN_SEED = _find_seeds()


class _FixedDraw:
    """Stands in for `random.Random()` so a drawn seed can be pinned."""

    def __init__(self, value: int) -> None:
        self.value = value

    def randrange(self, *_args, **_kwargs) -> int:
        return self.value


@contextlib.contextmanager
def drawing(value: int):
    """Pin what `random.Random()` draws, without touching `Random(seed)`.

    Only the unseeded construction is replaced: `faults.events` builds a
    `random.Random(seed)` inside the same call and must keep the real one, or
    the seed stops being the whole input and this stops testing anything.
    """
    original = random.Random

    def factory(*args, **kwargs):
        if args or kwargs:
            return original(*args, **kwargs)
        return _FixedDraw(value)

    random.Random = factory
    try:
        yield
    finally:
        random.Random = original


def run_main(argv: list[str]) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = runner.main(argv)
    return code, out.getvalue()


class MinimizeTest(unittest.TestCase):
    def test_padding_is_dropped_and_the_violation_survives(self):
        core = orphan_attestation_sequence()
        padding = [
            model.OpenLane(name="beta", acceptance=("unit",),
                           contract_sha="c0002", owned=OWNED),
            model.Work(name="beta", tree="t0002",
                       head=model.synthetic_commit(2),
                       touched=("harness/farm/beta.py",), dirty=False),
            model.AdvanceClock(mint_delta=0.0, consume_delta=30.0),
        ]
        noisy = padding[:1] + core[:2] + padding[1:2] + core[2:] + padding[2:]
        before = runner._first_violation(noisy)
        self.assertIsNotNone(before)

        smaller = runner.minimize(0, noisy)
        self.assertLess(len(smaller), len(noisy))
        after = runner._first_violation(smaller)
        self.assertIsNotNone(after)
        self.assertEqual(after[1], before[1])
        for event in smaller:
            self.assertIn(event, noisy)

    def test_a_clean_sequence_comes_back_unchanged(self):
        events = clean_sequence()
        self.assertIsNone(runner._first_violation(events))
        self.assertEqual(runner.minimize(0, events), events)

    def test_the_generated_counterexample_still_breaks_after_shrinking(self):
        events = faults.events(BREAKING_SEED)
        smaller = runner.minimize(BREAKING_SEED, events)
        self.assertLessEqual(len(smaller), len(events))
        found = runner._first_violation(smaller)
        self.assertIsNotNone(found)
        self.assertIn(found[1], invariants.INVARIANTS)


class RunSeedTest(unittest.TestCase):
    def test_a_clean_seed_produces_nothing(self):
        self.assertIsNone(runner.run_seed(CLEAN_SEED))

    def test_the_reported_detail_belongs_to_the_reported_sequence(self):
        ce = runner.run_seed(BREAKING_SEED)
        self.assertIsNotNone(ce)
        self.assertEqual(ce.seed, BREAKING_SEED)
        # The body prints `events` and claims `detail` at `step_index`. Walking
        # `events` has to produce exactly that, or the body is describing a run
        # the reader cannot get back.
        found = runner._first_violation(ce.events, ce.invariant)
        self.assertEqual(found, (ce.step_index, ce.invariant, ce.detail))

    def test_the_same_seed_gives_the_same_counterexample(self):
        first = runner.run_seed(BREAKING_SEED)
        second = runner.run_seed(BREAKING_SEED)
        self.assertEqual(first, second)


class IssueBodyTest(unittest.TestCase):
    def setUp(self):
        self.ce = runner.Counterexample(
            seed=4242, invariant="I6", detail="a token nobody spent",
            events=orphan_attestation_sequence(), step_index=5)

    def test_the_seed_and_the_reproduction_command_are_both_there(self):
        body = runner.issue_body(self.ce)
        self.assertIn("- seed: `4242`", body)
        self.assertIn("python3 -m harness.farm.sim.runner --seed 4242", body)
        self.assertIn("I6", body)
        self.assertIn("a token nobody spent", body)

    def test_the_breaking_step_is_marked_once(self):
        body = runner.issue_body(self.ce)
        self.assertEqual(body.count("<-- breaks here"), 1)
        marked = [line for line in body.splitlines()
                  if "<-- breaks here" in line]
        self.assertTrue(marked[0].lstrip().startswith("5 "))

    def test_no_replay_is_stated_in_words_not_by_omission(self):
        body = runner.issue_body(self.ce)
        self.assertIn("## differential replay", body)
        self.assertIn("差分再演していない", body)

    def test_a_replay_verdict_replaces_the_disclaimer(self):
        body = runner.issue_body(self.ce, "reproduced: it did the same thing")
        self.assertIn("reproduced: it did the same thing", body)
        self.assertNotIn("差分再演していない", body)


class MainTest(unittest.TestCase):
    def test_a_clean_run_exits_zero_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "issue.md"
            code, printed = run_main(["--seed", str(CLEAN_SEED), "--random", "0",
                                      "--issue-out", str(out)])
            self.assertEqual(code, 0)
            self.assertFalse(out.exists())
        self.assertIn(f"seed {CLEAN_SEED}: ok", printed)

    def test_a_counterexample_exits_one_and_writes_the_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "issue.md"
            code, _ = run_main(["--seed", str(BREAKING_SEED), "--random", "0",
                                "--issue-out", str(out)])
            self.assertEqual(code, 1)
            body = out.read_text(encoding="utf-8")
        self.assertIn(f"- seed: `{BREAKING_SEED}`", body)
        self.assertIn(
            f"python3 -m harness.farm.sim.runner --seed {BREAKING_SEED}", body)
        self.assertIn("差分再演していない", body)

    def test_a_drawn_seed_is_printed_and_carried_into_the_body(self):
        # The seed of a random run exists nowhere but this output. If it is not
        # in the body, the finding cannot be reproduced by anyone.
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "issue.md"
            with drawing(BREAKING_SEED):
                code, printed = run_main(
                    ["--seed", str(CLEAN_SEED), "--random", "1",
                     "--issue-out", str(out)])
            self.assertEqual(code, 1)
            body = out.read_text(encoding="utf-8")
        self.assertIn(f"random seed drawn: {BREAKING_SEED}", printed)
        self.assertIn(f"- seed: `{BREAKING_SEED}`", body)

    def test_the_drawn_seed_is_printed_before_the_run_that_may_die(self):
        with drawing(CLEAN_SEED):
            _, printed = run_main(["--seed", str(CLEAN_SEED), "--random", "1"])
        lines = printed.splitlines()
        drawn = [i for i, line in enumerate(lines)
                 if line.startswith("random seed drawn:")]
        results = [i for i, line in enumerate(lines)
                   if re.match(r"\Aseed \d+: ", line)]
        self.assertTrue(drawn and results)
        self.assertLess(drawn[0], results[0])

    def test_the_default_seed_list_is_the_one_the_docstring_pins(self):
        self.assertEqual(runner.DEFAULT_SEEDS, (1, 2, 3, 5, 8, 13, 21, 34, 55, 89))


if __name__ == "__main__":
    unittest.main()
