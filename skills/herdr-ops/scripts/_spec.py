"""Bridge herdr dispatch to the single TODO v3 implementation."""
import contextlib
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import todo_v3 as V3


def row(root, identity):
    root = Path(root)
    queue = root / V3.QUEUE
    if not queue.is_file() or not V3.v3_queue(queue):
        return None
    rows, _ = V3.load(root)
    # A herdr task id that names no row (spawn defaults it to the worker
    # name) is ordinary delegated work, not a Spec task.
    return next((r for r in rows if r["id"] == identity), None)


def controller_root(worktree):
    """Owner-input state belongs on main, never on a worker's queue copy."""
    result = V3.git(Path(worktree), "worktree", "list", "--porcelain", "-z")
    branch = "branch " + V3.main_ref(Path(worktree))
    for record in result.stdout.decode().split("\0\0"):
        fields = record.split("\0")
        if branch in fields:
            return Path(next(f.removeprefix("worktree ") for f in fields if f.startswith("worktree ")))
    raise ValueError("main must have a worktree for the controller's Human Input Queue")


def shared_path(path):
    """Spell a home path under `~`: the queue is committed and leak-check refuses home paths."""
    text, home = str(path), str(Path.home())
    return "~" + text[len(home):] if text == home or text.startswith(home + "/") else text


def carried(root, path, item):
    """Whether HEAD already holds this request's write to path."""
    shown = V3.git(root, "show", f"HEAD:{path}", check=False)
    records = V3.rows_from(shown.stdout.decode()) if shown.returncode == 0 else []
    if path == V3.INPUTS:
        return any(r.get("id") == item["id"] for r in records)
    reason = f"{item['type']}: {item['decision']}"
    return item["status"] != "pending" or all(
        r.get("status") == "waiting_owner" and r.get("reason") == reason
        for r in records if r.get("id") in item["rows"])


def landing_input(worktree, identity, lane, commit, evidence, record=None, check_body=None):
    root = controller_root(worktree)
    import repo_policy
    config = repo_policy.settings(root)
    pr = None
    if config:
        if record is None:
            raise ValueError('PR readiness requires the completed reviewer/acceptance record')
        import importlib.util
        source = SCRIPTS.parent / 'harness/farm/integrate.py'
        spec = importlib.util.spec_from_file_location('pr_ready_integrate', source)
        integrate = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = integrate
        spec.loader.exec_module(integrate)
        # Check-only consumes the same lane-tree receipt as the controller.
        receipt = f'_dev/farm/receipts/{lane}/spec-acceptance.json'
        (Path(worktree) / receipt).parent.mkdir(parents=True, exist_ok=True)
        result = V3.git(Path(worktree), 'rev-parse', 'HEAD').stdout.decode().strip()
        if result != commit:
            raise ValueError('reviewed head moved before PR readiness')
        import subprocess
        checked = subprocess.run(['bash', 'harness/verify/run.sh', '--out', receipt, '--',
            'python3', 'scripts/todo_v3.py', 'acceptance', '--row', identity], cwd=worktree)
        if checked.returncode:
            raise ValueError('lane acceptance failed before publishing PR')
        pr = integrate.publish_ready(root, lane, record, check_body)
        if pr is None:
            # Ready means a PR: without one there is nothing the owner can land.
            return None
    decision = (f'Land PR #{pr["number"]} lane {lane} at {commit}' if pr else
                f'Land lane {lane} at {commit}')
    if pr:
        evidence = [pr['url'], *evidence]
    paths = [V3.QUEUE, V3.INPUTS]
    def snapshot():
        return [(root / p).read_bytes() if (root / p).exists() else None for p in paths]
    lock = V3.queue_lock
    # One lock spans the request and its commit, so only this request's write
    # is committed; register_input's own acquisition would block on it.
    with lock(root):
        before = snapshot()
        V3.queue_lock = lambda _root: contextlib.nullcontext()
        try:
            item = V3.register_input(root, [identity], "LANDING", decision,
                                     "Approve landing after reviewing the acceptance and scope evidence.",
                                     [commit, *map(shared_path, evidence)])
        finally:
            V3.queue_lock = lock
        changed = [(p, old) for p, old, new in zip(paths, before, snapshot()) if old != new]
        # A request an earlier run left uncommitted, in either file, reads as
        # unchanged now; it is still this request's write, so commit it too.
        dirty = V3.git(root, "status", "--porcelain", "-z", "--", *paths).stdout
        for p, old in zip(paths, before):
            if (p not in [n for n, _ in changed] and f" {p}\0".encode() in dirty
                    and not carried(root, p, item)):
                changed.append((p, old))
        names = [p for p, _ in changed]
        if names:
            tracked = V3.git(root, "ls-files", "-z", "--", *names).stdout.decode().split("\0")
            new_names = [n for n in names if n not in tracked]
            try:
                if new_names:
                    V3.git(root, "add", "--", *new_names)
                V3.git(root, "commit", "--only", "-m",
                       f"Request owner landing for {identity} at {commit}", "--", *names)
            except BaseException:
                # An uncommitted request would make a retry look unchanged;
                # undo it so the retry registers and commits it again. A failed
                # --only commit leaves the index of tracked paths as it was.
                if new_names:
                    V3.git(root, "rm", "-q", "--cached", "--", *new_names, check=False)
                for name, old in changed:
                    if old is None:
                        (root / name).unlink(missing_ok=True)
                    else:
                        V3.atomic_write(root / name, old)
                raise
    if pr:
        import shlex
        commands = [
            shlex.join(['python3', 'scripts/todo_v3.py', 'resolve-input', '--id', item['id'],
                        '--owner-words', '取り込み']),
            shlex.join(['bash', 'harness/farm/integrate.sh', lane, '--pr', str(pr['number']),
                        '--owner-input', item['id']])]
        # Presentation metadata belongs to the round report, not the retained
        # Human Input record (whose existing format stays unchanged).
        return {**item, 'commands': commands}
    return item
