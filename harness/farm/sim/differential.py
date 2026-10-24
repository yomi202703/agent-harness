#!/usr/bin/env python3
"""Replay a model event sequence against the real gate, in a real repository.

A simulator that disagrees only with itself produces findings nobody can act
on. `model.py` is a hand copy of `integrate.py`, `attest.py` and `hookcheck.py`;
a violation it reports is a claim about the copy until the same sequence has
been driven through the originals. This module drives it.

Three answers, and only three:

  reproduced: ...     the real repository reached the state the model reached,
                      and the model's violation stands over that state
  not-reproduced: ... the replay ran, and the real repository went somewhere
                      the model did not ── or nowhere the invariants object to
  cannot-replay: ...  the sequence contains a step this module cannot perform
                      faithfully, named

Nothing is ever approximated into the first two. An approximated replay is not
evidence: it either invents a hole the code does not have or hides one it does.
When a step cannot be performed as written, the whole sequence comes back as
`cannot-replay` naming that step, before anything touches disk.

What cannot be replayed, and why:

  AdvanceClock with a nonzero delta   integrate.land and hookcheck.check_commit both
                                      read `time.time()` and take no injected
                                      clock. The only faithful replay of "300
                                      seconds passed" is 300 seconds, and a
                                      test that sleeps past a ttl is not a
                                      test. Every I7 counterexample lands here.
  Work with a head that is not 40 hex  no real git head is anything else, so
                                      the state the model is describing has no
                                      realisation on disk (this is what the
                                      model's gate (e) is about)
  BareMerge naming a commit no Work    there is no object to merge
  a name or path git cannot carry      quoting, `..`, absolute paths
  a BareMerge that conflicts          the model has no conflict state for a
                                      plain merge; the replay aborts it and
                                      says so. A conflicting landing is
                                      modelled: integrate.py refuses it with
                                      main untouched, and so does the model

How the model's synthetic world is realised, exactly and not approximately:

  `Lane.head` is a synthetic 40-hex id whose first nibble encodes `fix:`. Each
  `Work` resets the lane branch to the lane's base commit and lays down one
  commit carrying the whole accumulated `touched` set ── which is precisely the
  shape the model describes ("the model's lane is a single tip commit named
  by `Lane.head`", model's module docstring on model.Lane). The model id is
  written into the subject, so the real commit is unique and maps back without
  a second index.

  `WriteReceipt(tree=T)` writes the real tree id when T is a tree some `Work`
  produced, and writes T itself when it is not. Both are true statements: the
  receipt either names this tree or names something that is not this tree, and
  `receipts.check_receipts` compares the two ids for equality and nothing else.

  `RewriteContract(new_sha=S)` adds (or, when S is the anchored sha again,
  removes) a key in the contract's toml. The hash is taken over the parsed
  value (contract.sha256_of), so this moves it exactly as an edit to a path glob
  would.

  The contract's acceptance argv is `run <name>` (model.acceptance_argv), and
  landing runs it for real on the merge candidate. `_build` puts a `run`
  command on the replay's PATH that computes `model.acceptance_exit` from the
  candidate checkout: red on two or more files under `breaks-<name>/`, green
  otherwise. It is the model's rule, executed, not a stand-in that always
  passes.

  `Integrate(crash_after="mint")` runs the real `integrate.py` with
  `.git/index.lock` held. Building the candidate and running its acceptance
  touch no index of the main worktree, so it mints, and its fast-forward of
  main then dies on the lock ── the same durable state a killed process
  leaves. The postcondition (an attestation exists for the head, and main did
  not move) is checked afterwards whenever the run got as far as minting,
  which is when --check-only says ready or stale-ready and the run did not
  stop at "nothing to land" or a refused candidate; if it does not hold, the
  sequence comes back as `cannot-replay` rather than as a finding.

  After the last step, every lane's real `--check-only` exit is compared with
  `model.check_only`: ready 0, stale-ready 3, refused 1, conflict or failing
  earlier overlapping row's acceptance 5. Earlier rows are bounded by the
  landing lane's original base. Not after a
  `Restart`, which in the model drops receipts and dirt that stay on disk
  (see below), so the two would disagree for a reason already named.

  `Crash` is a no-op because every replayed step is already a separate process
  that ran to completion. `Restart` is a no-op because nothing the model
  restarts is process-resident. The model's `Restart` also drops the lane's
  receipts, which real restarts do not ── receipt files are on disk. That is a
  divergence in the model, and it surfaces here as `not-reproduced`, which is
  the honest answer and more use than a refusal.

This is the one module under `sim/` that touches disk. The repository it builds
is a fresh one under the system temp directory, and `repo` is read only as the
source of the real farm modules and the hook. The plan asked for a temp tree
under `repo`; it is not built there because a nested tree shows up in
`git status --untracked-files=all` at the repository root, which is the input
`open_lane.py`'s collision gate reads, and because other sessions keep live
untracked files under `_dev/`.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import invariants, model

# The farm modules the replay repository needs. Named, not globbed: `sim/` is a
# sibling here and a directory copy would drag it in.
FARM_MODULES = ("attest", "contract", "fixgate", "hookcheck", "integrate",
                "receipts", "registry", "scope", "spec")
# spec.py imports the TODO v3 implementation from the install root's scripts/.
TODO_V3 = ("scripts", "todo_v3.py")
HOOK = ("scripts", "git-hooks", "reference-transaction")
# The contract's acceptance command, as model.acceptance_exit defines it.
RUN_STUB = """#!/bin/sh
# run <name>: red on two or more files under breaks-<name>/ (model.acceptance_exit)
n=$(find "breaks-$1" -type f 2>/dev/null | wc -l)
[ "$n" -lt 2 ]
"""

_SAFE_NAME = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_SAFE_PATH = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9./*_-]*\Z")
_HEX40 = re.compile(r"\A[0-9a-f]{40}\Z")
# Fixed so a replay of the same events builds the same commits.
_EPOCH = 1700000000


class CannotReplay(Exception):
    """A step could not be performed as written. Carries the reason verbatim."""


# ------------------------------------------------------------------ scanning

def _safe_path(path: str) -> bool:
    return bool(_SAFE_PATH.match(path)) and ".." not in path.split("/")


def unreplayable(events: list) -> str | None:
    """The first step in `events` that cannot be replayed faithfully, or None.

    Runs over the whole sequence before anything is built, so a sequence that
    is going to come back `cannot-replay` never leaves a repository behind.
    """
    heads = {event.head for event in events if isinstance(event, model.Work)}
    for index, event in enumerate(events):
        where = f"event {index} {type(event).__name__}"
        if isinstance(event, model.AdvanceClock):
            if event.mint_delta or event.consume_delta:
                return (f"{where}(mint_delta={event.mint_delta!r}, "
                        f"consume_delta={event.consume_delta!r}): integrate.py "
                        "and hookcheck.py both read time.time() with no "
                        "injection point, so the only faithful replay of a "
                        "clock move is waiting it out")
        elif isinstance(event, model.OpenLane):
            if not _SAFE_NAME.match(event.name):
                return f"{where}: {event.name!r} is not a usable branch name"
            bad = [p for p in event.owned if not _safe_path(p)]
            if bad:
                return f"{where}: owned path {bad[0]!r} is not writable as a path"
            bad_names = [a for a in event.acceptance if not _SAFE_NAME.match(a)]
            if bad_names:
                return (f"{where}: acceptance name {bad_names[0]!r} is not "
                        "usable as a receipt filename")
        elif isinstance(event, model.Work):
            if not _HEX40.match(event.head):
                return (f"{where}(head={event.head!r}): a real git head is "
                        "always 40 hex, so this lane state has no realisation "
                        "on disk")
            bad = [p for p in event.touched if not _safe_path(p)]
            if bad:
                return f"{where}: touched path {bad[0]!r} is not writable as a path"
        elif isinstance(event, model.WriteReceipt):
            if not _SAFE_NAME.match(event.acceptance_name):
                return (f"{where}: {event.acceptance_name!r} is not usable as a "
                        "receipt filename")
        elif isinstance(event, model.BareMerge):
            if event.commit not in heads:
                return (f"{where}(commit={event.commit!r}): no Work in this "
                        "sequence creates that commit, so there is no object "
                        "to merge")
    return None


# ------------------------------------------------------------ the replay repo

@dataclass
class _Replay:
    root: Path
    repo: Path
    source: Path
    env: dict[str, str]
    registry: object
    worktrees: dict[str, Path] = field(default_factory=dict)
    base: dict[str, str] = field(default_factory=dict)
    owned: dict[str, tuple[str, ...]] = field(default_factory=dict)
    acceptance: dict[str, tuple[str, ...]] = field(default_factory=dict)
    anchor: dict[str, str] = field(default_factory=dict)
    real_of: dict[str, str] = field(default_factory=dict)
    model_of: dict[str, str] = field(default_factory=dict)
    tree_of: dict[str, str] = field(default_factory=dict)
    clock: int = 0

    def git(self, cwd: Path, *args: str, check: bool = True
            ) -> subprocess.CompletedProcess:
        env = dict(self.env)
        self.clock += 1
        stamp = f"{_EPOCH + self.clock} +0000"
        env["GIT_AUTHOR_DATE"] = stamp
        env["GIT_COMMITTER_DATE"] = stamp
        result = subprocess.run(("git", "-C", str(cwd)) + args,
                                capture_output=True, text=True, env=env)
        if check and result.returncode != 0:
            raise CannotReplay(
                f"git {' '.join(args)} failed in the replay repository: "
                f"{result.stderr.strip()}")
        return result

    def out(self, cwd: Path, *args: str) -> str:
        return self.git(cwd, *args).stdout.strip()

    @property
    def attest_dir(self) -> Path:
        return self.repo / "_dev" / "farm" / "attest"


def _load_registry(farm: Path):
    spec = importlib.util.spec_from_file_location(
        "farm_registry_replay", farm / "registry.py")
    if spec is None or spec.loader is None:  # pragma: no cover - install error
        raise CannotReplay("differential: cannot load registry.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _build(root: Path, source: Path) -> _Replay:
    """A repository with the real farm modules and the real hook installed."""
    for name in FARM_MODULES:
        if not (source / "harness" / "farm" / f"{name}.py").is_file():
            raise CannotReplay(
                f"{source} carries no harness/farm/{name}.py, so the real gate "
                "cannot be run from it")
    hook_source = source.joinpath(*HOOK)
    if not hook_source.is_file():
        raise CannotReplay(f"{source} carries no {'/'.join(HOOK)}")
    if not source.joinpath(*TODO_V3).is_file():
        raise CannotReplay(f"{source} carries no {'/'.join(TODO_V3)}")

    repo = root / "repo"
    repo.mkdir(parents=True)
    env = dict(os.environ)
    # The host's global hooks and identity must not reach the replay.
    env["GIT_CONFIG_GLOBAL"] = str(root / "absent-gitconfig")
    env["GIT_CONFIG_SYSTEM"] = str(root / "absent-gitconfig")
    env["GIT_TERMINAL_PROMPT"] = "0"
    bin_dir = root / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "run"
    stub.write_text(RUN_STUB, encoding="utf-8")
    stub.chmod(0o755)
    env["PATH"] = str(bin_dir) + os.pathsep + env.get("PATH", "")

    # The farm's code sits in an install root outside the repository, which
    # holds only its data in contracts/ (d-ah-20261015-132529).
    farm = root / "install" / "harness" / "farm"
    farm.mkdir(parents=True)
    for name in FARM_MODULES:
        shutil.copyfile(source / "harness" / "farm" / f"{name}.py",
                        farm / f"{name}.py")
    root.joinpath("install", TODO_V3[0]).mkdir()
    shutil.copyfile(source.joinpath(*TODO_V3), root.joinpath("install", *TODO_V3))
    (repo / "contracts").mkdir()
    (repo / "contracts" / "lanes.jsonl").write_text("", encoding="utf-8")

    state = _Replay(root=root, repo=repo, source=source, env=env,
                    registry=_load_registry(farm))
    state.git(repo, "init", "-q", "-b", "main")
    state.git(repo, "config", "user.email", "replay@example.invalid")
    state.git(repo, "config", "user.name", "replay")
    state.git(repo, "config", "commit.gpgsign", "false")
    state.git(repo, "add", "--", "contracts")
    state.git(repo, "commit", "-q", "--allow-empty", "-m", "base")

    # Only reference-transaction. Pointing at scripts/git-hooks whole would
    # bring the pre-commit hooks, which refuse outside this repository.
    hooks = root.joinpath("install", *HOOK[:-1])
    hooks.mkdir(parents=True)
    hook = hooks / "reference-transaction"
    shutil.copyfile(hook_source, hook)
    hook.chmod(0o755)
    state.git(repo, "config", "core.hooksPath", str(hooks))
    return state


# ----------------------------------------------------------------- contracts

def _toml_list(values) -> str:
    return json.dumps([str(v) for v in values], ensure_ascii=False)


def _contract_text(lane: str, owned: tuple[str, ...],
                   acceptance: tuple[str, ...], marker: str | None) -> str:
    lines = [f'lane = "{lane}"',
             f"owned_paths = {_toml_list(owned)}",
             "forbidden_paths = []",
             'on_deviation = "stop_and_report"']
    if marker is not None:
        # Ignored by contract.load, counted by contract.sha256_of, which hashes
        # the parsed value. This is a contract edit, not a comment.
        lines.append(f'replay_rewrite = "{marker}"')
    for name in acceptance:
        lines += ["", "[[acceptance]]", f'name = "{name}"',
                  f"command = {_toml_list(model.acceptance_argv(name))}"]
    return "\n".join(lines) + "\n"


def _write_contract(state: _Replay, lane: str, marker: str | None) -> None:
    path = state.repo / "contracts" / f"{lane}.toml"
    path.write_text(_contract_text(lane, state.owned[lane],
                                   state.acceptance[lane], marker),
                    encoding="utf-8")


# ------------------------------------------------------------------- the steps

def _open_lane(state: _Replay, event) -> None:
    ref = state.out(state.repo, "for-each-ref", "--format=%(refname:short)",
                    f"refs/heads/lane/{event.name}")
    if event.name in state.worktrees or ref:
        return  # registry.append refuses a second registration of one name
    state.owned[event.name] = tuple(event.owned)
    state.acceptance[event.name] = tuple(event.acceptance)
    state.anchor[event.name] = event.contract_sha
    _write_contract(state, event.name, None)
    state.git(state.repo, "add", "--", f"contracts/{event.name}.toml")
    state.git(state.repo, "commit", "-q", "-m", f"chore: contract {event.name}")
    base = state.out(state.repo, "rev-parse", "HEAD")

    worktree = state.root / "lanes" / event.name
    digest = _contract_sha(state, event.name)
    state.registry.append(
        state.repo / "contracts" / "lanes.jsonl",
        state.registry.LaneEntry(
            lane=event.name, worktree=str(worktree),
            contract=f"contracts/{event.name}.toml", contract_sha256=digest,
            base_commit=base, opened_at="2026-08-05T00:00:00Z"))
    state.git(state.repo, "worktree", "add", "-q", "-b",
              f"lane/{event.name}", str(worktree), base)
    state.worktrees[event.name] = worktree
    state.base[event.name] = base


def _contract_sha(state: _Replay, lane: str) -> str:
    spec = importlib.util.spec_from_file_location(
        "farm_contract_replay", state.root / "install" / "harness" / "farm" / "contract.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    try:
        return module.sha256_of(state.repo / "contracts" / f"{lane}.toml")
    except module.ContractError as exc:  # an empty acceptance list, say
        raise CannotReplay(f"the contract written for {lane} is unreadable: {exc}")


def _work(state: _Replay, event) -> None:
    worktree = state.worktrees.get(event.name)
    if worktree is None:
        return  # the model rejects work on a lane that was never opened
    # One tip commit carrying the whole accumulated diff, which is the lane the
    # model describes. Untracked files (receipts, the dirt marker) survive this.
    state.git(worktree, "reset", "-q", "--hard", state.base[event.name])
    touched = sorted(dict.fromkeys(event.touched))
    for path in touched:
        target = worktree / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"{event.head} {path}\n", encoding="utf-8")
    if touched:
        state.git(worktree, "add", "--", *touched)
    kind = "fix" if model.is_fix_commit(event.head) else "feat"
    state.git(worktree, "commit", "-q", "--allow-empty", "-m",
              f"{kind}: replay {event.head}")
    head = state.out(worktree, "rev-parse", "HEAD")
    state.real_of[event.head] = head
    state.model_of[head] = event.head
    state.tree_of[event.tree] = state.out(worktree, "rev-parse", "HEAD^{tree}")

    dirt = worktree / "replay-uncommitted.txt"
    if event.dirty:
        dirt.write_text(f"{event.head}\n", encoding="utf-8")
    elif dirt.exists():
        dirt.unlink()


def _write_receipt(state: _Replay, event) -> None:
    worktree = state.worktrees.get(event.name)
    if worktree is None:
        return
    directory = worktree / "_dev" / "farm" / "receipts" / event.name
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{event.acceptance_name}.json"
    if not event.complete:
        # receipts._load ── a half-written receipt is unreadable, not absent.
        path.write_text('{"argv": ["run",', encoding="utf-8")
        return
    path.write_text(json.dumps({
        "argv": list(model.acceptance_argv(event.acceptance_name)),
        "exit": event.exit,
        # A tree the replay never produced is passed through as written: the
        # receipt then names something that is not this tree, which is what the
        # model is saying.
        "tree": state.tree_of.get(event.tree, event.tree),
        "started_at": "2026-08-05T00:00:00Z",
        "finished_at": "2026-08-05T00:00:01Z",
        "cwd": str(worktree),
    }), encoding="utf-8")


def _rewrite_contract(state: _Replay, event) -> None:
    if event.name not in state.worktrees:
        return
    marker = None if event.new_sha == state.anchor[event.name] else event.new_sha
    _write_contract(state, event.name, marker)
    state.git(state.repo, "add", "--", f"contracts/{event.name}.toml")
    state.git(state.repo, "commit", "-q", "--allow-empty", "-m",
              f"chore: rewrite contract {event.name}")


def _run_integrate(state: _Replay, lane: str, *extra: str
                   ) -> subprocess.CompletedProcess:
    return subprocess.run(
        (sys.executable, str(state.root / "install" / "harness" / "farm" / "integrate.py"),
         lane, "--repo", str(state.repo)) + extra,
        capture_output=True, text=True, env=state.env, cwd=str(state.repo))


def _integrate(state: _Replay, event) -> None:
    if event.name not in state.worktrees:
        # integrate.gather_issues ── registry.find raises and the run stops there.
        _run_integrate(state, event.name)
        return
    if event.crash_after != "mint":
        # A conflicting candidate is refused by integrate.py itself, with
        # nothing left in the main worktree to abort.
        _run_integrate(state, event.name)
        return

    # Crash between mint and merge, driven through the real script: with the
    # index locked the mint lands and the merge dies. --check-only first so a
    # gate refusal is not mistaken for the crash device misfiring.
    passes = _run_integrate(state, event.name, "--check-only").returncode in (
        0, 3)
    head = state.out(state.worktrees[event.name], "rev-parse", "HEAD")
    before = state.out(state.repo, "rev-parse", "HEAD")
    lock = state.repo / ".git" / "index.lock"
    try:
        lock.write_text("", encoding="utf-8")
        run = _run_integrate(state, event.name)
    finally:
        if lock.exists():
            lock.unlink()
    # Runs that end before the mint by design: nothing to land, or a candidate
    # that conflicts or fails acceptance. The crash device caused neither.
    if "nothing to land" in run.stdout or "candidate refused" in run.stderr:
        passes = False
    after = state.out(state.repo, "rev-parse", "HEAD")
    minted = (state.attest_dir / f"{head}.json").is_file()
    if after != before:
        raise CannotReplay(
            f"Integrate({event.name!r}, crash_after='mint'): the merge went "
            "through with the index locked, so the crash was not realised")
    if passes and not minted:
        raise CannotReplay(
            f"Integrate({event.name!r}, crash_after='mint'): the gate passes "
            "but no attestation was minted under the lock, so the crash "
            "device changed what the run did")


def _abort_conflict(state: _Replay, where: str) -> None:
    if (state.repo / ".git" / "MERGE_HEAD").is_file():
        state.git(state.repo, "merge", "--abort", check=False)
        raise CannotReplay(
            f"{where}: the real merge conflicted, and the model has no "
            "conflicted state to compare that against")


def _bare_merge(state: _Replay, event) -> None:
    commit = state.real_of[event.commit]
    subprocess.run(("git", "-C", str(state.repo), "merge", "--no-ff", commit,
                    "-m", f"Merge {event.commit}"),
                   capture_output=True, text=True, env=state.env)
    _abort_conflict(state, f"BareMerge({event.commit!r})")


def _apply(state: _Replay, event) -> None:
    if isinstance(event, model.OpenLane):
        _open_lane(state, event)
    elif isinstance(event, model.Work):
        _work(state, event)
    elif isinstance(event, model.WriteReceipt):
        _write_receipt(state, event)
    elif isinstance(event, model.RewriteContract):
        _rewrite_contract(state, event)
    elif isinstance(event, model.Integrate):
        _integrate(state, event)
    elif isinstance(event, model.BareMerge):
        _bare_merge(state, event)
    elif isinstance(event, (model.Crash, model.Restart, model.AdvanceClock)):
        # Crash: every step above is already a process that ran to completion.
        # Restart: nothing the model restarts is process-resident.
        # AdvanceClock: only a zero move reaches here (see `unreplayable`).
        return
    else:
        raise CannotReplay(f"unknown event {type(event).__name__}")


# ------------------------------------------------------------- what happened

def _observed(state: _Replay) -> tuple[set[str], list[str], set[str]]:
    """(lane names on refs, commits merged into main in order, live tokens)."""
    refs = {line.strip() for line in state.out(
        state.repo, "for-each-ref", "--format=%(refname:short)",
        "refs/heads/lane/").splitlines() if line.strip()}
    lanes = {ref[len(model.LANE_REF_PREFIX):] for ref in refs}

    merged: list[str] = []
    log = state.out(state.repo, "log", "--merges", "--format=%H %P", "main")
    for line in reversed([ln for ln in log.splitlines() if ln.strip()]):
        parents = line.split()[1:]
        if len(parents) >= 2:
            merged.append(state.model_of.get(parents[1], parents[1]))

    live: set[str] = set()
    if state.attest_dir.is_dir():
        for path in sorted(state.attest_dir.iterdir()):
            if path.suffix == ".json":
                live.add(state.model_of.get(path.stem, path.stem))
    return lanes, merged, live


def _check_only(state: _Replay) -> dict[str, int]:
    return {lane: _run_integrate(state, lane, "--check-only").returncode
            for lane in sorted(state.worktrees)}


def _differences(state: _Replay, world, events: list) -> list[str]:
    lanes, merged, live = _observed(state)
    expected_lanes = {ref[len(model.LANE_REF_PREFIX):] for ref in world.refs}
    diffs: list[str] = []
    if lanes != expected_lanes:
        diffs.append(f"lane refs: model {sorted(expected_lanes)}, "
                     f"repository {sorted(lanes)}")
    if merged != list(world.merged):
        diffs.append(f"merged into main: model {list(world.merged)}, "
                     f"repository {merged}")
    if live != set(world.attest):
        diffs.append(f"live attestations: model {sorted(world.attest)}, "
                     f"repository {sorted(live)}")
    if not any(isinstance(event, model.Restart) for event in events):
        real = _check_only(state)
        modelled = {lane: model.check_only(world, lane) for lane in real}
        if real != modelled:
            diffs.append(f"--check-only exits: model {modelled}, "
                         f"repository {real}")
    return diffs


def replay(events: list, repo: Path) -> str:
    """Drive `events` through the real gate. One of three answers, always.

    `repo` is read as the source of the farm modules and the hook. The replay
    itself happens in a throwaway repository under the system temp directory,
    which is removed before this returns.
    """
    if shutil.which("git") is None:
        return ("cannot-replay: git is not on PATH, and the gate this is "
                "supposed to be evidence about is a git hook")
    reason = unreplayable(list(events))
    if reason is not None:
        return f"cannot-replay: {reason}"

    world = model.initial()
    for event in events:
        world = model.step(world, event)

    source = Path(repo).resolve()
    with tempfile.TemporaryDirectory(prefix="farm-replay-") as tmp:
        try:
            state = _build(Path(tmp), source)
            for index, event in enumerate(events):
                try:
                    _apply(state, event)
                except CannotReplay as exc:
                    return (f"cannot-replay: event {index} "
                            f"{type(event).__name__}: {exc}")
            diffs = _differences(state, world, list(events))
            lanes, merged, live = _observed(state)
        except CannotReplay as exc:
            return f"cannot-replay: {exc}"

    if diffs:
        return ("not-reproduced: the real repository went somewhere the model "
                "did not ── " + "; ".join(diffs))
    violations = invariants.check(world)
    if not violations:
        return ("not-reproduced: the repository matched the model at every "
                "point, and no invariant is violated at the end of this "
                "sequence")
    named = "; ".join(f"{name}: {detail}" for name, detail in violations)
    return (f"reproduced: the real repository reached the same state "
            f"(merged={merged}, live attestations={sorted(live)}, "
            f"lanes={sorted(lanes)}) and the model's finding stands over it "
            f"── {named}")
