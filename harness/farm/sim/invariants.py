#!/usr/bin/env python3
"""Seven pure predicates over a World. `None` means the World is fine.

These are the instrument, not the gate. Nothing here runs in production and
nothing here is allowed to leak back into `model.py`: the model copies the
implementation, holes included, and these predicates are what notices the
holes. If a predicate ever disagrees with what `harness/farm/` actually does,
the predicate is the thing that gets to be right ── that disagreement *is* the
finding.

  I1  no lane exists without a registry anchor
  I2  nothing merges without receipts covering every acceptance entry
  I3  no lane commit reaches main without an attestation being consumed
  I4  no attestation is consumed twice
  I5  after a crash and restart, the open lane set comes back from the ref store
  I6  no attestation outlives the integration run that minted it
  I7  clock skew does not extend an attestation past its TTL

Four of them (I2, I3, I4, I7) read `World.journal` as well as the state,
because the property is about *what happened*, not about what is currently
true. A merge that went through uncovered stays a violation after a later
restart tidies the evidence away, and a snapshot alone cannot say that.
The journal lines they read are `key=value` only; see `model.py`'s header for
the grammar.

`check` returns every violation. It never stops at the first ── a World that
breaks I6 usually breaks something else too, and reporting one of them sends
whoever reads the counterexample down a single path.
"""
from __future__ import annotations

from typing import Callable

from harness.farm.sim.model import (
    LANE_REF_PREFIX,
    TTL_SECONDS,
    World,
)


def _fields(line: str) -> tuple[str, dict[str, str]]:
    """Split one journal line into its kind and its `key=value` tokens.

    Free-text tails (a refusal reason) are not parsed. Nothing here reads them:
    the tokens the invariants need all sit before any free text and none of
    them contains a space.
    """
    parts = line.split(" ")
    fields: dict[str, str] = {}
    for token in parts[1:]:
        key, sep, value = token.partition("=")
        if sep:
            fields.setdefault(key, value)
    return parts[0], fields


def _merges(world: World) -> list[dict[str, str]]:
    out = []
    for line in world.journal:
        kind, fields = _fields(line)
        if kind == "merge":
            out.append(fields)
    return out


def _joined(reasons: list[str]) -> str | None:
    return "; ".join(reasons) if reasons else None


def i1_anchored(world: World) -> str | None:
    """A lane the registry never anchored is a lane nothing can check (b) on.

    `Restart` can produce one: `lane_refs` reads the ref store, which is a
    superset of the registry, so a branch under `lane/` with no registry entry
    comes back as a lane with an empty anchor.
    """
    reasons = [f"lane {name!r} has no registry anchor"
               for name in sorted(world.lanes)
               if not world.lanes[name].anchor_sha]
    return _joined(reasons)


def i2_receipts_before_merge(world: World) -> str | None:
    """Every commit that reached main had receipts covering its acceptance.

    Only the first merge of a commit counts: re-merging something main already
    carries is a no-op in git and produces no ref transaction, so it is not a
    second chance to smuggle work in.
    """
    reasons = []
    for fields in _merges(world):
        if fields.get("first") != "yes" or fields.get("lane", "-") == "-":
            continue
        if fields.get("receipts") != "ok":
            reasons.append(
                f"{fields.get('commit', '?')[:12]} (lane {fields.get('lane')}) "
                f"merged via {fields.get('via')} with receipts="
                f"{fields.get('receipts')}")
    return _joined(reasons)


def i3_attested_before_merge(world: World) -> str | None:
    """Lane work reaches main only by spending an attestation.

    This is the property the reference-transaction hook exists to hold, so a
    violation means the hook did not see the merge, or saw it and did not
    recognise it as lane work.
    """
    reasons = []
    for fields in _merges(world):
        if fields.get("first") != "yes" or fields.get("lane", "-") == "-":
            continue
        if fields.get("consumed") != "yes":
            reasons.append(
                f"{fields.get('commit', '?')[:12]} (lane {fields.get('lane')}) "
                f"merged via {fields.get('via')} with no attestation consumed "
                f"(gated={fields.get('gated')})")
    return _joined(reasons)


def i4_single_use(world: World) -> str | None:
    """An attestation is a one-shot bearer token: `consume` unlinks the file.

    Two consumptions of one commit id means either the unlink did not happen or
    two runs raced through the same token.
    """
    seen: set[str] = set()
    reasons = []
    for commit in world.consumed:
        if commit in seen:
            reasons.append(f"attestation for {commit[:12]} consumed twice")
        seen.add(commit)
    return _joined(reasons)


def i5_refs_are_the_lane_set(world: World) -> str | None:
    """The lane set is the ref store's, per d-ah-20260805-008.

    A lane the ref store does not carry is a lane the hook will not gate, and a
    ref with no lane behind it is work nothing is tracking. Both are the same
    disagreement, so both are reported.
    """
    from_refs = {ref[len(LANE_REF_PREFIX):] for ref in world.refs
                 if ref.startswith(LANE_REF_PREFIX)}
    from_lanes = set(world.lanes)
    reasons = []
    for name in sorted(from_lanes - from_refs):
        reasons.append(f"lane {name!r} has no ref in the ref store")
    for name in sorted(from_refs - from_lanes):
        reasons.append(f"ref {LANE_REF_PREFIX + name!r} has no lane")
    return _joined(reasons)


def i6_no_orphan_attestation(world: World) -> str | None:
    """No attestation outlives the integration run that minted it.

    A live token with no run in flight is a bearer credential lying on the
    floor for the rest of its TTL, and `git merge` will spend it: the hook
    cannot tell an authorised merge from anyone else holding the same token.

    `in_flight == "minted"` is the one state where a live token is expected ──
    the run is between its mint and its merge. Once a restart clears that, the
    run is over and anything still minted is an orphan.
    """
    if world.in_flight == "minted":
        return None
    reasons = [f"attestation for {commit[:12]} minted at {world.attest[commit]!r} "
               f"is live with no integration run in flight"
               for commit in sorted(world.attest)]
    return _joined(reasons)


def i7_ttl_survives_skew(world: World) -> str | None:
    """Clock skew does not extend an attestation past its TTL.

    Two clocks, because minting and consuming are two processes and nothing
    makes them agree. The TTL check subtracts one from the other, so a mint
    time in the future of the consume clock makes the difference negative and
    the comparison against the TTL vacuous.

    Two shapes of the same fault:

      live   a token whose recorded mint time is ahead of the consume clock.
             It cannot go stale until the consume clock catches up, and nothing
             obliges it to ── the window is unbounded, not TTL-long.
      spent  a consume that succeeded while the mint time was more than a whole
             TTL in the future. Under one clock that acceptance is impossible,
             so the token was demonstrably honoured outside any TTL-long window
             anchored at its minting.

    Skew smaller than the TTL is not reported on its own: the window is then
    still bounded by TTL + skew and the acceptance is not yet outside a window
    the TTL alone could have produced.
    """
    reasons = []
    for commit in sorted(world.attest):
        minted = world.attest[commit]
        if minted > world.consume_clock:
            reasons.append(
                f"attestation for {commit[:12]} was minted at {minted!r}, "
                f"ahead of the consume clock at {world.consume_clock!r}: "
                f"{minted - world.consume_clock!r}s of skew keeps "
                f"now - minted negative, so the {TTL_SECONDS}s ttl never bites")
    for line in world.journal:
        kind, fields = _fields(line)
        if kind != "consume" or fields.get("ok") != "yes":
            continue
        try:
            minted = float(fields["minted"])
            now = float(fields["now"])
        except (KeyError, ValueError):
            continue
        if minted - now > TTL_SECONDS:
            reasons.append(
                f"attestation for {fields.get('commit', '?')[:12]} was consumed "
                f"at {now!r} though it records a mint time of {minted!r}, "
                f"{minted - now!r}s in the future and beyond the "
                f"{TTL_SECONDS}s ttl")
    return _joined(reasons)


INVARIANTS: dict[str, Callable[[World], str | None]] = {
    "I1": i1_anchored,
    "I2": i2_receipts_before_merge,
    "I3": i3_attested_before_merge,
    "I4": i4_single_use,
    "I5": i5_refs_are_the_lane_set,
    "I6": i6_no_orphan_attestation,
    "I7": i7_ttl_survives_skew,
}


def check(world: World) -> list[tuple[str, str]]:
    """Every violation in this World, as (invariant id, detail).

    Every one, in I1..I7 order. Stopping at the first would hide the shape of
    a fault: an orphaned attestation (I6) that is also immortal (I7) is a
    different bug from either alone.
    """
    out = []
    for name in sorted(INVARIANTS):
        detail = INVARIANTS[name](world)
        if detail is not None:
            out.append((name, detail))
    return out
