"""Guards for `row_material.py closed-lanes` (docs/specs/lane-leftovers.md item 2).

The command removes the paths closed lanes left and no removal takes, only
those a `--dry-run` listing named, and keeps whole a lane that still has a
worktree, a branch or an open PR. lsof is replaced in process; a real listing
is read once, for a held directory.
"""
import datetime
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from git_fixtures import reached_without_mark
from test_pr_landing import commit, git, write

ROOT = Path(__file__).resolve().parents[1]
ROW = "t-ah-20261101-000001"
CLOSED = "2026-11-22T14:47:36Z"
CLOSED_TS = datetime.datetime(2026, 11, 22, 14, 47, 36, tzinfo=datetime.timezone.utc).timestamp()


def load():
    spec = importlib.util.spec_from_file_location("row_material_under_test", ROOT / "harness/farm/row_material.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class World:
    """A local repository whose lane records, leftovers and Claude Code state sit under tmp_path."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.root = tmp_path / "repo"
        self.root.mkdir()
        git(self.root, "init", "-qb", "main")
        git(self.root, "config", "user.name", "Closed Lanes Test")
        git(self.root, "config", "user.email", "closed@example.invalid")
        write(self.root, ".gitignore", "/_dev/\n")
        write(self.root, ".agent-harness.json", json.dumps(dict(service="local", main_branch="main", landing_mode="pr")))
        commit(self.root)
        self.config = tmp_path / "claude"
        (self.config / "projects").mkdir(parents=True)
        (self.config / "sessions").mkdir()
        self.claude_tmp = tmp_path / "claude-tmp"
        self.claude_tmp.mkdir()
        self.runs = tmp_path / "runs"
        self.runs.mkdir()
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(self.config))
        monkeypatch.setenv("CLAUDE_CODE_TMPDIR", str(self.claude_tmp))
        monkeypatch.setenv("HERDR_OPS_RUNS_ROOT", str(self.runs))
        reached_without_mark(monkeypatch)  # row_material.py removes the mark as it starts.
        self.material = load()
        self.held = []
        monkeypatch.setattr(self.material, "lsof_listing", lambda: (list(self.held), ""))
        self.plan = self.root / ".git" / "closed-lanes-plan.json"
        self.count = 0

    def row(self, row, status):
        write(self.root, f"docs/rows/{row}-{status}.json", json.dumps(dict(id=row, status=status)))

    def lane(self, name, *, row=ROW, closed=CLOSED, worktree=None):
        self.count += 1
        worktree = worktree or str(self.tmp / "worktrees" / name)
        record = dict(lane=name, worktree=worktree, contract=f"contracts/{name}.toml", base_commit="b",
                      opened_at="2026-11-20T00:00:00Z")
        if row:
            record["row_id"] = row
        write(self.root, f"docs/lanes/opened/20261120-{self.count:06d}.json", json.dumps(record))
        if closed:
            write(self.root, f"docs/lanes/closed/20261120-{self.count:06d}.json",
                  json.dumps(dict(lane=name, closed_at=closed)))
        return worktree

    def round_dir(self, lane, suffix=""):
        path = self.root / "_dev/farm/rounds" / f"{lane}{suffix}"
        (path / "round-1").mkdir(parents=True)
        (path / "round-1" / "report.md").write_text("report\n")
        return path

    def run_dir(self, lane, inside):
        run = inside / "round-1" / "w-1" if inside else self.runs / f"{lane}-run"
        run.mkdir(parents=True, exist_ok=True)
        (run / "ledger.json").write_text("{}")
        index = self.root / ".git/herdr-ops/lane-runs" / f"{lane}.txt"
        index.parent.mkdir(parents=True, exist_ok=True)
        with index.open("a") as fh:
            fh.write(str(run / "ledger.json") + "\n")
        return run

    def journal(self, lane):
        path = self.root / ".git/agent-harness-pr" / f"{lane}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}")
        return path

    def project(self, worktree, *, cwd=None, age=None):
        name = self.material.records and self.material._load("close_lane").claude_project_name(
            Path(os.path.realpath(worktree)))
        path = self.config / "projects" / name
        path.mkdir()
        transcript = path / "s1.jsonl"
        transcript.write_text(json.dumps(dict(cwd=cwd or worktree)) + "\n")
        if age is not None:
            os.utime(transcript, (age, age))
        return path

    def temp(self, worktree):
        path = self.material._load("close_lane").claude_temp_dir(Path(worktree))
        (path / "session").mkdir(parents=True)
        return path

    def closed_lanes(self, *args):
        return self.material.main(["closed-lanes", "--repo", str(self.root), "--plan", str(self.plan), *args])

    def listing(self):
        return json.loads(self.plan.read_text())

    def record(self):
        return self.root / "_dev/farm/controller/leftover/.closed-lanes.json"


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def test_a_listing_removes_nothing_and_the_real_run_removes_only_what_it_named(world, capsys):
    world.row(ROW, "done")
    worktree = world.lane("old-1")
    rounds = world.round_dir("old-1")
    world.round_dir("old-1", "-c2")
    inside = world.run_dir("old-1", rounds)
    outside = world.run_dir("old-1", None)
    controller = world.root / "_dev/farm/controller/old-1.json"
    write(world.root, "_dev/farm/controller/old-1.json", "{}")
    index = world.root / ".git/herdr-ops/lane-runs/old-1.txt"
    journal = world.journal("old-1")
    project = world.project(worktree)
    temp = world.temp(worktree)
    stale = world.round_dir("never-listed")
    old = time.time() - 10 ** 7
    for path in project.iterdir():
        os.utime(path, (old, old))

    assert world.closed_lanes("--dry-run") == 0
    shown = capsys.readouterr().out
    for path in (rounds, controller, inside, outside, index, journal, project, temp):
        assert path.exists(), path
    assert "totals:" in shown and "1 lanes to handle" in shown and "space taken, not space freed" in shown
    plan = world.listing()
    named = set(plan["lanes"]["old-1"]["remove"])
    assert {str(rounds), str(controller), str(outside), str(index), str(journal), str(project),
            os.path.realpath(temp)} <= named | {os.path.realpath(p) for p in named}
    assert str(inside) not in named, "a run directory inside a round directory goes with it"

    assert world.closed_lanes() == 0
    for path in (rounds, controller, outside, index, journal, project, temp, inside):
        assert not path.exists(), path
    assert stale.exists(), "material named after no lane is not touched"
    assert not world.record().exists()


def test_a_lane_with_a_worktree_a_branch_or_an_open_pr_is_kept_whole(world):
    world.row(ROW, "done")
    first = world.lane("with-tree")
    Path(first).mkdir(parents=True)
    world.lane("with-branch")
    git(world.root, "branch", "lane/with-branch")
    kept = [world.round_dir(name) for name in ("with-tree", "with-branch")]
    world.lane("plain")
    plain = world.round_dir("plain")

    assert world.closed_lanes("--dry-run") == 1
    plan = world.listing()
    assert set(plan["kept_whole"]) == {"with-tree", "with-branch"}
    assert set(plan["lanes"]) == {"plain"}
    assert world.closed_lanes() == 1
    assert all(path.exists() for path in kept) and not plain.exists()
    items = json.loads(world.record().read_text())["kept"]
    assert {item["lane"] for item in items} == {"with-tree", "with-branch"}


def test_a_lane_whose_row_is_not_ended_is_left_and_keeps_a_path_it_shares(world):
    world.row(ROW, "done")
    world.row("t-ah-20261101-000002", "idea")
    shared = str(world.tmp / "worktrees" / "shared")
    world.lane("ended-1", worktree=shared)
    world.lane("live-1", row="t-ah-20261101-000002", worktree=shared)
    project = world.project(shared)
    rounds = world.round_dir("ended-1")
    live_rounds = world.round_dir("live-1")

    assert world.closed_lanes("--dry-run") == 1
    plan = world.listing()
    assert "live-1" not in plan["lanes"] and "live-1" not in plan["kept_whole"]
    assert str(project) in [k["path"] for k in plan["lanes"]["ended-1"]["keep"]]
    assert str(rounds) in plan["lanes"]["ended-1"]["remove"]
    assert world.closed_lanes() == 1
    assert project.exists() and live_rounds.exists() and not rounds.exists()


def test_a_project_directory_with_a_file_after_the_close_is_kept_with_its_temporary_tree(world):
    world.row(ROW, "done")
    worktree = world.lane("late-1")
    project = world.project(worktree)
    temp = world.temp(worktree)
    new = time.time()
    os.utime(project / "s1.jsonl", (new, new))
    other = world.lane("old-2")
    old_project = world.project(other)
    os.utime(old_project / "s1.jsonl", (CLOSED_TS - 60, CLOSED_TS - 60))

    assert world.closed_lanes("--dry-run") == 1
    plan = world.listing()
    kept = {k["path"]: k["reason"] for lane in plan["lanes"].values() for k in lane["keep"]}
    assert "modified after" in kept[str(project)]
    assert os.path.realpath(temp) in kept
    assert str(old_project) in plan["lanes"]["old-2"]["remove"]
    world.closed_lanes()
    assert project.exists() and temp.exists() and not old_project.exists()


def test_a_project_directory_naming_another_cwd_is_kept(world):
    world.row(ROW, "done")
    worktree = world.lane("foreign-1")
    project = world.project(worktree, cwd="/somewhere/else", age=CLOSED_TS - 60)
    world.closed_lanes("--dry-run")
    keep = world.listing()["lanes"]["foreign-1"]["keep"]
    assert [k["path"] for k in keep] == [str(project)] and "another cwd" in keep[0]["reason"]


def test_a_run_directory_outside_the_round_directories_keeps_the_index_and_the_journal(world):
    world.row(ROW, "done")
    world.lane("hand-1")
    hand = world.root / "_dev/farm/rounds/hand-1-s1"
    rounds = world.round_dir("hand-1")
    run = world.run_dir("hand-1", hand)
    index = world.root / ".git/herdr-ops/lane-runs/hand-1.txt"
    journal = world.journal("hand-1")

    assert world.closed_lanes("--dry-run") == 1
    plan = world.listing()["lanes"]["hand-1"]
    kept = {k["path"]: k["reason"] for k in plan["keep"]}
    assert str(run) in kept and str(index) in kept and str(journal) in kept
    assert world.closed_lanes() == 1
    assert run.exists() and index.exists() and journal.exists() and not rounds.exists()


def test_a_path_the_plan_does_not_name_is_left_and_the_record_is_removed_once_nothing_is_kept(world):
    world.row(ROW, "done")
    world.lane("first-1")
    first = world.round_dir("first-1")
    assert world.closed_lanes("--dry-run") == 0
    world.lane("second-1")
    second = world.round_dir("second-1")

    assert world.closed_lanes() == 1
    assert not first.exists() and second.exists()
    record = json.loads(world.record().read_text())
    assert [item["path"] for item in record["kept"]] == [str(second)]
    assert "not named" in record["kept"][0]["reason"]
    assert "closed-lanes" in record["command"] and "--dry-run" in record["command"] and str(world.plan) in record["command"]
    assert "row" not in record and "completed_lane" not in record["kept"][0]

    assert world.closed_lanes("--dry-run") == 0
    assert world.closed_lanes() == 0
    assert not second.exists() and not world.record().exists()


def test_a_path_the_plan_names_that_is_already_gone_is_reported_and_is_not_a_failure(world, capsys):
    world.row(ROW, "done")
    world.lane("gone-1")
    rounds = world.round_dir("gone-1")
    assert world.closed_lanes("--dry-run") == 0
    import shutil
    shutil.rmtree(rounds)
    capsys.readouterr()
    assert world.closed_lanes() == 0
    assert "no longer produced" in capsys.readouterr().out


def test_a_held_directory_and_a_held_file_are_kept(world):
    world.row(ROW, "done")
    world.lane("held-1")
    rounds = world.round_dir("held-1")
    lock = world.root / "_dev/farm/controller/held-1.lock"
    write(world.root, "_dev/farm/controller/held-1.lock", "")
    world.held = [(999999, str(rounds.resolve() / "round-1" / "report.md")), (999998, str(lock.resolve()))]

    assert world.closed_lanes("--dry-run") == 1
    keep = {k["path"]: k["reason"] for k in world.listing()["lanes"]["held-1"]["keep"]}
    assert "pid 999999" in keep[str(rounds)] and "pid 999998" in keep[str(lock)]
    assert world.closed_lanes() == 1
    assert rounds.exists() and lock.exists()


def test_nothing_is_removed_when_lsof_cannot_be_read(world):
    world.row(ROW, "done")
    world.lane("blind-1")
    rounds = world.round_dir("blind-1")
    world.material.lsof_listing = lambda: (None, "cannot list open files: lsof exit 1: boom")
    assert world.closed_lanes("--dry-run") == 1
    assert world.closed_lanes() == 1
    assert rounds.exists()


def test_a_real_lsof_listing_sees_a_process_working_in_a_lane_directory(world):
    world.row(ROW, "done")
    world.lane("cwd-1")
    rounds = world.round_dir("cwd-1")
    process = subprocess.Popen(["sleep", "30"], cwd=rounds / "round-1")
    try:
        world.material.lsof_listing = load().lsof_listing
        assert world.closed_lanes("--dry-run") == 1
        assert "open by a running process" in world.listing()["lanes"]["cwd-1"]["keep"][0]["reason"]
    finally:
        process.kill()
        process.wait()


def test_another_leftover_record_naming_a_lane_makes_the_listing_exit_1_and_is_only_shown_by_the_real_run(world, capsys):
    world.row(ROW, "done")
    world.lane("named-1")
    rounds = world.round_dir("named-1")
    leftover = world.root / "_dev/farm/controller/leftover" / f"{ROW}.json"
    write(world.root, f"_dev/farm/controller/leftover/{ROW}.json", json.dumps(dict(row=ROW, kept=[], command="x")))
    broken = world.root / "_dev/farm/controller/leftover/broken.json"
    broken.write_text("{")
    assert world.closed_lanes("--dry-run") == 1
    shown = capsys.readouterr().out
    assert str(leftover) in shown and str(broken) in shown
    assert world.closed_lanes() == 0, "the real run only shows such a record"
    assert not rounds.exists() and leftover.exists() and broken.exists()
    assert str(leftover) in capsys.readouterr().out


def test_a_record_naming_only_lanes_whose_paths_are_gone_does_not_count(world):
    world.row(ROW, "done")
    world.lane("empty-1")
    write(world.root, f"_dev/farm/controller/leftover/{ROW}.json", json.dumps(dict(row=ROW, kept=[], command="x")))
    assert world.closed_lanes("--dry-run") == 0


def test_a_lane_without_a_row_is_selected_and_its_answer_files_go(world):
    world.lane("rowless-1", row=None)
    write(world.root, "docs/human-input/items/20261120-000001.json",
          json.dumps(dict(id="i-1", lane="rowless-1", status="pending")))
    answer = world.root / "_dev/farm/controller/answers/i-1.txt"
    write(world.root, "_dev/farm/controller/answers/i-1.txt", "answer")
    assert world.closed_lanes("--dry-run") == 0
    assert world.closed_lanes() == 0
    assert not answer.exists()
    assert (world.root / "docs/human-input/items/20261120-000001.json").exists()


def test_errors_stop_the_run_with_exit_1_and_write_no_plan(world, capsys):
    world.row(ROW, "done")
    world.lane("bad-1", closed="2026-11-22 14:47:36")
    rounds = world.round_dir("bad-1")
    world.plan.write_text("an earlier plan")
    assert world.closed_lanes("--dry-run") == 1
    assert not world.plan.exists(), "the earlier plan is removed first"
    assert "closed_at" in capsys.readouterr().err
    assert world.closed_lanes() == 1, "no plan to read"
    assert rounds.exists() and not world.record().exists()
    world.plan.write_text("[]")
    assert world.closed_lanes() == 1 and rounds.exists()


def test_a_lane_record_without_a_worktree_stops_the_run(world, capsys):
    world.row(ROW, "done")
    world.lane("nowt-1")
    for path in (world.root / "docs/lanes/opened").glob("*.json"):
        data = json.loads(path.read_text())
        data["worktree"] = ""
        path.write_text(json.dumps(data))
    assert world.closed_lanes("--dry-run") == 1
    assert "worktree" in capsys.readouterr().err


def test_only_the_github_and_local_services_run(world, capsys):
    write(world.root, ".agent-harness.json", json.dumps(dict(
        service="bitbucket", main_branch="main", landing_mode="pr", repository="a/b", remote="origin")))
    commit(world.root)
    assert world.closed_lanes("--dry-run") == 1
    assert "not supported" in capsys.readouterr().err


def test_a_listing_that_cannot_read_the_local_branches_keeps_every_lane_whole(world, monkeypatch):
    world.row(ROW, "done")
    world.lane("branchless-1")
    rounds = world.round_dir("branchless-1")
    real = world.material._git

    def broken(repo, *args):
        if args[:1] == ("for-each-ref",):
            return subprocess.CompletedProcess(args, 1, "", "boom")
        return real(repo, *args)

    monkeypatch.setattr(world.material, "_git", broken)
    assert world.closed_lanes("--dry-run") == 1
    assert "branchless-1" in world.listing()["kept_whole"]
    world.closed_lanes()
    assert rounds.exists()


def test_a_lane_with_an_open_local_pr_is_kept_whole(world):
    world.row(ROW, "done")
    world.lane("pr-1")
    rounds = world.round_dir("pr-1")
    tree = git(world.root, "write-tree")
    dangling = git(world.root, "commit-tree", tree, "-m", "candidate")
    directory = world.root / ".git" / "agent-harness-local-prs"
    directory.mkdir()
    (directory / "1.json").write_text(json.dumps(dict(number=1, source_branch="lane/pr-1", state="open",
                                                      merge_commit=dangling)))
    assert world.closed_lanes("--dry-run") == 1
    assert "open PR #1" in world.listing()["kept_whole"]["pr-1"]
    world.closed_lanes()
    assert rounds.exists()


def test_a_lane_that_became_whole_after_the_listing_is_kept_as_the_new_selection_keeps_it(world):
    world.row(ROW, "done")
    worktree = world.lane("turn-1")
    rounds = world.round_dir("turn-1")
    assert world.closed_lanes("--dry-run") == 0
    Path(worktree).mkdir(parents=True)
    assert world.closed_lanes() == 1
    assert rounds.exists()


def test_a_lane_whose_records_differ_is_kept_whole_with_those_values(world):
    world.row(ROW, "done")
    world.row("t-ah-20261101-000002", "dropped")
    world.lane("twin-1")
    world.lane("twin-1", row="t-ah-20261101-000002")
    rounds = world.round_dir("twin-1")
    assert world.closed_lanes("--dry-run") == 1
    reason = world.listing()["kept_whole"]["twin-1"]
    assert ROW in reason and "t-ah-20261101-000002" in reason
    world.closed_lanes()
    assert rounds.exists()


def test_a_plan_path_whose_lane_left_the_selection_is_reported_and_left(world, capsys):
    world.row(ROW, "done")
    world.lane("back-1")
    rounds = world.round_dir("back-1")
    assert world.closed_lanes("--dry-run") == 0
    world.row(ROW, "open")  # sorts after "done": the row's last state is open again
    capsys.readouterr()
    assert world.closed_lanes() == 0
    out = capsys.readouterr().out
    assert rounds.exists()
    assert str(rounds) in out and "no longer produced" in out
