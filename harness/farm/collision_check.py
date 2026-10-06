#!/usr/bin/env python3
"""Can this lane be opened beside the lanes that are already open?

Four checks, and every failing one comes back rather than the first:

  a  the new lane's owned_paths intersect an open lane's        halt
  b  a file already dirty in the tree is one the new lane owns  halt
  c  a live sibling has touched, or declares, a path the new    halt
     lane owns
  d  an idle sibling has already touched a file the new lane    warn
     owns

(a) and (b) widen refusal beyond the shape this was modelled on, where only a
blocking, live worktree stopped an allocation and an idle sibling was a
warning. They are deliberate: a declared path overlap and a dirty file are both
knowable before any work starts, so refusing them costs nothing that a later
merge conflict would not cost more. (c) and (d) keep the original shape ── the
same material, split by whether anything is actually running there. Until
2026-10-06 (c) halted on any live sibling, overlap or not, and one lane with an
idle shell open in its worktree kept every other lane shut for forty minutes
(d-ah-20261005-124535 unknown-then); a live sibling whose declared paths and
touched files are both disjoint from the new lane now opens it in silence.

No I/O. Everything this decides on is passed in, so the decision is testable
without a repository and the collection of material stays in one place
(`open_lane.py`), where it can be read against the rule that lane existence is
read from the ref store and never from the work-tree registry.
"""
from __future__ import annotations

import importlib.util
import itertools
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

_HERE = Path(__file__).resolve().parent


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"farm_{name}", _HERE / f"{name}.py")
    if spec is None or spec.loader is None:  # pragma: no cover - install error
        raise ImportError(f"collision_check: cannot load {name}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# The glob semantics live in scope.py and are not reimplemented here. `_TOKEN`
# is reached into on purpose: probe generation below has to split a pattern on
# exactly the tokens scope translates, and a second tokenizer that drifted from
# it would make this module answer a different question than the scope gate.
scope = _load("scope")

SEVERITIES = ("halt", "warn")
_PROBE_CAP = 4096
_WORD = re.compile(r"[^/.\\]+")


@dataclass(frozen=True)
class Finding:
    check: str
    severity: str
    detail: str


@dataclass(frozen=True)
class Lane:
    """What the caller could learn about one lane.

    `owned_paths` is None when the lane's contract could not be read. That is
    not the same as a lane owning nothing: nothing can be proved disjoint from
    an unreadable contract, so it is refused rather than skipped.

    `touched` is the concrete files the lane has already changed ── committed on
    its branch plus uncommitted in its worktree. It is what (d) reads, and it is
    concrete files rather than globs so that (d) says something (a) does not.
    """
    lane: str
    owned_paths: list[str] | None = None
    worktree: str | None = None
    touched: list[str] = field(default_factory=list)


# --- glob intersection ----------------------------------------------------


def _words(pattern: str) -> list[str]:
    """The literal words in a pattern, used as substitution candidates.

    Probing with the *other* pattern's own words is what makes the two-sided
    test find overlaps that sit in the middle of a wildcard: `src/*a*` and
    `src/*b*` share `src/ab`, which no generic filler would ever produce.
    """
    out: list[str] = []
    index = 0
    for match in scope._TOKEN.finditer(pattern):
        out.extend(_WORD.findall(pattern[index:match.start()]))
        index = match.end()
    out.extend(_WORD.findall(pattern[index:]))
    return out


def _probes(pattern: str, words: list[str]) -> list[str] | None:
    """Concrete paths the pattern matches. None when the search would not fit.

    None is not "no probes": it means the pattern has enough wildcards that
    enumerating candidates is unbounded, and the caller treats that as an
    intersection, because a pattern whose reach cannot be enumerated cannot be
    shown disjoint from anything.
    """
    fills = list(dict.fromkeys([w for w in words if w] + ["x"]))
    flat = [f for f in fills if "/" not in f]
    segments: list[tuple[str, list[str]]] = []
    total = 1
    index = 0
    for match in scope._TOKEN.finditer(pattern):
        token = match.group(0)
        if token == "**/":
            options = [""] + [f"{f}/" for f in flat]
        elif token == "**":
            options = [""] + fills
        elif token == "*":
            options = [""] + flat
        elif token == "?":
            options = [f[0] for f in flat] or ["x"]
        else:  # a [...] class: any one member is enough
            body = token[1:-1]
            options = [body[0]] if body else ["x"]
        options = list(dict.fromkeys(options))
        total *= len(options)
        if total > _PROBE_CAP:
            return None
        segments.append((pattern[index:match.start()], options))
        index = match.end()
    tail = pattern[index:]
    if not segments:
        return [pattern]
    out = []
    for combo in itertools.product(*[options for _, options in segments]):
        parts: list[str] = []
        for (literal, _), choice in zip(segments, combo):
            parts.append(literal)
            parts.append(choice)
        parts.append(tail)
        out.append("".join(parts))
    return out


def patterns_intersect(left: str, right: str) -> bool:
    """Is there a path both patterns match?

    Decided by construction rather than by comparing the patterns: build
    concrete paths one pattern matches and ask the scope matcher whether the
    other matches any of them, in both directions. Exact for the pattern shapes
    a contract actually carries; where it gives up it says yes, so the error
    direction is a refusal to open a lane rather than a missed collision.
    """
    for source, target in ((left, right), (right, left)):
        probes = _probes(source, _words(target))
        if probes is None:
            return True
        if any(scope.matches(probe, [target]) for probe in probes):
            return True
    return False


def _colliding(new: list[str], other: list[str]) -> list[tuple[str, str]]:
    return [(a, b) for a in new for b in other if patterns_intersect(a, b)]


def _within(cwd: str, worktree: str) -> bool:
    root = worktree.rstrip("/")
    return cwd == root or cwd.startswith(root + "/")


# --- the gate -------------------------------------------------------------


def check(new: Lane, existing: list[Lane], dirty: list[str],
          live_cwds: list[str] | None) -> list[Finding]:
    """Every reason this lane should not open, in check order.

    `live_cwds` is None when the caller could not enumerate running processes.
    That produces a (c) warning rather than silence: an environment where the
    check cannot run is allowed to proceed, but not to look like one where the
    check ran and found nothing.
    """
    findings: list[Finding] = []

    # (a) declared overlap
    if new.owned_paths is None:
        findings.append(Finding(
            "a", "halt",
            f"lane {new.lane!r}: its own contract could not be read, so nothing "
            "can be shown disjoint from it"))
    for other in existing:
        if other.owned_paths is None:
            findings.append(Finding(
                "a", "halt",
                f"lane {other.lane!r} is open but its contract could not be "
                "read; no intersection can be ruled out"))
            continue
        if new.owned_paths is None:
            continue
        for mine, theirs in _colliding(new.owned_paths, other.owned_paths):
            findings.append(Finding(
                "a", "halt",
                f"owned path {mine!r} intersects {theirs!r}, owned by open "
                f"lane {other.lane!r}"))

    # (b) work already in flight on paths this lane would own
    if new.owned_paths is not None:
        for path in dirty:
            if scope.matches(path, new.owned_paths):
                findings.append(Finding(
                    "b", "halt",
                    f"{path} is uncommitted in the tree and inside owned path "
                    f"of lane {new.lane!r}"))

    # (c) a sibling worktree with something running in it
    live_lanes: set[str] = set()
    if live_cwds is None:
        findings.append(Finding(
            "c", "warn",
            "live process cwds could not be enumerated, so no sibling worktree "
            "was checked for a running process"))
    else:
        for other in existing:
            if not other.worktree:
                continue
            # The registry stores a worktree under `~` when it is under home,
            # so an unexpanded value is a relative path whose first component
            # is literally `~` and matches no live cwd -- the check would then
            # answer "no process inside" for every sibling.
            other_tree = os.path.expanduser(other.worktree)
            inside = [cwd for cwd in live_cwds if _within(cwd, other_tree)]
            if not inside:
                continue
            live_lanes.add(other.lane)
            where = f"lane {other.lane!r} at {other.worktree} (cwd {inside[0]})"
            # A live sibling is only a collision when its material meets the
            # new lane's: the files it has already touched (the same test (d)
            # applies to an idle sibling) or the paths it declares (the same
            # test (a) applies to every sibling). A contract that cannot be
            # read proves nothing disjoint, so it halts as (a) does.
            if new.owned_paths is None or other.owned_paths is None:
                findings.append(Finding(
                    "c", "halt",
                    f"a live process is working in {where} and a contract "
                    "could not be read, so no overlap can be ruled out"))
                continue
            shared = [f for f in other.touched
                      if scope.matches(f, new.owned_paths)]
            if shared:
                findings.append(Finding(
                    "c", "halt",
                    f"a live process is working in {where}, which has already "
                    f"changed {', '.join(sorted(shared))}, owned by lane "
                    f"{new.lane!r}"))
                continue
            declared = _colliding(new.owned_paths, other.owned_paths)
            if declared:
                mine, theirs = declared[0]
                findings.append(Finding(
                    "c", "halt",
                    f"a live process is working in {where}, whose owned path "
                    f"{theirs!r} intersects {mine!r}, owned by lane "
                    f"{new.lane!r}"))

    # (d) an idle sibling that has already touched what this lane would own
    if new.owned_paths is not None:
        for other in existing:
            if other.lane in live_lanes:
                continue
            shared = [f for f in other.touched
                      if scope.matches(f, new.owned_paths)]
            if shared:
                findings.append(Finding(
                    "d", "warn",
                    f"idle lane {other.lane!r} has already changed "
                    f"{', '.join(sorted(shared))}, which this lane owns"))

    return findings


def halts(findings: list[Finding]) -> bool:
    return any(f.severity == "halt" for f in findings)
