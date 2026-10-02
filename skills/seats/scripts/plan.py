#!/usr/bin/env python3
"""Check a chosen set of seats against the run's limits.

Every rule the design fixes lives here and nowhere else, so dispatch stays a
dispatcher. The two that are easy to get backwards:

Duplication flips with permission. Copying a readonly seat only redraws the
same distribution, so it is refused. Copying a writing seat gives each copy
its own worktree and the owner picks a winner, so it is allowed. A single
"no duplicates" rule would have banned the bake-off the owner actually asked
for; a single "duplicates fine" rule would have sold correlated seats as
independent ones.

Budgets are separate, not one total. Twelve inspection seats cost reading;
three writing seats cost merging, which is a different currency and a much
steeper one.
"""

import argparse
import json
import os
import re
import subprocess
import sys

import catalog
import ledger
from verify import FIXED_ENV as FIXED_ENV

MAX_INSPECT = 12
MAX_WRITE = 3
REFUTER_PANEL_SIZES = (1, 3)

# Spec §3.9: warn (never refuse) when common part + material is roughly over
# 180k tokens. No tokenizer is measured in this repo; chars/4 is the
# conventional English/code estimate and is stated as such on the warning
# line so a reader never mistakes it for a counted token total.
PROMPT_TOKEN_WARN = 180_000


def estimate_prompt_tokens(text):
    """Rough token estimate: character count divided by four."""
    if not isinstance(text, str):
        return 0
    return (len(text) + 3) // 4


def warn_prompt_budget(briefs, file=None):
    """Print a warning if any brief exceeds PROMPT_TOKEN_WARN. Never refuses.

    ``briefs`` is an iterable of prompt strings (the full brief text each
    seat receives). The common part and material are not split out by the
    harness -- the operator embeds them in the brief -- so the whole brief
    is the upper bound on common+material. Returns the list of warnings
    printed (empty when silent) so callers and tests can assert without
    scraping stderr.
    """
    if file is None:
        file = sys.stderr
    warnings = []
    for index, brief in enumerate(briefs):
        est = estimate_prompt_tokens(brief)
        if est > PROMPT_TOKEN_WARN:
            msg = (
                f"plan warning: brief[{index}] ≈{est} tokens "
                f"(chars/4) exceeds {PROMPT_TOKEN_WARN}; cliff risk. "
                f"Not refusing."
            )
            print(msg, file=file)
            warnings.append(msg)
    return warnings

# Panel exception is keyed on catalogue group "independence", not a seat id.
# The group exists so any seat whose job is independence (today: refuter;
# tomorrow: a rename or a second seat) inherits the 1-or-3 panel rule without
# plan.py hard-coding a spelling. catalog.GROUPS names the valid groups.
_INDEPENDENCE_GROUP = "independence"


class PlanError(ValueError):
    """A chosen seat set that breaks a run limit.

    The message always describes the broken rule. When a specific seat is
    involved (unknown id, illegal clone, illegal panel size, duplicate seat
    definition), that seat is named. Budget, worktree, and empty-picks errors
    name the rule, not a seat.
    """


def is_git_repo(path="."):
    """True if path is inside a work tree. False if not. None if git failed.

    Read as bytes: ``text=True`` decodes stderr strictly, and git echoes the
    path it was handed (``fatal: cannot change to '…'``). A briefs JSON can
    carry a lone surrogate, so that decode raises before the guard runs.
    """
    try:
        proc = subprocess.run(
            ["git", "-C", path, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, timeout=10, env=FIXED_ENV,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return False
    return proc.stdout.strip() == b"true"


def _git_rev_parse(path, *rev_args):
    """Run ``git -C path rev-parse …``; return the path it printed, or None.

    Read as bytes and decoded with ``os.fsdecode``. Text mode would turn on
    universal newlines, rewriting a CR *inside* a path to LF, and ``.strip()``
    would remove trailing whitespace that is part of the name. Both produce a
    path that is not the one asked about, and when a directory by the mangled
    name exists every later samefile question is answered about it -- the one
    way this guard can fail open. Only the trailing newline git itself adds is
    removed.
    """
    try:
        proc = subprocess.run(
            ["git", "-C", path, "rev-parse", *rev_args],
            capture_output=True, timeout=10, env=FIXED_ENV,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    out = proc.stdout
    if out.endswith(b"\n"):
        out = out[:-1]
    return os.fsdecode(out) if out else None


def git_toplevel(path):
    """Return the realpath of ``git rev-parse --show-toplevel``, or None."""
    top = _git_rev_parse(path, "--show-toplevel")
    if top is None:
        return None
    try:
        return os.path.realpath(top)
    except OSError:
        return None


def git_absolute_git_dir(path):
    """Return the realpath of ``git rev-parse --absolute-git-dir``, or None.

    Identifies the per-worktree git dir (``.git`` for a main worktree,
    ``.git/worktrees/<name>`` for a linked one, ``.git/modules/<name>``
    for a submodule). Same directory means same index and status.
    """
    git_dir = _git_rev_parse(path, "--absolute-git-dir")
    if git_dir is None:
        return None
    try:
        return os.path.realpath(git_dir)
    except OSError:
        return None


def git_common_dir(path):
    """Return the realpath of the repository's common git dir, or None.

    Administrative area (objects, worktree metadata). A writing-seat cwd
    must never sit inside it.

    Derives an absolute path without ``--path-format`` (Git 2.31+), so an
    older git still yields a usable common dir: a relative answer is joined
    to ``path`` before realpath.
    """
    common = _git_rev_parse(path, "--git-common-dir")
    if common is None:
        return None
    if not os.path.isabs(common):
        common = os.path.join(path, common)
    try:
        return os.path.realpath(common)
    except OSError:
        return None


def _rel_under(inner, outer):
    """Relative path of inner within outer, or None if it is not under it.

    One walk answers both questions -- containment, and the path to hand to
    git -- using os.path.samefile (device+inode), so a case-only difference
    in spelling cannot make a real child look like a sibling. Returns "."
    when the two name the same directory.
    """
    try:
        current = os.path.realpath(inner)
        base = os.path.realpath(outer)
    except OSError:
        return None
    parts = []
    while True:
        try:
            same = os.path.samefile(current, base)
        except OSError:
            return None
        if same:
            return os.path.join(*reversed(parts)) if parts else "."
        parent = os.path.dirname(current)
        if parent == current:
            return None
        parts.append(os.path.basename(current))
        current = parent


def _path_resolves(path):
    """True if path names an existing filesystem object; False if not.

    Uses ``os.stat`` so a missing path fails closed. Catches ``ValueError``
    (NUL in path) alongside ``OSError``.
    """
    try:
        os.stat(path)
        return True
    except (OSError, ValueError):
        return False


def _tracked_in_superproject(worktree_root, path):
    """True if worktree_root tracks path; False if not; None if git/path failed.

    ``ls-files --error-unmatch`` has three outcomes, not two: tracked (0),
    genuinely not matched (1), and could-not-answer (other, typically 128).
    Only 0 and 1 are answers; any other return code is None so the guard
    fails closed.

    ``--literal-pathspecs`` (a git-global option, before the subcommand) turns
    pathspec magic off as a language. Without it a directory literally named
    ``:(x)`` exits 128 ("Invalid pathspec magic") and a valid-magic name like
    ``:(icase)q`` exits 1 — the same code as a genuine miss — so a tracked
    nested tree is read as untracked and the guard accepts.

    Read as bytes: ``text=True`` would decode stderr, which echoes the
    pathspec, and raise on a non-UTF-8 name that is simply untracked.

    Relative path is computed with ``_rel_under`` (samefile walk) so a
    case-only spelling difference cannot make a real child look external.
    Callers must pass a git-canonical path (e.g. ``toplevel(cwd)``), never
    a raw operator spelling, when the index lookup must match a case-
    sensitive git index.
    """
    if not _path_resolves(path) or not _path_resolves(worktree_root):
        return None
    rel = _rel_under(path, worktree_root)
    if rel is None:
        return False
    if rel == ".":
        return None
    try:
        proc = subprocess.run(
            ["git", "-C", worktree_root, "--literal-pathspecs",
             "ls-files", "--error-unmatch", "--", rel],
            capture_output=True, timeout=10, env=FIXED_ENV,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode == 0:
        return True
    if proc.returncode == 1:
        return False
    return None


def _index_gitlinks(worktree_root):
    """Absolute paths of every gitlink (submodule) in worktree_root's index.

    One ``ls-files`` over the whole index, with no pathspec. A pathspec would
    have to be built from the on-disk spelling, and the index keeps its own:
    a submodule directory renamed to a case variant, or checked out under a
    different Unicode normalisation, is a real gitlink the index still names
    the old way. Comparing by string misses it; comparing by inode does not.
    Dropping the pathspec also drops pathspec magic.

    The output is read as bytes and decoded with ``os.fsdecode``. Text mode
    would decode as UTF-8 and raise on one undecodable path anywhere in the
    index -- refusing every nested cwd in the repository, for a path that
    need not be near any of them -- and its universal newlines would rewrite
    a CR inside a path, leaving this rule silently inert for that submodule.
    Records are filtered while scanning so a large index is never held twice.
    None if git failed.
    """
    try:
        proc = subprocess.run(
            ["git", "-C", worktree_root, "ls-files", "-s", "-z"],
            capture_output=True, timeout=10, env=FIXED_ENV,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    out = []
    buf = proc.stdout
    start = 0
    while True:
        end = buf.find(b"\0", start)
        if end == -1:
            break
        record, start = buf[start:end], end + 1
        if not record.startswith(b"160000 "):
            continue
        _, _, path = record.partition(b"\t")
        if path:
            out.append(os.path.join(worktree_root, os.fsdecode(path)))
    return out


def _gitlink_at_or_above(worktree_root, cwd_top):
    """True if cwd_top is a tracked gitlink, or sits below one.

    ``git status`` recurses into submodules, so a change at or under a
    gitlink surfaces in the superproject as ``M <gitlink>`` and moves the run
    root's rev. Containment is decided by ``_rel_under``'s samefile walk, so
    the index's spelling and the filesystem's spelling need not match; a
    gitlink whose directory no longer exists simply contains nothing.
    None if git failed.
    """
    gitlinks = _index_gitlinks(worktree_root)
    if gitlinks is None:
        return None
    for gitlink in gitlinks:
        if _rel_under(cwd_top, gitlink) is not None:
            return True
    return False


# Guard outcomes for a writing seat cwd against run_root.
_GUARD_ACCEPT = "accept"
_GUARD_UNDER_REVIEW = "under_review"
_GUARD_GIT_FAILED = "git_failed"


def _cwd_guard_verdict(cwd, run_root):
    """Classify cwd relative to the tree under review.

    Let GDc = absolute-git-dir(cwd), GDr = absolute-git-dir(run_root),
    T = toplevel(run_root), Cc = toplevel(cwd),
    COMMON = git-common-dir(run_root). Any of these None -> git_failed.

    1. samefile(GDc, GDr) -> under_review (one worktree: one index, one status)
    2. samefile(Cc, T) -> under_review (one working tree, two git dirs)
    3. cwd inside COMMON -> under_review (administrative area)
    4. Cc under T -> nested worktree or submodule; refuse if cwd_top is at
       or under a tracked gitlink (inode containment, not path-string
       equality), else refuse if T tracks cwd_top
    5. T under Cc -> under_review (cwd encloses the run root)
    6. Otherwise -> accept
    """
    if not _path_resolves(cwd) or not _path_resolves(run_root):
        return _GUARD_GIT_FAILED

    cwd_git = git_absolute_git_dir(cwd)
    root_git = git_absolute_git_dir(run_root)
    if cwd_git is None or root_git is None:
        return _GUARD_GIT_FAILED
    try:
        same_git = os.path.samefile(cwd_git, root_git)
    except OSError:
        return _GUARD_GIT_FAILED
    if same_git:
        return _GUARD_UNDER_REVIEW

    top = git_toplevel(run_root)
    cwd_top = git_toplevel(cwd)
    if top is None or cwd_top is None:
        return _GUARD_GIT_FAILED
    try:
        same_top = os.path.samefile(cwd_top, top)
    except OSError:
        return _GUARD_GIT_FAILED
    if same_top:
        return _GUARD_UNDER_REVIEW

    common = git_common_dir(run_root)
    if common is None:
        return _GUARD_GIT_FAILED
    if not _path_resolves(common):
        return _GUARD_GIT_FAILED
    if _rel_under(cwd, common) is not None:
        return _GUARD_UNDER_REVIEW

    # Nested worktree or submodule: Cc under T. Two independent questions,
    # neither of which subsumes the other: the index may track cwd_top by
    # path, and cwd_top may sit at or under a gitlink whose directory the
    # index no longer names the way the disk does. Both refuse, so the order
    # changes no verdict -- measured across 21 layouts, swapping them leaves
    # every one identical. It is written gitlink-first because that check
    # answers by inode and does not depend on the spelling.
    rel = _rel_under(cwd_top, top)
    if rel is not None and rel != ".":
        gitlink = _gitlink_at_or_above(top, cwd_top)
        if gitlink is None:
            return _GUARD_GIT_FAILED
        if gitlink:
            return _GUARD_UNDER_REVIEW
        tracked = _tracked_in_superproject(top, cwd_top)
        if tracked is None:
            return _GUARD_GIT_FAILED
        if tracked:
            return _GUARD_UNDER_REVIEW
        return _GUARD_ACCEPT

    # Cwd encloses the run root: T properly under Cc (equality is step 2).
    rel_encl = _rel_under(top, cwd_top)
    if rel_encl is not None and rel_encl != ".":
        return _GUARD_UNDER_REVIEW

    return _GUARD_ACCEPT


def _panel_sizes_text(sizes):
    return " or ".join(str(n) for n in sizes)


# A path a brief names: at least one directory segment and a dotted basename,
# so a bare word and a sentence's final full stop are not candidates. It is not
# matched against any repository layout -- the whole rule is to resolve the
# string twice and compare, so a token that resolves nowhere is not a finding.
BRIEF_PATH = re.compile(
    r"(?<![\w/.-])((?:[\w.-]+/)+[\w.-]+\.[A-Za-z0-9]{1,6})(?![\w/])")


def root_mismatches(seat_briefs, run_root):
    """(seat, path) pairs a brief names that a worker in the run root cannot open.

    A brief writes its subject's paths relative to the repository, because that
    is how the repository's own documents write them. The worker is launched in
    ``--cwd``. When those two are not the same directory, every such path is a
    path the worker cannot open, and a seat that could not read its subject
    answers from the brief alone -- which has the shape of a finding without
    being one.

    Measured 2026-10-02 over every loop under ``~/.claude/seats-rounds`` that
    recorded a cwd, n=20 with the run root still on disk: in 19 the run root IS
    its own git toplevel, so this rule has nothing to compare and is inert by
    construction, not by luck. The twentieth is ``doc-roles-3-1ad09732``, whose
    cwd is ``<repo>/_dev/plan`` while its plan is
    ``<repo>/_dev/plan/doc-roles-3.md``: it fires in 11 of that loop's 15
    rounds, on 22 distinct paths and 101 distinct (seat, path) pairs,
    including every seat's citation of the plan under review itself. So the
    rule fires on one loop in twenty and that loop is the broken one.

    The first rule measured was wider -- a token that resolves under ANY
    ancestor of the run root -- and it was wrong in a way worth recording,
    because it looked right: 14 hits on the same known-bad round and 0 on a
    correct one. Swept over the whole history it named four more loops, and all
    four were correct briefs. Three wrote a path under the owner's home -- a
    host settings file and a state directory, each named relative to home --
    and one wrote an explicit ``../``; the home directory is an ancestor of
    every run root on this machine and is not a tree any run is about. Narrowing the
    outer bound from "an ancestor" to "the repository the run root sits in"
    took those four to zero and left the 99 standing.

    Fails open. git not answering, or a run root that is not under the toplevel
    git named for it, returns no mismatch: this reads prose for path-shaped
    strings, and a guess about a brief is not grounds to refuse a run.
    """
    top = git_toplevel(run_root)
    if top is None:
        return ()
    rel = _rel_under(run_root, top)
    if rel is None or rel == ".":
        return ()
    out = []
    seen = set()
    for seat, brief in seat_briefs:
        for name in BRIEF_PATH.findall(brief or ""):
            if (seat, name) in seen:
                continue
            seen.add((seat, name))
            if _path_resolves(os.path.join(run_root, name)):
                continue
            if _path_resolves(os.path.join(top, name)):
                out.append((seat, name))
    return tuple(out)


def check_run_root(seat_briefs, run_root, allow_outside_root=None):
    """Raise PlanError unless the run root encloses the brief paths.

    Beside check_external and check_evidence_kinds, and for their reason: it
    asks whether this run can be read afterwards, not whether the seat set is
    legal. Unlike those two it is called from dispatch.py alone, because the
    question is about brief text and plan.py's command line takes seat ids.

    allow_outside_root is the reason the mismatch stands, or None. A blank
    reason is refused the way --without-external's is: the flag exists so the
    run states the oddity in its own command line, and a flag with nothing
    behind it states nothing.
    """
    mismatches = root_mismatches(seat_briefs, run_root)
    if not mismatches:
        return
    if allow_outside_root is None:
        shown = ", ".join(f"{seat} -> {name}" for seat, name in mismatches[:4])
        if len(mismatches) > 4:
            shown += f", and {len(mismatches) - 4} more"
        raise PlanError(
            f"the run root does not enclose the brief paths. --cwd is "
            f"{run_root}, which sits inside the repository "
            f"{git_toplevel(run_root)}, and {len(mismatches)} path(s) the "
            f"briefs name resolve only from that repository root: {shown}. A "
            "worker launched in --cwd cannot open its own subject, and a seat "
            "that did not read what it was asked about still returns "
            "findings. Pass the repository root as --cwd, or "
            "--allow-outside-root with the reason"
        )
    if not allow_outside_root.strip():
        raise PlanError(
            "--allow-outside-root needs the reason. A bare opt-out is the "
            "same run with a flag in front of it"
        )


def check_external(chosen, without_external=None):
    """Raise PlanError unless a first-wave panel carries `external`.

    Separate from validate, and called by the two entry points that start a
    run rather than by the structural check itself. validate answers "is this
    set legal" -- budgets, worktrees, duplicate readonly seats -- and its
    tests pick whatever seats make each rule clearest. This answers "is this
    panel one-sided", which is a question about a run, so it belongs beside
    the run. Both `plan.py` (the set a session checks before dispatching) and
    `dispatch.py` (the dispatch itself) call it, so there is no path that
    starts a panel without passing it.

    `external` reads the world and withholds this repository's implementation.
    Every other readonly seat is reasoning about the same bytes, so a panel
    without it can only establish that the tree agrees with itself. Measured
    2026-10-01 over every loop directory under ~/.claude/seats-rounds, n=20
    loops and 281 rounds: `external` appears in none of them, while all four
    of coldread, assumption, attacker and citation appear together in 17, which
    is the reflexive default the skill warns about in prose and nothing
    refused. Ten of the seventeen seats have never been dispatched at all. Its
    one recorded run returned 16 findings, all unique and all resting on
    sources outside the tree, and they contradicted the mechanism's premises
    rather than its spelling.

    Count the directories, not registry.json: `rounds.py close` pops the
    closed loop's row, so the registry holds the live loops and is not the
    record of what this machine has run. An earlier reading of this same
    question off the registry reported n=16 and 11, both understated.

    Second-wave seats are exempt because they cannot run in a first wave at
    all: `outside` and `completeness` take `findings` as material, so a
    dispatch of those alone is the second wave and has no first-wave panel to
    put `external` beside. A writing-only set is exempt for the same reason --
    it has no inspection dimension to be one-sided about.

    without_external is the reason the panel omits it, or None. A blank
    reason is refused: the flag exists so the run states the omission in its
    own command line, the way --substitute-runtime does, and a flag with
    nothing behind it states nothing.
    """
    inspects = [s for s in chosen if s.permission != "write"]
    first_wave = [s for s in inspects if "findings" not in (s.material or [])]
    if not first_wave or any(s.id == "external" for s in first_wave):
        return
    if without_external is None:
        raise PlanError(
            "no `external` seat. A readonly panel reads the bytes this "
            "repository already has; `external` is the only seat that reads "
            "the world instead, and it appears in none of the 20 loops this "
            "machine has ever run. Add it, or pass --without-external with "
            "the reason, which the run then records in its own command line"
        )
    if not without_external.strip():
        raise PlanError(
            "--without-external needs the reason. A bare opt-out is the same "
            "omission with a flag in front of it"
        )


def check_evidence_kinds(chosen, without_evidence_mix=None):
    """Raise PlanError unless a first-wave panel can produce two kinds of evidence.

    Beside check_external and for the same reason: this is a question about a
    run, not about whether the set is structurally legal, so it is called from
    the two entry points that start one rather than from validate.

    A withhold changes what a seat believes going in. It does not change what
    the seat can do, and the record says that is the binding constraint.
    Measured 2026-10-01 over every ledger under ~/.claude/seats-rounds,
    n=3228 findings: 3137 are `text_at`, 97 percent, against 72
    `url_resolves`, 12 `command_result`, 5 `count_relation` and 2 `symbol`.
    Nobody ran a command to settle a question twelve times in the whole
    history of the tool. The catalogue explains it: of the 17 seats, all 17
    can assert `text_at`, 4 carry `grep`, 3 carry `web`, and 2 are allowed
    `command_result`. The reflexive default four are three `read`-only seats
    and one with `grep`.

    What that costs was measured the same day, n=915 seat instances: 751 of
    them, 82 percent, reached no subject the other seats on their panel did
    not also reach, and the median unique-subject rate is exactly 0.000. The
    rule rests on that and on nothing else. The sentence that used to stand
    here -- that the first verifiable-mode run scored the four-seat default and
    a single unwithheld worker at the same 4 of 5, the same hits and the same
    miss -- is withdrawn: d-ah-20261001-200228 superseded
    d-ah-20261001-181856, and that 4-of-5 pair came from a hand re-score the
    unit itself rejected as not derivable from anything measured. Under
    `locus_of`, the ruler this code ships, the same saved results score the
    panel 3 of 5 and the baseline 1 of 5 at n=5 key items, a gap
    `wilson_verdict` does not resolve until about n=30. So the record does not
    say four readers return one reader's answer. It says they reach the same
    subjects, which is enough for this rule and is all it claims.

    So the rule is about capability and not about count: a first-wave panel of
    two or more inspection seats must be able to assert something other than a
    quoted line. One seat is exempt because there is nothing for it to
    duplicate -- grill-plan's frame-doubt gate dispatches exactly one -- and a
    writing-only set is exempt because it has no inspection dimension.

    A panel that satisfies check_external satisfies this one too: `external`
    carries `web`. The two rules were derived from different measurements and
    happen to agree, which is worth saying rather than collapsing them.

    without_evidence_mix is the reason the panel is single-kind, or None. A
    blank reason is refused on the same ground as --without-external: the flag
    exists so the run states the narrowing in its own command line.
    """
    inspects = [s for s in chosen if s.permission != "write"]
    first_wave = [s for s in inspects if "findings" not in (s.material or [])]
    if len(first_wave) < 2:
        return
    kinds = set()
    for seat in first_wave:
        kinds |= ledger.evidence_kinds(seat)
    if len(kinds) > 1:
        return
    if without_evidence_mix is None:
        raise PlanError(
            "every seat on this panel can only quote a line. `text_at` is "
            "97% of the 3228 findings this machine has ever recorded, and 751 "
            "of 915 seat instances reached no subject another seat on their "
            "panel did not also reach. Add a seat that carries "
            "`grep`, `web` or `shell` -- enumerate, reach, refuter, external, "
            "primary, outside, execute, repro -- or pass "
            "--without-evidence-mix with the reason, which the run then "
            "records in its own command line"
        )
    if not without_evidence_mix.strip():
        raise PlanError(
            "--without-evidence-mix needs the reason. A bare opt-out is the "
            "same panel with a flag in front of it"
        )


def validate(picks, seats, in_git_worktree, cwds=None, run_root=None):
    """Return the picked seats in order, or raise PlanError.

    Unknown seat ids are fatal on their own and named in the message. Every
    other violation is collected and raised together so a caller sees the full
    illegal set. Budget, worktree, and empty-picks errors name the rule; seat-
    specific errors name the seat.

    cwds is a list the same length as picks, each entry a path or None.
    Passing None for the whole argument means no seat has a per-seat cwd.
    Writing seats require a distinct git-worktree cwd each; inspection seats
    must not carry one.

    run_root is the tree under review (dispatch --cwd). A writing seat whose
    cwd shares the run root's worktree (same absolute-git-dir or same
    toplevel), sits inside the repository common dir, is a tracked nested
    path under the worktree toplevel, or encloses the run root, is refused.
    A separate linked worktree is accepted. Unresolvable paths and git
    failures are refused with an explicit git-failed message: the guard
    fails closed.

    Whether the panel is one-sided is a separate question, asked by
    check_external beside the run rather than here.
    """
    if type(in_git_worktree) is not bool:
        raise TypeError(
            f"in_git_worktree must be bool, not {type(in_git_worktree).__name__}"
        )

    if not picks:
        raise PlanError("No seats chosen. Pick at least one seat")

    seen_ids = set()
    for s in seats:
        if s.id in seen_ids:
            raise PlanError(
                f"seats list has duplicate id {s.id!r}. "
                "Fix the catalogue definition"
            )
        seen_ids.add(s.id)

    by_id = {s.id: s for s in seats}

    unknowns = [pick for pick in picks if pick not in by_id]
    if unknowns:
        named = ", ".join(repr(u) for u in unknowns)
        raise PlanError(
            f"unknown seat {named}. Catalogue has: "
            f"{', '.join(sorted(by_id))}"
        )

    chosen = [by_id[pick] for pick in picks]
    writes = [s for s in chosen if s.permission == "write"]
    inspects = [s for s in chosen if s.permission != "write"]

    errors = []

    if cwds is None:
        resolved_cwds = [None] * len(picks)
    else:
        if len(cwds) != len(picks):
            errors.append(
                f"cwds length {len(cwds)} does not match picks length "
                f"{len(picks)}"
            )
            resolved_cwds = None
        else:
            resolved_cwds = list(cwds)

    if len(inspects) > MAX_INSPECT:
        errors.append(
            f"inspection seats: {len(inspects)}. Cap is {MAX_INSPECT}"
        )
    if len(writes) > MAX_WRITE:
        errors.append(
            f"writing seats: {len(writes)}. Cap is {MAX_WRITE}"
        )
    if writes and not in_git_worktree:
        errors.append(
            "Writing seats may only be chosen in a git repo. Without a "
            "worktree to cut, replace them with readonly seats"
        )

    counts = {}
    for seat in chosen:
        counts[seat.id] = counts.get(seat.id, 0) + 1

    for seat_id, count in counts.items():
        seat = by_id[seat_id]
        # Independence seats form a panel; every count consults REFUTER_PANEL_SIZES.
        if seat.group == _INDEPENDENCE_GROUP:
            if count not in REFUTER_PANEL_SIZES:
                allowed = _panel_sizes_text(REFUTER_PANEL_SIZES)
                errors.append(
                    f"{seat_id} must be {allowed} ({count} seats were chosen). "
                    "Panel size is limited to sizes where a majority can form "
                    "without a tie"
                )
            continue
        if count > 1 and seat.permission != "write":
            errors.append(
                f"cannot duplicate seat {seat_id!r} to {count} copies. A "
                "readonly seat only redraws the same probability distribution. "
                "Change the seat type"
            )

    if resolved_cwds is not None:
        write_cwd_owners = {}
        for index, (seat, cwd) in enumerate(zip(chosen, resolved_cwds)):
            if cwd is None:
                if seat.permission == "write":
                    errors.append(
                        f"seat {seat.id!r}: writing seat has no cwd and would "
                        f"run in the main tree; cut a worktree and pass it"
                    )
                continue
            if seat.permission != "write":
                errors.append(
                    f"seat {seat.id!r}: cwd is only for writing seats "
                    f"(inspection seats read the tree under review)"
                )
                continue
            # Empty cwd is its own refusal: is_git_repo("") returns True
            # because `git -C ""` is a no-op against the process cwd, and
            # the later guard would then name "git failed … against the run
            # root" which is the wrong cause.
            if cwd == "":
                errors.append(
                    f"seat {seat.id!r}: cwd is empty; a writing seat needs "
                    f"a worktree path"
                )
                continue
            inside = is_git_repo(cwd)
            if inside is None:
                errors.append(
                    f"seat {seat.id!r}: git failed while checking cwd "
                    f"{cwd!r}; refusing"
                )
                continue
            if not inside:
                errors.append(
                    f"seat {seat.id!r}: cwd {cwd!r} is not a git worktree"
                )
                continue
            if run_root is not None:
                verdict = _cwd_guard_verdict(cwd, run_root)
                if verdict == _GUARD_UNDER_REVIEW:
                    errors.append(
                        f"seat {seat.id!r}: cwd {cwd!r} is the tree under "
                        f"review; cut a worktree and pass that instead"
                    )
                    continue
                if verdict == _GUARD_GIT_FAILED:
                    errors.append(
                        f"seat {seat.id!r}: git failed while checking cwd "
                        f"{cwd!r} against the run root; refusing"
                    )
                    continue
            # Two writing seats sharing one cwd is not a bake-off.
            # Compare resolved paths so "./wt" and "wt" count as the same.
            try:
                cwd_key = os.path.realpath(cwd)
            except OSError:
                cwd_key = cwd
            owner = write_cwd_owners.get(cwd_key)
            if owner is not None:
                errors.append(
                    f"seat {seat.id!r} and {owner!r} share cwd {cwd!r}; "
                    f"each writing seat needs its own worktree"
                )
            else:
                write_cwd_owners[cwd_key] = seat.id

    if errors:
        raise PlanError("\n".join(errors))
    return chosen


def assign_seat_cwds(picks, specs):
    """Map repeatable ``--seat-cwd id=path`` onto picks, in order.

    Returns a list the same length as picks, or None when specs is empty so
    ``validate(cwds=None)`` keeps the inspection-only shape. Each ``id=path``
    fills the next pick of that id. An id with no remaining pick, a spec
    missing ``=``, or an empty id or path, raises PlanError: the mismatch
    is named rather than silently dropped. Picks with no spec stay None;
    validate then applies the writing-seat rules. This is the same cwds
    list dispatch.py builds from briefs.json.
    """
    if not specs:
        return None
    cwds = [None] * len(picks)
    next_index = {}
    for spec in specs:
        if not isinstance(spec, str) or "=" not in spec:
            raise PlanError(f"--seat-cwd {spec!r} is not id=path")
        seat_id, _, path = spec.partition("=")
        if not seat_id or not path:
            raise PlanError(f"--seat-cwd {spec!r} is not id=path")
        start = next_index.get(seat_id, 0)
        slot = None
        for index in range(start, len(picks)):
            if picks[index] == seat_id:
                slot = index
                break
        if slot is None:
            raise PlanError(
                f"--seat-cwd {seat_id!r}: no unmatched pick of that id"
            )
        cwds[slot] = path
        next_index[seat_id] = slot + 1
    return cwds


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("picks", nargs="*", help="seat ids, repeat for a bake-off")
    ap.add_argument(
        "--cwd", default=".",
        help="tree under review (dispatch --cwd); tested for a git worktree",
    )
    ap.add_argument(
        "--seat-cwd", action="append", metavar="ID=PATH", default=None,
        help="worktree for writing seat ID; repeat for a bake-off",
    )
    ap.add_argument(
        "--without-external", metavar="REASON", default=None,
        help="run a first-wave panel with no `external` seat, for this reason",
    )
    ap.add_argument(
        "--without-evidence-mix", metavar="REASON", default=None,
        help=("run a first-wave panel whose seats can only quote a line, "
              "for this reason"),
    )
    args = ap.parse_args(argv)
    try:
        seats = catalog.load()
    except (OSError, ValueError) as exc:
        print(f"catalogue error: {exc}", file=sys.stderr)
        return 1
    in_git = is_git_repo(args.cwd)
    if in_git is None:
        print(
            f"plan error: git failed while checking cwd {args.cwd!r}; refusing",
            file=sys.stderr,
        )
        return 1
    try:
        cwds = assign_seat_cwds(args.picks, args.seat_cwd)
        chosen = validate(
            args.picks, seats, in_git,
            cwds=cwds, run_root=os.path.abspath(args.cwd),
        )
        check_external(chosen, args.without_external)
        check_evidence_kinds(chosen, args.without_evidence_mix)
    except PlanError as exc:
        print(f"plan error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps([s.__dict__ for s in chosen], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
