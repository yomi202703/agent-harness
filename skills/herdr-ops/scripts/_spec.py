"""Bridge herdr dispatch to the single TODO v3 implementation."""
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
    for record in result.stdout.decode().split("\0\0"):
        fields = record.split("\0")
        if "branch refs/heads/main" in fields:
            return Path(next(f.removeprefix("worktree ") for f in fields if f.startswith("worktree ")))
    raise ValueError("main must have a worktree for the controller's Human Input Queue")


def shared_path(path):
    """Spell a home path under `~`: the queue is committed and leak-check refuses home paths."""
    text, home = str(path), str(Path.home())
    return "~" + text[len(home):] if text == home or text.startswith(home + "/") else text


def landing_input(worktree, identity, lane, commit, evidence):
    root = controller_root(worktree)
    item = V3.register_input(root, [identity], "LANDING", f"Land lane {lane} at {commit}",
                             "Approve landing after reviewing the acceptance and scope evidence.",
                             [commit, *map(shared_path, evidence)])
    paths = [V3.QUEUE, V3.INPUTS]
    # Commit under the queue lock so no other controller write is caught half-done.
    with V3.queue_lock(root):
        if V3.git(root, "status", "--porcelain", "--", *paths).stdout:
            V3.git(root, "add", "--", *paths)
            V3.git(root, "commit", "--only", "-m",
                   f"Request owner landing for {identity} at {commit}", "--", *paths)
    return item
