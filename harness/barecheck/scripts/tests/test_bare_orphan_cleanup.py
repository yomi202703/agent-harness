import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "AGENTS.md").is_file())
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm")]
import investigate
import row_material
from git_fixtures import configure, reached_without_mark, unmarked

# Rendering the reviewed Spec runs Git; only the review launch is replaced.
REAL_POPEN = subprocess.Popen


ROW = "test-row"
NAME = "example"
BRANCH = f"investigate/{NAME}"
PID = 34567


@pytest.fixture(autouse=True)
def without_mark(monkeypatch):
    # investigate.py and row_material.py remove the mark as they start.
    reached_without_mark(monkeypatch)


@pytest.fixture
def investigation(tmp_path):
    repo = tmp_path / "repo"
    worktree = tmp_path / "worktree"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "commit", "--quiet", "--allow-empty", "-m", "Base"], check=True, env=unmarked())
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-qb", BRANCH, str(worktree)], check=True, env=unmarked())
    spec = worktree / f"docs/specs/{NAME}.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("# example\n\n## Aim\n\n## Scope\n\nx\n\n## Verification\n\n- Test: x\n\n## Preconditions\n\n"
                    "## Narrow path\n\n## Constraints\n\n## Non-goals\n\n## Follow-ups\n")
    directory = repo / f"_dev/explore/{NAME}"
    directory.mkdir(parents=True)
    status = directory / "status.json"
    status.write_text(json.dumps({
        "idea_row": ROW, "spec": f"docs/specs/{NAME}.md", "runtime": "codex",
        "branch": BRANCH, "worktree": str(worktree),
        "state": "checking", "bare_pid": PID, "bare_group": PID,
    }))
    return repo, worktree, directory, status


@pytest.mark.parametrize("command", ["state", "bare"])
@pytest.mark.parametrize("state", ["checking", "completed"])
def test_retry_waits_for_the_previous_detached_group(investigation, monkeypatch, command, state):
    repo, _, _, status = investigation
    original = json.loads(status.read_text())
    original["state"] = state
    status.write_text(json.dumps(original))
    live = {-PID}
    launches = []

    def launch(*args, **kwargs):
        if args[0][0] == "git":
            return REAL_POPEN(*args, **kwargs)
        launches.append("state")
        return SimpleNamespace(pid=PID + 1)

    def check(*args, **kwargs):
        launches.append("bare")
        return {"state": "completed"}, []

    monkeypatch.setattr(investigate, "alive", live.__contains__)
    monkeypatch.setattr(investigate.subprocess, "Popen", launch)
    monkeypatch.setattr(investigate, "bare_check", check)
    args = SimpleNamespace(name=NAME, state="checking")
    if command == "state":
        # A review that has not recorded its result goes on (T4 of
        # docs/specs/auto-adopt.md); one that has, and whose process has not
        # ended, is waited for (T9).
        assert investigate.state(args, repo)["state"] == ("checking" if state == "checking" else "running")
    else:
        with pytest.raises(investigate.Refused, match="already running"):
            investigate.bare(args, repo)
    assert not launches
    assert json.loads(status.read_text())["bare_group"] == PID

    live.clear()
    getattr(investigate, command)(args, repo)
    assert launches == [command]


def test_detached_child_records_its_group_if_the_idle_command_is_interrupted(investigation, monkeypatch):
    repo, _, _, status = investigation
    original = json.loads(status.read_text())
    original.pop("bare_pid")
    original.pop("bare_group")
    original["state"] = "idle"
    status.write_text(json.dumps(original))
    args = SimpleNamespace(name=NAME, state="checking")
    launches = []

    def launch(*args, **kwargs):
        if args[0][0] == "git":
            return REAL_POPEN(*args, **kwargs)
        assert kwargs["start_new_session"]
        launches.append(PID)
        return SimpleNamespace(pid=PID)

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(investigate.subprocess, "Popen", launch)
    with monkeypatch.context() as patch:
        patch.setattr(investigate, "write_json", interrupt)
        with pytest.raises(KeyboardInterrupt):
            investigate.state(args, repo)
    assert launches == [PID]
    assert json.loads(status.read_text()) == original

    with monkeypatch.context() as patch:
        patch.setattr(investigate.os, "getpid", lambda: PID)
        patch.setattr(investigate.os, "getpgrp", lambda: PID)
        patch.setattr(investigate, "bare_check", interrupt)
        with pytest.raises(KeyboardInterrupt):
            investigate.bare(args, repo)

    monkeypatch.setattr(investigate, "alive", {-PID}.__contains__)
    # The review run by hand has not recorded its result: it goes on (T4).
    assert investigate.state(args, repo)["state"] == "checking"
    assert launches == [PID]


@pytest.mark.parametrize("state", ["checking", "completed"])
@pytest.mark.parametrize("launcher_stops_during_cleanup", [False, True])
def test_cleanup_prunes_unused_material_while_an_orphaned_group_holds_scratch(
    investigation, monkeypatch, state, launcher_stops_during_cleanup,
):
    repo, worktree, directory, status = investigation
    original = json.loads(status.read_text())
    original["state"] = state
    status.write_text(json.dumps(original))
    scratch, unused_scratch = repo.parent / "external", repo.parent / "unused"
    scratch.mkdir()
    unused_scratch.mkdir()
    index = directory / row_material.BARE_CODEX_SCRATCH
    index.write_text(f"{unused_scratch}\n{scratch}\n")
    ledger = directory / "herdr/ledger.json"
    ledger.parent.mkdir()
    ledger.write_text('{"created": []}')
    unused = [directory / "brief.md", directory / "bare-history.json", ledger.parent / "report.md"]
    for path in unused:
        path.touch()
    live = {-PID}
    processes = {}
    if launcher_stops_during_cleanup:
        live.update({PID, PID + 1})
        processes = {
            PID: (1, f"python3 scripts/investigate.py bare --name {NAME}"),
            PID + 1: (PID, "codex exec"),
        }
    held = [(PID + 1, str(scratch.resolve()))]
    closure = subprocess.CompletedProcess([], 0, '{"result": {"closed": ["test-tab"]}}', "")

    def stop(targets):
        processes.clear()
        live.remove(PID)
        return [target for target in targets if target in live]

    monkeypatch.setattr(row_material.Removal, "discard_tabs", lambda self, path: closure if path.is_file() else None)
    monkeypatch.setattr(row_material, "process_table", lambda: processes.copy())
    monkeypatch.setattr(row_material, "alive", live.__contains__)
    monkeypatch.setattr(row_material, "stop", stop)
    monkeypatch.setattr(row_material.os, "getpgid", lambda pid: PID if pid == PID + 1 else 1)
    monkeypatch.setattr(row_material, "open_files", lambda: held)
    monkeypatch.setattr(row_material, "row_status", lambda *args: "done")

    first = row_material.Removal(repo, ROW).run()
    assert not worktree.exists(), "cleanup left the unused investigation worktree"
    branch = subprocess.run(["git", "-C", str(repo), "show-ref", "--verify", "--quiet", f"refs/heads/{BRANCH}"], env=unmarked())
    assert branch.returncode == 1
    assert not any(path.exists() for path in [ledger, *unused])
    assert not unused_scratch.exists(), "cleanup left scratch from an earlier review"
    assert all(path.exists() for path in (status, index, scratch))
    assert any(item["path"] == f"process group {PID}" for item in first.kept)

    held.clear()
    retried, = row_material.retry(repo)
    assert retried.kept and all(path.exists() for path in (status, index))
    live.clear()
    retried, = row_material.retry(repo)
    assert not retried.kept
    assert not scratch.exists()
    assert not directory.exists()
