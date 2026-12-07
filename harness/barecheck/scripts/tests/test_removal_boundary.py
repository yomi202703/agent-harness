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


@pytest.fixture(autouse=True)
def without_mark(monkeypatch):
    # investigate.py and row_material.py remove the mark as they start.
    reached_without_mark(monkeypatch)


@pytest.fixture
def investigation(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    worktree = tmp_path / "worktree"
    spec = worktree / "docs/specs/example.md"
    spec.parent.mkdir(parents=True)
    spec.write_text("# example\n\n## Aim\n\n## Scope\n\nx\n\n## Verification\n\n- Test: x\n\n## Preconditions\n\n"
                    "## Narrow path\n\n## Constraints\n\n## Non-goals\n\n## Follow-ups\n")
    directory = repo / "_dev/explore/example"
    directory.mkdir(parents=True)
    status = directory / "status.json"
    status.write_text(json.dumps({
        "idea_row": "test-row", "spec": "docs/specs/example.md", "runtime": "codex",
        "worktree": str(worktree),
    }))
    monkeypatch.setattr(row_material.Removal, "investigation_worktree", lambda *args, **kwargs: True)
    monkeypatch.setattr(row_material, "open_files", lambda: [])
    monkeypatch.setattr(row_material, "row_status", lambda *args: "dropped")
    return repo, directory, status


def test_bare_launch_is_refused_after_removal_starts(investigation, monkeypatch):
    repo, directory, _ = investigation
    external = repo.parent / "external"
    index = directory / row_material.BARE_CODEX_SCRATCH
    launches = []

    def discard_tabs(self, ledger):
        def launch(argv, **kwargs):
            if argv[0] == "git":
                return REAL_POPEN(argv, **kwargs)
            launches.append(argv)
            return SimpleNamespace(pid=34567)

        with monkeypatch.context() as patch:
            patch.setattr(investigate.subprocess, "Popen", launch)
            try:
                investigate.state(SimpleNamespace(name="example", state="checking"), repo)
            except investigate.Refused:
                pass

    def material_removal(name):
        # Once cleanup has checked the scratch index, let a child which
        # passed the launcher start and register its scratch.
        if launches and not external.exists():
            index.write_text(f"{external}\n")
            external.mkdir()
        return load(name)

    load = row_material._load
    monkeypatch.setattr(row_material, "process_table", lambda: {})
    monkeypatch.setattr(row_material.Removal, "discard_tabs", discard_tabs)
    monkeypatch.setattr(row_material, "_load", material_removal)

    row_material.Removal(repo, "test-row").run()
    assert not external.exists() or index.exists(), "cleanup left external scratch without its index"
    assert not launches, "cleanup allowed a new detached review after removal started"
    assert not directory.exists()


def test_removal_accounts_for_a_child_accepted_after_its_initial_process_snapshot(investigation, monkeypatch):
    repo, directory, status = investigation
    external = repo.parent / "external"
    index = directory / row_material.BARE_CODEX_SCRATCH
    pid = 34567
    processes = {}
    stopped = []

    def launch(argv, **kwargs):
        if argv[0] == "git":
            return REAL_POPEN(argv, **kwargs)
        assert kwargs["start_new_session"]
        processes[pid] = (1, " ".join(argv))
        return SimpleNamespace(pid=pid)

    def stop(pids):
        stopped.append(pids)
        # A starting child and a review retry both encounter the ending
        # transition even when the process could not be stopped yet.
        with pytest.raises(investigate.Refused, match="is ending"):
            investigate.bare(SimpleNamespace(name="example"), repo)
        with pytest.raises(investigate.Refused, match="is ending"):
            with investigate.codex_review_directory(directory):
                pytest.fail("cleanup accepted new Codex scratch during shutdown")
        return list(pids)

    monkeypatch.setattr(row_material, "process_table", lambda: processes.copy())
    monkeypatch.setattr(row_material, "stop", stop)
    monkeypatch.setattr(row_material, "alive", lambda pid: False)

    removal = row_material.Removal(repo, "test-row")
    with monkeypatch.context() as patch:
        patch.setattr(investigate.subprocess, "Popen", launch)
        assert investigate.state(SimpleNamespace(name="example", state="checking"), repo)["state"] == "checking"
    assert json.loads(status.read_text())["bare_pid"] == pid
    external.mkdir()
    index.write_text(f"{external}\n")

    removal.run()
    assert stopped == [{pid}], "cleanup missed the accepted review"
    assert all(path.exists() for path in (status, index, external))
    assert removal.kept
    assert index.read_text().splitlines() == [str(external)]
    with pytest.raises(investigate.Refused, match="is ending"):
        investigate.state(SimpleNamespace(name="example", state="checking"), repo)

    processes.clear()
    retried, = row_material.retry(repo)
    assert not retried.kept
    assert not external.exists()
    assert not directory.exists()


def test_removal_retries_the_detached_group_after_its_launcher_exits(investigation, monkeypatch):
    repo, directory, status = investigation
    external = repo.parent / "external"
    external.mkdir()
    index = directory / row_material.BARE_CODEX_SCRATCH
    index.write_text(f"{external}\n")
    pid = 34567
    processes = {}
    stopped = []
    live_groups = {-pid}

    def launch(argv, **kwargs):
        if argv[0] == "git":
            return REAL_POPEN(argv, **kwargs)
        processes[pid] = (1, " ".join(argv))
        return SimpleNamespace(pid=pid)

    def stop(targets):
        stopped.append(targets)
        processes.clear()
        # A writer forked after the process snapshot and outlived the
        # review launcher. Its process group still belongs to the review.
        return [target for target in targets if target in live_groups]

    monkeypatch.setattr(row_material, "process_table", lambda: processes.copy())
    monkeypatch.setattr(row_material, "stop", stop)
    monkeypatch.setattr(row_material, "alive", live_groups.__contains__)
    with monkeypatch.context() as patch:
        patch.setattr(investigate.subprocess, "Popen", launch)
        assert investigate.state(SimpleNamespace(name="example", state="checking"), repo)["state"] == "checking"

    row_material.Removal(repo, "test-row").run()
    assert stopped and -pid in stopped[-1], "cleanup missed a writer in the detached review group"
    assert all(path.exists() for path in (status, index, external))

    retried, = row_material.retry(repo)
    assert len(stopped) == 1, "cleanup must not signal an unverified process group"
    assert retried.kept
    assert all(path.exists() for path in (status, index, external))

    live_groups.clear()
    retried, = row_material.retry(repo)
    assert not retried.kept
    assert not external.exists()
    assert not directory.exists()
