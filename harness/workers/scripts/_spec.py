"""Bridge herdr dispatch to the single TODO v3 implementation."""
from pathlib import Path
import sys

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import todo_v3 as V3


def row(root, identity):
    root = Path(root)
    if not V3.v3_queue(root / V3.records.ROWS):
        return None
    rows, _ = V3.load(root)
    # A herdr task id that names no row (spawn defaults it to the worker
    # name) is ordinary delegated work, not a Spec task.
    return next((r for r in rows if r["id"] == identity), None)


def controller_root(worktree):
    """Owner-input state belongs to the main checkout, never to a worker's copy."""
    result = V3.git(Path(worktree), "worktree", "list", "--porcelain", "-z")
    branch = "branch " + V3.main_ref(Path(worktree))
    for record in result.stdout.decode().split("\0\0"):
        fields = record.split("\0")
        if branch in fields:
            return Path(next(f.removeprefix("worktree ") for f in fields if f.startswith("worktree ")))
    raise ValueError("main must have a worktree for the controller's Human Input Queue")


def landing_input(worktree, lane, commit, record):
    """Open or update the lane's PR, which is its landing report.

    Writes no LANDING item, no waiting_owner state record and no commit on
    main (local-main-pr-only item 3); the only records the publish writes
    are those of the lane's record commit, on the PR. Returns the PR's
    journal entry, or None when the lane no longer combines with main.
    """
    import importlib.util
    source = SCRIPTS.parent / 'harness/farm/integrate.py'
    spec = importlib.util.spec_from_file_location('pr_ready_integrate', source)
    integrate = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = integrate
    spec.loader.exec_module(integrate)
    result = V3.git(Path(worktree), 'rev-parse', 'HEAD').stdout.decode().strip()
    if result != commit:
        raise ValueError('reviewed head moved before PR readiness')
    # The round takes no turn, so it fetches no main (farm-rebuild item 2).
    return integrate.publish_ready(controller_root(worktree), lane, record, fetch=False)
