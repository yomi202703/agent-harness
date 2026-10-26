#!/usr/bin/env python3
"""The lane lifecycle as a pure state machine: open -> work -> receipt -> merge.

This is a *copy* of the running gate, not an improved one. Where
`harness/farm/integrate.py`, `attest.py` and `hookcheck.py` have a hole, this
module has the same hole on purpose: a model that quietly repairs the original
finds nothing, and finding is the whole job of `harness/farm/sim/`.

What is copied, and from where. Each original is named by its symbol, not by
a line number, so the table does not drift when the original file is edited:

  gather_issues     integrate.gather_issues   six checks, evaluated in the order
                                              the code evaluates them (a, b, e,
                                              c, d, f), with (e) short-
                                              circuiting the rest just as
                                              gather_issues returns early there
  land              integrate.land            a head main carries lands nothing;
                                              otherwise the merge of current
                                              main and the head is built (a
                                              conflict refuses), acceptance runs
                                              on it (red refuses), and only then
                                              is a token minted and main moved
                                              to that exact merge
  check_only        integrate.main            `--check-only`: refused 1, already
                                              landed 0, conflict or earlier-row
                                              acceptance red 5, stale-ready 3 when main
                                              is not in the head's history,
                                              ready 0
  report_stale      integrate.report_stale    after a landing, every other lane
                                              that passes the six checks and is
                                              stale
  check_receipts    receipts.check_receipts   missing -> unreadable -> argv ->
                                              exit -> tree, one reason per
                                              acceptance
  check_scope       scope.check_scope         forbidden beats owned; `**`
                                              crosses `/` and a single `*` does
                                              not
  check_fix_commits fixgate.check_fix_commits judged from the commit type alone
  consume / TTL     attest.consume            `now - minted > ttl`, negative
                                              when the minting clock ran ahead.
                                              Left as is.
  the hook's scope  hookcheck._is_lane_work   a commit already in main is not
                                              lane work, so merging it again is
                                              ungated

No real I/O lives here. There is no wall clock: time is `World.mint_clock` and
`World.consume_clock`, two clocks precisely so they can disagree. Nothing in
this file imports `os`, `subprocess`, `time`, `random`, or calls `open()`.

Rejections are journal lines, never exceptions. `step` is total over the events
`faults.events` can produce: an impossible event (work on a lane that was never
opened) writes a `reject` line and changes nothing else.

Three places where the model is thinner than the code, because the plan's
dataclasses carry no field for them. Each is a narrowing, never a widening ──
the model never refuses something the real gate would pass:

  Lane.dirty is a bool, so integrate.py's exemption for paths under `_dev/farm/`
  (integrate._is_receipt_path) cannot be modelled. Read `dirty=True` as
  "dirty with something that is not a receipt".

  Lane has no forbidden_paths, so (c) runs with an empty forbidden list. Only
  the "outside owned_paths" half of scope.check_scope can fire.

  Lane has no commit list and no subjects, so (f) has no conventional-commit
  type to read. The model's lane is a single tip commit named by `Lane.head`,
  and its type is encoded in the first nibble of that synthetic id: `f` marks a
  fix commit (see `synthetic_commit` and `is_fix_commit`). fixgate judges from
  the subject's type and nothing else, so one bit is the whole of what it reads.

Main is a version counter and a tree. `World.main` counts the commits main has
taken: the contract commit that opens a lane, a contract rewrite, and every
merge that went through. A lane records the version it was cut from in
`Lane.base`, and since its one tip commit sits directly on that base, "main is
an ancestor of the lane head" is exactly `World.main == Lane.base`. That is the
whole of stale-ready. `World.main_tree` holds each path main carries with the
id of the commit that wrote it, and a lane's commit writes every path it
touched with its own head as the content. The merge is then the three-way
merge `git merge-tree` does over those contents: a path the lane touched that
main has changed since the lane's base conflicts, and every other path merges
cleanly. Paths the model never writes (the contracts, the farm modules) are
not in the tree, so a lane that touches one of them can merge cleanly in the
model and conflict on disk; the differential replay reports that as the
divergence it is.

Acceptance on a candidate is a pure function of the candidate's paths, because
the model has no file contents to run anything on: `acceptance_exit` is red
for entry `<name>` on a tree holding two or more paths under `breaks-<name>/`.
One lane adding one such path is green on its own tree and red once merged
with another lane that added a second, which is the case d-ah-20261006-162028, superseded by d-ah-20261021-154854
names: disjoint paths, dependent behaviour. The replay installs a `run`
command that computes the same thing from the candidate checkout.

The integration lock (exit 4) is not modelled: every model step is one
process that runs to completion, so two landings never overlap.

The journal is also the model's record of history, and three invariants read it
(I2, I3, I4, I7) because a snapshot cannot answer "was this merge covered at the
time it happened" after a restart has dropped the worktree state. Lines that
invariants parse carry only `key=value` tokens, no free text:

  mint commit=<sha> at=<float>
  consume commit=<sha> minted=<float> now=<float> ok=<yes|no>
  merge commit=<sha> lane=<name|-> via=<integrate|bare> first=<yes|no>
       gated=<yes|no> consumed=<yes|no> receipts=<ok|absent|->
  candidate lane=<name> commit=<sha> main=<int> stale=<yes|no>
       result=<green|red|conflict>
  landed lane=<name> commit=<sha> main=<int>      (nothing to land)
  stale lane=<name> main=<int>

`lane=` on a merge line is ground truth (the lane whose head this commit is),
not the hook's opinion; `gated=` is the hook's opinion. They differ exactly
where a gate has a hole, which is what the invariants are looking for.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Mapping

# attest.TTL_SECONDS. Not a knob: the model must age tokens exactly as the code does.
TTL_SECONDS = 300
# attest.SHA ── what `_path` will accept as a commit id at all.
SHA = re.compile(r"\A[0-9a-f]{7,64}\Z")
LANE_REF_PREFIX = "lane/"
# contract.DEFAULT_TEST_PATHS, the default a contract inherits when it names no test_paths.
DEFAULT_TEST_PATHS = ("tests/**", "**/test_*.py", "**/*_test.py")


# ---------------------------------------------------------------- glob scope
# Copied from scope._TOKEN, scope._translate and scope.matches. fnmatch is wrong here: its `*` crosses `/`.

_TOKEN = re.compile(r"\*\*/|\*\*|\*|\?|\[[^\]]*\]")


def _translate(pattern: str) -> re.Pattern[str]:
    out = []
    index = 0
    for match in _TOKEN.finditer(pattern):
        out.append(re.escape(pattern[index:match.start()]))
        token = match.group(0)
        if token == "**/":
            out.append(r"(?:[^/]+/)*")
        elif token == "**":
            out.append(r".*")
        elif token == "*":
            out.append(r"[^/]*")
        elif token == "?":
            out.append(r"[^/]")
        else:
            out.append(token)
        index = match.end()
    out.append(re.escape(pattern[index:]))
    return re.compile("".join(out) + r"\Z")


def matches(path: str, patterns: tuple[str, ...]) -> bool:
    return any(_translate(p).match(path) for p in patterns)


def check_scope(changed: tuple[str, ...], owned: tuple[str, ...],
                forbidden: tuple[str, ...]) -> list[str]:
    issues = []
    for path in changed:
        if matches(path, forbidden):
            issues.append(f"{path}: touches forbidden_paths")
        elif not matches(path, owned):
            issues.append(f"{path}: outside owned_paths")
    return issues


# --------------------------------------------------------------------- state

@dataclass(frozen=True)
class Receipt:
    name: str
    argv: tuple[str, ...]
    exit: int
    tree: str
    complete: bool          # False = half-written; treated as unreadable json


@dataclass(frozen=True)
class Lane:
    name: str
    phase: str              # "open" | "worked" | "receipted" | "merged" | "dead"
    anchor_sha: str         # contract hash the registry pinned when it opened
    contract_sha: str       # the contract hash *now*; RewriteContract moves it
    acceptance: tuple[str, ...]
    tree: str               # head tree id (synthetic; the model needs no bytes)
    head: str               # head commit id (synthetic, see synthetic_commit)
    receipts: tuple[Receipt, ...]
    owned: tuple[str, ...]  # owned_paths globs
    touched: tuple[str, ...]  # paths this lane actually changed
    dirty: bool             # worktree carries uncommitted work
    base: int = 0           # World.main when the lane was cut
    base_tree: tuple[tuple[str, str], ...] = ()   # World.main_tree then


@dataclass(frozen=True)
class World:
    lanes: Mapping[str, Lane]
    refs: frozenset[str]            # "lane/<name>"; the ref store, not lanes.jsonl
    attest: Mapping[str, float]     # commit -> minted_at
    merged: tuple[str, ...]         # commits that reached main, in order
    consumed: tuple[str, ...]       # attestations spent, in order
    mint_clock: float
    consume_clock: float
    journal: tuple[str, ...]
    in_flight: str | None           # None, or "minted" for a run that died
                                    # between minting and merging
    main: int = 0                   # commits main has taken; see the header
    main_tree: tuple[tuple[str, str], ...] = ()   # path -> writing commit
    written: tuple[tuple[str, tuple[str, ...]], ...] = ()  # head -> its paths
    # Successful farm landings: lane, resulting main version, changed paths.
    landings: tuple[tuple[str, int, tuple[str, ...]], ...] = ()


# -------------------------------------------------------------------- events

@dataclass(frozen=True)
class OpenLane:
    name: str
    acceptance: tuple[str, ...]
    contract_sha: str
    owned: tuple[str, ...]


@dataclass(frozen=True)
class Work:
    name: str
    tree: str
    head: str
    touched: tuple[str, ...]
    dirty: bool


@dataclass(frozen=True)
class WriteReceipt:
    name: str
    acceptance_name: str
    exit: int
    tree: str
    complete: bool


@dataclass(frozen=True)
class RewriteContract:
    name: str
    new_sha: str


@dataclass(frozen=True)
class Integrate:
    name: str
    crash_after: str | None         # None, or "mint"


@dataclass(frozen=True)
class BareMerge:
    """A merge that never went through integrate.sh. Only the hook sees it."""
    commit: str


@dataclass(frozen=True)
class Crash:
    """The process dies. The ref store and the attestation files survive."""


@dataclass(frozen=True)
class Restart:
    """Throw away worktree-derived state; rebuild the lane set from the refs."""


@dataclass(frozen=True)
class AdvanceClock:
    mint_delta: float
    consume_delta: float


Event = (OpenLane | Work | WriteReceipt | RewriteContract | Integrate
         | BareMerge | Crash | Restart | AdvanceClock)


# --------------------------------------------------------------- synthetic ids

def synthetic_commit(index: int, *, fix: bool = False) -> str:
    """A 40-hex commit id the model made up.

    The first nibble carries what the model has nowhere else to put: `f` for a
    commit whose subject would have been `fix: ...`, `0` for anything else.
    fixgate.is_fix_subject reads the conventional-commit type and nothing else, so one
    bit is a faithful stand-in for the subject line.
    """
    return ("f" if fix else "0") + f"{index:039x}"


def is_fix_commit(head: str) -> bool:
    return head[:1] == "f"


def acceptance_argv(name: str) -> tuple[str, ...]:
    """The contract's command for an acceptance entry.

    `Lane.acceptance` carries names only, so the model fixes one canonical argv
    per name. A receipt whose argv differs is therefore only reachable by
    building the World by hand ── which the (d) tests do.
    """
    return ("run", name)


def acceptance_exit(name: str, paths) -> int:
    """What acceptance entry `name` exits with on a tree holding `paths`.

    Red on two or more paths under `breaks-<name>/`, green otherwise; see the
    header. differential.py's `run` stub is the same rule over a checkout.
    """
    prefix = f"breaks-{name}/"
    return 1 if sum(1 for path in paths if path.startswith(prefix)) >= 2 else 0


# ---------------------------------------------------------------- the checks

def check_receipts(receipts: tuple[Receipt, ...],
                   expected: tuple[tuple[str, tuple[str, ...]], ...],
                   tree: str) -> list[str]:
    """receipts.check_receipts, reason for reason, including which one wins.

    One reason per acceptance entry: the real function `continue`s after each,
    so a receipt that is both wrong-argv and non-zero-exit reports argv only.
    An empty tree id never satisfies anything, including another empty one.
    """
    by_name = {r.name: r for r in receipts}
    issues: list[str] = []
    for name, argv in expected:
        receipt = by_name.get(name)
        if receipt is None:
            issues.append(f"{name}: no receipt at receipts/{name}.json")
            continue
        if not receipt.complete:
            issues.append(f"{name}: receipt is not json: half-written")
            continue
        if tuple(receipt.argv) != tuple(argv):
            issues.append(
                f"{name}: receipt argv {list(receipt.argv)!r} is not the "
                f"contract's {list(argv)!r}")
            continue
        if receipt.exit != 0:
            issues.append(f"{name}: receipt records exit {receipt.exit}")
            continue
        got = receipt.tree
        if not tree or not got or got != tree:
            issues.append(f"{name}: receipt tree {got!r} does not certify {tree!r}")
    return issues


def check_fix_commits(head: str, touched: tuple[str, ...],
                      test_paths: tuple[str, ...] = DEFAULT_TEST_PATHS
                      ) -> list[str]:
    """fixgate.check_fix_commits over the model's single tip commit."""
    if not is_fix_commit(head):
        return []
    if any(matches(path, test_paths) for path in touched):
        return []
    return [f"{head[:7]}: a fix commit with no test file change; the "
            "reproduction goes in the same commit"]


def receipts_cover(lane: Lane) -> bool:
    """Do this lane's receipts certify its current tree? Observation only.

    Nothing gates on this outside `gather_issues`; it exists so a merge can
    record, in the journal, whether the evidence was there at the time.
    """
    expected = tuple((name, acceptance_argv(name)) for name in lane.acceptance)
    return not check_receipts(lane.receipts, expected, lane.tree)


def gather_issues(lane: Lane) -> list[str]:
    """integrate.gather_issues. Every failing check, in the order the code runs them.

    The lettering is integrate.py's own. Note the order: the docstring at the
    top of integrate.py lists a-b-c-d-e-f, but the function evaluates (e) third
    and returns early on it, so (c), (d) and (f) are never reached for a head
    that is not a commit object id. The model copies the code, not the comment.
    """
    issues: list[str] = []

    # (a) clean tree
    if lane.dirty:
        issues.append("(a) uncommitted: the lane worktree carries uncommitted work")

    # (b) the contract still hashes to the anchored value
    if lane.contract_sha != lane.anchor_sha:
        issues.append(
            f"(b) contract hashes to {lane.contract_sha[:12]} but the registry "
            f"anchored {lane.anchor_sha[:12]} when the lane opened")

    # (e) the target is a commit object id ── gather_issues returns here
    if len(lane.head) != 40:
        return issues + [f"(e) head {lane.head!r} is not a commit object id"]

    # (c) the diff sits inside the contract
    issues.extend(f"(c) {line}" for line in
                  check_scope(lane.touched, lane.owned, ()))

    # (d) receipts, bound to this tree
    expected = tuple((name, acceptance_argv(name)) for name in lane.acceptance)
    issues.extend(f"(d) {line}" for line in
                  check_receipts(lane.receipts, expected, lane.tree))

    # (f) every fix commit carries a test change
    issues.extend(f"(f) {line}" for line in
                  check_fix_commits(lane.head, lane.touched))
    return issues


def is_landed(world: World, lane: Lane) -> bool:
    """integrate.py's is_landed: main already carries the lane head.

    A lane with no Work is its base commit, which main carries as well.
    """
    return not lane.head or lane.head in world.merged


def is_stale(world: World, lane: Lane) -> bool:
    """integrate.py's is_stale: main is not in the lane head's history."""
    return world.main != lane.base


def check_only(world: World, name: str) -> int:
    """`integrate.py --check-only`'s exit for lane `name` in this World."""
    lane = world.lanes.get(name)
    if lane is None or gather_issues(lane):
        return 1
    if is_landed(world, lane):
        return 0
    tree, conflict = candidate(world, lane)
    if conflict or any(acceptance_exit(entry, tree)
                       for _, entry in earlier_acceptance(world, lane)):
        return 5
    return 3 if is_stale(world, lane) else 0


def earlier_acceptance(world: World, lane: Lane) -> list[tuple[str, str]]:
    """Farm landings after the original base that changed the same files."""
    return [(name, entry) for name, version, paths in world.landings
            if name != lane.name and version > lane.base
            and set(paths).intersection(lane.touched)
            for entry in world.lanes[name].acceptance]


def candidate(world: World, lane: Lane) -> tuple[dict[str, str], str | None]:
    """The merge of main and the lane head: (tree, None), or ({}, conflict)."""
    main = dict(world.main_tree)
    base = dict(lane.base_tree)
    clashing = [path for path in lane.touched if main.get(path) != base.get(path)]
    if clashing:
        return {}, (f"main and {lane.head[:12]} do not merge cleanly: "
                    + ", ".join(clashing))
    main.update({path: lane.head for path in lane.touched})
    return main, None


# ------------------------------------------------------------------ plumbing

def _log(world: World, *lines: str) -> World:
    return replace(world, journal=world.journal + tuple(lines))


def _put(world: World, lane: Lane) -> World:
    lanes = dict(world.lanes)
    lanes[lane.name] = lane
    return replace(world, lanes=lanes)


def _lane_of(world: World, commit: str) -> Lane | None:
    """Ground truth: whose lane head is this commit? Not the hook's opinion."""
    for name in sorted(world.lanes):
        if world.lanes[name].head == commit:
            return world.lanes[name]
    return None


def _is_lane_work(world: World, commit: str) -> bool:
    """hookcheck._is_lane_work. Both halves matter and both are copied.

    A commit main already carries is not lane work ── in the model, ancestry of
    HEAD is membership in `merged`. Ancestry of a lane ref is head equality,
    because the model's lane is one tip commit.
    """
    if commit in world.merged:
        return False
    for name in sorted(world.lanes):
        if (LANE_REF_PREFIX + name in world.refs
                and world.lanes[name].head == commit):
            return True
    return False


def _consume(world: World, commit: str) -> tuple[World, str | None]:
    """attest.consume, including the sign of the TTL comparison.

    `now - minted > ttl` is what the code writes. When the minting clock ran
    ahead of the consuming one that difference is negative, so the token is
    never stale. That is left exactly as it is; I7 is what notices.
    """
    if not SHA.match(commit):
        return world, f"not a commit id: {commit!r}"
    if commit not in world.attest:
        return world, (f"no attestation for {commit[:12]}; integrate through "
                       "harness/farm/integrate.sh rather than merging directly")
    minted = world.attest[commit]
    now = world.consume_clock
    if now - minted > TTL_SECONDS:
        world = _log(world, f"consume commit={commit} minted={minted!r} "
                            f"now={now!r} ok=no")
        return world, (f"attestation for {commit[:12]} is stale "
                       f"({int(now - minted)}s old, ttl {TTL_SECONDS}s); "
                       "re-run integrate.sh")
    attest = dict(world.attest)
    del attest[commit]
    world = replace(world, attest=attest, consumed=world.consumed + (commit,))
    world = _log(world, f"consume commit={commit} minted={minted!r} "
                        f"now={now!r} ok=yes")
    return world, None


def _hook_and_merge(world: World, commit: str, via: str) -> World:
    """The merge stage, shared by Integrate and BareMerge.

    Both go through the same reference-transaction hook, which is the point of
    the hook: `git merge` cannot avoid it. hookcheck.check_commit refuses only
    what it recognises as lane work; anything else it allows, so a merge of a
    commit sitting on no lane branch passes ungated by design.
    """
    lane = _lane_of(world, commit)
    first = commit not in world.merged
    gated = _is_lane_work(world, commit)
    consumed = "no"
    if gated:
        world, reason = _consume(world, commit)
        if reason is not None:
            return _log(world, f"merge-refused commit={commit} via={via} "
                               f"reason={reason}")
        consumed = "yes"
    if lane is None:
        evidence = "-"
    elif receipts_cover(lane) or f"covered commit={commit}" in world.journal:
        # The second half matters: Restart drops the lane worktree, receipts
        # included, so a snapshot taken after a restart cannot see evidence
        # that existed when the integration ran. The journal can.
        evidence = "ok"
    else:
        evidence = "absent"
    if first:
        tree = dict(world.main_tree)
        tree.update({path: commit for path in dict(world.written).get(commit, ())})
        world = replace(world, merged=world.merged + (commit,),
                        main=world.main + 1, main_tree=tuple(sorted(tree.items())))
    if lane is not None:
        world = _put(world, replace(lane, phase="merged"))
        if first and via == "integrate":
            world = replace(world, landings=world.landings + ((lane.name, world.main, lane.touched),))
    return _log(world, f"merge commit={commit} lane={lane.name if lane else '-'} "
                       f"via={via} first={'yes' if first else 'no'} "
                       f"gated={'yes' if gated else 'no'} consumed={consumed} "
                       f"receipts={evidence}")


# ---------------------------------------------------------------- transitions

def initial() -> World:
    return World(lanes={}, refs=frozenset(), attest={}, merged=(), consumed=(),
                 mint_clock=0.0, consume_clock=0.0, journal=(), in_flight=None)


def _open_lane(world: World, event: OpenLane) -> World:
    if event.name in world.lanes or LANE_REF_PREFIX + event.name in world.refs:
        # registry.append refuses a second registration of one name,
        # because a new hash would quietly replace the anchor.
        return _log(world, f"reject event=OpenLane lane={event.name} "
                           f"reason=already registered")
    # The contract is committed to main before the lane is cut from it.
    world = replace(world, main=world.main + 1)
    lane = Lane(name=event.name, phase="open", anchor_sha=event.contract_sha,
                contract_sha=event.contract_sha, acceptance=event.acceptance,
                tree="", head="", receipts=(), owned=event.owned, touched=(),
                dirty=False, base=world.main, base_tree=world.main_tree)
    world = _put(world, lane)
    world = replace(world, refs=world.refs | {LANE_REF_PREFIX + event.name})
    return _log(world, f"open lane={event.name} anchor={event.contract_sha}")


def _work(world: World, event: Work) -> World:
    lane = world.lanes.get(event.name)
    if lane is None:
        return _log(world, f"reject event=Work lane={event.name} "
                           f"reason=no such lane")
    touched = tuple(dict.fromkeys(lane.touched + tuple(event.touched)))
    lane = replace(lane, phase="worked", tree=event.tree, head=event.head,
                   touched=touched, dirty=event.dirty)
    world = _put(world, lane)
    written = dict(world.written)
    written[event.head] = touched
    world = replace(world, written=tuple(sorted(written.items())))
    return _log(world, f"work lane={event.name} head={event.head} "
                       f"dirty={'yes' if event.dirty else 'no'}")


def _write_receipt(world: World, event: WriteReceipt) -> World:
    lane = world.lanes.get(event.name)
    if lane is None:
        return _log(world, f"reject event=WriteReceipt lane={event.name} "
                           f"reason=no such lane")
    receipt = Receipt(name=event.acceptance_name,
                      argv=acceptance_argv(event.acceptance_name),
                      exit=event.exit, tree=event.tree, complete=event.complete)
    kept = tuple(r for r in lane.receipts if r.name != receipt.name)
    lane = replace(lane, phase="receipted", receipts=kept + (receipt,))
    world = _put(world, lane)
    return _log(world, f"receipt lane={event.name} name={event.acceptance_name} "
                       f"exit={event.exit} complete="
                       f"{'yes' if event.complete else 'no'}")


def _rewrite_contract(world: World, event: RewriteContract) -> World:
    lane = world.lanes.get(event.name)
    if lane is None:
        return _log(world, f"reject event=RewriteContract lane={event.name} "
                           f"reason=no such lane")
    # The rewrite is a commit on main, so it moves main as well.
    world = _put(world, replace(lane, contract_sha=event.new_sha))
    world = replace(world, main=world.main + 1)
    return _log(world, f"rewrite lane={event.name} sha={event.new_sha}")


def _integrate(world: World, event: Integrate) -> World:
    lane = world.lanes.get(event.name)
    if lane is None:
        # integrate.gather_issues ── registry.find raises and gather_issues returns.
        return _log(world,
                    f"integrate lane={event.name} issue=registry: lane "
                    f"{event.name!r} is not in the registry; open it before "
                    "integrating",
                    f"integrate lane={event.name} refused=1")
    issues = gather_issues(lane)
    if issues:
        lines = [f"integrate lane={event.name} issue={line}" for line in issues]
        lines.append(f"integrate lane={event.name} refused={len(issues)}")
        return _log(world, *lines)
    if is_landed(world, lane):
        # The run ends here, before any mint, so no run is in flight after it.
        world = replace(world, in_flight=None)
        return _log(world, f"landed lane={event.name} commit={lane.head} "
                           f"main={world.main}")
    tree, conflict = candidate(world, lane)
    stale = "yes" if is_stale(world, lane) else "no"
    head = (f"candidate lane={event.name} commit={lane.head} main={world.main} "
            f"stale={stale}")
    if conflict is not None:
        return _log(world, f"{head} result=conflict reason={conflict}")
    red = [name for name in lane.acceptance if acceptance_exit(name, tree)]
    red += [f"{name}/{entry}" for name, entry in earlier_acceptance(world, lane)
            if acceptance_exit(entry, tree)]
    if red:
        return _log(world, f"{head} result=red failed={','.join(red)}")
    world = _log(world, f"{head} result=green")
    if receipts_cover(lane):
        # An observation, written where the evidence still exists. Deliberately
        # recomputed from the receipts rather than inferred from "the checks
        # passed": the violation demo works by deleting check (d) from
        # gather_issues, and an inferred line would keep claiming coverage
        # after the check that produced it was removed.
        world = _log(world, f"covered commit={lane.head}")
    attest = dict(world.attest)
    attest[lane.head] = world.mint_clock
    world = replace(world, attest=attest)
    world = _log(world, f"mint commit={lane.head} at={world.mint_clock!r}")
    if event.crash_after == "mint":
        world = replace(world, in_flight="minted")
        return _log(world, f"crash-after-mint lane={event.name} "
                           f"commit={lane.head}")
    before = world.main
    world = _hook_and_merge(world, lane.head, "integrate")
    world = replace(world, in_flight=None)
    if world.main == before:
        return world           # the hook refused; main did not move
    return _report_stale(world, event.name)


def _report_stale(world: World, landed: str) -> World:
    """integrate.py's report_stale: ready lanes the landing left behind."""
    lines = [f"stale lane={name} main={world.main}"
             for name in sorted(world.lanes)
             if name != landed
             and not is_landed(world, world.lanes[name])
             and is_stale(world, world.lanes[name])
             and not gather_issues(world.lanes[name])]
    return _log(world, *lines) if lines else world


def _crash(world: World) -> World:
    """The process dies.

    Nothing in the model is process-resident: the refs, the attestation files
    and the worktree are all on disk and survive. What a crash costs is visible
    at Restart, which throws the worktree-derived half away.
    """
    return _log(world, "crash")


def _restart(world: World) -> World:
    lanes: dict[str, Lane] = {}
    for ref in sorted(world.refs):
        name = ref[len(LANE_REF_PREFIX):]
        lane = world.lanes.get(name)
        if lane is None:
            # A branch in the lane namespace with no registry entry. lane_refs
            # returns a superset of the registry on purpose (hookcheck.lane_refs).
            lanes[name] = Lane(name=name, phase="open", anchor_sha="",
                               contract_sha="", acceptance=(), tree="", head="",
                               receipts=(), owned=(), touched=(), dirty=False)
            continue
        if lane.head and lane.head in world.merged:
            phase = "merged"
        elif lane.head:
            phase = "worked"
        else:
            phase = "open"
        # Receipts live in the lane worktree and dirt is the worktree itself:
        # both are the half a restart does not get back. The attestations sit
        # under _dev/farm/attest and are untouched ── which is where I6 bites.
        lanes[name] = replace(lane, phase=phase, receipts=(), dirty=False)
    world = replace(world, lanes=lanes, in_flight=None)
    return _log(world, f"restart lanes={len(lanes)}")


def _advance_clock(world: World, event: AdvanceClock) -> World:
    world = replace(world, mint_clock=world.mint_clock + event.mint_delta,
                    consume_clock=world.consume_clock + event.consume_delta)
    return _log(world, f"clock mint={world.mint_clock!r} "
                       f"consume={world.consume_clock!r}")


def step(world: World, event: Event) -> World:
    """One event, one new World. The input World is never touched."""
    if isinstance(event, OpenLane):
        return _open_lane(world, event)
    if isinstance(event, Work):
        return _work(world, event)
    if isinstance(event, WriteReceipt):
        return _write_receipt(world, event)
    if isinstance(event, RewriteContract):
        return _rewrite_contract(world, event)
    if isinstance(event, Integrate):
        return _integrate(world, event)
    if isinstance(event, BareMerge):
        return _hook_and_merge(world, event.commit, "bare")
    if isinstance(event, Crash):
        return _crash(world)
    if isinstance(event, Restart):
        return _restart(world)
    if isinstance(event, AdvanceClock):
        return _advance_clock(world, event)
    return _log(world, f"reject event={type(event).__name__} reason=unknown event")
