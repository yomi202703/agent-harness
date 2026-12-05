"""The age sweep retries the runs of closed lanes whose scratch close_lane.py kept.

t-ah-20261015-182507: a run tied to a closed lane is cleaned by the sweep once
it is no longer live, with close_lane's keep rules (records always kept); a run
tied to a lane still open is never touched. herdr is replaced in process.
"""
import json
import subprocess
from pathlib import Path

import pytest

import _common
import cleanup
import scratch
from git_fixtures import configure, unmarked


def git_repo(path: Path) -> Path:
    path.mkdir()
    subprocess.run(["git", "init", "-q", str(path)], check=True, env=unmarked())
    configure(path)
    return path.resolve()


def registry(repo: Path, rows: list[dict]) -> None:
    """The lanes as their records: one open record each, and a close record when closed."""
    for kind in ("opened", "closed"):
        target = repo / "docs" / "lanes" / kind
        target.mkdir(parents=True, exist_ok=True)
        for old in target.glob("*.json"):
            old.unlink()
    for number, row in enumerate(rows):
        opened = {k: v for k, v in row.items() if k != "closed_at"}
        (repo / "docs/lanes/opened" / f"20200101-{number:06d}.json").write_text(json.dumps(opened), encoding="utf-8")
        if row.get("closed_at"):
            closed = dict(lane=row["lane"], closed_at=row["closed_at"])
            (repo / "docs/lanes/closed" / f"20200101-{number:06d}.json").write_text(json.dumps(closed), encoding="utf-8")


def lane_run(run_dir: Path, repo: Path, lane: str, tab_id: str) -> dict:
    """A lane run as spawn.py leaves it: ledger, report records, worker scratch, indexed."""
    attempt = run_dir / f"w-{tab_id}"
    (attempt / "scratch").mkdir(parents=True)
    (attempt / "scratch" / "build.log").write_text("scratch\n")
    report = attempt / "report.md"
    report.write_text("report\n")
    Path(str(report) + ".status").write_text("activity: done\n")
    (run_dir / "events.jsonl").write_text("")
    (run_dir / "trace.jsonl").write_text("")
    entry = {"attempt_id": f"a-{tab_id}", "tab_id": tab_id, "pane_id": f"p-{tab_id}", "report": str(report),
             "lane": {"name": lane, "repo": str(repo)}}
    ledger = {"run_id": f"run-{tab_id}", "workspace": "ws", "created": [entry]}
    path = run_dir / "ledger.json"
    path.write_text(json.dumps(ledger))
    scratch.record_lane_run(entry["lane"], str(path))
    return {"dir": run_dir, "ledger": path, "scratch": attempt / "scratch", "report": report}


class Herdr:
    """tab list / tab close for one workspace; every call is logged."""

    def __init__(self):
        self.tabs: dict[str, str] = {}
        self.calls: list[list[str]] = []

    def __call__(self, argv, timeout_s):
        self.calls.append(argv)
        if argv[:2] == ["tab", "list"]:
            tabs = [{"tab_id": t, "agent_status": s, "pane_count": 1} for t, s in self.tabs.items()]
            return {"exit": 0, "json": {"result": {"tabs": tabs}}}
        if argv[:2] == ["tab", "close"]:
            self.tabs.pop(argv[2], None)
            return {"exit": 0, "json": {"result": {"type": "ok"}}}
        return {"exit": 1, "json": {"error": {"code": "unexpected"}}}


@pytest.fixture
def farm(tmp_path, monkeypatch, request):
    repo = git_repo(tmp_path / "repo")
    registry(repo, [
        {"lane": "closed-1", "worktree": "~/x", "contract": "c", "contract_sha256": "s", "base_commit": "b",
         "opened_at": "2026-10-01T00:00:00Z", "closed_at": "2026-10-02T00:00:00Z"},
        {"lane": "open-1", "worktree": "~/y", "contract": "c", "contract_sha256": "s", "base_commit": "b",
         "opened_at": "2026-10-01T00:00:00Z"},
    ])
    root = tmp_path / "runs"
    root.mkdir()
    monkeypatch.setenv("HERDR_OPS_RUNS_ROOT", str(root))
    monkeypatch.delenv("HERDR_TAB_ID", raising=False)
    herdr = Herdr()
    monkeypatch.setattr(_common, "run_herdr", herdr)
    monkeypatch.setattr(cleanup, "owned_tab", lambda entry, tab: True)
    # Runs under the runs root, or farm rounds in the repository found through its lane indexes.
    base = root if getattr(request, "param", "root") == "root" else repo / "_dev" / "farm" / "rounds"
    closed = lane_run(base / "closed-1", repo, "closed-1", "t1")
    opened = lane_run(base / "open-1", repo, "open-1", "t2")
    return {"repo": repo, "root": root, "herdr": herdr, "closed": closed, "open": opened}


def records_kept(run: dict) -> None:
    for path in (run["ledger"], run["report"], Path(str(run["report"]) + ".status"),
                 run["dir"] / "events.jsonl", run["dir"] / "trace.jsonl"):
        assert path.is_file(), path


def test_sweep_cleans_a_closed_lanes_kept_run_once_it_settles_and_leaves_an_open_lanes_run(farm):
    herdr, closed, opened = farm["herdr"], farm["closed"], farm["open"]

    # close_lane kept the run: its worker was still working at close time.
    herdr.tabs = {"t1": "working", "t2": "idle"}
    first = scratch.sweep(farm["root"])
    assert first["swept"] == []
    assert [k["run"] for k in first["kept"]] == [str(closed["dir"])]
    assert "t1 is working" in first["kept"][0]["reason"]
    assert closed["scratch"].is_dir()

    # The worker settled: the sweep closes its idle tab and removes its scratch.
    herdr.tabs["t1"] = "idle"
    second = scratch.sweep(farm["root"])
    assert [s["run"] for s in second["swept"]] == [str(closed["dir"])]
    assert second["swept"][0]["closed"] == ["t1"]
    assert second["kept"] == []
    assert not closed["scratch"].exists()
    records_kept(closed)
    assert json.loads(closed["ledger"].read_text()).get("scratch_removed_at")

    # The open lane's run was never touched: tab, scratch and ledger as they were.
    assert ["tab", "close", "t2"] not in herdr.calls
    assert herdr.tabs == {"t2": "idle"}
    assert (opened["scratch"] / "build.log").is_file()
    assert "scratch_removed_at" not in json.loads(opened["ledger"].read_text())

    # A swept run is not settled again.
    assert scratch.sweep(farm["root"]) == {"swept": [], "kept": []}


@pytest.mark.parametrize("farm", ["rounds"], indirect=True)
def test_cleanup_of_a_farm_round_retries_its_repositorys_closed_lane_runs(farm):
    """cleanup.py closing a farm round outside the runs root runs the sweep over its repository."""
    found = cleanup.sweep_runs(str(farm["open"]["ledger"]))
    assert found == {"swept": 1, "kept": 0}
    assert not farm["closed"]["scratch"].exists()
    records_kept(farm["closed"])
    assert (farm["open"]["scratch"] / "build.log").is_file()
    assert "scratch_removed_at" not in json.loads(farm["open"]["ledger"].read_text())


def gone_workspace(monkeypatch, code="workspace_not_found"):
    """herdr answers every tab list for the run's workspace as a nonzero exit with this code."""
    calls = []

    def herdr(argv, timeout_s):
        calls.append(argv)
        return {"exit": 1, "json": {"error": {"code": code, "message": "workspace ws not found"}}}

    monkeypatch.setattr(_common, "run_herdr", herdr)
    return calls


def test_a_closed_lanes_run_in_a_workspace_herdr_no_longer_has_has_no_open_tab(farm, monkeypatch):
    """Item 1 of docs/specs/lane-leftovers.md: workspace_not_found holds no open worker tab."""
    closed = farm["closed"]
    gone_workspace(monkeypatch)
    checked = scratch.close_lane_runs(farm["repo"], "closed-1", check_only=True)
    assert checked["kept"] == [] and closed["scratch"].is_dir()
    result = scratch.close_lane_runs(farm["repo"], "closed-1")
    assert result["kept"] == [] and [c["run"] for c in result["cleaned"]] == [str(closed["dir"])]
    assert not closed["scratch"].exists()
    records_kept(closed)
    assert json.loads(closed["ledger"].read_text()).get("scratch_removed_at")


def test_a_run_whose_tab_list_fails_with_any_other_code_is_kept_until_the_workspace_is_gone(farm, monkeypatch):
    # Raised, not counted as a gone workspace: a herdr that answers a closed workspace otherwise keeps the run.
    gone_workspace(monkeypatch, "server_busy")
    result = scratch.close_lane_runs(farm["repo"], "closed-1")
    assert [k["reason"] for k in result["kept"]] == ["unreadable: herdr tab list failed: code=server_busy"]
    assert farm["closed"]["scratch"].is_dir()
    gone_workspace(monkeypatch)
    again = scratch.close_lane_runs(farm["repo"], "closed-1")
    assert again["kept"] == [] and not farm["closed"]["scratch"].exists()


def test_a_swept_run_in_a_workspace_herdr_no_longer_has_is_cleaned_and_its_records_kept(farm, monkeypatch):
    gone_workspace(monkeypatch)
    result = scratch.sweep(farm["root"])
    assert [s["run"] for s in result["swept"]] == [str(farm["closed"]["dir"])] and result["kept"] == []
    assert not farm["closed"]["scratch"].exists()
    records_kept(farm["closed"])
    assert (farm["open"]["scratch"] / "build.log").is_file()
