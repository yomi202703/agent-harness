"""The trial of an investigation: a disposable worktree of the investigated repository in which the agent
reproduces the state a Spec's Scope sets out and runs the repository's check (docs/specs/agent-review.md
Scope 2). `start` makes it, `check` runs the check in it, `end` removes it."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[1] / "harness/workers/scripts"))
sys.path.append(str(Path(__file__).resolve().parents[1] / "harness/farm"))
from narrow_path import registered, step_env  # noqa: E402

TREE = "trial"
BASE = "trial-base.txt"
OUTPUT = "trial-check-{number:04d}.log"
OUTPUT_PREFIX, OUTPUT_SUFFIX = "trial-check-", ".log"


def _investigate():
    import investigate
    return investigate


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          env=step_env(), stdin=subprocess.DEVNULL)


def present(tree: Path) -> bool:
    return tree.exists() or tree.is_symlink()


def remove_worktree(root: Path, tree: Path) -> str | None:
    """Remove the trial worktree TREE as the narrow path removes its worktree: `git worktree remove --force
    --force`, then `git worktree prune`. Returns why it is still there, or None."""
    if registered(root, tree):
        git(root, "worktree", "remove", "--force", "--force", str(tree))
    if present(tree):
        try:
            if tree.is_symlink() or not tree.is_dir():
                tree.unlink()
            else:
                shutil.rmtree(tree)
        except OSError as exc:
            git(root, "worktree", "prune")
            return str(exc)
    pruned = git(root, "worktree", "prune")
    if pruned.returncode:
        return pruned.stderr.strip()[-500:]
    return None


def paths(root: Path, name: str):
    I = _investigate()
    directory = I.run_path(root, name)
    if not (directory / "status.json").is_file():
        raise I.Refused(f"there is no investigation {name}")
    return directory, directory / TREE


def start(root: Path, name: str) -> dict:
    I = _investigate()
    directory, tree = paths(root, name)
    with I.accepting(directory):
        if not present(tree) and registered(root, tree):
            git(root, "worktree", "prune")
        if present(tree) or registered(root, tree):
            raise I.Refused(f"the trial worktree {tree} exists already, so end it with "
                            f"`trial end` before starting another")
        base = I.selected_main(root)
        I.git(root, "worktree", "add", "--quiet", "--detach", str(tree), base)
        try:
            import _worktree
            linked = _worktree.link_untracked(root, tree)
            (directory / BASE).write_text(base + "\n", encoding="utf-8")
        except Exception as exc:
            remove_worktree(root, tree)
            raise I.Refused(f"the trial worktree could not be made: {exc}") from exc
    return {"worktree": str(tree), "base": base, "linked": linked["linked"], "skipped": linked["skipped"]}


def base_of(directory: Path) -> str:
    try:
        return (directory / BASE).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def next_output(directory: Path):
    taken = []
    for entry in directory.iterdir():
        middle = entry.name[len(OUTPUT_PREFIX):-len(OUTPUT_SUFFIX)]
        if entry.name.startswith(OUTPUT_PREFIX) and entry.name.endswith(OUTPUT_SUFFIX) and middle.isdigit():
            taken.append(int(middle))
    number = max(taken, default=0) + 1
    while True:
        path = directory / OUTPUT.format(number=number)
        try:
            return path, os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            number += 1


def check(root: Path, name: str) -> dict:
    I = _investigate()
    import run_marks
    import todo_v3
    directory, tree = paths(root, name)
    with I.accepting(directory):
        if not (tree.is_dir() and registered(root, tree)):
            raise I.Refused(f"there is no trial worktree {tree}, so make it with `trial start`")
        try:
            command = todo_v3.check_command(tree)
        except todo_v3.V3Error as exc:
            raise I.Refused(str(exc)) from exc
        output, descriptor = next_output(directory)
    env = run_marks.mark_command(step_env())
    process = None

    def term(signum, _frame):
        raise SystemExit(128 + signum)

    before = {number: signal.signal(number, term) for number in (signal.SIGTERM, signal.SIGHUP)}
    try:
        with os.fdopen(descriptor, "wb") as stream:
            process = subprocess.Popen(command, shell=True, cwd=tree, env=env, stdin=subprocess.DEVNULL,
                                       stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
            code = process.wait()
    finally:
        if process is not None and process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        for number, handler in before.items():
            signal.signal(number, handler)
        run_marks.after_command(env, repository=root, runner="trial check", cwd=tree)
    return {"base": base_of(directory), "exit": code, "output": str(output)}


def end(root: Path, name: str) -> dict:
    I = _investigate()
    directory, tree = paths(root, name)
    with I.accepting(directory):
        existed = present(tree) or registered(root, tree)
        if why := remove_worktree(root, tree):
            raise I.Refused(f"the trial worktree {tree} was not removed: {why}")
        (directory / BASE).unlink(missing_ok=True)
    return {"worktree": str(tree), "removed": existed}


def run(args, root: Path) -> dict:
    name = _investigate().component(args.name)
    return {"start": start, "check": check, "end": end}[args.word](root, name)

