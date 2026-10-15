"""Phase 3 contract tests: real git/queue writers, fake external processes only."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

import pytest

from grill_harness import ROW, SCRIPTS, UNIT, Case, Runner, admit, changes, finding, row, seat_checkpoint, work
from inspect_unit import EXITS, SEATS, inspect_unit, ranked_operable
from round_adapter import LOOP_RULES, extend_prompt
from run import DEADLINES, RunError, StepError, invoke, main
from spec_contract import ScopeError, sha256


def inspect(rows, **kw):
    return inspect_unit(rows, UNIT, head="head", **kw)


@pytest.mark.parametrize("state,rows,kw", [
    ("BUSY", [row()], dict(busy=True)),
    ("RUNNABLE", [row()], {}),
    ("NEEDS_SEATS", [row(status="waiting_owner", reason="why")], {}),
    ("WAITING_OWNER", [row(status="waiting_owner", reason="why")], dict(first_pass=6)),
    ("BLOCKED", [row(status="blocked", reason="cycle")], {}),
    ("READY_TO_LAND", [row(status="done")], dict(first_pass=6, final_head="head", acceptance_ok=True, merge_ok=True)),
    ("BLOCKED", [], {}),
])
def test_each_unit_state_and_exit(state, rows, kw):
    result = inspect(rows, **kw)
    assert result.state == state
    assert result.exit_code == EXITS[state]


@pytest.mark.parametrize("rows,kw,expected", [
    # BUSY against every otherwise possible state.
    ([row()], dict(busy=True), "BUSY"),
    ([row(status="waiting_owner", reason="q")], dict(busy=True), "BUSY"),
    ([row(status="waiting_owner", reason="q")], dict(busy=True, first_pass=6), "BUSY"),
    ([row(status="blocked", reason="b")], dict(busy=True), "BUSY"),
    ([row(status="done")], dict(busy=True, first_pass=6, final_head="head", acceptance_ok=True, merge_ok=True), "BUSY"),
    # A workable row wins against seats, waits, and structural blocks.
    ([row(), row("q", "waiting_owner", reason="q")], {}, "RUNNABLE"),
    ([row(), row("q", "waiting_owner", reason="q")], dict(first_pass=6), "RUNNABLE"),
    ([row(), row("b", "blocked", reason="b")], {}, "RUNNABLE"),
    # First-pass seats win over owner waits. Blocks suppress seats.
    ([row(status="waiting_owner", reason="q")], {}, "NEEDS_SEATS"),
    ([row(status="waiting_owner", reason="q"), row("b", "blocked", reason="b")], {}, "WAITING_OWNER"),
    ([row(status="blocked", reason="b")], {}, "BLOCKED"),
    # NEEDS_SEATS also outranks a blocked dependency on a waiting owner (not structural).
    ([row(depends_on=["q"]), row("q", "waiting_owner", reason="q")], {}, "NEEDS_SEATS"),
])
def test_all_colliding_precedence_pairs(rows, kw, expected):
    assert inspect(rows, **kw).state == expected


def test_wait_lists_every_question_and_block():
    result = inspect([row(status="waiting_owner", reason="one"), row("q", "waiting_owner", reason="two"),
                      row("b", "blocked", reason="three")], first_pass=6)
    assert result.questions == ((ROW, "one"), ("q", "two"))
    assert result.blocked == (("b", "three"),)


@pytest.mark.parametrize("rows,fragment", [
    ([row(depends_on=["missing"])], "unknown"),
    ([row(depends_on=["b"]), row("b", depends_on=[ROW])], "cycle"),
])
def test_structural_dependencies_suppress_seats(rows, fragment):
    result = inspect(rows)
    assert result.state == "BLOCKED"
    assert fragment in result.blocked[0][1]


def test_live_row_not_operable_and_priority_inherits_without_mutation():
    rows = [row("parent", depends_on=["dep"]), row("dep"), row("other")]
    rows[0]["p"] = 1
    assert ranked_operable(rows, UNIT)[0]["id"] == "dep"
    assert rows[1]["p"] == 2
    assert inspect([row()], live_rows=[ROW], first_pass=6).state == "BLOCKED"
    # Later queue decision supersedes design file-order tie wording.
    assert ranked_operable([row("z"), row("a")], UNIT)[0]["id"] == "a"


@pytest.fixture
def lane_repo(tmp_path):
    """A scratch repository whose lanes.jsonl closes lane gone-1; lane/open-1
    holds a commit HEAD does not. Judged by check_todo's own Lanes."""
    def git(*args):
        subprocess.run(("git", "-c", "user.name=t", "-c", "user.email=t@users.noreply.github.com",
                        "-c", "core.hooksPath=/dev/null", *args), cwd=tmp_path, check=True,
                       capture_output=True, env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})
    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "base")
    git("checkout", "-q", "-b", "lane/open-1")
    git("commit", "-q", "--allow-empty", "-m", "lane work")
    git("checkout", "-q", "-")
    (tmp_path / "contracts").mkdir(parents=True)
    (tmp_path / "contracts/lanes.jsonl").write_text(
        json.dumps({"lane": "gone-1", "closed_at": "2026-10-11T00:00:00Z"}) + "\n")
    import inspect_unit as module
    return module._check_todo().Lanes(tmp_path)


def test_a_met_lane_dependency_lets_the_row_become_operable(lane_repo):
    rows = [row(depends_on=["lane:gone-1"])]
    assert inspect(rows, lanes=lane_repo).row == ROW
    assert inspect(rows, lanes=lane_repo).state == "RUNNABLE"


@pytest.mark.parametrize("entry", ["lane:open-1", "lane:never-1"])
def test_an_unmet_lane_dependency_waits_without_a_structural_block(lane_repo, entry):
    rows = [row(depends_on=[entry]), row("other", depends_on=[ROW])]
    assert ranked_operable(rows, UNIT, lanes=lane_repo) == []
    result = inspect(rows, lanes=lane_repo, first_pass=6)
    assert result.blocked == ()
    assert (result.state, result.reason) == ("BLOCKED", "open dependencies cannot move")


def test_a_runner_judges_a_lane_dependency_in_the_repository_it_was_given(case):
    """Runner.inspect passes lanes bound to its queue's directory: a lane
    closed only in the --repo worktree's lanes.jsonl, unknown to this
    checkout, lets the row run."""
    (case.repo / "contracts").mkdir(parents=True)
    (case.repo / "contracts/lanes.jsonl").write_text(
        json.dumps({"lane": "scratch-gone-1", "closed_at": "2026-10-11T00:00:00Z"}) + "\n")
    case.seed([row(depends_on=["lane:scratch-gone-1"])])
    result = case.runner().inspect()
    assert (result.state, result.row) == ("RUNNABLE", ROW)


def test_inspect_unit_does_not_read_its_callers_frame(lane_repo, tmp_path_factory, monkeypatch):
    """A caller whose `self.queue` sits in a repository closing the lane does
    not lend that queue to inspect_unit: without lanes= the lane is judged in
    the current directory, here outside git, so it stays unmet."""
    import inspect_unit as module
    assert not hasattr(module, "_queue_directory")
    monkeypatch.chdir(tmp_path_factory.mktemp("outside-git"))
    (lane_repo.directory / "docs").mkdir()

    class Holder:
        queue = lane_repo.directory / "docs/TODO.jsonl"

        def inspect(self):
            # Called directly, so the caller's frame is this method, holding `self`.
            return inspect_unit([row(depends_on=["lane:gone-1"])], UNIT, head="head")
    assert Holder().inspect().row is None
    assert inspect([row(depends_on=["lane:gone-1"])], lanes=module.lanes_at(lane_repo.directory / "docs")).row == ROW


@pytest.mark.parametrize("proof", [dict(acceptance_ok=False, merge_ok=True), dict(acceptance_ok=True, merge_ok=False)])
def test_readiness_requires_both_proofs(proof):
    assert inspect([row(status="done")], first_pass=6, final_head="head", **proof).exit_code == 22


def test_stale_final_head_needs_a_new_sweep():
    assert inspect([row(status="done")], first_pass=6, final_head="old", acceptance_ok=True, merge_ok=True).state == "NEEDS_SEATS"


@pytest.mark.parametrize("rows,proof,expected", [
    ([row()], {}, "RUNNABLE"),
    ([row(status="waiting_owner", reason="question")], {}, "WAITING_OWNER"),
    ([row(status="blocked", reason="blocked")], {}, "BLOCKED"),
    ([row(status="done")], {}, "BLOCKED"),
    ([row(status="done")], dict(acceptance_ok=True), "BLOCKED"),
    ([row(status="done")], dict(merge_ok=True), "BLOCKED"),
    ([row(status="done")], dict(acceptance_ok=True, merge_ok=True), "READY_TO_LAND"),
])
def test_no_seats_inspection_preserves_state_and_readiness_proofs(rows, proof, expected):
    assert inspect(rows, no_seats=True, **proof).state == expected


# Process spine: seated, six rounds, both six-seat passes, real queue tools,
# fakes as processes through the real invoke boundary.
def test_more_than_three_rounds_history_all_rules_and_ready(spine):
    case = spine
    case.setup(round=[changes("defect " + str(i)) for i in range(5)] + [dict(commit="fixed")])
    runner = case.runner()
    result = runner.run()
    assert result.state == "READY_TO_LAND"
    assert result.exit_code == 0
    assert runner.round_progress(ROW)["spent"] == 6
    rounds = case.calls("round")
    assert len(rounds) == 6
    for i, call in enumerate(rounds):
        assert len(call["history"]) == i
        if i:
            for j in range(i):
                assert "defect " + str(j) in call["prompt"]
            assert "every sibling site" in call["prompt"]
            assert "defect class once" in call["prompt"]
            assert "introduced, left behind, or moved" in call["prompt"]
            assert "minimal fix instead of repairing on top" in call["prompt"]
    assert [c["seat"] for c in case.calls("seats")] == list(SEATS[:4]) * 2
    assert len(case.calls("naked-agent")) == 2
    assert len(case.calls("chatgpt-app")) == 2
    assert "main" == case.git("branch", "--list", "main").stdout.strip()
    assert case.git("status", "--porcelain").stdout == ""
    assert runner.report(result)["message"].startswith("全行")


def test_semantic_repeat_goes_to_the_controller_then_the_owner(case):
    """d-ah-20261013-124703 R5: the first left_behind on an item is the controller's approach
    change (a new reviewer brief, no writer); the second on that item waits for the owner."""
    case.setup(round=[changes("defect"), changes("defect still present", same_theme_as="1:1", label="left_behind"),
                      changes("defect still present again", same_theme_as="2:1", label="left_behind", root="1:1")])
    runner = case.runner()
    assert work(runner)["status"] == "waiting_owner"
    assert len(case.calls("round")) == 3
    progress = runner.round_progress(ROW)
    assert progress["orchestrated"] == ["1:1"] and progress["spent"] == 3
    assert [c["after_round"] for c in progress["approach_changes"]] == [2]
    assert runner.selected()[0]["reason"].startswith("repeat: left_behind")


@pytest.mark.parametrize("label", ["introduced", "moved"])
def test_introduced_or_moved_repeat_goes_to_the_next_round(case, label):
    """d-ah-20261010-130955: only left_behind waits for the owner."""
    case.setup(round=[changes("defect"), changes("follow-on", same_theme_as="1:1", label=label), {}])
    runner = case.runner()
    assert work(runner)["status"] == "done"
    assert len(case.calls("round")) == 3
    history = runner.round_progress(ROW)["history"]
    assert history[-1]["findings"][0]["label"] == label


@pytest.mark.parametrize("bad", [
    changes("follow-on", same_theme_as="1:1"),
    changes("follow-on", same_theme_as="1:1", label="recurrence"),
    dict(exit=10, result=dict(verdict="changes-needed", left_behind=True,
                              findings=[dict(finding="follow-on", same_theme_as="1:1", label="left_behind")])),
    dict(exit=13, result=dict(verdict="changes-needed", findings=[dict(finding="follow-on")])),
], ids=["unlabelled", "unknown-label", "left-behind-without-exit-13", "exit-13-without-left-behind"])
def test_a_round_repeat_without_a_consistent_label_is_refused(case, bad):
    case.setup(round=[changes("defect"), bad, bad])
    runner = case.runner()
    row_state = work(runner)
    assert row_state["status"] == "waiting_owner"
    assert "after retry" in row_state["reason"] and "repeat" not in row_state["reason"]
    assert len(case.calls("round")) == 3


@pytest.mark.parametrize("label,status", [("left_behind", "waiting_owner"), ("introduced", "open"), ("moved", "open")])
def test_a_seat_finding_on_a_done_row_waits_only_when_left_behind(case, label, status):
    case.seed([row(status="done")])
    verdict = case.runner().derive_attempt(finding(same_theme_as=ROW, label=label), "subject")
    assert (verdict.row["status"], verdict.returning, verdict.linked_row) == (status, label == "left_behind", None)


@pytest.mark.parametrize("theme", [dict(same_theme_as=ROW), dict(same_theme_as=ROW, label="again"), dict(label="moved")])
def test_a_seat_theme_without_exactly_one_label_is_refused(case, theme):
    case.seed([row(status="done")])
    with pytest.raises(StepError, match="label"):
        case.runner().normalise_finding(finding(**theme))


@pytest.mark.parametrize("failure", [
    dict(exit=2, result=dict(stop_state="died", error={"message": "worker failed"})),
    dict(exit=2, result=dict(stop_state="died", error={"message": "worker died"})),
    dict(exit=2, result=dict(stop_state="died", error={"message": "reviewer timeout"})),
])
def test_worker_failure_death_timeout_retries_once_spends_no_round(case, failure):
    case.setup(round=[failure, {}])
    runner = case.runner()
    runner.work_row(ROW)
    assert runner.selected()[0]["status"] == "done"
    assert runner.round_progress(ROW)["spent"] == 1
    first, second = case.calls("round")
    assert first["args"][first["args"].index("--round-dir") + 1] != second["args"][second["args"].index("--round-dir") + 1]
    assert "--retry" not in second["args"]
    assert case.calls("round")[1]["history"] == []


def test_second_worker_failure_waits_without_spending(case):
    case.setup(round=[dict(exit=2, result=dict(stop_state="died", error={"message": "gone"}))])
    runner = case.runner()
    runner.work_row(ROW)
    assert runner.selected()[0]["status"] == "waiting_owner"
    assert len(case.calls("round")) == 2
    assert runner.round_progress(ROW)["spent"] == 0


# Process spine: owner wait, first pass, then an answered resume to READY.
def test_owner_answer_allocates_new_round_preserves_stopped_records_and_findings(spine):
    case = spine
    case.setup(round=[changes("earlier finding"),
                     dict(exit=12, result=dict(stop_state="needs_decision", error={"message": "which invariant?"})), {}])
    runner = case.runner()
    assert runner.run().exit_code == 21
    assert runner.round_progress(ROW)["spent"] == 1
    old_paths = [Path(a["directory"]) for a in runner.round_progress(ROW)["attempts"]]
    before = {str(p): p.read_bytes() for d in old_paths for p in d.rglob("*") if p.is_file()}
    resumed = case.runner()
    assert resumed.run(answer=(ROW, "Use the unit's invariant.")).exit_code == 0
    calls = case.calls("round")
    assert "--resume" not in calls[-1]["args"]
    assert "earlier finding" in calls[-1]["prompt"]
    assert "Owner: Use the unit's invariant." in calls[-1]["prompt"]
    assert resumed.round_progress(ROW)["spent"] == 2
    assert {str(p): p.read_bytes() for d in old_paths for p in d.rglob("*") if p.is_file()} == before
    assert Path(calls[-1]["args"][calls[-1]["args"].index("--round-dir") + 1]) not in old_paths
    assert "Owner: Use the unit's invariant." in resumed.selected()[0]["reason"]


@pytest.mark.parametrize("role,reverted", [("worker", False), ("reviewer", False), ("reviewer", True)])
def test_any_queue_commit_fails_even_edit_then_revert(spine, role, reverted):
    case = spine  # queue integrity: process queue tools and fakes
    case.setup(round=[dict(queue_edit=role, revert_queue=reverted)])
    runner = case.runner()
    result = runner.run()
    assert result.exit_code == 22
    assert "queue" in result.reason or "TODO.jsonl" in result.reason
    assert runner.selected()[0]["status"] == "open"
    assert len(case.calls("round")) == 1
    assert not case.calls("integrate")


def test_seats_run_beside_waiting_owner_in_first_pass(case):
    case.seed([row(status="waiting_owner", reason="choose meaning")])
    runner = case.runner()
    assert runner.run().exit_code == 21
    assert [r["seat"] for r in runner.state["seat_records"]] == list(SEATS)
    assert not case.calls("round")
    assert not case.calls("integrate")


def test_final_sweep_returning_defect_stops_immediately(case):
    case.setup(subject=[{}, dict(record=dict(status="admitted:new", claim="returned", same_theme_as=ROW,
                                             label="left_behind"))])
    runner = case.runner()
    assert runner.run().exit_code == 21
    assert [r["seat"] for r in runner.state["seat_records"]] == list(SEATS) + ["subject"]
    assert next(r for r in runner.selected() if r["id"] == ROW)["status"] == "done"
    returned = next(r for r in runner.selected() if r["id"] != ROW)
    assert returned["status"] == "waiting_owner"
    assert returned["reason"].startswith("repeat")
    assert len(case.calls("derive")) == 1


def test_open_matching_finding_linked_not_duplicated(case):
    case.seed([row(status="waiting_owner", reason="question")])
    case.setup(subject=[dict(record=dict(status="admitted:new", claim="same unresolved defect", same_theme_as=ROW,
                                          label="left_behind"))])
    runner = case.runner()
    assert runner.run().exit_code == 21
    assert len(runner.selected()) == 1
    assert runner.state["links"][0]["row"] == ROW
    assert len(case.calls("derive")) == 1


def test_outside_normalised_findings_independently_reviewed_and_underived_waits(case):
    case.setup(**{"naked-agent": [dict(result=dict(findings=[finding()]))],
                  "derive": [dict(result=dict(derived=False, question="Does the unit authorise this fix?"))]})
    runner = case.runner()
    assert runner.run().exit_code == 21
    assert len(case.calls("derive")) == 1
    request = case.calls("naked-agent")[0]["request"]
    assert set(request) == {"unit", "unit_text", "head", "rows", "change_description", "deadline"}
    derived = case.calls("derive")[0]["request"]
    assert set(derived["finding"]) >= {"claim", "evidence", "affected_scope", "proposed_action"}
    assert next(r for r in runner.selected() if r["id"] != ROW)["reason"] == "Does the unit authorise this fix?"
    assert runner.report(runner.inspect())["added_rows_by_origin"] == {"seat:naked-agent": 1}


def test_new_seat_rows_worked_and_final_sweep_restarts_without_cap(case):
    case.setup(subject=[{}, dict(record=dict(status="admitted:new", claim="new sweep defect")), {}])
    runner = case.runner()
    assert runner.run().exit_code == 0
    assert len(runner.selected()) == 2
    assert all(r["status"] == "done" for r in runner.selected())
    assert [r["seat"] for r in runner.state["seat_records"]] == list(SEATS) + ["subject"] + list(SEATS)
    assert len(case.calls("round")) == 2


def ready_checkpoint(case, **kw):
    """The stored unit at its final head: rows worked, first pass and final sweep empty."""
    work(case.runner(**kw))
    seat_checkpoint(case)
    return case.runner(**kw)


def test_current_main_integrate_failure_refuses_ready(case):
    case.setup(integrate=[dict(exit=1)])
    runner = ready_checkpoint(case)
    assert runner.run().exit_code == 22
    assert "--check-only" in case.calls("integrate")[0]["args"]
    assert runner.selected()[0]["status"] == "done"


def test_stale_main_merge_conflict_refuses_ready_even_with_integrate_success(case):
    case.git("checkout", "main")
    (case.repo / "code.txt").write_text("main changed")
    case.git("commit", "-am", "Concurrent main change")
    case.git("checkout", "lane/unit-" + UNIT)
    case.setup(round=[dict(commit="lane changed")])
    runner = ready_checkpoint(case)
    assert runner.run().exit_code == 22
    assert len(case.calls("integrate")) == 1
    assert case.git("merge-tree", "--write-tree", "main", runner.branch, check=False).returncode != 0


FARM_LANE = "demo-1"
FARM_CONTRACT = f"""lane = "{FARM_LANE}"
owned_paths = ["src/**"]
forbidden_paths = ["contracts/**"]
on_deviation = "stop_and_report"

[[acceptance]]
name = "check"
command = ["true"]
"""


def farm_lane(tmp_path, monkeypatch):
    """A lane opened by open_lane.py in a real repository, one commit of work on it
    and the acceptance receipt the farm leaves untracked in _dev/farm/receipts/<lane>/.
    Returns the main worktree, the lane worktree, a Runner on the lane and the
    list that collects each integrate.sh --check-only result."""
    install = SCRIPTS.parents[2]
    config = tmp_path / "gitconfig"
    config.write_text("[core]\n\thooksPath = /dev/null\n[user]\n\tname = Farm Fixture\n\temail = farm@example.invalid\n"
                      "[commit]\n\tgpgsign = false\n[init]\n\tdefaultBranch = main\n")
    for name in [k for k in os.environ if k.startswith("GIT_")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(tmp_path / "absent"))
    repo, lane = (tmp_path / "repo").resolve(), (tmp_path / ("lane-" + FARM_LANE)).resolve()
    repo.mkdir()
    farm_git(repo, "init", "-q")
    (repo / "docs/decisions/units").mkdir(parents=True)
    (repo / "docs/decisions/units" / (UNIT + ".md")).write_text("# Unit\nBuild src/a.txt.\n")
    (repo / "docs/TODO.jsonl").write_text(json.dumps(row(status="done", acceptance="python3 -c 'pass'")) + "\n")
    (repo / "docs/TODO.policy.json").write_text('{"grandfathered": []}')
    (repo / "contracts").mkdir()
    (repo / "contracts" / (FARM_LANE + ".toml")).write_text(FARM_CONTRACT)
    (repo / "contracts/lanes.jsonl").write_text("")
    farm_git(repo, "add", "-A")
    farm_git(repo, "commit", "-q", "-m", "base")

    opened = subprocess.run([sys.executable, str(install / "harness/farm/open_lane.py"), FARM_LANE,
                             "--repo", str(repo), "--worktree", str(lane), "--independent-of"],
                            text=True, capture_output=True)
    assert opened.returncode == 0, opened.stdout + opened.stderr
    assert farm_git(repo, "log", "-1", "--format=%s").strip() == "farm: open " + FARM_LANE
    assert FARM_LANE not in (lane / "contracts/lanes.jsonl").read_text()
    (lane / "src").mkdir()
    (lane / "src/a.txt").write_text("work\n")
    farm_git(lane, "add", "src/a.txt")
    farm_git(lane, "commit", "-q", "-m", "lane work")
    receipts = lane / "_dev/farm/receipts" / FARM_LANE
    receipts.mkdir(parents=True)
    subprocess.run(["bash", str(install / "harness/verify/run.sh"), "--out", str(receipts / "check.json"),
                    "--", "true"], cwd=lane, check=True, capture_output=True)
    assert farm_git(lane, "status", "--porcelain").strip() == "?? _dev/"  # nothing ignores the receipts

    integrations = []

    def executor(argv, **options):
        result = invoke(argv, **options)
        if isinstance(argv, list) and argv[-1:] == ["--check-only"]:
            integrations.append(result)
        return result
    return repo, lane, Runner(lane, UNIT, lane=FARM_LANE, executor=executor), integrations


def farm_git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], text=True, capture_output=True, check=True).stdout


def test_a_farm_opened_lane_reaches_the_passing_check_only_gate(tmp_path, monkeypatch):
    """open_lane.py commits the lane's registry row on main after the lane's
    base, so only the main worktree's contracts/lanes.jsonl holds it: run.py
    must give integrate.sh that repository as --repo, not the lane worktree.
    The lane's own receipts stay untracked, as the farm leaves them, and the
    clean checks of acceptance and readiness pass over them as integrate does."""
    repo, lane, runner, integrations = farm_lane(tmp_path, monkeypatch)
    assert runner.readiness(mutate=False) == (True, "")
    [integrated] = integrations
    assert integrated.args[integrated.args.index("--repo") + 1] == str(repo)
    assert integrated.returncode == 3, integrated.stdout + integrated.stderr  # main moved by the open commit
    assert runner.stale_ready["main"] == farm_git(repo, "rev-parse", "main").strip()


@pytest.mark.parametrize("stray", [
    "?? src/stray.txt",
    "?? _dev/farm/stray.txt",
    f"?? _dev/farm/receipts/{FARM_LANE}0/check.json",
    " M src/a.txt",
], ids=["untracked-owned", "untracked-farm", "other-lane-receipts", "modified"])
def test_a_farm_lane_with_anything_beyond_its_receipts_is_refused(tmp_path, monkeypatch, stray):
    """Only the lane's own receipt directory is passed over; any other untracked
    or modified path still fails readiness, including one integrate would pass
    because it sits elsewhere under _dev/farm/."""
    repo, lane, runner, integrations = farm_lane(tmp_path, monkeypatch)
    path = stray[3:]
    (lane / path).parent.mkdir(parents=True, exist_ok=True)
    (lane / path).write_text("stray\n")
    assert stray in farm_git(lane, "status", "--porcelain", "--untracked-files=all").splitlines()
    ready, reason = runner.readiness(mutate=False)
    assert not ready, reason


@pytest.mark.parametrize("stray", [
    "src/stray.txt",
    "_dev/farm/stray.txt",
    f"_dev/farm/receipts/{FARM_LANE}0/check.json",
    "src/a.txt",
], ids=["untracked-owned", "untracked-farm", "other-lane-receipts", "modified"])
def test_entry_and_resume_allow_only_the_lanes_receipts(tmp_path, monkeypatch, stray):
    """Start and resume through run(), with the real farm receipts and gate;
    any other untracked or modified path must still fail at entry."""
    repo, lane, original, integrations = farm_lane(tmp_path, monkeypatch)
    runner = Runner(lane, UNIT, lane=FARM_LANE, no_seats=True, executor=original.executor)
    result = runner.run(inspect_only=True)
    assert result.state == "READY_TO_LAND", result.reason
    resumed = Runner(lane, UNIT, lane=FARM_LANE, executor=original.executor)
    assert resumed.run(inspect_only=True).state == "READY_TO_LAND"
    assert len(integrations) == 2
    (lane / stray).parent.mkdir(parents=True, exist_ok=True)
    (lane / stray).write_text("stray\n")
    result = resumed.run(inspect_only=True)
    assert (result.state, result.reason) == ("BLOCKED", "worktree/index must be clean at entry")
    assert len(integrations) == 2


@pytest.mark.parametrize("stray", [
    "new/stray.txt",
    "_dev/farm/stray.txt",
    "_dev/farm/receipts/{lane}0/check.json",
])
def test_spec_completion_allows_only_the_lanes_untracked_receipts(case, stray):
    """Receipts are runtime artifacts; other untracked paths remain subject
    to the admitted spec, including siblings and undeclared new files."""
    admit(case)
    runner = case.runner()
    runner.prepare_contract()
    receipt = case.repo / "_dev/farm/receipts" / runner.lane / "nested/check.json"
    receipt.parent.mkdir(parents=True)
    receipt.write_text("{}\n")
    runner.check_contract_completion()
    path = stray.format(lane=runner.lane)
    (case.repo / path).parent.mkdir(parents=True, exist_ok=True)
    (case.repo / path).write_text("stray\n")
    with pytest.raises(ScopeError, match=re.escape(path)):
        runner.check_contract_completion()


@pytest.mark.parametrize("spec", [False, True], ids=["legacy", "spec"])
def test_seat_checkpoint_matches_a_real_spine(tmp_path, repo_template, spec):
    """The generated checkpoint equals, rebound, the one a process spine emits.

    Same state, same runtime files and the same twelve seat requests; only
    the repository path, commit ids and the ledger's run id and clock differ,
    and the lock file, which run() creates on its next entry. The spec case
    admits a spec_ref unit and the process spine resumes: one run stores the
    admitted snapshot, a second runs to READY; both checkpoints hold the
    admitted-spec bytes and every outside seat request the spec_ref unit.
    """
    emitted, built = (Case(tmp_path / name, repo_template, inprocess=name == "built")
                      for name in ("emitted", "built"))
    if spec:
        ref, data = admit(emitted)
        assert admit(built) == (ref, data)
        stored = emitted.runner()
        stored.prepare_contract()
        stored.save()
        assert emitted.calls() == []
    assert emitted.runner().run().state == "READY_TO_LAND"
    work(built.runner())
    seat_checkpoint(built)

    def view(case, log):
        runner = case.runner()
        names = {case.git("rev-parse", "HEAD").stdout.strip(): "<head>", runner.state["base"]: "<base>",
                 str(case.repo.resolve()): "<repo>", str(case.repo): "<repo>",
                 str(case.log.parent.resolve()): "<case>", str(case.log.parent): "<case>"}
        def rebind(text):
            for value, name in names.items():
                text = text.replace(value, name)
            text = re.sub(r'"run_id": "[0-9a-f]{8}"', '"run_id": "<id>"', text)
            return re.sub(r'"started_at": "[^"]+"', '"started_at": "<clock>"', text)
        files = {str(p.relative_to(runner.directory)): rebind(p.read_text())
                 for p in sorted(runner.directory.rglob("*")) if p.is_file() and p.name != "unit.lock"}
        seats = [c for c in json.loads(log.read_text()) if c["mode"] in ("seats", "naked-agent", "chatgpt-app")]
        return files, json.loads(rebind(json.dumps(seats))), case.queue.read_text()

    real, generated = view(emitted, emitted.log), view(built, built.log.with_name("build-calls.json"))
    assert len(real[1]) == 12 and "state.json" in real[0]
    if spec:
        for case in (emitted, built):
            runner = case.runner()
            snapshot = (runner.directory / "admitted-spec.json").read_bytes()
            assert snapshot == data and sha256(snapshot) == ref["sha256"]
        outside = [c["request"] for c in real[1] if c["mode"] != "seats"]
        assert len(outside) == 4 and all(ref["sha256"] in r["unit_text"] for r in outside), outside
        assert real[0]["admitted-spec.json"] == data.decode()
    else:
        assert "admitted-spec.json" not in real[0]
    assert real == generated
    assert built.runner().run().state == "READY_TO_LAND"


def test_busy_live_lock_wins_over_everything_without_external_calls(case):
    runner = case.runner()
    runner.lock_path.parent.mkdir(parents=True)
    with runner.lock_path.open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert runner.run().exit_code == 20
    assert case.calls() == []


def test_cli_exit_zero_only_at_ready_and_inspector_runnable_nonzero(case, capsys, tmp_path):
    commands = tmp_path / "commands.json"
    commands.write_text(json.dumps(case.commands))
    args = [UNIT, "--repo", str(case.repo), "--commands", str(commands)]
    assert main(args, inspect_only=True) == 23
    assert json.loads(capsys.readouterr().out)["state"] == "RUNNABLE"
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "READY_TO_LAND"


def test_no_seats_cli_reaches_ready_without_dispatch_and_inspects_recorded_choice(case, capsys, tmp_path):
    commands = tmp_path / "commands.json"
    commands.write_text(json.dumps(case.commands))
    args = [UNIT, "--repo", str(case.repo), "--commands", str(commands)]
    case.seed([row(acceptance="python3 -c 'pass'")])
    assert main(args + ["--no-seats"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "READY_TO_LAND"
    assert "6席" not in result["message"]
    runner = case.runner()
    assert json.loads(runner.path.read_text())["no_seats"] is True
    assert runner.state["first_pass"] == 0
    assert runner.state["final_head"] is None
    assert runner.state["seat_records"] == []
    assert runner.selected()[0]["status"] == "done"
    assert len(case.calls("round")) == 1
    assert main(args, inspect_only=True) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "READY_TO_LAND"
    assert len(case.calls("integrate")) == 2
    assert all("--check-only" in call["args"] for call in case.calls("integrate"))
    assert not any(case.calls(name) for name in ("seats", "naked-agent", "chatgpt-app", "derive"))


def test_no_seats_resume_keeps_choice_through_owner_wait_and_answer(case):
    case.setup(round=[dict(exit=12, result=dict(stop_state="needs_decision", question="Choose meaning")), {}])
    runner = case.runner(no_seats=True)
    assert runner.run().exit_code == 21
    assert runner.state["seat_records"] == []
    assert case.runner().run(inspect_only=True).state == "WAITING_OWNER"
    resumed = case.runner()
    assert resumed.run(answer=(ROW, "Use the admitted invariant.")).state == "READY_TO_LAND"
    assert resumed.state["no_seats"] is True
    assert resumed.state["seat_records"] == []
    assert len(case.calls("round")) == 2
    assert not any(case.calls(name) for name in ("seats", "naked-agent", "chatgpt-app"))


@pytest.mark.parametrize("no_seats", [False, True])
def test_resume_refuses_explicit_seat_mode_change_without_mutation(case, no_seats):
    case.seed([row(status="waiting_owner", reason="question")])
    runner = case.runner(no_seats=no_seats)
    assert runner.run().exit_code == 21
    checkpoint = runner.path.read_bytes()
    calls = case.calls()
    with pytest.raises(RunError, match="seat mode differs from checkpoint"):
        case.runner(no_seats=not no_seats)
    assert runner.path.read_bytes() == checkpoint
    assert case.calls() == calls


@pytest.mark.parametrize("choice", [None, False])
def test_seated_run_retains_both_six_seat_passes(case, choice):
    runner = case.runner(no_seats=choice)
    assert runner.run().state == "READY_TO_LAND"
    assert runner.state["no_seats"] is False
    assert [(r["sequence"], r["seat"]) for r in runner.state["seat_records"]] == [
        (sequence, seat) for sequence in ("first", "sweep-1") for seat in SEATS]
    assert len(case.calls("seats")) == 8
    assert len(case.calls("naked-agent")) == len(case.calls("chatgpt-app")) == 2
    assert case.runner().run(inspect_only=True).state == "READY_TO_LAND"


def test_legacy_checkpoint_keeps_seats_and_refuses_no_seats(case):
    runner = case.runner()
    assert runner.run(inspect_only=True).state == "RUNNABLE"
    runner.state.pop("no_seats")
    runner.save()
    with pytest.raises(RunError, match="seat mode differs from checkpoint"):
        case.runner(no_seats=True)
    resumed = case.runner()
    assert resumed.run().state == "READY_TO_LAND"
    assert resumed.state["no_seats"] is False
    assert [r["seat"] for r in resumed.state["seat_records"]] == list(SEATS) * 2


@pytest.mark.parametrize("failure", ["acceptance", "integration", "merge-conflict"])
def test_no_seats_still_requires_acceptance_and_current_main_integration(case, failure):
    if failure == "acceptance":
        case.seed([row(status="done", acceptance="python3 -c 'raise SystemExit(1)'")])
        result = case.runner(no_seats=True).run(inspect_only=True)
        assert "acceptance failed" in result.reason
        assert not case.calls("integrate")
    else:
        if failure == "integration":
            case.setup(integrate=[dict(exit=1)])
        else:
            case.git("checkout", "main")
            (case.repo / "code.txt").write_text("main changed")
            case.git("commit", "-am", "Concurrent main change")
            case.git("checkout", "lane/unit-" + UNIT)
            case.setup(round=[dict(commit="lane changed")])
        result = case.runner(no_seats=True).run()
        assert "current-main" in result.reason
    assert result.state == "BLOCKED"
    assert not any(case.calls(name) for name in ("seats", "naked-agent", "chatgpt-app"))


def test_invalid_queue_and_multiple_initial_rows_refused(spine):
    case = spine  # queue integrity: process queue tools and fakes
    case.seed([row(), row("t-ah-20261007-022125")])
    assert case.runner().run().exit_code == 22
    assert case.calls() == []


UNIT_QUOTE = {"file": "docs/decisions/units/" + UNIT + ".md", "text": "Build code.txt with checks."}


def quoting(case, rows, quote_from="t-ah-20261001-000000"):
    """Turn the row-quotation rule on (d-ah-20261007-111159) and seed rows."""
    (case.repo / "docs/TODO.policy.json").write_text(
        json.dumps({"grandfathered": [], "quote_from": quote_from}))
    case.git("add", "docs/TODO.policy.json")
    case.seed(rows)


def test_a_unit_is_admitted_with_one_row_per_phase_in_depends_on_order(case):
    first, second, third = ROW, "t-ah-20261007-022125", "t-ah-20261007-022126"
    # Refusals first: admission is judged only before the first checkpoint.
    case.seed([row(first), row(second, depends_on=[first]), row(third, depends_on=[first])])
    view = case.runner().run(inspect_only=True)
    assert view.state == "BLOCKED" and f"{third} must list {second}" in view.reason
    case.seed([row(first, origin="seat:subject")])
    view = case.runner().run(inspect_only=True)
    assert (view.state, view.reason) == ("BLOCKED", "admission requires one or more initial rows")
    case.seed([row(first), row(second, depends_on=[first]), row(third, depends_on=[second])])
    runner = case.runner()
    assert runner.admission_problem() is None
    view = runner.run(inspect_only=True)
    assert (view.state, view.row) == ("RUNNABLE", first)
    assert case.calls() == []


def test_a_derived_row_inherits_its_origin_rows_quotation(case):
    phase = {"file": UNIT_QUOTE["file"], "text": "Seats authorised."}
    second = "t-ah-20261007-022125"
    quoting(case, [row(quote=UNIT_QUOTE), row(second, depends_on=[ROW], quote=phase)])
    runner = case.runner()
    assert runner.row_payload("Fix", origin=second)["quote"] == phase
    # A seat names no row: its row quotes the unit's first initial row's passage.
    seat_row = runner.row_payload("Fix", origin="seat:subject")
    assert seat_row["quote"] == UNIT_QUOTE
    runner.validate_row(seat_row)
    with pytest.raises(StepError):
        runner.validate_row({**seat_row, "quote": {**UNIT_QUOTE, "text": "Not in the unit."}})
    added = runner.add("Fix", origin=second)
    assert {r["id"]: r for r in runner.rows()}[added]["quote"] == phase


def test_a_contract_brief_still_carries_the_row_quotation(case, tmp_path):
    from round_adapter import load_tool
    from types import SimpleNamespace
    tool = load_tool(str(SCRIPTS.parents[1] / "herdr-ops/scripts/round.py"), "grill_quote_round")
    tool.assignment = lambda args: "Generated contract task.\n"
    case.write_rows([row(quote=UNIT_QUOTE)])
    args = SimpleNamespace(worktree=str(case.repo), row=ROW, round_dir=str(tmp_path / "rounds"))
    (tmp_path / "rounds").mkdir()
    text = tool.task_text(args, [], {})
    assert text.startswith("Generated contract task.")
    assert json.dumps(UNIT_QUOTE) in text
    assert "every change whose basis is not in the row's quotation" in text


def test_alarm_guard_fails_a_test_that_cancels_rearms_extends_or_catches_the_inherited_alarm(tmp_path):
    # The contract acceptance bounds the run by an alarm inherited through
    # exec; the autouse guard fails any test that takes it away, and puts it back.
    # test_extends is the reproduced case: 0.1 s elapsed, deadline pushed 0.05 s
    # later, the timer still below its value at the test's start.
    (tmp_path / "conftest.py").write_text(
        f"import sys\nsys.path.insert(0, {str(Path(__file__).parent)!r})\n"
        "from grill_harness import inherited_alarm  # noqa: F401\n")
    (tmp_path / "test_alarm.py").write_text(
        "import signal, time\n"
        "def test_inherited():\n    assert signal.getitimer(signal.ITIMER_REAL)[0] > 0\n"
        "def test_waits():\n    time.sleep(.1)\n"
        "def test_cancels():\n    signal.alarm(0)\n"
        "def test_restored():\n    assert 0 < signal.getitimer(signal.ITIMER_REAL)[0] <= 300\n"
        "def test_rearms():\n    signal.alarm(500)\n"
        "def test_extends():\n    left = signal.getitimer(signal.ITIMER_REAL)[0]\n    time.sleep(.1)\n"
        "    signal.setitimer(signal.ITIMER_REAL, left - .05)\n"
        "def test_catches():\n    signal.signal(signal.SIGALRM, lambda *a: None)\n"
        "def test_last():\n    assert signal.getsignal(signal.SIGALRM) is signal.SIG_DFL\n"
        "    assert 0 < signal.getitimer(signal.ITIMER_REAL)[0] <= 300\n")
    result = subprocess.run(["perl", "-e", "alarm shift; exec @ARGV or die", "300", sys.executable, "-m", "pytest",
                             "-q", "-p", "no:cacheprovider", "-rE", str(tmp_path)],
                            cwd=tmp_path, capture_output=True, text=True, timeout=120)
    out = result.stdout
    assert result.returncode == 1, out + result.stderr
    assert "8 passed, 4 errors" in out, out  # a guard failure is a teardown error
    assert "was cancelled" in out and "armed, re-armed or extended" in out and "SIGALRM disposition changed" in out, out
    for name in ("test_cancels", "test_rearms", "test_extends", "test_catches"):
        assert "ERROR test_alarm.py::" + name in out, out


@pytest.mark.parametrize("left_after,elapsed,disturbed", [
    (299.9, .1, False),   # time passed, nothing touched
    (299.95, .1, True),   # the reproduction: extended 0.05 s, still below the start
    (299.905, .1, False), # within the clock-read slack
    (300.5, .1, True),    # re-armed above the start
])
def test_alarm_guard_measures_the_timer_against_remaining_less_elapsed(left_after, elapsed, disturbed):
    from grill_harness import alarm_disturbed
    before = (signal.SIG_DFL, (300.0, 0.0), 1000.0)
    after = (signal.SIG_DFL, (left_after, 0.0), 1000.0 + elapsed)
    assert (alarm_disturbed(before, after) is not None) == disturbed


def test_deadline_values_pinned():
    assert DEADLINES == dict(round=60 * 60, acceptance=10 * 60, seat=30 * 60, **{"chatgpt-app": 20 * 60})


def boundary_checkpoint(case, boundary, **kw):
    """The stored unit just before the boundary's step: the row open for a round,
    else the row done and the first pass stored up to the seat (subject for derive)."""
    if boundary != "round":
        worked = work(case.runner())
        assert worked["status"] == "done", worked.get("reason")
        seat = "subject" if boundary == "derive" else boundary
        seat_checkpoint(case, SEATS.index(seat))
    return case.runner(**kw)


def boundary_step(runner, boundary):
    """The one controller step that calls the boundary, as run() takes it."""
    if boundary == "round":
        runner.work_row(ROW)
    else:
        runner.next_seat()


@pytest.mark.parametrize("name,kind", [("round", "round"), ("subject", "seat"),
                                       ("naked-agent", "seat"), ("chatgpt-app", "chatgpt-app"), ("derive", "seat")])
def test_every_external_deadline_enforced_one_retry_then_owner(case, name, kind):
    config = {name: [dict(sleep=2)]}
    if name == "derive":
        config["subject"] = [dict(record=dict(status="admitted:new", claim="derive this"))]
    case.setup(**config)
    deadlines = dict(DEADLINES, **{kind: 0.25})
    runner = boundary_checkpoint(case, name, deadlines=deadlines)
    # Count launches as the controller makes them: the fake logs its call only
    # after interpreter startup, which under load can outlast the 0.25 s
    # deadline, so its log may miss an attempt the controller did make.
    launched, execute = [], runner.executor
    def counting(argv, **kw):
        if isinstance(argv, list) and argv[:2] == [sys.executable, str(case.fake)]:
            mode, _, _, *args = argv[2:]
            launched.append(json.loads(Path(args[args.index("--run") + 1]).read_text())["seats"][0]["seat"]
                            if mode == "seats" else mode)
        return execute(argv, **kw)
    runner.executor = counting
    start = time.monotonic()
    boundary_step(runner, name)
    assert time.monotonic() - start < 12
    assert launched.count(name) == 2
    if name == "round":
        assert runner.round_progress(ROW)["spent"] == 0
    assert any(r["status"] == "waiting_owner" and "after retry" in r.get("reason", "") for r in runner.selected())


def test_acceptance_deadline_one_retry_then_owner_without_round_spend(case):
    check = case.repo / "check.py"
    check.write_text("import time\ntime.sleep(2)\n")
    case.git("add", "check.py")
    case.git("commit", "-m", "Add slow check")
    case.seed([row(acceptance="python3 check.py")])
    runner = case.runner(deadlines=dict(DEADLINES, acceptance=0.3))
    assert work(runner)["status"] == "waiting_owner"
    assert runner.round_progress(ROW)["spent"] == 0
    assert len(next(v for k, v in runner.state["steps"].items() if k.startswith("acceptance:" + ROW))) == 2
    assert len(case.calls("round")) == 1


def test_acceptance_failure_after_ok_spends_round_and_carries_finding(case):
    check = case.repo / "check.py"
    check.write_text("from pathlib import Path\nraise SystemExit(0 if Path('code.txt').read_text() != 'base' else 1)\n")
    case.git("add", "check.py")
    case.git("commit", "-m", "Add machine check")
    case.seed([row(acceptance="python3 check.py")])
    case.setup(round=[{}, dict(commit="fixed")])
    runner = case.runner()
    assert work(runner)["status"] == "done"
    assert runner.round_progress(ROW)["spent"] == 2
    assert "acceptance failed" in case.calls("round")[1]["prompt"]


def test_seat_hole_retries_once_not_an_empty_seat(case):
    case.setup(subject=[dict(record=dict(status="hole:worker"))])
    runner = boundary_checkpoint(case, "subject")
    boundary_step(runner, "subject")
    assert len([c for c in case.calls("seats") if c["seat"] == "subject"]) == 2
    assert next(r for r in runner.selected() if r["id"] != ROW)["origin"] == "seat:subject"


def test_subprocess_deadline_kills_its_child_group(tmp_path):
    script = tmp_path / "late.py"
    marker = tmp_path / "late-marker"
    script.write_text("import time\nfrom pathlib import Path\ntime.sleep(.7)\nPath(" + repr(str(marker)) + ").write_text('late')\n")
    with pytest.raises(StepError):
        invoke([sys.executable, str(script)], cwd=tmp_path, timeout=0.1)
    time.sleep(0.8)
    assert not marker.exists()


def eperm_killpg(monkeypatch):
    # Darwin under load: every kill of the owned group fails with EPERM; the
    # existence probe (signal 0) still answers truthfully.
    groups = []
    real = os.killpg
    def refuse(pgid, signum):
        groups.append(pgid)
        if signum == 0:
            return real(pgid, 0)
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(os, "killpg", refuse)
    return groups


def test_final_kill_eperm_on_a_dead_group_is_confirmed_bounded(tmp_path, monkeypatch):
    groups = eperm_killpg(monkeypatch)
    start = time.monotonic()
    result = invoke([sys.executable, "-c", "print('done')"], cwd=tmp_path, timeout=10)
    assert (result.returncode, result.stdout) == (0, "done\n")
    assert groups and time.monotonic() - start < 10


def test_final_kill_eperm_on_a_live_group_is_a_machinery_error_bounded(tmp_path, monkeypatch):
    real = os.killpg
    groups = eperm_killpg(monkeypatch)
    start = time.monotonic()
    try:
        with pytest.raises(RunError, match="refused SIGKILL"):
            invoke([sys.executable, "-c", "import time; time.sleep(30)"], cwd=tmp_path, timeout=0.2)
        assert time.monotonic() - start < 10
    finally:
        for pgid in set(groups):
            try:
                real(pgid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                os.waitpid(pgid, 0)
            except ChildProcessError:
                pass


def test_loop_prompt_carries_all_findings_without_loss():
    history = [{"round": 1, "findings": ["one", "two"]}, {"round": 2, "findings": ["three"]}]
    text = extend_prompt("row id", history)
    assert json.dumps(history) in text
    assert LOOP_RULES in text


# Process spine: a prerequisite derived, added and worked through the real queue tools.
def test_prerequisite_admitted_by_reviewer_and_dependency_written_by_queue_script(spine):
    case = spine
    case.setup(round=[dict(result=dict(prerequisites=[finding("Build prerequisite")])), {}, {}])
    runner = case.runner()
    assert runner.run().exit_code == 0
    original = next(r for r in runner.selected() if r["id"] == ROW)
    prerequisite = next(r for r in runner.selected() if r["id"] != ROW)
    assert original["depends_on"] == [prerequisite["id"]]
    assert prerequisite["origin"] == ROW
    assert prerequisite["p"] == 1
    assert prerequisite["status"] == "done"
    calls = case.calls("round")
    assert calls[1]["args"][calls[1]["args"].index("--row") + 1] == prerequisite["id"]
    assert calls[2]["args"][calls[2]["args"].index("--row") + 1] == ROW
    assert case.calls("derive")[0]["request"]["seat"] == "round-prerequisite"
    git_dir = Path(case.git("rev-parse", "--absolute-git-dir").stdout.strip())
    assert list((git_dir / "todo-writes").glob("*"))


@pytest.mark.parametrize("roles", [("writer",), ("reviewer",), ("writer", "reviewer")])
def test_real_round_adapter_extends_generated_prompt_and_extracts_report_protocol(tmp_path, roles):
    tool = tmp_path / "round.py"
    reports, expected = {}, []
    for role in roles:
        report = tmp_path / (role + "-report.md")
        prerequisite = finding("Prerequisite found by " + role)
        report.write_text("grill-prerequisite: " + json.dumps(prerequisite) + "\n")
        reports[role] = {"report": str(report)}
        expected.append(prerequisite)
    tool.write_text('''import json
from pathlib import Path
from types import SimpleNamespace

def task_text(args, previous, record):
    return "Row id, queue, units, report protocol\\n"
def drive(args, directory):
    return ''' + repr(reports) + '''
def main():
    args = SimpleNamespace()
    record = drive(args, Path("."))
    record["prompt"] = task_text(args, [], record)
    print(json.dumps(record))
''')
    history = tmp_path / "history.json"
    history.write_text(json.dumps([dict(round=1, findings=["one", "two"])]))
    proc = subprocess.run([sys.executable, str(SCRIPTS / "round_adapter.py")], text=True,
        capture_output=True, check=True, env=dict(os.environ, GRILL_ROUND_TOOL=str(tool), GRILL_HISTORY=str(history)))
    result = json.loads(proc.stdout)
    assert result["prerequisites"] == expected
    assert "one" in result["prompt"] and "two" in result["prompt"]
    assert LOOP_RULES in result["prompt"]


def test_acceptance_failure_output_is_carried_in_full(case):
    (case.repo / "check.py").write_text("print('unique acceptance evidence')\nraise SystemExit(1)\n")
    case.git("add", "check.py")
    case.git("commit", "-m", "Check output")
    case.seed([row(acceptance="python3 check.py")])
    case.setup(round=[{}, changes("repeat", same_theme_as="1:1", label="left_behind")])
    runner = case.runner()
    assert work(runner)["status"] == "waiting_owner"
    assert "unique acceptance evidence" in case.calls("round")[1]["prompt"]


@pytest.mark.parametrize("name,kind", [("round", "round"), ("subject", "seat"),
                                       ("naked-agent", "seat"), ("chatgpt-app", "chatgpt-app"), ("derive", "seat")])
def test_deadline_retry_can_recover_without_an_owner_hold(case, name, kind):
    config = {name: [dict(sleep=2), {}]}
    if name == "derive":
        config["subject"] = [dict(record=dict(status="admitted:new", claim="new defect")), {}]
    case.setup(**config)
    runner = boundary_checkpoint(case, name, deadlines=dict(DEADLINES, **{kind: 0.3}))
    boundary_step(runner, name)
    mode = "seats" if name == "subject" else name
    assert len([c for c in case.calls(mode) if c["seat"] == name]) == 2
    assert not any(r["status"] == "waiting_owner" for r in runner.selected())
    assert next(r for r in runner.selected() if r["id"] == ROW)["status"] == "done"
    # A recovered derivation admits its row for work (run() would work it next).
    assert [r["status"] for r in runner.selected() if r["id"] != ROW] == (["open"] if name == "derive" else [])
    assert not runner.state["steps"]


def test_final_acceptance_deadline_creates_new_owner_row_preserves_done(case):
    (case.repo / "check.py").write_text("import time\ntime.sleep(2)\n")
    case.git("add", "check.py")
    case.git("commit", "-m", "Slow final check")
    case.seed([row(status="done", acceptance="python3 check.py")])
    seat_checkpoint(case)
    runner = case.runner(deadlines=dict(DEADLINES, acceptance=0.2))
    assert runner.run().exit_code == 21
    assert next(r for r in runner.selected() if r["id"] == ROW)["status"] == "done"
    added = next(r for r in runner.selected() if r["id"] != ROW)
    assert added["status"] == "waiting_owner"
    assert added["origin"] == ROW


def test_main_move_during_readiness_refused(case):
    runner = ready_checkpoint(case)
    assert runner.run().exit_code == 0
    old_main = case.git("rev-parse", "main").stdout.strip()
    old_invoke = runner.executor
    def moving(argv, **kwargs):
        result = old_invoke(argv, **kwargs)
        if isinstance(argv, list) and "--check-only" in argv:
            case.git("update-ref", "refs/heads/main", runner.head(), old_main)
        return result
    runner.executor = moving
    assert runner.run().exit_code == 22


def test_outside_bridge_naked_has_web_only_no_tree(monkeypatch, tmp_path, capsys):
    import io
    from types import SimpleNamespace
    import external
    observed = {}
    def run_single(prompt, **kwargs):
        observed.update(kwargs)
        assert list(Path(kwargs["cwd"]).iterdir()) == []
        assert "no repository tree" in prompt
        return SimpleNamespace(payload={"findings": []})
    monkeypatch.setattr(external, "load_tool", lambda *a: SimpleNamespace(run_single=run_single))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(dict(unit_text="unit", change_description="diff", deadline=1800))))
    assert external.main(["naked-agent", "--tools-root", str(tmp_path)]) == 0
    assert observed["tools"] == ("web_search", "web_fetch")
    assert {"Read", "Bash", "Write", "Edit"} <= set(observed["deny"])
    assert json.loads(capsys.readouterr().out) == {"findings": []}


def test_outside_bridge_chatgpt_sends_then_fetches_by_the_issued_id(monkeypatch, tmp_path, capsys):
    import io
    import external
    from round_adapter import load_tool
    # The real client's argv and parsing; only the processes are faked.
    client = load_tool(SCRIPTS.parents[1] / "chatgpt-app/scripts/client.py", "test_chatgpt_client")
    monkeypatch.setattr(external, "load_tool", lambda *a: client)
    calls = []
    def run_process(argv, **kwargs):
        calls.append((argv, kwargs["timeout"]))
        if argv[2:] == ["fetch", "c-issued"]:
            conversation = dict(conversation_id="c-issued", settled=True, turns=[
                dict(user="the prompt", assistant='{"findings": []}')])
            return subprocess.CompletedProcess(argv, 0, json.dumps(conversation), '')
        return subprocess.CompletedProcess(argv, 0, "c-issued\n", '')
    monkeypatch.setattr(external, "invoke", run_process)
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(dict(unit_text="unit", change_description="diff", deadline=1200))))
    assert external.main(["chatgpt-app", "--tools-root", str(tmp_path)]) == 0
    (send, send_timeout), (fetch, fetch_timeout) = calls
    assert send[send.index("--timeout") + 1] == "1200" and send_timeout == 1200
    assert not {"--new", "--continue", "--temporary", "--window"} & set(send)
    assert fetch[2:] == ["fetch", "c-issued"] and 0 < fetch_timeout <= 1200
    assert json.loads(capsys.readouterr().out) == {"findings": []}


def test_outside_bridge_chatgpt_without_an_issued_id_never_fetches(monkeypatch, tmp_path):
    import io
    import external
    from round_adapter import load_tool
    client = load_tool(SCRIPTS.parents[1] / "chatgpt-app/scripts/client.py", "test_chatgpt_client")
    monkeypatch.setattr(external, "load_tool", lambda *a: client)
    calls = []
    monkeypatch.setattr(external, "invoke", lambda argv, **kw: (
        calls.append(argv), subprocess.CompletedProcess(argv, 9, "", "ERROR: no id issued"))[1])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(dict(unit_text="unit", change_description="diff", deadline=1200))))
    with pytest.raises(RuntimeError, match="no id issued"):
        external.main(["chatgpt-app", "--tools-root", str(tmp_path)])
    assert len(calls) == 1


def test_inspector_cannot_write_an_owner_answer(case):
    case.seed([row(status="waiting_owner", reason="question")])
    runner = case.runner()
    before = case.queue.read_bytes()
    assert runner.run(inspect_only=True, answer=(ROW, "answer")).exit_code == 22
    assert case.queue.read_bytes() == before
    assert not case.calls()


def test_blocking_review_and_changes_needed_share_next_round_path(case):
    case.setup(round=[dict(exit=11, result=dict(verdict="blocking", findings=[dict(finding="blocking defect")])), {}])
    runner = case.runner()
    assert work(runner)["status"] == "done"
    assert runner.round_progress(ROW)["spent"] == 2
    assert "blocking defect" in case.calls("round")[1]["prompt"]


def test_worktree_change_during_integrate_check_refuses_ready(case):
    runner = ready_checkpoint(case)
    assert runner.run().exit_code == 0
    old_invoke = runner.executor
    def changing(argv, **kwargs):
        result = old_invoke(argv, **kwargs)
        if isinstance(argv, list) and "--check-only" in argv:
            (case.repo / "code.txt").write_text("uncommitted concurrent change")
        return result
    runner.executor = changing
    assert runner.run().exit_code == 22


@pytest.mark.parametrize("site", ["waiting_owner", "depends_on", "reason", "done", "added_row", "answer"])
def test_only_controller_committed_writes_move_queue_hash(spine, site):
    case = spine  # queue integrity: process queue tools and fakes
    runner = case.runner()
    initial = runner.state["queue_hash"]
    if site == "waiting_owner":
        runner.wait(ROW, "question")
    elif site == "depends_on":
        runner.update(ROW, {"depends_on": []})
    elif site == "reason":
        runner.update(ROW, {"reason": "Controller observation"})
    elif site == "done":
        assert runner.complete(runner.selected()[0])
    elif site == "answer":
        runner.wait(ROW, "question")
        runner.answer(ROW, "Owner answer")
    else:
        runner.add("A derived prerequisite", origin=ROW)
    assert runner.state["queue_hash"] != initial
    runner.check_queue_write()
    case.setup(round=[dict(queue_edit="worker")])
    runner.work_row(ROW)
    assert runner.state.get("guard_failure")


@pytest.mark.parametrize("method", ["answer", "update", "add", "complete"])
def test_queue_changed_during_owner_wait_never_becomes_baseline(spine, method):
    case = spine  # queue integrity: process queue tools and fakes
    runner = case.runner()
    runner.wait(ROW, "Question")
    baseline = runner.state["queue_hash"]
    rows = runner.rows()
    rows[0]["reason"] = "worker committed during owner wait"
    case.seed(rows)
    foreign = case.queue.read_bytes()
    runner = case.runner()
    with pytest.raises(RunError, match="queue differs"):
        if method == "answer":
            runner.answer(ROW, "Proceed")
        elif method == "update":
            runner.update(ROW, {"reason": "new reason"})
        elif method == "add":
            runner.add("new row", origin=ROW)
        else:
            runner.complete(runner.selected()[0])
    assert runner.state["queue_hash"] == baseline
    assert case.queue.read_bytes() == foreign


def test_owner_answer_after_exhausted_worker_retry_can_reach_ready(case):
    failure = dict(exit=2, result=dict(stop_state="died", error={"message": "worker gone"}))
    case.setup(round=[failure, failure, {}])
    runner = case.runner()
    assert work(runner)["status"] == "waiting_owner"
    seat_checkpoint(case)  # the first pass run() takes beside the owner wait
    resumed = case.runner()
    assert resumed.inspect().state == "WAITING_OWNER"
    assert resumed.run(answer=(ROW, "Retry with the existing unit.")).exit_code == 0
    assert resumed.round_progress(ROW)["spent"] == 1
    assert "guard_failure" not in resumed.state


@pytest.mark.parametrize("seat", SEATS)
def test_every_seat_receives_admitted_unit_and_each_rows_acceptance(case, seat):
    case.seed([row(status="waiting_owner", reason="question", acceptance="python3 unit_check.py")])
    seat_checkpoint(case, SEATS.index(seat))
    runner = case.runner()
    runner.next_seat()
    assert case.calls() and all(c["seat"] == seat for c in case.calls())
    call = next(c for c in case.calls() if c["seat"] == seat)
    context = call["context"] if seat in SEATS[:4] else call["request"]
    assert context["unit"] == UNIT
    assert context["unit_text"] == runner.unit_text()
    assert context["rows"][0]["id"] == ROW
    assert context["rows"][0]["acceptance"] == "python3 unit_check.py"
    assert context["head"] == runner.state["seat_records"][SEATS.index(seat)]["head"]


@pytest.mark.parametrize("seat", SEATS[:4])
def test_real_seats_adapter_delivers_context_to_the_dispatched_brief(tmp_path, seat):
    context = dict(unit=UNIT, unit_text="Rule: only reviewed checks complete a row.",
                   rows=[row(acceptance="python3 unique_unit_check.py")], head="head")
    path = tmp_path / "context.json"
    path.write_text(json.dumps(context))
    tool = tmp_path / "dispatch.py"
    tool.write_text('''from types import SimpleNamespace
lc = SimpleNamespace(seat_brief=lambda seat, **kwargs: "Original replay protocol")
def main():
    print(lc.seat_brief({"seat": ''' + repr(seat) + '''}, run_kind="normal", budget_s=1800))
    return 0
''')
    result = subprocess.run([sys.executable, str(SCRIPTS / "seats_adapter.py")], text=True, capture_output=True,
        env=dict(os.environ, GRILL_SEATS_TOOL=str(tool), GRILL_SEAT_CONTEXT=str(path)), check=True)
    assert "Original replay protocol" in result.stdout
    assert context["unit_text"] in result.stdout
    assert ROW in result.stdout and "python3 unique_unit_check.py" in result.stdout


def fake_role_round(tmp_path, durations, late_delay=1.3):
    """A round tool with the real per-role wait API and no live workers.

    Each role first starts a descendant that acknowledges its PID in
    LATE_MARKER.acks/ before its late write.
    """
    tool = tmp_path / "role_round.py"
    tool.write_text('''import json, time, os, subprocess, sys
from pathlib import Path
class Refusal(Exception):
    def __init__(self, error):
        self.error = error
        super().__init__(str(error))
def task_text(*args):
    return "row"
def call(*args):
    with Path(os.environ["CLEANUP_MARKER"]).open("a") as log:
        log.write("closed own ledger\\n")
LATE = os.environ["LATE_MARKER"]
ACKS = LATE + ".acks"
def spawn_late():
    # A child would leak if only its direct parent were killed. It acknowledges
    # its PID before its late write; the spawner returns only after that.
    os.makedirs(ACKS, exist_ok=True)
    child = 'echo $$ > "$ACKS/$$.tmp" && mv "$ACKS/$$.tmp" "$ACKS/$$" && sleep ''' + repr(late_delay) + ''' && echo late > "$LATE"'
    subprocess.run(["/bin/sh", "-c", "sh -c '" + child + "' </dev/null >/dev/null 2>&1 & "
                    'while [ ! -e "$ACKS/$!" ]; do sleep .01; done'], env=dict(os.environ, ACKS=ACKS, LATE=LATE))
def wait(entry, ledger, cutoff=0, checkpoint=lambda seq: None, deadline=None):
    duration = entry["duration"]
    spawn_late()
    until = time.time() + duration
    while time.time() < until:
        if time.time() >= deadline:
            raise Refusal({"code": "timeout"})
        time.sleep(.01)
    return 1
def drive(args, directory):
    if os.environ.get("ATTEMPT_MARKER"):
        with Path(os.environ["ATTEMPT_MARKER"]).open("a") as log:
            log.write("invocation\\n")
    budget = float(os.environ["GRILL_ROUND_SECONDS"])
    for role, duration in zip(("writer", "reviewer"), ''' + repr(durations) + '''):
        wait({"duration": duration}, directory / "ledger.json", deadline=time.time() + budget)
    return {"writer": {}, "verdict": "ok", "findings": []}
def main():
    try:
        print(json.dumps(drive(None, Path("."))))
    except Refusal as error:
        print(json.dumps({"stop_state": "died", "error": error.error}))
        raise SystemExit(2)
''')
    return tool


def assert_late_descendants_gone(late, bound=30):
    """Every acknowledged descendant started and is gone, so none can write later."""
    acks = [int(p.name) for p in Path(str(late) + ".acks").iterdir() if p.name.isdigit()]
    assert acks, "no descendant acknowledged its start"
    end = time.monotonic() + bound
    for pid in acks:
        while True:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            assert time.monotonic() < end, f"descendant {pid} outlived its owned group"
            time.sleep(.02)
    assert not late.exists()
    return acks


@pytest.mark.parametrize("durations,success", [([1.8, 1.8], True), ([6, 0], False), ([.1, 6], False)])
def test_writer_reviewer_each_get_separate_deadline_and_timeout_cleanup(tmp_path, durations, success):
    # Each successful role fits its own budget, but their sum exceeds one.
    # Leave scheduling room for Python startup and owned cleanup under load.
    deadline = 3
    late_delay = 2 * deadline + 1
    tool = fake_role_round(tmp_path, durations, late_delay=late_delay)
    history = tmp_path / "history.json"
    history.write_text("[]")
    phase = tmp_path / "phase.json"
    late = tmp_path / "late"
    cleanup = tmp_path / "cleanup"
    env = dict(os.environ, GRILL_ROUND_TOOL=str(tool), GRILL_HISTORY=str(history),
               GRILL_PHASE_PATH=str(phase), GRILL_ROUND_SECONDS=str(deadline), GRILL_OWNED_GROUP="1",
               LATE_MARKER=str(late), CLEANUP_MARKER=str(cleanup))
    started = time.monotonic()
    try:
        result = invoke([sys.executable, str(SCRIPTS / "round_adapter.py")], cwd=tmp_path,
                        timeout=deadline, env=env, phase_path=phase, ledger=tmp_path / "owned/ledger.json",
                        cleanup=[sys.executable, "-c", "from pathlib import Path; Path(" + repr(str(cleanup)) + ").write_text('closed')"])
    except StepError:
        assert not success
    else:
        assert (result.returncode == 0) == success
    assert time.monotonic() - started < 3 * deadline
    if not success:
        assert cleanup.exists()
    # Both roles start a descendant, except the reviewer after a writer timeout.
    assert len(assert_late_descendants_gone(late)) == (1 if durations[0] > deadline else 2)


@pytest.mark.parametrize("boundary", ["complete", "final-acceptance", "seats", "naked-agent", "chatgpt-app", "derive"])
def test_deadlines_leave_no_acceptance_or_adapter_descendants(case, tmp_path, boundary):
    marker = tmp_path / (boundary + "-late")
    child = tmp_path / "late.py"
    child.write_text("import time\nfrom pathlib import Path\ntime.sleep(.9)\nPath(" + repr(str(marker)) + ").write_text('late')\n")
    if boundary in ("complete", "final-acceptance"):
        check = case.repo / "check.py"
        check.write_text("import subprocess, sys, time\nsubprocess.Popen([sys.executable, " + repr(str(child)) + "])\ntime.sleep(3)\n")
        case.git("add", "check.py")
        case.git("commit", "-m", "Slow check with descendant")
        case.seed([row(status="done" if boundary == "final-acceptance" else "open", acceptance="python3 check.py")])
        if boundary == "final-acceptance":
            seat_checkpoint(case)
        runner = case.runner(deadlines=dict(DEADLINES, acceptance=.35))
        if boundary == "complete":
            assert work(runner)["status"] == "waiting_owner"
            assert runner.round_progress(ROW)["spent"] == 0
        else:
            assert runner.run().exit_code == 21
    else:
        # A nested session (the seats sandbox) plus inherited CLI children
        # (outside clients) must both be closed by adapter termination.
        tool = tmp_path / "fake_tool.py"
        tool.write_text('''import subprocess, sys, time
from types import SimpleNamespace
lc = SimpleNamespace(seat_brief=lambda *a, **kw: "generic")
def work(*args, **kwargs):
    subprocess.run([sys.executable, ''' + repr(str(child)) + '''], timeout=3)
    time.sleep(3)
def main():
    return work()
run_single = work
run_exec = work
READ_ONLY = "read"
def send_command(*args):
    return [sys.executable, ''' + repr(str(child)) + ''']
''')
        if boundary == "seats":
            context = tmp_path / "context.json"
            context.write_text(json.dumps(dict(unit=UNIT, unit_text="unit", rows=[])))
            argv = [sys.executable, str(SCRIPTS / "seats_adapter.py")]
            env = dict(os.environ, GRILL_SEATS_TOOL=str(tool), GRILL_SEAT_CONTEXT=str(context), GRILL_OWNED_GROUP="1")
            payload = None
        else:
            # Copy only the fake clients to an isolated tools root.
            for name in ("grok-ops", "chatgpt-app", "codex-ops"):
                target = tmp_path / "tools/skills" / name / "scripts/client.py"
                target.parent.mkdir(parents=True)
                target.write_text(tool.read_text())
            argv = [sys.executable, str(SCRIPTS / "external.py"), boundary, "--tools-root", str(tmp_path / "tools")]
            env = dict(os.environ, GRILL_OWNED_GROUP="1")
            payload = json.dumps(dict(unit_text="unit", change_description="diff", rows=[], deadline=.35, repo=str(case.repo)))
        with pytest.raises(StepError):
            invoke(argv, cwd=tmp_path, timeout=.35, env=env, payload=payload)
    time.sleep(1)
    assert not marker.exists()


@pytest.mark.parametrize("role", ["writer", "reviewer"])
def test_each_role_deadline_retries_once_then_waits_without_round_spend(case, tmp_path, role):
    tool = fake_role_round(tmp_path, [.8, 0] if role == "writer" else [.05, .8])
    cleanup = tmp_path / "cleanup"
    late = tmp_path / "late"
    wrapper = tmp_path / "round_entry.py"
    wrapper.write_text("import os, runpy, sys\nsys.path.insert(0, " + repr(str(SCRIPTS)) + ")\nos.environ['GRILL_ROUND_TOOL'] = " + repr(str(tool))
        + "\nos.environ['CLEANUP_MARKER'] = " + repr(str(cleanup))
        + "\nos.environ['LATE_MARKER'] = " + repr(str(late))
        + "\nos.environ['ATTEMPT_MARKER'] = " + repr(str(tmp_path / "attempts"))
        + "\nrunpy.run_path(" + repr(str(SCRIPTS / "round_adapter.py")) + ", run_name='__main__')\n")
    case.commands["round"] = [sys.executable, str(wrapper)]
    runner = case.runner(deadlines=dict(DEADLINES, round=.4))
    assert work(runner)["status"] == "waiting_owner"
    assert runner.round_progress(ROW)["spent"] == 0
    assert (tmp_path / "attempts").read_text().splitlines() == ["invocation", "invocation"]
    assert len(case.calls("cleanup")) == 2
    assert len(assert_late_descendants_gone(late)) == (2 if role == "writer" else 4)


def test_full_round_can_exceed_one_role_deadline_and_still_reach_ready(case, tmp_path):
    tool = fake_role_round(tmp_path, [.38, .38])
    wrapper = tmp_path / "round_entry.py"
    wrapper.write_text("import os, runpy, sys\nsys.path.insert(0, " + repr(str(SCRIPTS))
        + ")\nos.environ['GRILL_ROUND_TOOL'] = " + repr(str(tool))
        + "\nos.environ['CLEANUP_MARKER'] = " + repr(str(tmp_path / "cleanup"))
        + "\nos.environ['LATE_MARKER'] = " + repr(str(tmp_path / "late"))
        + "\nrunpy.run_path(" + repr(str(SCRIPTS / "round_adapter.py")) + ", run_name='__main__')\n")
    case.commands["round"] = [sys.executable, str(wrapper)]
    runner = case.runner(deadlines=dict(DEADLINES, round=.6))
    assert work(runner)["status"] == "done"
    assert runner.round_progress(ROW)["spent"] == 1
    assert not runner.state["steps"]


def test_chatgpt_inner_deadline_also_closes_cli_grandchildren(tmp_path):
    marker = tmp_path / "late"
    child = tmp_path / "child.py"
    child.write_text("import time\nfrom pathlib import Path\ntime.sleep(.6)\nPath(" + repr(str(marker)) + ").write_text('late')\n")
    cli = tmp_path / "cli.py"
    cli.write_text("import subprocess, sys, time\nsubprocess.Popen([sys.executable, " + repr(str(child)) + "])\ntime.sleep(3)\n")
    client = tmp_path / "tools/skills/chatgpt-app/scripts/client.py"
    client.parent.mkdir(parents=True)
    client.write_text("def send_command(*args):\n    return " + repr([sys.executable, str(cli)]) + "\n")
    request = dict(unit_text="unit", change_description="diff", rows=[], deadline=.2)
    result = invoke([sys.executable, str(SCRIPTS / "external.py"), "chatgpt-app", "--tools-root", str(tmp_path / "tools")],
        cwd=tmp_path, timeout=1.2, env=dict(os.environ, GRILL_OWNED_GROUP="1"), payload=json.dumps(request))
    assert result.returncode == 2
    time.sleep(.7)
    assert not marker.exists()


# Two combinations keep the malformed bytes crossing a real process boundary.
PROCESS_MALFORMED = {("round", False), ("subject", True)}


@pytest.mark.parametrize("boundary", ["round", "subject", "naked-agent", "chatgpt-app", "derive"])
@pytest.mark.parametrize("recover", [True, False])
def test_whole_attempt_includes_malformed_output_parse_and_validation(request, boundary, recover):
    case = request.getfixturevalue("spine" if (boundary, recover) in PROCESS_MALFORMED else "case")
    config = {boundary: [dict(malformed=True), {}] if recover else [dict(malformed=True)]}
    if boundary == "derive":
        config["subject"] = [dict(record=dict(status="admitted:new", claim="new defect")), {}]
    case.setup(**config)
    runner = boundary_checkpoint(case, boundary)
    boundary_step(runner, boundary)
    # Recovery leaves no owner wait (the derived row is admitted open for work).
    assert any(r["status"] == "waiting_owner" for r in runner.selected()) == (not recover)
    mode = "seats" if boundary == "subject" else boundary
    attempts = [c for c in case.calls(mode) if c["seat"] == boundary]
    assert len(attempts) >= 2
    if not recover:
        assert len(attempts) == 2
        assert any("after retry" in r.get("reason", "") for r in runner.selected())
    if boundary == "round":
        assert runner.round_progress(ROW)["spent"] == (1 if recover else 0)


def test_all_child_start_calls_live_in_one_spawning_function():
    import ast
    starts = []
    for path in SCRIPTS.rglob("*.py"):
        if "tests" in path.relative_to(SCRIPTS).parts:
            continue
        tree = ast.parse(path.read_text())
        aliases = {"Popen", "run", "call", "check_call", "check_output", "getoutput", "getstatusoutput"}
        direct = {"_PROCESS"}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "subprocess":
                direct.update(a.asname or a.name for a in node.names if a.name in aliases)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Attribute):
                if isinstance(node.value.value, ast.Name) and node.value.value.id == "subprocess" and node.value.attr == "Popen":
                    direct.update(t.id for t in node.targets if isinstance(t, ast.Name))
        parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            target = node.func
            child_call = (isinstance(target, ast.Name) and target.id in direct) or (
                isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and (
                    target.value.id == "subprocess" and target.attr in aliases or
                    target.value.id == "os" and target.attr.startswith(("spawn", "fork", "exec", "posix_spawn", "system", "popen"))))
            if child_call:
                parent = node
                while parent in parents and not isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    parent = parents[parent]
                starts.append((path.name, getattr(parent, "name", None)))
    assert starts == [("process_scope.py", "invoke")]


@pytest.mark.parametrize("hang", ["spawn", "delivery"])
def test_ledger_owned_before_spawn_and_pre_wait_timeout_cleanup(case, tmp_path, hang):
    alive = tmp_path / "owned-worker-alive"
    closed = tmp_path / "closed"
    unrelated = tmp_path / "unrelated"
    unrelated.write_text("keep")
    helper = tmp_path / "fake-herdr-call.py"
    helper.write_text('''import json, sys, time
from pathlib import Path
ledger = Path(sys.argv[sys.argv.index('--created-file') + 1])
assert ledger.exists(), 'ownership must precede spawn and delivery'
value = json.loads(ledger.read_text())
value['created'] = [{'tab_id': 'fake-owned-worker'}]
ledger.write_text(json.dumps(value))
Path(''' + repr(str(alive)) + ''').write_text('alive')
if sys.argv[1] == ''' + repr(hang) + ''':
    time.sleep(3)
print('{}')
''')
    cleanup = tmp_path / "fake-cleanup.py"
    cleanup.write_text('''import json, sys
from pathlib import Path
ledger = Path(sys.argv[sys.argv.index('--created-file') + 1])
assert json.loads(ledger.read_text())['created'] == [{'tab_id': 'fake-owned-worker'}]
Path(''' + repr(str(alive)) + ''').unlink(missing_ok=True)
with Path(''' + repr(str(closed)) + ''').open('a') as out:
    out.write('closed\\n')
''')
    tool = tmp_path / "pre-wait-round.py"
    tool.write_text('''import json, os, subprocess, sys
from pathlib import Path
def task_text(*args):
    return 'row'
def call(script, *args):
    proc = subprocess.run([sys.executable, ''' + repr(str(helper)) + ''', 'spawn' if script == 'spawn.py' else 'delivery', *map(str, args)], capture_output=True, text=True)
    return json.loads(proc.stdout)
def drive(args, directory):
    ledger = directory / 'owned/ledger.json'
    call('spawn.py', '--created-file', ledger)
    call('deliver.py', '--created-file', ledger)
    raise AssertionError('test must time out before wait')
def main():
    directory = Path(sys.argv[sys.argv.index('--round-dir') + 1])
    print(json.dumps(drive(None, directory)))
''')
    wrapper = tmp_path / "entry.py"
    wrapper.write_text("import os, runpy, sys\nsys.path.insert(0, " + repr(str(SCRIPTS))
        + ")\nos.environ['GRILL_ROUND_TOOL'] = " + repr(str(tool))
        + "\nrunpy.run_path(" + repr(str(SCRIPTS / "round_adapter.py")) + ", run_name='__main__')\n")
    case.commands["round"] = [sys.executable, str(wrapper)]
    case.commands["cleanup"] = [sys.executable, str(cleanup)]
    runner = case.runner(deadlines=dict(DEADLINES, round=.35))
    original_wait = runner.wait
    def wait(row_id, reason):
        assert not alive.exists(), 'unit workers must be gone before waiting_owner'
        return original_wait(row_id, reason)
    runner.wait = wait
    assert work(runner)["status"] == "waiting_owner"
    assert closed.read_text().splitlines() == ["closed", "closed"]
    assert unrelated.read_text() == "keep"
    assert runner.round_progress(ROW)["spent"] == 0


def test_owner_answer_after_real_round_exhaustion_uses_fresh_directory(case, tmp_path, monkeypatch):
    # Exercise the actual round.py directory refusal without any live herdr call.
    from round_adapter import load_tool
    tool = load_tool(SCRIPTS.parents[1] / 'herdr-ops/scripts/round.py', 'test_existing_round')
    failure = dict(exit=2, result=dict(stop_state="exhausted", error={"message": "worker exhausted"}))
    case.setup(round=[failure, {}])
    runner = case.runner()
    # Exhaustion is retried as a whole launch, so make both initial attempts fail.
    case.setup(round=[failure, failure, {}])
    assert work(runner)["status"] == "waiting_owner"
    seat_checkpoint(case)  # the first pass run() takes beside the owner wait
    attempts = [Path(a["directory"]) for a in runner.round_progress(ROW)["attempts"]]
    # Real drive refuses stopped input before looking at worker infrastructure.
    for directory in attempts:
        (directory / "stop.json").write_text(json.dumps({"error": {"message": "exhausted", "code": "exhausted", "next": "owner"}}))
        with pytest.raises(tool.Refusal):
            tool.drive(None, directory)
    before = {str(p): p.read_bytes() for d in attempts for p in d.rglob('*') if p.is_file()}
    resumed = case.runner()
    assert resumed.run(answer=(ROW, "Continue in a fresh round.")).exit_code == 0
    fresh = Path(resumed.round_progress(ROW)["attempts"][-1]["directory"])
    assert fresh not in attempts
    from types import SimpleNamespace
    args = SimpleNamespace(lane=resumed.lane, branch=resumed.branch, base=resumed.state["base"],
                           unit=UNIT, row=ROW, worktree=str(case.repo), writer_kind="codex", resume=False, retry=False)
    def no_workers(args, previous, record, save, resume=False):
        record.update(stage="complete", verdict="ok", stop_state=None, exit_code=0)
        save()
    monkeypatch.setattr(tool, "run", no_workers)
    assert tool.drive(args, fresh)["verdict"] == "ok"
    assert {str(p): p.read_bytes() for d in attempts for p in d.rglob('*') if p.is_file()} == before


def test_cleanup_failure_blocks_instead_of_waiting_with_owned_worker(case, tmp_path):
    cleanup = tmp_path / "cleanup-fails.py"
    cleanup.write_text("raise SystemExit(2)\n")
    case.commands["cleanup"] = [sys.executable, str(cleanup)]
    runner = case.runner()
    with pytest.raises(RunError, match="cannot enter waiting_owner"):
        runner.run()
    assert runner.selected()[0]["status"] == "open"
    assert len(case.calls("round")) == 1
    assert not any(runner.state["steps"].values())


@pytest.mark.parametrize("bad", [[], None, "not a result"])
def test_malformed_result_object_retries_before_owner_wait(case, bad):
    case.setup(round=[dict(result=dict(verdict="wrong", findings=bad)), {}])
    runner = case.runner()
    runner.work_row(ROW)
    assert runner.selected()[0]["status"] == "done"
    assert len(case.calls("round")) == 2
    assert runner.round_progress(ROW)["spent"] == 1


def test_queue_noop_write_does_not_move_committed_hash(spine):
    case = spine  # queue integrity: process queue tools and fakes
    runner = case.runner()
    runner.save()
    initial_head, initial_hash = runner.head(), runner.state["queue_hash"]
    runner.update(ROW, {"status": "open"})
    assert runner.head() == initial_head
    assert runner.state["queue_hash"] == initial_hash


def test_native_round_controller_accepts_preowned_ledger_and_cross_directory_history(case, tmp_path):
    actual = SCRIPTS.parents[1] / "herdr-ops/scripts/round.py"
    tool = tmp_path / "native-fake-backend.py"
    # Use the real parser/drive/history/output contract; only worker operations
    # are fake. In particular, do not replace the round directory admission gate.
    tool.write_text("import sys\nsys.path.insert(0, " + repr(str(actual.parent)) + ")\n" + actual.read_text().replace("from __future__ import annotations\n", "") + '''
def call(script, *args):
    if script == 'deliver.py':
        assert '--reviewer' in args
        assert '--prior-findings' in args
    return {}
def run(args, previous, record, save, resume=False):
    directory = Path(record['paths']['directory'])
    ledger = Path(record['paths']['ledger'])
    assert ledger.exists() and ledger.parent.name == 'owned'
    assert directory.exists()
    registry = json.loads(Path(record['paths']['prior_findings']).read_text())
    earlier = json.loads(Path(os.environ['GRILL_HISTORY']).read_text())
    prompt = task_text(args, previous, record)
    call('deliver.py', '--reviewer', '--target', 'fake')
    R.atomic_json(Path(args.round_dir) / 'backend.json', dict(registry=registry, prompt=prompt))
    findings = [] if earlier else [{'finding': '- [blocking] code.txt:1 Close the invariant'}]
    report = directory / 'writer.md'
    report.write_text('fake writer report')
    for role in ('writer', 'reviewer'):
        record[role].update(attempt_id='fake-' + role, pane_id='fake-' + role, report=str(report))
    record.update(stage='complete', stop_state=None, findings=findings,
                  verdict='changes-needed' if findings else 'ok', exit_code=10 if findings else 0)
    save()
''')
    wrapper = tmp_path / "native-entry.py"
    wrapper.write_text("import os, runpy, sys\nsys.path.insert(0, " + repr(str(SCRIPTS))
        + ")\nos.environ['HERDR_ENV'] = '1'\nos.environ['GRILL_ROUND_TOOL'] = " + repr(str(tool))
        + "\nrunpy.run_path(" + repr(str(SCRIPTS / "round_adapter.py")) + ", run_name='__main__')\n")
    case.commands["round"] = [sys.executable, str(wrapper)]
    runner = case.runner()
    assert work(runner)["status"] == "done"
    attempts = runner.round_progress(ROW)["attempts"]
    assert len(attempts) == 2
    second = json.loads((Path(attempts[1]["directory"]) / "backend.json").read_text())
    assert second["registry"] == [{"id": "1:1", "finding": "- [blocking] code.txt:1 Close the invariant"}]
    assert "Close the invariant" in second["prompt"] and LOOP_RULES in second["prompt"]


def test_seats_blob_and_sandbox_bridges_share_owned_invocation(case, tmp_path):
    import base64
    from types import SimpleNamespace
    from seats_adapter import owned_bridges
    sandbox = SimpleNamespace(available=lambda: True, write_profile=lambda *a: tmp_path / 'profile',
                              SANDBOX_EXEC=sys.executable, PROFILE_VERSION='fake-profile')
    # Python ignores '-f profile' only through this fake sandbox launcher.
    launcher = tmp_path / 'sandbox.py'
    launcher.write_text("import subprocess, sys\nraise SystemExit(subprocess.run(sys.argv[3:]).returncode)\n")
    sandbox.SANDBOX_EXEC = str(launcher)
    launcher.write_text('#!' + sys.executable + '\n' + launcher.read_text())
    launcher.chmod(0o755)
    tool = SimpleNamespace(materialise=SimpleNamespace(MaterialiseError=RuntimeError), sandbox=sandbox)
    owned_bridges(tool)
    oid = case.git('rev-parse', 'HEAD:code.txt').stdout.strip()
    assert tool.materialise._blobs(case.repo, [oid]) == {oid: b'base'}
    assert tool.materialise._blobs(case.repo, []) == {}
    result = sandbox.run([sys.executable, '-c', "print('bridge output')"], cwd=tmp_path, env=os.environ,
                         copy=tmp_path, scratch=tmp_path, timeout_s=2, max_output_bytes=100)
    assert result['exit'] == 0 and result['sandboxed'] and not result['timed_out']
    assert base64.b64decode(result['stdout_b64']) == b'bridge output\n'
    result = sandbox.run([sys.executable, '-c', 'import time; time.sleep(2)'], cwd=tmp_path, env=os.environ,
                         copy=tmp_path, scratch=tmp_path, timeout_s=.1, max_output_bytes=100)
    assert result['timed_out'] and result['exit'] is None


def test_owner_answer_after_acceptance_exhaustion_gets_new_attempt_budget(case):
    # The initial check must time out; the repaired check should have ample
    # startup/queue-validation time because that timing is not under test.
    (case.repo / 'check.py').write_text("import time\nfrom pathlib import Path\nif Path('code.txt').read_text() == 'base': time.sleep(30)\n")
    case.git('add', 'check.py')
    case.git('commit', '-m', 'Acceptance can be fixed by worker')
    case.seed([row(acceptance='python3 check.py')])
    case.setup(round=[{}, dict(commit='fixed')])
    runner = case.runner(deadlines=dict(DEADLINES, acceptance=3))
    assert work(runner)['status'] == 'waiting_owner'
    seat_checkpoint(case)  # the first pass run() takes beside the owner wait
    assert runner.round_progress(ROW)['spent'] == 0
    stopped = runner.round_progress(ROW)['attempts'][0]
    old = {str(p): p.read_bytes() for p in Path(stopped['directory']).rglob('*') if p.is_file()}
    resumed = case.runner(deadlines=dict(DEADLINES, acceptance=3))
    assert resumed.run(answer=(ROW, 'Fix the acceptance invariant.')).exit_code == 0
    assert resumed.round_progress(ROW)['spent'] == 1
    assert {str(p): p.read_bytes() for p in Path(stopped['directory']).rglob('*') if p.is_file()} == old


def test_committed_queue_hash_uses_exact_blob_bytes(spine):
    case = spine  # queue integrity: process queue tools and fakes
    case.queue.write_bytes(case.queue.read_bytes().replace(b'\n', b'\r\n'))
    case.git('add', 'docs/TODO.jsonl')
    case.git('commit', '-m', 'Queue with CRLF bytes')
    runner = case.runner()
    runner.check_queue_write()
    runner.update(ROW, {'reason': 'Controller write'})
    runner.check_queue_write()
    assert runner.state['queue_hash'] != ''


@pytest.mark.parametrize("source", ["seat", "prerequisite"])
def test_derive_attempt_last_queue_field_check_retries_whole_call(case, source):
    config = {"derive": [dict(result=dict(owned_paths="code.txt"))]}
    if source == "seat":
        config["subject"] = [dict(record=dict(status="admitted:new", claim="Derived defect"))]
    else:
        config["round"] = [dict(result=dict(prerequisites=[finding("Derived prerequisite")]))]
    case.setup(**config)
    runner = boundary_checkpoint(case, "derive" if source == "seat" else "round")
    boundary_step(runner, "derive" if source == "seat" else "round")
    assert len(case.calls("derive")) == 2
    assert len(runner.selected()) == (2 if source == "seat" else 1)
    waiting = next(r for r in runner.selected() if r["status"] == "waiting_owner")
    assert "owned_paths" in waiting["reason"]
    # Re-entering a stopped step neither calls derive a third time nor writes a
    # partially validated row. The policy belongs to this attempt sequence.
    assert case.runner().run().exit_code == 21
    assert len(case.calls("derive")) == 2


@pytest.mark.parametrize("fields", [dict(body=17), dict(owned_paths=[17]),
                                     dict(acceptance="echo invalid"), dict(acceptance="")])
def test_derive_attempt_validates_every_written_field_before_return(case, fields):
    case.setup(subject=[dict(record=dict(status="admitted:new", claim="Derived defect"))],
               derive=[dict(result=fields)])
    runner = boundary_checkpoint(case, "derive")
    boundary_step(runner, "derive")
    assert len(case.calls("derive")) == 2
    assert len(runner.selected()) == 2  # original done row and the seat hole only
    assert next(r for r in runner.selected() if r["status"] == "waiting_owner")["body"] == "Resolve seat subject"


def test_derive_attempt_last_check_can_recover_without_partial_rows(case):
    case.setup(subject=[dict(record=dict(status="admitted:new", claim="Derived defect")), {}],
               derive=[dict(result=dict(owned_paths="code.txt")), {}])
    runner = boundary_checkpoint(case, "derive")
    boundary_step(runner, "derive")
    assert len(case.calls("derive")) == 2
    assert len(runner.selected()) == 2
    # The recovered row is admitted whole and open for work; no partial row or wait.
    added = next(r for r in runner.selected() if r["id"] != ROW)
    assert next(r for r in runner.selected() if r["id"] == ROW)["status"] == "done"
    assert (added["status"], added["owned_paths"], added["origin"]) == ("open", ["code.txt"], "seat:subject")
    assert not runner.state["steps"]


def test_underived_attempt_normalises_empty_ownership_before_row_validation(case):
    case.setup(subject=[dict(record=dict(status="admitted:new", claim="Ask the owner"))],
               derive=[dict(result=dict(derived=False, body="", owned_paths=[], question="Authorise this scope?"))])
    runner = boundary_checkpoint(case, "derive")
    boundary_step(runner, "derive")
    waiting = next(r for r in runner.selected() if r["status"] == "waiting_owner")
    assert waiting["owned_paths"] == ["code.txt"]
    assert waiting["body"] == "Ask the owner"
    assert waiting["reason"] == "Authorise this scope?"
    assert len(case.calls("derive")) == 1


@pytest.mark.parametrize("role", ["writer", "reviewer"])
def test_round_attempt_last_role_check_retries_whole_round(case, role):
    if role == "writer":
        bad = dict(result=dict(prerequisites=[finding(same_theme_as="unknown-row")]))
    else:
        bad = dict(result=dict(findings=[dict(finding="A reviewer defect", same_theme_as=[])]))
    case.setup(round=[bad, bad, {}])
    runner = case.runner()
    assert work(runner)["status"] == "waiting_owner"
    assert len(case.calls("round")) == 2
    assert runner.round_progress(ROW)["spent"] == 0
    assert len(runner.selected()) == 1
    assert "after retry" in runner.selected()[0]["reason"]
    directories = [c["args"][c["args"].index("--round-dir") + 1] for c in case.calls("round")]
    assert directories[0] != directories[1]


@pytest.mark.parametrize("seat", SEATS)
def test_seat_attempt_last_theme_check_retries_whole_call(case, seat):
    # Every other field passes. The last normalisation/cross-field check finds
    # a theme which is not a row of this unit, before any derive call can run.
    if seat in SEATS[:4]:
        bad = dict(record=dict(status="admitted:new", claim="Defect", same_theme_as="unknown-row"))
    else:
        bad = dict(result=dict(findings=[finding(same_theme_as="unknown-row")]))
    case.setup(**{seat: [bad]})
    runner = boundary_checkpoint(case, seat)
    boundary_step(runner, seat)
    mode = "seats" if seat in SEATS[:4] else seat
    assert len([c for c in case.calls(mode) if c["seat"] == seat]) == 2
    assert case.calls("derive") == []
    waiting = next(r for r in runner.selected() if r["status"] == "waiting_owner")
    assert waiting["origin"] == "seat:" + seat
    assert "same_theme_as" in waiting["reason"]


def test_completion_attempt_last_done_check_blocks_after_one_attempt(case):
    # A fake completion child says success but leaves the row open. A missing
    # result is a completion machinery error (d-ah-20261010-113044): one
    # attempt, row blocked, no round spent.
    case.commands["complete"] = [sys.executable, str(case.fake), "complete", str(case.config), str(case.log)]
    case.seed([row(acceptance="python3 -c 'pass'")])
    runner = case.runner()
    assert runner.run().exit_code == EXITS["BLOCKED"]
    assert len(case.calls("complete")) == 1
    assert len(case.calls("round")) == 1
    assert runner.round_progress(ROW)["spent"] == 0
    assert runner.selected()[0]["status"] == "blocked"
    assert "without setting done" in runner.selected()[0]["reason"]


def test_final_acceptance_attempt_last_worktree_check_retries_whole_command(case, tmp_path):
    calls = tmp_path / "final-check-calls.txt"
    (case.repo / "check.py").write_text("from pathlib import Path\n"
        + "p = Path(" + repr(str(calls)) + ")\np.write_text(p.read_text() + 'call\\n' if p.exists() else 'call\\n')\n"
        + "Path('code.txt').write_text('unexpected acceptance change')\n")
    case.git("add", "check.py")
    case.git("commit", "-m", "Check with unexpected effect")
    case.seed([row(status="done", acceptance="python3 check.py")])
    seat_checkpoint(case)
    runner = case.runner()
    assert runner.run().exit_code == 21
    assert calls.read_text().splitlines() == ["call", "call"]
    assert next(r for r in runner.selected() if r["id"] == ROW)["status"] == "done"
    waiting = next(r for r in runner.selected() if r["status"] == "waiting_owner")
    assert "head/worktree changed" in waiting["reason"]
    assert case.calls("integrate") == []


# f-ah-20261010-113020: an adapter TypeError once spent a round per attempt,
# without end. Each test below runs the controller in a child with its own
# bound, so a regression fails instead of hanging the suite.
BOUND_S = 120


def bounded_cli(case, tmp_path, *extra):
    commands = tmp_path / "commands.json"
    commands.write_text(json.dumps(case.commands))
    try:
        proc = subprocess.run([sys.executable, str(SCRIPTS / "run.py"), UNIT, "--repo", str(case.repo),
                               "--commands", str(commands), *extra],
                              text=True, capture_output=True, timeout=BOUND_S)
    except subprocess.TimeoutExpired:
        pytest.fail(f"controller did not stop within {BOUND_S}s; rounds: {len(case.calls('round'))}")
    return proc.returncode, json.loads(proc.stdout)


def test_real_queue_completion_through_adapter_reaches_ready_bounded(case, tmp_path):
    assert "complete" not in case.commands  # complete_adapter.py over scripts/run_todo_done.py
    case.seed([row(acceptance="python3 -c 'pass'")])
    code, result = bounded_cli(case, tmp_path, "--no-seats")
    assert (code, result["state"]) == (0, "READY_TO_LAND"), result
    runner = case.runner()
    assert runner.selected()[0]["status"] == "done"
    assert runner.round_progress(ROW)["spent"] == 1
    assert len(case.calls("round")) == 1


@pytest.mark.parametrize("fault", ["queue-script-raises", "adapter-process-traceback"])
def test_completion_machinery_error_blocks_after_one_attempt_bounded(case, tmp_path, fault):
    attempts = tmp_path / "complete-attempts.txt"
    tool = tmp_path / "broken_done.py"
    tool.write_text("from pathlib import Path\nROOT = Path('.')\n"
                    "def evaluate(command, cwd=ROOT, timeout=60):\n    return 'satisfied', ''\n"
                    "def main():\n    raise RuntimeError('injected completion fault')\n")
    wrapper = tmp_path / "complete_wrapper.py"
    wrapper.write_text("import os, runpy, sys\nfrom pathlib import Path\n"
        f"p = Path({str(attempts)!r})\np.write_text((p.read_text() if p.exists() else '') + 'attempt\\n')\n"
        + ("raise RuntimeError('injected completion fault')\n" if fault == "adapter-process-traceback" else "")
        + f"os.environ['GRILL_DONE_TOOL'] = {str(tool)!r}\n"
        f"sys.path.insert(0, {str(SCRIPTS)!r})\n"
        f"sys.argv[0] = {str(SCRIPTS / 'complete_adapter.py')!r}\n"
        f"runpy.run_path({str(SCRIPTS / 'complete_adapter.py')!r}, run_name='__main__')\n")
    case.commands["complete"] = [sys.executable, str(wrapper)]
    case.seed([row(acceptance="python3 -c 'pass'")])
    code, result = bounded_cli(case, tmp_path, "--no-seats")
    assert (code, result["state"]) == (EXITS["BLOCKED"], "BLOCKED"), result
    assert "injected completion fault" in result["reason"]
    assert attempts.read_text().splitlines() == ["attempt"]
    assert len(case.calls("round")) == 1
    runner = case.runner()
    blocked = runner.selected()[0]
    assert blocked["status"] == "blocked"
    assert "injected completion fault" in blocked["reason"]
    assert runner.round_progress(ROW)["spent"] == 0
    assert runner.round_progress(ROW)["history"] == []
    # The blocked row stays blocked on the next invocation; no round starts.
    code, result = bounded_cli(case, tmp_path)
    assert (code, result["state"]) == (EXITS["BLOCKED"], "BLOCKED")
    assert len(case.calls("round")) == 1


def test_acceptance_exit_one_through_real_queue_script_still_spends_round_bounded(case, tmp_path):
    check = case.repo / "check.py"
    check.write_text("from pathlib import Path\nraise SystemExit(0 if Path('code.txt').read_text() != 'base' else 1)\n")
    case.git("add", "check.py")
    case.git("commit", "-m", "Add machine check")
    case.seed([row(acceptance="python3 check.py")])
    case.setup(round=[{}, dict(commit="fixed")])
    code, result = bounded_cli(case, tmp_path, "--no-seats")
    assert (code, result["state"]) == (0, "READY_TO_LAND"), result
    assert case.runner().round_progress(ROW)["spent"] == 2
    rounds = case.calls("round")
    assert len(rounds) == 2
    assert "acceptance failed after reviewer ok" in rounds[1]["prompt"]


def adapter_wrapper(tmp_path, attempts, tool_main, before=""):
    """complete_adapter.py over a stand-in queue script; counts its attempts."""
    tool = tmp_path / "stand_in_done.py"
    tool.write_text("import sys\nfrom pathlib import Path\nROOT = Path('.')\n"
                    "def evaluate(command, cwd=ROOT, timeout=60):\n    return 'satisfied', ''\n"
                    "def main():\n" + tool_main)
    wrapper = tmp_path / "complete_wrapper.py"
    wrapper.write_text("import os, runpy, sys\nfrom pathlib import Path\n"
        f"p = Path({str(attempts)!r})\np.write_text((p.read_text() if p.exists() else '') + 'attempt\\n')\n"
        + before
        + f"os.environ['GRILL_DONE_TOOL'] = {str(tool)!r}\n"
        f"sys.path.insert(0, {str(SCRIPTS)!r})\n"
        f"sys.argv[0] = {str(SCRIPTS / 'complete_adapter.py')!r}\n"
        f"runpy.run_path({str(SCRIPTS / 'complete_adapter.py')!r}, run_name='__main__')\n")
    return [sys.executable, str(wrapper)]


# Review round 1, defect 1: a missing completion result (exit 0, row not
# done) and a queue-script refusal (exit 2, no acceptance evaluated, even
# when its text reads like an unevaluated check) are machinery errors.
@pytest.mark.parametrize("fault,tool_main", [
    ("exit-zero-not-done", "    print('DONE claimed')\n    return 0\n"),
    ("queue-script-refusal", f"    print('q: {ROW} acceptance unevaluated: no answer in 1s', file=sys.stderr)\n"
                             "    return 2\n"),
], ids=["exit-zero-not-done", "queue-script-refusal"])
def test_missing_result_or_queue_refusal_blocks_once_bounded(case, tmp_path, fault, tool_main):
    attempts = tmp_path / "complete-attempts.txt"
    case.commands["complete"] = adapter_wrapper(tmp_path, attempts, tool_main)
    case.seed([row(acceptance="python3 -c 'pass'")])
    code, result = bounded_cli(case, tmp_path, "--no-seats")
    assert (code, result["state"]) == (EXITS["BLOCKED"], "BLOCKED"), result
    assert attempts.read_text().splitlines() == ["attempt"]
    assert len(case.calls("round")) == 1
    runner = case.runner()
    assert runner.selected()[0]["status"] == "blocked"
    assert runner.round_progress(ROW)["spent"] == 0


# Review round 1, defect 2: an exit-1 traceback whose message reads like the
# queue script's acceptance report is still a machinery error. The second
# round stops for the owner, so the old misclassification fails fast.
def test_traceback_quoting_acceptance_open_blocks_once_bounded(case, tmp_path):
    attempts = tmp_path / "complete-attempts.txt"
    case.commands["complete"] = adapter_wrapper(tmp_path, attempts, "    return 0\n",
        before=f"raise RuntimeError('q: {ROW} acceptance open: spoofed by a traceback')\n")
    case.seed([row(acceptance="python3 -c 'pass'")])
    case.setup(round=[{}, dict(exit=12, result=dict(stop_state="needs_decision", question="stop"))])
    code, result = bounded_cli(case, tmp_path, "--no-seats")
    assert (code, result["state"]) == (EXITS["BLOCKED"], "BLOCKED"), result
    assert "spoofed by a traceback" in result["reason"]
    assert attempts.read_text().splitlines() == ["attempt"]
    assert len(case.calls("round")) == 1
    runner = case.runner()
    assert runner.selected()[0]["status"] == "blocked"
    assert runner.round_progress(ROW)["spent"] == 0
    assert runner.round_progress(ROW)["history"] == []


# Review round 2: a queue-script exit is never an acceptance outcome. The
# stand-in queue scripts below call the adapter's evaluate with a check that
# really fails (OPEN), really times out (UNEVALUATED) or passes (SATISFIED),
# then fail or return in every way the adapter must not pass through.
OPEN = "    evaluate(\"python3 -c 'raise SystemExit(1)'\", timeout=5)\n"
UNEVALUATED = "    evaluate('sleep 5', timeout=0.05)\n"
SATISFIED = "    evaluate(\"python3 -c 'pass'\", timeout=5)\n"
# A call that fails at binding is never recorded (review round 4); one that
# fails inside the evaluator's body stays recorded as an error.
SWALLOWED = "    try:\n        evaluate('true', timeout=5, bogus=1)\n    except TypeError:\n        pass\n"
BODY_ERROR = ("    try:\n        evaluate('true', cwd='/nonexistent-grill-cwd', timeout=5)\n"
              "    except OSError:\n        pass\n")
MACHINERY = {
    "raise-before-evaluate": "    raise RuntimeError('injected')\n",
    "raise-after-open": OPEN + "    raise RuntimeError('injected')\n",
    "raise-after-unevaluated": UNEVALUATED + "    raise RuntimeError('injected')\n",
    "no-evaluation-return-1": "    return 1\n",
    "no-evaluation-return-2": "    return 2\n",
    "two-evaluations-open": OPEN + OPEN + "    return 1\n",
    "two-evaluations-unevaluated": UNEVALUATED + UNEVALUATED + "    return 2\n",
    "open-then-unevaluated": OPEN + UNEVALUATED + "    return 2\n",
    "evaluate-binding-error": "    evaluate('true', timeout=5, bogus=1)\n    return 0\n",
    "swallowed-evaluate-body-error-return-0": BODY_ERROR + "    return 0\n",
    "swallowed-evaluate-body-error-then-open": BODY_ERROR + OPEN + "    return 1\n",
    "open-return-2": OPEN + "    return 2\n",
    "open-return-0": OPEN + "    return 0\n",
    "open-return-true": OPEN + "    return True\n",
    "unevaluated-return-1": UNEVALUATED + "    return 1\n",
    "unevaluated-return-0": UNEVALUATED + "    return 0\n",
    "unevaluated-return-float": UNEVALUATED + "    return 2.0\n",
    "satisfied-return-1": SATISFIED + "    return 1\n",
    "satisfied-return-2": SATISFIED + "    return 2\n",
    **{f"{label}-system-exit-{name}": prefix + f"    raise SystemExit({code})\n"
       for label, prefix in (("no-evaluation", ""), ("open", OPEN), ("unevaluated", UNEVALUATED))
       for name, code in (("0", 0), ("1", 1), ("2", 2), ("70", 70), ("71", 71), ("72", 72), ("str", "'spoof'"))},
}


def run_adapter(tmp_path, tool_main, env=None):
    tool = tmp_path / "stand_in_done.py"
    tool.write_text("import sys\nfrom pathlib import Path\nROOT = Path('.')\n"
                    "def evaluate(command, cwd=ROOT, timeout=60):\n    return 'satisfied', ''\n"
                    "def main():\n" + tool_main)
    return subprocess.run([sys.executable, str(SCRIPTS / "complete_adapter.py")], cwd=tmp_path,
                          env=dict(os.environ, GRILL_DONE_TOOL=str(tool), GRILL_STEP_SECONDS="5", **(env or {})),
                          text=True, capture_output=True, timeout=30)


@pytest.mark.parametrize("tool_main", MACHINERY.values(), ids=MACHINERY.keys())
def test_adapter_exits_internal_on_every_machinery_failure(tmp_path, tool_main):
    proc = run_adapter(tmp_path, tool_main)
    assert proc.returncode == 70, proc.stderr


@pytest.mark.parametrize("tool_main,expected", [
    (OPEN + "    return 1\n", 71), (UNEVALUATED + "    return 2\n", 72),
    (SATISFIED + "    return 0\n", 0), ("    return 0\n", 0),
    # Out of reach by decision: the swallowed binding error was never
    # recorded, so the later evaluation decides the exit.
    (SWALLOWED + OPEN + "    return 1\n", 71),
], ids=["open", "unevaluated", "satisfied", "no-acceptance", "swallowed-binding-error-then-open"])
def test_adapter_reports_only_recorded_outcomes(tmp_path, tool_main, expected):
    assert run_adapter(tmp_path, tool_main).returncode == expected


def test_adapter_installs_evaluator_with_explicit_signature(tmp_path):
    # d-ah-20261010-113044: the installed evaluator itself takes the timeout
    # as an explicit keyword, with no *args or **kwargs.
    seen = tmp_path / "signature.json"
    proc = run_adapter(tmp_path, "    import inspect, json\n"
                       "    params = inspect.signature(evaluate).parameters.values()\n"
                       f"    Path({str(seen)!r}).write_text(json.dumps("
                       "[(p.name, p.kind.name, p.default is not p.empty) for p in params]))\n"
                       "    return 0\n")
    assert proc.returncode == 0, proc.stderr
    assert json.loads(seen.read_text()) == [
        ["command", "POSITIONAL_OR_KEYWORD", False], ["cwd", "POSITIONAL_OR_KEYWORD", True],
        ["timeout", "KEYWORD_ONLY", False]]


@pytest.mark.parametrize("call", ["evaluate('true', timeout=5, bogus=1)", "evaluate('true')"],
                         ids=["extra-keyword", "missing-timeout"])
def test_adapter_bad_evaluator_keyword_exits_internal(tmp_path, call):
    proc = run_adapter(tmp_path, f"    {call}\n    return 0\n")
    assert proc.returncode == 70, proc.stderr
    assert "TypeError" in proc.stderr


# Review round 5: a BaseException escaping the evaluator after it recorded the
# check's state (here a KeyboardInterrupt raised by a trace function on the
# first line event after the record, i.e. the return line), swallowed by the
# queue script, is an error, never the recorded "open".
def test_adapter_interrupt_after_recorded_state_exits_internal(tmp_path):
    fired = tmp_path / "fired"
    proc = run_adapter(tmp_path, "    fired = []\n"
        "    def local(frame, event, arg):\n"
        "        if event == 'line' and not fired and 'slot' in frame.f_locals:\n"
        "            if frame.f_locals['outcomes'][frame.f_locals['slot']] == 'open':\n"
        f"                fired.append(1)\n                Path({str(fired)!r}).write_text('')\n"
        "                raise KeyboardInterrupt('injected after record')\n"
        "        return local\n"
        "    sys.settrace(lambda frame, event, arg:\n"
        "                 local if frame.f_code is evaluate.__code__ else None)\n"
        "    try:\n"
        "        evaluate(\"python3 -c 'raise SystemExit(1)'\", timeout=5)\n"
        "    except KeyboardInterrupt:\n        pass\n"
        "    finally:\n        sys.settrace(None)\n"
        "    return 1\n")
    assert fired.exists(), proc.stderr
    assert proc.returncode == 70, proc.stderr


# Review round 6 pins the shipped boundary against the real queue script: an
# interrupt it does not swallow, raised at the status write after evaluate
# recorded "satisfied", exits 70. complete() also reaches the status write for
# a row without acceptance, with no evaluation recorded; this case covers the
# satisfied path. Its one narrow catch there takes SystemExit, OSError and
# ValueError, never an interrupt, and its 2 exits 70 on either path.
def test_real_queue_script_interrupt_after_recorded_outcome_exits_internal_bounded(case, tmp_path):
    case.seed([row(acceptance="python3 -c 'pass'")])
    reached = tmp_path / "reached"
    real = SCRIPTS.parents[2] / "scripts"
    wrapper = tmp_path / "complete_wrapper.py"
    wrapper.write_text("import os, runpy, sys\nfrom pathlib import Path\n"
        f"sys.path.insert(0, {str(real)!r})\nimport new_todo\n"
        "def update(*args, **kwargs):\n"
        f"    Path({str(reached)!r}).write_text('')\n"
        "    raise KeyboardInterrupt('injected at the status write')\n"
        "new_todo.update = update\n"
        f"os.environ['GRILL_DONE_TOOL'] = {str(real / 'run_todo_done.py')!r}\n"
        f"sys.path.insert(0, {str(SCRIPTS)!r})\n"
        f"sys.argv = [{str(SCRIPTS / 'complete_adapter.py')!r}, {str(case.queue)!r}, '--reviewer-ok', {ROW!r}]\n"
        f"runpy.run_path({str(SCRIPTS / 'complete_adapter.py')!r}, run_name='__main__')\n")
    proc = subprocess.run([sys.executable, str(wrapper)], cwd=case.repo, text=True, capture_output=True,
                          env=dict(os.environ, GRILL_STEP_SECONDS="30"), timeout=60)
    assert reached.exists(), proc.stderr
    assert proc.returncode == 70, proc.stderr
    assert "KeyboardInterrupt" in proc.stderr and "grill-complete-internal-error" in proc.stderr
    assert json.loads(case.queue.read_text().splitlines()[0])["status"] == "open"


def test_adapter_sigterm_unwind_is_never_an_outcome(tmp_path):
    # The queue script swallows the unwind and returns the open status; the
    # adapter still reports the termination and leaves no check behind.
    started, late = tmp_path / "started", tmp_path / "late"
    tool = tmp_path / "stand_in_done.py"
    tool.write_text("from pathlib import Path\nROOT = Path('.')\n"
                    "def evaluate(command, cwd=ROOT, timeout=60):\n    return 'satisfied', ''\n"
                    "def main():\n" + OPEN
                    + f"    Path({str(started)!r}).write_text('')\n"
                    + "    try:\n"
                    + f"        evaluate('sleep 2; touch {late}', timeout=10)\n"
                    + "    except BaseException:\n        pass\n    return 1\n")
    proc = subprocess.Popen([sys.executable, str(SCRIPTS / "complete_adapter.py")], cwd=tmp_path,
                            env=dict(os.environ, GRILL_DONE_TOOL=str(tool), GRILL_STEP_SECONDS="10"),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        end = time.monotonic() + 20
        while not started.exists():
            assert time.monotonic() < end and proc.poll() is None
            time.sleep(.02)
        time.sleep(.2)
        proc.terminate()
        proc.communicate(timeout=10)
    finally:
        proc.kill()
    assert proc.returncode == 143
    time.sleep(2.5)
    assert not late.exists()


# Every MACHINERY case exits 70 above, and run.py blocks on every exit but 0,
# 71 and 72. Through the controller, one case per kind of failure keeps the
# suite inside its bound on a loaded machine.
CONTROLLER = ["raise-before-evaluate", "raise-after-unevaluated", "two-evaluations-open",
              "swallowed-evaluate-body-error-then-open", "open-return-true", "unevaluated-return-float",
              "no-evaluation-system-exit-71", "open-system-exit-71", "unevaluated-system-exit-72",
              "open-system-exit-str"]


@pytest.mark.parametrize("tool_main", [MACHINERY[key] for key in CONTROLLER], ids=CONTROLLER)
def test_completion_machinery_failure_blocks_once_without_round_bounded(case, tmp_path, tool_main):
    attempts = tmp_path / "complete-attempts.txt"
    case.commands["complete"] = adapter_wrapper(tmp_path, attempts, tool_main)
    case.seed([row(acceptance="python3 -c 'pass'")])
    # A wrongly spent round stops at the second round instead of looping.
    case.setup(round=[{}, dict(exit=12, result=dict(stop_state="needs_decision", question="stop"))])
    code, result = bounded_cli(case, tmp_path, "--no-seats")
    assert (code, result["state"]) == (EXITS["BLOCKED"], "BLOCKED"), result
    assert attempts.read_text().splitlines() == ["attempt"]
    assert len(case.calls("round")) == 1
    runner = case.runner()
    assert runner.selected()[0]["status"] == "blocked"
    assert runner.round_progress(ROW)["spent"] == 0
    assert runner.round_progress(ROW)["history"] == []


def test_recorded_open_spends_one_round_bounded(case, tmp_path):
    attempts = tmp_path / "complete-attempts.txt"
    case.commands["complete"] = adapter_wrapper(tmp_path, attempts, OPEN + "    return 1\n")
    case.seed([row(acceptance="python3 -c 'pass'")])
    case.setup(round=[{}, dict(exit=12, result=dict(stop_state="needs_decision", question="stop"))])
    code, result = bounded_cli(case, tmp_path, "--no-seats")
    assert result["state"] == "WAITING_OWNER", result
    assert attempts.read_text().splitlines() == ["attempt"]
    assert len(case.calls("round")) == 2
    assert "acceptance failed after reviewer ok" in case.calls("round")[1]["prompt"]


def test_recorded_unevaluated_retries_once_then_waits_bounded(case, tmp_path):
    attempts = tmp_path / "complete-attempts.txt"
    case.commands["complete"] = adapter_wrapper(tmp_path, attempts, UNEVALUATED + "    return 2\n")
    case.seed([row(acceptance="python3 -c 'pass'")])
    code, result = bounded_cli(case, tmp_path, "--no-seats")
    assert result["state"] == "WAITING_OWNER", result
    assert attempts.read_text().splitlines() == ["attempt", "attempt"]
    assert len(case.calls("round")) == 1
    runner = case.runner()
    assert runner.round_progress(ROW)["spent"] == 0
    assert "acceptance deadline/failure after retry" in runner.selected()[0]["reason"]


# integrate.sh --check-only exit 3 is stale-ready: ready against an older main,
# and landing re-runs acceptance on the merge (d-ah-20261006-162028).
def move_main(case, path="other.txt", text="main moved"):
    case.git("checkout", "main")
    (case.repo / path).write_text(text)
    case.git("add", path)
    case.git("commit", "-m", "Concurrent main change")
    main = case.git("rev-parse", "main").stdout.strip()
    case.git("checkout", "lane/unit-" + UNIT)
    return main


# Process spine: stale-ready from a full seated run.
def test_stale_ready_exit_three_reaches_ready_with_stale_handoff(spine):
    case = spine
    base = case.git("rev-parse", "main").stdout.strip()
    main = move_main(case)
    case.setup(integrate=[dict(exit=3)])
    runner = case.runner()
    result = runner.run()
    assert result.state == "READY_TO_LAND"
    assert result.exit_code == 0
    message = runner.report(result)["message"]
    assert "stale-ready" in message
    assert base[:12] in message and main[:12] in message
    assert "受け入れ確認を再実行" in message
    assert "現在の main への統合確認も通りました" not in message


def test_stale_ready_handoff_absent_when_check_only_exits_zero(case):
    runner = ready_checkpoint(case)
    result = runner.run()
    assert result.state == "READY_TO_LAND"
    assert "stale-ready" not in runner.report(result)["message"]


def test_stale_ready_exit_one_is_not_ready(case):
    move_main(case)
    case.setup(integrate=[dict(exit=1)])
    runner = ready_checkpoint(case)
    assert runner.run().exit_code == 22


def test_stale_ready_exit_three_with_merge_conflict_is_not_ready(case):
    move_main(case, path="code.txt", text="main changed")
    case.setup(round=[dict(commit="lane changed")], integrate=[dict(exit=3)])
    runner = ready_checkpoint(case)
    result = runner.run()
    assert result.exit_code == 22
    assert "merge-tree" in result.reason


def test_stale_ready_exit_three_with_main_moving_during_check_is_not_ready(case):
    move_main(case)
    case.setup(integrate=[dict(exit=3)])
    runner = ready_checkpoint(case)
    old_invoke = runner.executor
    def moving(argv, **kwargs):
        result = old_invoke(argv, **kwargs)
        if isinstance(argv, list) and "--check-only" in argv:
            case.git("update-ref", "refs/heads/main", case.git("commit-tree", "-p", "main", "-m", "Another main change",
                                                               "main^{tree}").stdout.strip())
        return result
    runner.executor = moving
    result = runner.run()
    assert result.exit_code == 22
    assert result.reason == "main or branch moved during readiness checks"


def test_stale_ready_exit_three_with_branch_moving_during_check_is_not_ready(case):
    move_main(case)
    case.setup(integrate=[dict(exit=3)])
    runner = ready_checkpoint(case)
    assert runner.run().state == "READY_TO_LAND"
    old_invoke = runner.executor
    def moving(argv, **kwargs):
        result = old_invoke(argv, **kwargs)
        if isinstance(argv, list) and "--check-only" in argv:
            case.git("commit", "--allow-empty", "-m", "Concurrent lane change")
        return result
    runner.executor = moving
    assert runner.readiness(mutate=False) == (False, "main or branch moved during readiness checks")


# d-ah-20261010-161500 as amended by d-ah-20261013-124703, through the real
# run.py, round_adapter.py and round.py. Only herdr worker operations are fake
# (spawn, deliver, wait, pane close); review_summary.py and outside_check.py
# run as they do in production, against fake outside clients.
REAL_ROUND_FAKES = r'''
SCRIPTS = Path(%(scripts)r)
_REPORTS = {}
_original_call = call
_original_run_child = run_child


def run_child(script, args):
    if script == "outside_check.py" and %(argv_client)r:
        proc = subprocess.run([sys.executable, %(outside_wrapper)r, *map(str, args)],
                              capture_output=True, text=True)
        return proc.returncode, proc.stdout
    return _original_run_child(script, args)


def _log(entry):
    path = Path(os.environ["FAKE_WORKERS_LOG"])
    entries = json.loads(path.read_text()) if path.exists() else []
    entries.append(entry)
    path.write_text(json.dumps(entries))
    return entries


def call(script, *args):
    args = [str(a) for a in args]
    entries = _log([script, *args])
    if script == "pin_check.py":
        return {}
    if script == "spawn.py":
        name = args[args.index("--name") + 1]
        report = Path(args[args.index("--created-file") + 1]).parent / name / "report.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        _REPORTS["p-" + name] = report
        return dict(model=None, attempt_id="a-" + name, report=str(report),
                    status_file=str(report) + ".status", pane_id="p-" + name)
    if script == "deliver.py":
        report = _REPORTS[args[args.index("--target") + 1]]
        if "--reviewer" in args:
            reviews = json.loads(Path(os.environ["FAKE_WORKERS"]).read_text())
            n = sum(e[0] == "deliver.py" and "--reviewer" in e for e in entries) - 1
            report.write_text(reviews[min(n, len(reviews) - 1)])
        else:
            report.write_text("writer done\n")
        return {}
    if script == "cleanup.py":
        return {"closed": []}
    return _original_call(script, *args)


def wait(entry, ledger, cutoff=0, checkpoint=lambda seq: None, deadline=None):
    return cutoff + 1
'''

FAKE_OPUS = r'''#!/usr/bin/env python3
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.stdin.read()
with open(os.path.join(here, "outside.log"), "a") as fh:
    fh.write("opus\n")
answers = json.load(open(os.path.join(here, "opus.json")))
answer = answers.pop(0) if answers else {"complete": True, "findings": []}
json.dump(answers, open(os.path.join(here, "opus.json"), "w"))
if answer == "fail":
    sys.exit(1)
print(json.dumps({"type": "result", "is_error": False, "structured_output": answer}))
'''

FAKE_ASK = r'''import json, os, sys
from pathlib import Path
here = os.path.dirname(os.path.abspath(__file__))
if sys.argv[1] == "fetch":
    print(json.dumps({"turns": [{"assistant": json.dumps({"complete": True, "findings": []})}]}))
    sys.exit(0)
args = sys.argv[1:]
prompt = (Path(args[args.index("--prompt-file") + 1]).read_text(encoding="utf-8")
          if "--prompt-file" in args else args[-1])
Path(here, "prompt.txt").write_text(prompt, encoding="utf-8")
Path(here, "argv.json").write_text(json.dumps(args))
with open(os.path.join(here, "outside.log"), "a") as fh:
    fh.write("chatgpt\n")
print("conv-fake")
'''


def real_round(case, tmp_path, monkeypatch, reviews, opus=(), *, argv_client=False):
    actual = SCRIPTS.parents[1] / "herdr-ops/scripts/round.py"
    outside_wrapper = tmp_path / "argv-outside-check.py"
    if argv_client:
        # This scenario is explicitly about the legacy argv limit, regardless
        # of which transport the installed shared client currently implements.
        outside_wrapper.write_text("import sys\nsys.path.insert(0, " + repr(str(actual.parent)) + ")\n"
            "import outside_check as O\nclient = O.load_chatgpt()\n"
            "def send(message, meta_path, timeout, ask=None):\n"
            "    return [sys.executable, str(ask), '--timeout', str(int(timeout)), '--meta', str(meta_path), message]\n"
            "client.send_command = send\nO.load_chatgpt = lambda: client\nO.main()\n")
    tool = tmp_path / "real-round.py"
    tool.write_text("import sys\nsys.path.insert(0, " + repr(str(actual.parent)) + ")\n"
                    + actual.read_text().replace("from __future__ import annotations\n", "")
                    + REAL_ROUND_FAKES % {"scripts": str(actual.parent), "argv_client": argv_client,
                                          "outside_wrapper": str(outside_wrapper)})
    wrapper = tmp_path / "real-round-entry.py"
    wrapper.write_text("import os, runpy, sys\nsys.path.insert(0, " + repr(str(SCRIPTS))
        + ")\nos.environ['HERDR_ENV'] = '1'\nos.environ['GRILL_ROUND_TOOL'] = " + repr(str(tool))
        + "\nrunpy.run_path(" + repr(str(SCRIPTS / "round_adapter.py")) + ", run_name='__main__')\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "claude").write_text(FAKE_OPUS.replace("#!/usr/bin/env python3", "#!" + sys.executable, 1))
    (outside / "claude").chmod(0o755)
    (outside / "ask.py").write_text(FAKE_ASK)
    (outside / "opus.json").write_text(json.dumps(list(opus)))
    (tmp_path / "reviews.json").write_text(json.dumps(reviews))
    monkeypatch.setenv("HERDR_OPS_CLAUDE_BIN", str(outside / "claude"))
    monkeypatch.setenv("HERDR_OPS_CHATGPT_ASK", str(outside / "ask.py"))
    monkeypatch.setenv("FAKE_WORKERS", str(tmp_path / "reviews.json"))
    monkeypatch.setenv("FAKE_WORKERS_LOG", str(tmp_path / "workers.json"))
    case.commands["round"] = [sys.executable, str(wrapper)]
    return lambda: (json.loads((tmp_path / "workers.json").read_text()),
                    (outside / "outside.log").read_text().split() if (outside / "outside.log").exists() else [])


def review(*findings, verdict="changes-needed"):
    return "verdict: " + verdict + "\nchecks: none named\ndiffstat: 0 files, +0 -0\n" + "".join(f + "\n" for f in findings)


def spawned(workers):
    """The roles each round.py invocation spawned, in order, and whether each was a writer."""
    return [(e[e.index("--name") + 1][0], "--write" in e) for e in workers if e[0] == "spawn.py"]


def test_real_round_writer_once_left_behind_to_controller_then_owner(case, tmp_path, monkeypatch):
    calls = real_round(case, tmp_path, monkeypatch, [
        review("- [minor] code.txt:1 Defect."),
        review("- [minor] code.txt:1 Defect remains, needs the owner. same_theme_as: 1:1 left_behind"),
        review("- [minor] code.txt:2 Defect again at its root. same_theme_as: 2:1 left_behind")])
    runner = case.runner()
    assert work(runner)["status"] == "waiting_owner"
    workers, outside = calls()
    progress = runner.round_progress(ROW)
    # One writer, in loop round 1 only; every round a fixing reviewer spawned as a writer.
    assert spawned(workers) == [("w", True), ("r", True), ("r", True), ("r", True)]
    assert outside == ["opus", "chatgpt", "opus"]
    # Round 2's first left_behind went to the controller: a new reviewer brief, no writer.
    assert progress["orchestrated"] == ["1:1"]
    assert progress["approach_changes"][0]["after_round"] == 2
    third = Path(progress["attempts"][2]["directory"]) / "round-1/task.txt"
    assert progress["approach_changes"][0]["text"] in third.read_text()
    # Round 3's left_behind on the same item goes to the owner.
    assert progress["spent"] == 3
    assert "again after the controller's approach change on 1:1" in runner.selected()[0]["reason"]
    records = [json.loads((Path(a["directory"]) / "round-1.json").read_text()) for a in progress["attempts"]]
    assert [r["loop_round"] for r in records] == [1, 2, 3]
    assert [r["roles"] for r in records] == [["writer", "reviewer"], ["reviewer"], ["reviewer"]]


def test_real_round_incomplete_outside_check_blocks_without_spending_then_done(case, tmp_path, monkeypatch):
    calls = real_round(case, tmp_path, monkeypatch, [review(verdict="ok")], opus=["fail"])
    runner = case.runner()
    result = runner.run()
    assert result.state == "BLOCKED"
    assert "outside check machinery error" in result.reason
    progress = runner.round_progress(ROW)
    assert progress["spent"] == 0 and progress["history"] == []
    assert len(progress["attempts"]) == 1  # never retried, never read as no findings
    assert runner.selected()[0]["status"] == "blocked"
    workers, outside = calls()
    assert outside == ["opus"]
    # The owner unblocks the row; the next attempt is still loop round 1 and done on one commit.
    case.git("checkout", "--", ".")
    rows = runner.rows()
    rows[0].update(status="open")
    case.seed(rows)
    runner = case.runner()
    runner.state["queue_hash"] = __import__("hashlib").sha256(case.queue.read_bytes()).hexdigest()
    assert work(runner)["status"] == "done"
    record = json.loads((Path(runner.round_progress(ROW)["attempts"][-1]["directory"]) / "round-1.json").read_text())
    assert (record["done"], record["loop_round"], record["exit_code"]) == (True, 1, 0)


def test_real_round_repeated_acceptance_escalates_from_fresh_directories(case, tmp_path, monkeypatch):
    case.seed([row(acceptance="python3 -c \"exit(print('FAILED tests/test_x.py::test_y - defect') or 1)\"")])
    calls = real_round(case, tmp_path, monkeypatch, [review(verdict="ok")])
    runner = case.runner()
    for _ in range(3):
        runner.work_row(ROW)
    progress = runner.round_progress(ROW)
    assert runner.selected()[0]["status"] == "waiting_owner"
    assert progress["spent"] == 3
    assert progress["orchestrated"] == ["1:1"]
    assert "again after the controller's approach change on 1:1" in runner.selected()[0]["reason"]
    records = [json.loads((Path(a["directory"]) / "round-1.json").read_text()) for a in progress["attempts"]]
    assert records[1]["open_items"][0]["same_theme_as"] == "1:1"
    assert records[2]["left_behind_items"][0]["root"] == "1:1"
    for record in records[1:]:
        brief = (Path(record["paths"]["directory"]) / "task.txt").read_text()
        assert "Open items handed to this round's reviewer" in brief
        assert "FAILED tests/test_x.py::test_y - defect" in brief
    workers, outside = calls()
    assert spawned(workers) == [("w", True), ("r", True), ("r", True), ("r", True)]
    assert outside == ["opus", "chatgpt", "opus"]


def test_real_round_transport_limit_blocks_without_spending_a_round(case, tmp_path, monkeypatch):
    calls = real_round(case, tmp_path, monkeypatch, [review(verdict="ok")], argv_client=True)
    runner = case.runner()
    progress = runner.round_progress(ROW)
    progress["spent"] = 1  # continuing the loop into ChatGPT, in a fresh directory
    (case.repo / "code.txt").write_text("transport marker " + "x" * os.sysconf("SC_ARG_MAX"))
    case.git("add", "code.txt")
    case.git("commit", "-m", "Large text change")
    runner.work_row(ROW)
    assert runner.selected()[0]["status"] == "blocked"
    assert progress["spent"] == 1 and progress["history"] == []
    assert len(progress["attempts"]) == 1
    reason = runner.selected()[0]["reason"]
    assert "argv transport limit" in reason
    assert str(os.sysconf("SC_ARG_MAX")) in reason
    assert "chatgpt-app prompt-file route is required" in reason
    workers, outside = calls()
    assert spawned(workers) == [("r", True)]
    assert outside == []


def test_real_round_shared_client_oversized_material_follows_its_transport(case, tmp_path, monkeypatch):
    calls = real_round(case, tmp_path, monkeypatch, [review(verdict="ok")])
    from external import load_tool
    client = load_tool(SCRIPTS.parents[1] / "chatgpt-app/scripts/client.py", "oversized_chatgpt_client")
    probe = client.send_command("probe", tmp_path / "probe-meta.json", 1, ask="ask-fake.py")
    runner = case.runner()
    progress = runner.round_progress(ROW)
    progress["spent"] = 1
    (case.repo / "code.txt").write_text("transport marker " + "x" * os.sysconf("SC_ARG_MAX"))
    case.git("add", "code.txt")
    case.git("commit", "-m", "Large text change")
    runner.work_row(ROW)
    workers, outside = calls()
    assert spawned(workers) == [("r", True)]
    if "--prompt-file" not in probe:
        assert runner.selected()[0]["status"] == "blocked"
        assert progress["spent"] == 1 and outside == []
        return
    assert runner.selected()[0]["status"] == "done"
    assert progress["spent"] == 2 and outside == ["chatgpt"]
    record = json.loads((Path(progress["attempts"][0]["directory"]) / "round-1.json").read_text())
    assert record["done"] and record["outside"]["complete"]
    material = Path(record["outside"]["material"]).read_text()
    prompt = (tmp_path / "outside/prompt.txt").read_text()
    assert len(prompt.encode()) > os.sysconf("SC_ARG_MAX")
    assert material in prompt
    args = json.loads((tmp_path / "outside/argv.json").read_text())
    path = Path(args[args.index("--prompt-file") + 1])
    assert path.read_bytes() == prompt.encode()
    assert path.stat().st_mode & 0o777 == 0o600
    assert prompt not in args


def test_real_round_later_reviewer_can_request_a_prerequisite(case, tmp_path, monkeypatch):
    prerequisite = finding("Build the missing prerequisite")
    report = (review("- [blocking] code.txt:1 Needs a prerequisite.", verdict="blocking")
              + "grill-prerequisite: " + json.dumps(prerequisite) + "\n")
    calls = real_round(case, tmp_path, monkeypatch, [report])
    runner = case.runner()
    progress = runner.round_progress(ROW)
    progress["spent"] = 1  # a later loop round has only the fixing reviewer
    runner.work_row(ROW)
    original = next(r for r in runner.selected() if r["id"] == ROW)
    assert original["status"] == "open"
    assert len(original["depends_on"]) == 1
    derived = next(r for r in runner.selected() if r["id"] == original["depends_on"][0])
    assert derived["origin"] == ROW and derived["status"] == "open"
    assert case.calls("derive")[0]["request"]["finding"]["claim"] == prerequisite["claim"]
    workers, outside = calls()
    assert spawned(workers) == [("r", True)]
    assert outside == ["chatgpt"]
    record = json.loads((Path(progress["attempts"][0]["directory"]) / "round-1.json").read_text())
    assert Path(record["reviewer"]["report"]).read_text() == report
    assert record["findings"][0]["finding"] == "- [blocking] code.txt:1 Needs a prerequisite."
    assert record["prerequisites"] == [prerequisite]
