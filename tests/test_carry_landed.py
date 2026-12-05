"""Guard for `records.py carry` leaving `LANDED` items in the store (docs/specs/landed-path.md item 1)."""
import json
import subprocess
import sys
from pathlib import Path

from git_fixtures import isolate_git
from test_pr_landing import commit, git, write

ROOT = Path(__file__).resolve().parents[1]
STORE = "_dev/farm/records"
ITEMS = "docs/human-input/items"
ANSWERS = "docs/human-input/answers"
WITHDRAWALS = "docs/human-input/withdrawals"
CLOSED_LANE = "carried-lane"


def test_carry_leaves_landed_items_and_the_records_of_none_in_the_store(tmp_path, monkeypatch):
    isolate_git(monkeypatch, tmp_path)
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-qb", "main")
    git(root, "config", "user.name", "Carry Test")
    git(root, "config", "user.email", "carry@example.invalid")
    write(root, ".gitignore", "/_dev/\n")
    write(root, ".agent-harness.json", json.dumps(dict(service="local", main_branch="main", landing_mode="pr")))
    home = str(Path.home())

    def landed(identity):
        return dict(id=identity, type="LANDED", lane=CLOSED_LANE,
                    decision=f"answer with `cd {home}/repo && answer --id {identity}`")

    write(root, f"{ITEMS}/20260101-000001.json", json.dumps(landed("on-main")))
    commit(root)
    stored = {
        f"docs/lanes/opened/20260101-000010.json": dict(lane=CLOSED_LANE, worktree=f"{home}/wt"),
        f"docs/lanes/closed/20260101-000011.json": dict(lane=CLOSED_LANE),
        f"{ITEMS}/20260101-000020.json": landed("landed-one"),
        f"{ITEMS}/20260101-000021.json": landed("landed-two"),
        f"{ANSWERS}/20260101-000030.json": dict(input="landed-one", answer=home),
        f"{WITHDRAWALS}/20260101-000031.json": dict(input="landed-two"),
        f"{ANSWERS}/20260101-000032.json": dict(input="no-such-item"),
        f"{ANSWERS}/20260101-000033.json": dict(answer="no input"),
        f"{WITHDRAWALS}/20260101-000034.json": dict(input=7),
        f"{ITEMS}/20260101-000040.json": dict(id="escalation", type="ESCALATION", lane=CLOSED_LANE, decision="d"),
        f"{ANSWERS}/20260101-000041.json": dict(input="escalation", answer="a"),
        f"{ITEMS}/20260101-000042.json": dict(id="untyped", lane=CLOSED_LANE, decision="d"),
        f"{ANSWERS}/20260101-000043.json": dict(input="on-main", answer="a"),
    }
    for rel, record in stored.items():
        write(root, f"{STORE}/{rel}", json.dumps(record))
    kept = {f"{STORE}/{rel}" for rel in list(stored)[2:9]}
    carried = {rel for rel in stored} - {rel for rel in list(stored)[2:9]}

    done = subprocess.run([sys.executable, str(ROOT / "scripts/records.py"), "carry", "--root", str(root)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    on_main = set(git(root, "ls-tree", "-r", "--name-only", "main", "--", "docs").splitlines())
    assert on_main - {f"{ITEMS}/20260101-000001.json"} == carried
    assert all((root / rel).is_file() for rel in kept)
