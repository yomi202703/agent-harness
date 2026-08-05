#!/usr/bin/env python3
"""Run seeds through the lane model, shrink what breaks, write it up.

    python3 -m harness.farm.sim.runner
    python3 -m harness.farm.sim.runner --seed 8 --repo . --issue-out /tmp/i.md

exit 0 = every seed passed. exit 1 = at least one counterexample.

Two things this module exists to guarantee, both easy to lose:

  The seed is in the issue body, always. A counterexample nobody can re-run is
  a rumour, and the whole point of driving the model from `random.Random(seed)`
  is that the seed is the entire input. The random seeds are drawn from an
  unseeded `random.Random()` and are printed the moment they are drawn, so a
  crash mid-run still leaves the reader something to type.

  When differential replay did not run, the body says so in as many words. A
  body that simply omits the section reads exactly like a body whose replay
  agreed, and those are opposite findings.

The fixed seed list is `1, 2, 3, 5, 8, 13, 21, 34, 55, 89`. There is no reason
behind those numbers ── they are Fibonacci because something had to be typed.
Being fixed is the requirement: a regression run has to cover the same ground
as the run before it, and only a hard-coded list does that. Coverage of new
ground is the `--random` half's job, not this list's.

Real I/O here is exactly two things: writing `--issue-out`, and calling
`differential.replay`. Everything else in this package is pure by design and
`differential.py` is the one file allowed to touch a disk.
"""
from __future__ import annotations

import argparse
import random
import sys
from dataclasses import dataclass
from pathlib import Path

from . import differential, faults, invariants, model

# Fixed on purpose, arbitrary by admission. See the module docstring.
DEFAULT_SEEDS = (1, 2, 3, 5, 8, 13, 21, 34, 55, 89)
REPRO = "python3 -m harness.farm.sim.runner --seed {seed}"
NO_REPLAY = ("差分再演していない (no differential replay was run): --repo was "
             "not given, so nothing here has been checked against the real "
             "integrate.py / attest.py / hookcheck.py. This is a claim about "
             "the model only.")


@dataclass(frozen=True)
class Counterexample:
    seed: int
    invariant: str
    detail: str
    events: list        # after minimization
    step_index: int     # index into `events` of the step that broke it


def _first_violation(events: list, invariant: str | None = None
                     ) -> tuple[int, str, str] | None:
    """Walk the events, stopping at the first violation.

    Returns (index, invariant id, detail) for the event whose application first
    produced a violation, or None if the whole sequence stays clean. With
    `invariant` given, only that one counts ── which is the predicate the
    minimizer needs.
    """
    world = model.initial()
    for index, event in enumerate(events):
        world = model.step(world, event)
        for name, detail in invariants.check(world):
            if invariant is None or name == invariant:
                return index, name, detail
    return None


def minimize(seed: int, events: list) -> list:
    """Drop events for as long as the same invariant keeps breaking.

    Plain delta debugging at granularity one: repeatedly try the sequence
    without each event, keep every removal that still breaks the invariant the
    full sequence broke. `step` is pure and does no I/O, so a few thousand
    replays cost nothing and there is no reason to be clever about it.

    The predicate is "the same invariant id still breaks". The detail string is
    deliberately not part of it: details name commits and lanes, so a shorter
    sequence that breaks I3 for the same reason often words it differently, and
    holding the wording fixed only stops the shrink. Callers must re-read the
    detail off the minimized sequence rather than carrying the old one over ──
    `run_seed` does. An issue body showing a detail that its own event list
    does not produce is worse than no minimization at all.

    `seed` is not consulted: with `step` pure, the event list is the entire
    input. It stays in the signature because it names the run this list came
    from, and every caller has it to hand.
    """
    found = _first_violation(events)
    if found is None:
        return list(events)
    target = found[1]

    current = list(events[:found[0] + 1])
    changed = True
    while changed:
        changed = False
        index = 0
        while index < len(current):
            candidate = current[:index] + current[index + 1:]
            if _first_violation(candidate, target) is not None:
                current = candidate
                changed = True
            else:
                index += 1
    # By construction the last accepted candidate still breaks it; say so out
    # loud anyway, because everything downstream is built on this holding.
    assert _first_violation(current, target) is not None, (
        f"minimize(seed={seed}) returned a sequence that no longer breaks "
        f"{target}")
    return current


def run_seed(seed: int, steps: int = 40) -> Counterexample | None:
    """One seed: generate, walk, shrink. None when the seed stays clean."""
    events = faults.events(seed, steps)
    found = _first_violation(events)
    if found is None:
        return None
    minimized = minimize(seed, events)
    # Re-read the finding off the sequence that will actually be printed.
    again = _first_violation(minimized, found[1])
    assert again is not None, "minimize kept a sequence that does not break"
    index, name, detail = again
    return Counterexample(seed=seed, invariant=name, detail=detail,
                          events=minimized, step_index=index)


def issue_body(ce: Counterexample, replay: str | None = None) -> str:
    """The issue text. Seed and reproduction command are never optional."""
    lines = [
        f"# {ce.invariant} broken by the lane model (seed {ce.seed})",
        "",
        f"- seed: `{ce.seed}`",
        f"- invariant: `{ce.invariant}`",
        f"- detail: {ce.detail}",
        f"- broken by step {ce.step_index} of {len(ce.events)} "
        "(minimized sequence)",
        "",
        "## reproduce",
        "",
        "```",
        REPRO.format(seed=ce.seed),
        "```",
        "",
        "The seed is the whole input: `faults.events` draws from "
        "`random.Random(seed)` and nothing else, and `model.step` is pure.",
        "",
        "## minimized event sequence",
        "",
        "```python",
    ]
    for index, event in enumerate(ce.events):
        mark = "  <-- breaks here" if index == ce.step_index else ""
        lines.append(f"{index:>3}  {event!r}{mark}")
    lines += ["```", "", "## differential replay", ""]
    lines.append(replay if replay is not None else NO_REPLAY)
    lines.append("")
    return "\n".join(lines)


def _parse_seeds(text: str) -> list[int]:
    seeds = []
    for piece in text.split(","):
        piece = piece.strip()
        if piece:
            seeds.append(int(piece))
    return seeds


def main(argv: list[str]) -> int:
    """`argv` without the program name, as `sys.argv[1:]` gives it."""
    parser = argparse.ArgumentParser(
        prog="python3 -m harness.farm.sim.runner",
        description="run the lane lifecycle model against its invariants")
    parser.add_argument("--seeds", default=None,
                        help="comma separated, e.g. 1,2,3 "
                             f"(default {','.join(str(s) for s in DEFAULT_SEEDS)})")
    parser.add_argument("--seed", type=int, action="append", default=None,
                        help="one seed; repeatable. The form the issue body's "
                             "reproduction command uses")
    parser.add_argument("--random", type=int, default=1, metavar="N",
                        help="additionally draw N unseeded seeds (default 1)")
    parser.add_argument("--steps", type=int, default=40,
                        help="events per seed (default 40)")
    parser.add_argument("--issue-out", default=None, metavar="PATH",
                        help="write the first counterexample's issue body here")
    parser.add_argument("--repo", default=None, metavar="PATH",
                        help="replay the counterexample against the real gate, "
                             "reading this repository's farm modules and hook")
    args = parser.parse_args(argv)

    seeds: list[int] = []
    if args.seeds is not None:
        seeds += _parse_seeds(args.seeds)
    if args.seed:
        seeds += args.seed
    if not seeds:
        seeds = list(DEFAULT_SEEDS)
    # Explicit seeds first, so pasting the reproduction command back reports
    # the counterexample it names rather than whatever the fresh random seed
    # happened to turn up.
    drawn = random.Random()
    for _ in range(max(0, args.random)):
        seed = drawn.randrange(1, 2 ** 31)
        # Printed as it is drawn: a run that dies later still leaves this.
        print(f"random seed drawn: {seed}")
        seeds.append(seed)

    found: list[Counterexample] = []
    for seed in seeds:
        ce = run_seed(seed, args.steps)
        if ce is None:
            print(f"seed {seed}: ok")
            continue
        found.append(ce)
        print(f"seed {seed}: {ce.invariant} broken at step {ce.step_index} "
              f"of {len(ce.events)} minimized events ── {ce.detail}")

    if not found:
        print(f"{len(seeds)} seeds, no counterexample")
        return 0

    ce = found[0]
    replay: str | None = None
    if args.repo is not None:
        try:
            replay = differential.replay(ce.events, Path(args.repo))
        except Exception as exc:  # noqa: BLE001 - reported, never swallowed
            replay = (f"cannot-replay: the replay itself failed with "
                      f"{type(exc).__name__}: {exc}")
        print(f"differential replay: {replay}")
    body = issue_body(ce, replay)
    if args.issue_out is not None:
        Path(args.issue_out).write_text(body, encoding="utf-8")
        print(f"issue body written to {args.issue_out}")
    else:
        print()
        print(body)
    print(f"{len(found)} of {len(seeds)} seeds produced a counterexample")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
