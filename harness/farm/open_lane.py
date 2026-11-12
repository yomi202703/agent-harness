#!/usr/bin/env python3
"""Open a lane: anchor its contract and cut the worktree.

Overlapping lanes run in separate trees; integration checks their combined
result, so opening checks no paths against other lanes (d-ah-20261112-150202).

Anchoring is the whole reason this is a command rather than a note in a doc.
The hash has to be taken and recorded at the moment the lane starts, by
something other than the lane, or there is nothing to compare the contract
against later.

Three things follow from where the gate sits:

  the set of open lanes is read from the ref store, `git for-each-ref
  refs/heads/lane/`, through `lane_refs`. Never from the lane records. A
  record is a file that `git reset --hard` or a cleanup can take away, so a
  gate counting lanes there could read "no lanes" and open
  (d-ah-20260805-008). The open records are still read, but only so a corrupt
  one refuses.

  every check runs and every failing one is printed. A gate that stops at the
  first problem makes the caller run it once per defect.

  nothing is written until every check has passed.

Once the checks pass, open-lane cuts the worktree and branch from `--repo`'s
HEAD, writes the lane's open record (docs/lanes/opened/, scripts/records.py)
in the main checkout, where it stays uncommitted beside the contract the
controller wrote there, and commits those two files at their repository paths
on the lane branch in the new worktree ("farm: open LANE"), so the lane's PR
carries them and the lane's base on main is unchanged by the open
(docs/specs/local-main-pr-only.md item 4). In a repository configured by
`.agent-harness.json` the main checkout keeps both under `_dev/farm/records/`,
which git ignores, and the contract is loaded, hashed and checked there
(docs/specs/controller-no-main.md item 3). A commit that fails takes the
record, the worktree and the branch back with it, so a refused open leaves
nothing.

With `--existing`, `--worktree` is an investigation's worktree, whose branch
holds the row's admission (docs/specs/branch-lanes.md item 4): no worktree or
branch is cut. The row is read from that branch, the lane's base is the main
commit the branch last joined, and once every check has passed the branch is
renamed `lane/LANE`; the worktree stays where it is and the open record names
it, with the branch's admission commit as `admitted`.

`--independent-of` is the inversion the stage is for: the caller does not
assert "these look parallelisable", it names every lane it has checked against.
A lane it failed to name is a lane it did not check.
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent

LANE_REF_PREFIX = "refs/heads/lane/"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"farm_{name}", HERE / f"{name}.py")
    if spec is None or spec.loader is None:
        raise SystemExit(f"open-lane: cannot load {name}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(("git", "-C", str(repo)) + args, capture_output=True,
                          text=True)


def _lines(result: subprocess.CompletedProcess[str]) -> list[str]:
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line.strip()]


def lane_refs(repo: Path) -> list[str]:
    """Every live branch in the lane namespace, read from the ref store."""
    result = subprocess.run(("git", "-C", str(repo), "for-each-ref", "--format=%(refname)",
                             LANE_REF_PREFIX), capture_output=True, text=True)
    if result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def gather(repo: Path, registry_mod, self_lane: str,
           registry_path: Path) -> tuple[list[str], str | None]:
    """(open lane names, registry error). Lanes come from the refs."""
    registry_error = None
    try:
        registry_mod.read(registry_path)
    except registry_mod.RegistryError as exc:
        if registry_mod.records.has_dir(registry_path, registry_mod.records.LANES_OPENED):
            registry_error = str(exc)
    lanes = [ref[len(LANE_REF_PREFIX):] for ref in lane_refs(repo)]
    return [name for name in lanes if name != self_lane], registry_error


def check_base(repo: Path, base_commit: str, acceptance: list) -> list[str]:
    """Run gating acceptance in a disposable detached checkout; return refusals.

    An entry declaring red_at_base is not run; only its program is checked.
    """
    halts = []
    temporary_parent = Path(tempfile.gettempdir()).resolve()
    if temporary_parent.is_relative_to(repo.resolve()):
        return ["(base-check) temporary directory is inside the repository; "
                "NEXT: set TMPDIR to a directory outside the repository"]
    with tempfile.TemporaryDirectory(prefix="farm-base-check-",
                                     dir=temporary_parent) as temporary:
        worktree = Path(temporary) / "worktree"
        try:
            made = _git(repo, "worktree", "add", "--detach", "-q",
                        str(worktree), base_commit)
            if made.returncode != 0:
                halts.append(f"(base-check) cannot create detached worktree: "
                             f"{made.stderr.strip()}")
                return halts
            runner = HERE.parent / "verify" / "run.sh"
            for index, item in enumerate(acceptance):
                command = list(item.command)
                program = command[0] if command else ""
                found = program and shutil.which(
                    str(worktree / program) if os.sep in program else program)
                # A declared red_at_base may fail or pass at base and the open
                # proceeds either way, so only the gating entries need a base
                # run; a declared entry whose program cannot start still halts.
                if item.red_at_base is not None:
                    if found:
                        print(f"open-lane: {item.name}: not run at base; "
                              f"red_at_base: {item.red_at_base}")
                    else:
                        halts.append(f"(base-check) {item.name}: cannot run command: "
                                     f"{program!r} not found")
                    continue
                # Through run.sh a base result already proven on an unchanged
                # fingerprint is reused; live entries always run. A program
                # that cannot start still runs bare so it halts as before.
                receipt = None
                if runner.is_file() and found:
                    receipt = Path(temporary) / f"receipt-{index}.json"
                    command = ["bash", str(runner), "--out", str(receipt),
                               *(["--live"] if item.live else []), "--", *command]
                # Spool both streams to disk so a noisy suite cannot fill memory.
                with tempfile.TemporaryFile(mode="w+", encoding="utf-8",
                                            errors="replace") as output:
                    try:
                        result = subprocess.run(command, cwd=worktree,
                                                stdout=output, stderr=subprocess.STDOUT)
                        code = result.returncode
                    except (OSError, ValueError, IndexError) as exc:
                        halts.append(f"(base-check) {item.name}: cannot run command: {exc}")
                        continue
                    if code != 0:
                        output.seek(0)
                        tail = deque(output, maxlen=20)
                        # Without its receipt run.sh itself failed, not the
                        # acceptance, so the open halts without blaming the base.
                        if receipt is not None and not receipt.is_file():
                            halts.append("\n".join([
                                f"(base-check) {item.name}: run.sh failed (exit {code}) "
                                "without a receipt",
                                *(f"    {line.rstrip()}" for line in tail)]))
                            continue
                        detail = [f"(base-check) {item.name}: exit {code} at base"]
                        detail.extend(f"    {line.rstrip()}" for line in tail)
                        detail.append(
                            'NEXT: fix the base, narrow the command, or declare '
                            'red_at_base = "<reason>" if this lane makes it pass')
                        halts.append("\n".join(detail))
        finally:
            removed = _git(repo, "worktree", "remove", "--force", "--force",
                           str(worktree))
            if removed.returncode != 0:
                # A failed or interrupted add can register a checkout whose
                # directory is incomplete or absent. Remove its files before
                # pruning so git can discard that stale registration.
                shutil.rmtree(worktree, ignore_errors=True)
                pruned = _git(repo, "worktree", "prune", "--expire", "now")
                if pruned.returncode != 0:
                    halts.append(f"(base-check) cannot prune temporary worktree: "
                                 f"{pruned.stderr.strip()}")
    return halts


def undo_open(repo: Path, record: Path | None,
              worktree: Path, lane: str, base_commit: str) -> list[str]:
    """Take back only this open's record, worktree and branch; return what stayed.

    The record is this call's own uncommitted file, so removing it is not
    the deletion of a record already on main."""
    left = []
    try:
        if record is not None:
            record.unlink(missing_ok=True)
    except OSError as exc:
        left.append(f"open record {record}: {exc}")
    removed = _git(repo, "worktree", "remove", "--force", str(worktree))
    if removed.returncode != 0:
        left.append(f"worktree {worktree}: {removed.stderr.strip()}")
    # Deleted only at the commit it was cut from, so a branch someone moved in
    # the meantime is kept rather than lost.
    deleted = _git(repo, "update-ref", "-d", f"refs/heads/lane/{lane}", base_commit)
    if deleted.returncode != 0:
        left.append(f"branch lane/{lane}: {deleted.stderr.strip()}")
    return left


def joined_main(repo: Path, head: str) -> str:
    """The main commit `head` last joined: its merge-base with the configured
    remote's main as last fetched, else with local main."""
    scripts = HERE.parents[1] / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import repo_policy
    import todo_v3
    config = repo_policy.settings(repo)
    mains = [f"refs/remotes/{config['remote']}/{config['main_branch']}"] if config else []
    for main in [*mains, todo_v3.main_ref(repo)]:
        joined = _git(repo, "merge-base", head, main)
        if joined.returncode == 0 and joined.stdout.strip():
            return joined.stdout.strip()
    raise ValueError(f"{head[:12]} shares no commit with main")


def undo_existing(repo: Path, record: Path | None, worktree: Path, lane: str,
                  branch: str, files: list[str]) -> list[str]:
    """Take back a branch lane's open: its record, the copies made in the
    worktree and the rename; the worktree and its branch stay."""
    left = []
    try:
        if record is not None:
            record.unlink(missing_ok=True)
    except OSError as exc:
        left.append(f"open record {record}: {exc}")
    for rel in files:
        if _git(worktree, "ls-files", "--error-unmatch", "--", rel).returncode == 0:
            _git(worktree, "rm", "-q", "--cached", "--", rel)
        (worktree / rel).unlink(missing_ok=True)
    if _git(repo, "rev-parse", "--verify", "-q", f"refs/heads/lane/{lane}").returncode == 0:
        renamed = _git(repo, "branch", "-m", f"lane/{lane}", branch)
        if renamed.returncode != 0:
            left.append(f"branch lane/{lane}: {renamed.stderr.strip()}")
    return left


def commit_open(worktree: Path, files: dict[str, Path], message: str) -> str:
    """Copy each file to its path in the lane worktree and commit them there.

    The commit is on the lane branch, never on main; the repository's own
    hooks judge it as any other commit."""
    for rel, source in files.items():
        dest = worktree / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.is_file() or dest.read_bytes() != source.read_bytes():
            shutil.copyfile(source, dest)
    paths = list(files)
    added = _git(worktree, "add", "--", *paths)
    if added.returncode != 0:
        raise ValueError(added.stderr.strip() or "git add failed")
    staged = _git(worktree, "diff", "--cached", "--quiet", "--", *paths)
    if staged.returncode == 0:
        raise ValueError("the open commit would be empty")
    done = _git(worktree, "commit", "-q", "-m", message, "--", *paths)
    if done.returncode != 0:
        raise ValueError(done.stderr.strip() or done.stdout.strip() or "git commit failed")
    return _git(worktree, "rev-parse", "HEAD").stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lane")
    parser.add_argument("--worktree", required=True)
    parser.add_argument("--contract", help="default: contracts/<lane>.toml")
    parser.add_argument("--repo", default=".")
    parser.add_argument("--existing", action="store_true",
                        help="--worktree is an investigation's worktree whose branch becomes the lane's")
    parser.add_argument("--now", help="ISO8601, for tests")
    parser.add_argument(
        "--independent-of", nargs="*", required=True, metavar="LANE",
        help="every lane currently open that this one has been checked "
             "against; pass it with no names when none are open")
    args = parser.parse_args(argv)

    repo = Path(args.repo).resolve()
    contract_rel = args.contract or f"contracts/{args.lane}.toml"
    contract_mod = _load("contract")
    registry_mod = _load("registry")
    contract_path = registry_mod.records.locate(repo, contract_rel)
    try:
        contract = contract_mod.load(contract_path)
        digest = contract_mod.sha256_of(contract_path)
    except contract_mod.ContractError as exc:
        print(f"open-lane: {exc}", file=sys.stderr)
        return 1
    if contract.lane != args.lane:
        print(f"open-lane: {contract_rel} names lane {contract.lane!r}, "
              f"not {args.lane!r}", file=sys.stderr)
        return 1

    existing = Path(args.worktree).resolve() if args.existing else None
    source_branch = admitted = ""
    if existing is not None:
        named = _git(existing, "symbolic-ref", "--short", "HEAD")
        head = _git(existing, "rev-parse", "HEAD")
        if named.returncode != 0 or head.returncode != 0:
            print(f"open-lane: {existing} has no branch checked out; nothing was written",
                  file=sys.stderr)
            return 1
        source_branch, admitted = named.stdout.strip(), head.stdout.strip()

    try:
        _load("spec").check_open(repo, contract, tree=existing)
    except (ValueError, OSError) as exc:
        print(f"open-lane: {exc}; nothing was written", file=sys.stderr)
        return 1

    if existing is not None:
        try:
            base_commit = joined_main(repo, admitted)
        except (ValueError, OSError) as exc:
            print(f"open-lane: {exc}; nothing was written", file=sys.stderr)
            return 1
    else:
        base = _git(repo, "rev-parse", "HEAD")
        if base.returncode != 0:
            print(f"open-lane: {base.stderr.strip()}", file=sys.stderr)
            return 1
        base_commit = base.stdout.strip()

    registry_path = registry_mod.registry_path(repo)
    lanes, registry_error = gather(repo, registry_mod, args.lane, registry_path)

    halts = []
    if registry_error:
        halts.append(f"(registry) {registry_error}")
    unnamed = sorted(set(lanes) - set(args.independent_of))
    if unnamed:
        halts.append(
            f"(independent-of) open but not named: {', '.join(unnamed)} ── name "
            "every open lane to state it was checked against, or do this "
            "sequentially")

    if not halts:
        halts.extend(check_base(repo, base_commit, contract.acceptance))
    if halts:
        print(f"open-lane: refusing {args.lane} ── {len(halts)} check(s) failed:",
              file=sys.stderr)
        for line in halts:
            print(f"  {line}", file=sys.stderr)
        print("open-lane: nothing was written: no registry entry, no worktree, "
              "no branch", file=sys.stderr)
        return 1

    close_mod = _load("close_lane")
    try:
        close_mod.branch_ref(repo)
    except close_mod.CommitError as exc:
        print(f"open-lane: {exc}; nothing was written", file=sys.stderr)
        return 1

    entry = registry_mod.LaneEntry(
        lane=args.lane,
        worktree=registry_mod.store_path(Path(args.worktree).resolve()),
        contract=contract_rel, contract_sha256=digest, base_commit=base_commit,
        row_id=contract.row_id, spec=contract.spec, admitted=admitted,
        opened_at=args.now or datetime.now(timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"))
    worktree = registry_mod.worktree_path(entry)
    if existing is not None:
        made = _git(repo, "branch", "-m", source_branch, f"lane/{args.lane}")
        what = f"cannot rename {source_branch} to lane/{args.lane}"
    else:
        made = _git(repo, "worktree", "add", "-q", "-b", f"lane/{args.lane}",
                    str(worktree), base_commit)
        what = "cannot create the worktree"
    if made.returncode != 0:
        print(f"open-lane: {what}: {made.stderr.strip()}; "
              "nothing was written", file=sys.stderr)
        return made.returncode

    record = None
    try:
        record = registry_mod.append(registry_path, entry)
        commit = commit_open(worktree, {
            contract_rel: contract_path,
            registry_mod.records.repo_path(registry_path, record): record,
        }, f"farm: open {args.lane}")
    except (registry_mod.RegistryError, OSError, ValueError) as exc:
        if existing is not None:
            copies = [contract_rel] + ([registry_mod.records.repo_path(registry_path, record)] if record else [])
            left = undo_existing(repo, record, worktree, args.lane, source_branch, copies)
        else:
            left = undo_open(repo, record, worktree, args.lane, base_commit)
        print(f"open-lane: refusing {args.lane}: the open record was not "
              f"committed on the lane branch: {exc}", file=sys.stderr)
        if left:
            print("open-lane: could not take back: " + "; ".join(left),
                  file=sys.stderr)
        else:
            print("open-lane: nothing was left: no open record, no worktree, "
                  "no branch", file=sys.stderr)
        return 1

    # A repository that lands locally keeps its direct commits on main: the
    # same files go on main too, and identical adds merge cleanly.
    import todo_v3
    try:
        todo_v3.commit_local(registry_path, [contract_rel, registry_mod.records.repo_path(registry_path, record)],
                             f"farm: open {args.lane}")
    except todo_v3.V3Error as exc:
        print(f"open-lane: open record {record.name} committed on lane/{args.lane} but not on "
              f"main: {exc}", file=sys.stderr)

    print(f"open-lane: {args.lane} at {entry.worktree}")
    print(f"  contract {contract_rel} anchored at {digest[:12]}")
    print(f"  base {base_commit[:12]}")
    print(f"  open record {record.name} written in the main checkout, committed on lane/{args.lane} as {commit[:12]}")
    print(f"  checked against {len(lanes)} open lane(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
