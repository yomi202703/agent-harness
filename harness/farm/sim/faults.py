#!/usr/bin/env python3
"""seed -> event sequence. The only source of nondeterminism in the simulator.

`random.Random(seed)` and nothing else: no module-level `random.random()`, no
clock, no environment. Same seed, same list, on any machine, forever ── the
runner's counterexamples are worthless the moment that stops being true.

The five faults the plan asks for, and the macro that emits each:

  process death                     `_crash`      Crash, usually then Restart
  half-written receipt              `_receipt`    WriteReceipt(complete=False)
  contract rewritten mid-lane       `_rewrite`    RewriteContract
  crash between mint and merge      `_integrate`  Integrate(crash_after="mint")
  clock skew (two clocks, one each   `_clock`     AdvanceClock(a, b), a != b
  for minting and consuming)

Plus the sixth thing d-ah-20260805-012 (superseded by d-ah-20260805-013) left unverified: two lanes open at once
with one of them merging. `_open` runs until there are two.

Each has to be *reachable* across the seed space, not present in every seed.
`tests/test_farm_sim_model.py` is what holds that: it sweeps seeds and asserts
each kind shows up somewhere.

The generator keeps a shadow of the lane table so it emits events that mean
something ── a Work naming a lane that was opened, a receipt carrying the tree
the lane is actually on. It is deliberately not a second model: it never reads
`World`, it drifts from the real state after a Restart drops receipts, and that
is fine. `step` is total, so a stale guess costs a journal `reject` line and
nothing else. Impossible events are not an error to generate, only a waste.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from harness.farm.sim.model import (
    AdvanceClock,
    BareMerge,
    Crash,
    Event,
    Integrate,
    OpenLane,
    RewriteContract,
    Restart,
    Work,
    WriteReceipt,
    synthetic_commit,
)

LANE_NAMES = ("alpha", "beta")
ACCEPTANCE = ("unit", "lint")
BROAD_OWNED = ("harness/farm/**", "tests/**")
NARROW_OWNED = ("harness/farm/sim/**",)
INSIDE = ("harness/farm/alpha.py", "harness/farm/beta.py")
TEST_PATH = ("tests/test_alpha.py", "tests/test_beta.py")
OUTSIDE = ("docs/notes.md", "README.md")


@dataclass
class _Lane:
    name: str
    acceptance: tuple[str, ...]
    tree: str
    head: str


@dataclass
class _Gen:
    rng: random.Random
    lanes: dict[str, _Lane] = field(default_factory=dict)
    heads: list[str] = field(default_factory=list)
    counter: int = 0

    def _next_id(self) -> int:
        self.counter += 1
        return self.counter

    # -- macros ----------------------------------------------------------

    def _open(self) -> list[Event]:
        free = [n for n in LANE_NAMES if n not in self.lanes]
        if not free:
            return []
        name = free[0]
        acceptance = (ACCEPTANCE if self.rng.random() < 0.7
                      else (ACCEPTANCE[0],))
        owned = (BROAD_OWNED if self.rng.random() < 0.8 else NARROW_OWNED)
        self.lanes[name] = _Lane(name=name, acceptance=acceptance, tree="",
                                 head="")
        return [OpenLane(name=name, acceptance=acceptance,
                         contract_sha=f"c{self._next_id():04d}", owned=owned)]

    def _work(self) -> list[Event]:
        lane = self._pick_lane()
        if lane is None:
            return []
        index = self._next_id()
        fix = self.rng.random() < 0.25
        touched = [self.rng.choice(INSIDE)]
        if fix and self.rng.random() < 0.6:
            touched.append(self.rng.choice(TEST_PATH))
        elif self.rng.random() < 0.3:
            touched.append(self.rng.choice(TEST_PATH))
        if self.rng.random() < 0.12:
            touched.append(self.rng.choice(OUTSIDE))
        head = synthetic_commit(index, fix=fix)
        if self.rng.random() < 0.08:
            # A ref that resolves to something that is not a commit object:
            # check (e), and the only path that reaches integrate.py's early
            # return.
            head = f"{index:07x}"
        lane.tree = f"t{index:04d}"
        lane.head = head
        self.heads.append(head)
        return [Work(name=lane.name, tree=lane.tree, head=head,
                     touched=tuple(touched), dirty=self.rng.random() < 0.15)]

    def _receipt(self) -> list[Event]:
        lane = self._pick_lane()
        if lane is None or not lane.tree:
            return []
        out: list[Event] = []
        for name in lane.acceptance:
            if self.rng.random() < 0.1:
                continue                      # no receipt at all
            tree = lane.tree
            if self.rng.random() < 0.08:
                tree = f"t{self._next_id():04d}"   # certifies another tree
            out.append(WriteReceipt(
                name=lane.name, acceptance_name=name,
                exit=0 if self.rng.random() < 0.88 else 1,
                tree=tree, complete=self.rng.random() >= 0.1))
        return out

    def _rewrite(self) -> list[Event]:
        lane = self._pick_lane()
        if lane is None:
            return []
        return [RewriteContract(name=lane.name,
                                new_sha=f"c{self._next_id():04d}")]

    def _integrate(self) -> list[Event]:
        lane = self._pick_lane()
        if lane is None:
            return []
        crash = "mint" if self.rng.random() < 0.3 else None
        out: list[Event] = [Integrate(name=lane.name, crash_after=crash)]
        if crash == "mint":
            out.append(Crash())
            if self.rng.random() < 0.7:
                out.append(Restart())
        return out

    def _bare_merge(self) -> list[Event]:
        if not self.heads:
            return []
        roll = self.rng.random()
        if roll < 0.7:
            commit = self.rng.choice(self.heads)
        elif roll < 0.85:
            commit = synthetic_commit(self._next_id())   # nobody's lane head
        else:
            commit = "not-a-commit"
        return [BareMerge(commit=commit)]

    def _crash(self) -> list[Event]:
        out: list[Event] = [Crash()]
        if self.rng.random() < 0.8:
            out.append(Restart())
        return out

    def _clock(self) -> list[Event]:
        roll = self.rng.random()
        if roll < 0.4:
            # Both clocks move together: no skew, just time passing.
            delta = self.rng.choice((1.0, 30.0, 400.0))
            return [AdvanceClock(mint_delta=delta, consume_delta=delta)]
        if roll < 0.7:
            # The minting side runs ahead. This is the one that drives the
            # subtraction in attest.consume negative.
            return [AdvanceClock(mint_delta=self.rng.choice((60.0, 600.0)),
                                 consume_delta=0.0)]
        return [AdvanceClock(mint_delta=0.0,
                             consume_delta=self.rng.choice((30.0, 400.0)))]

    # -- driver ----------------------------------------------------------

    def _pick_lane(self) -> _Lane | None:
        if not self.lanes:
            return None
        return self.lanes[self.rng.choice(sorted(self.lanes))]

    def _macro(self) -> list[Event]:
        if not self.lanes:
            return self._open()
        roll = self.rng.random()
        if roll < 0.12 and len(self.lanes) < len(LANE_NAMES):
            return self._open()
        if roll < 0.40:
            return self._work()
        if roll < 0.62:
            return self._receipt()
        if roll < 0.80:
            return self._integrate()
        if roll < 0.87:
            return self._bare_merge()
        if roll < 0.92:
            return self._rewrite()
        if roll < 0.96:
            return self._clock()
        return self._crash()


def events(seed: int, steps: int = 40) -> list[Event]:
    """A reproducible event sequence of exactly `steps` events (or fewer if the
    generator runs dry, which it does not in practice: `_open` always fires on
    an empty table).

    Truncation cuts the last macro in half on purpose. A run that dies between
    minting and merging is the interesting one, and the cheapest way to keep
    generating them is to let the tail be ragged.
    """
    gen = _Gen(rng=random.Random(seed))
    out: list[Event] = []
    guard = 0
    while len(out) < steps and guard < steps * 20:
        guard += 1
        out.extend(gen._macro())
    return out[:steps]
