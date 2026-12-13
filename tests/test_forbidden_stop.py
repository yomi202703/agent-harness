"""Guards for docs/specs/forbidden-stop.md: a change a round refuses is caught and undone within the round."""
import contextlib
import io
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace

import pytest

from git_fixtures import reached_without_mark
from test_leak_early import LANE, ROOT, ROW, SPEC, lane_of, work
from test_pr_landing import commit, git, write

sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/workers/scripts", "harness/farm", "harness/supervisor")]
import farm
import round as lane_round
import records
import store

LOCKED = "locked.txt"
FILES = {LOCKED: "as at base\n", "locked/kept.txt": "kept\n"}
FORBIDDEN = (LOCKED, "locked/**", "other.txt")
CODE = "lane_branch_refused"
QUESTION = dict(kind="needs_decision", question_key="q", event_id="e1", attempt_id="w-attempt", line="which?")


def lane(tmp_path):
    return lane_of(tmp_path, "local", FORBIDDEN, FILES)


def restore(lane_, path, source=None):
    """What a reviewer does as the finding says: restore the path from the base and commit the result."""
    git(lane_.worktree, "--literal-pathspecs", "restore", f"--source={source or lane_.base}", "--staged",
        "--worktree", "--", path)
    return commit(lane_.worktree, f"Restore {path}")


@pytest.fixture
def rounds(monkeypatch, tmp_path):
    """Drive round.py through `main`; only the worker processes and the lane tests are stood in for."""
    reached_without_mark(monkeypatch)
    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HERDR_OPS_TRACE", str(tmp_path / "trace.jsonl"))
    kept = dict(investigation="demo", amendments=[], stop=None, tests="made", restore=False,
                returned={}, accepted=[])
    monkeypatch.setattr(lane_round.lane_stage, "lane",
                        lambda args: (records.main_checkout(Path(args.worktree)), kept))
    monkeypatch.setattr(lane_round.lane_stage.T, "place_references", lambda *args: None)
    monkeypatch.setattr(lane_round.lane_stage, "tested", lambda *args: None)
    monkeypatch.setattr(lane_round.S, "landing_input", lambda *args: None)
    state = SimpleNamespace(briefs=[], writer=lambda: None, reviewer=lambda: None, asks=False, accepted=[])

    def acceptance(args, record, save):
        """The row's own acceptance is the gate's business; the round only has to run it or not."""
        commit_ = record["judged_commit"] = lane_round.head_of(args.worktree)
        state.accepted.append(commit_)
        record["clean_before_check"] = True
        record["acceptance"] = dict(command="stood in", commit=commit_, passed=True, exit=0, failed=[])
        record["clean"] = lane_round.worktree_clean(args.worktree)

    monkeypatch.setattr(lane_round, "acceptance", acceptance)

    def call(script, *args):
        options = dict(zip(args, args[1:]))
        if script == "spawn.py":
            name = options["--name"]
            return dict(attempt_id="w-attempt" if options["--role"] == "writer" else name, pane_id=name,
                        model=options["--model"], report=str(Path(options["--created-file"]).parent / f"{name}.md"))
        if script == "deliver.py" and "--task-file" in options:
            role = "writer" if "--writer" in args else "reviewer"
            state.briefs.append((role, Path(options["--task-file"]).read_text(encoding="utf-8")))
            getattr(state, role)()
        if script == "review_summary.py":
            return dict(closed_items=[])
        return {}

    def wait(entry, *args):
        if state.asks and entry.get("attempt_id") == "w-attempt":
            state.asks = False
            raise lane_round.Refusal({"code": "needs_decision", "message": "which?", "questions": [QUESTION]},
                                     lane_round.F.NEEDS_DECISION)
        return 1

    monkeypatch.setattr(lane_round, "call", call)
    monkeypatch.setattr(lane_round, "wait", wait)
    monkeypatch.setattr(lane_round, "resume_ready", lambda record: None)
    monkeypatch.setattr(lane_round, "reboot_events", lambda *args: [])
    monkeypatch.setattr(lane_round, "ledger_for", lambda record: {"run_id": "run", "created": []})
    monkeypatch.setattr(lane_round, "worker_evidence", lambda *args: {"open_questions": {}})
    monkeypatch.setattr(lane_round, "published_report", lambda *args: False)
    monkeypatch.setattr(lane_round, "completed_report", lambda *args: True)
    monkeypatch.setattr(lane_round.C, "load_ledger", lambda path: {"run_id": "run", "created": []})
    monkeypatch.setattr(lane_round.R, "answers", lambda *args: [])

    def start(lane_, *flags):
        argv = ["--lane", LANE, "--worktree", str(lane_.worktree), "--branch", f"lane/{LANE}", "--base", lane_.base,
                "--row", ROW, "--round-dir", str(lane_.directory), *flags]
        lane_.directory.mkdir(parents=True, exist_ok=True)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
                pytest.raises(SystemExit) as stopped:
            lane_round.main(argv)
        value = json.loads(out.getvalue().strip().splitlines()[-1])
        if value.get("detail_path"):
            value = json.loads(Path(value["detail_path"]).read_text())
        return stopped.value.code, value

    state.start = start
    return state


def brief(rounds, role):
    return [text for name, text in rounds.briefs if name == role][-1]


def finished(value):
    return value["result"]


def test_a_forbidden_change_the_writer_commits_is_told_to_the_reviewer_who_restores_it(tmp_path, rounds):
    lane_ = lane(tmp_path)
    made = []
    rounds.writer = lambda: made.append(work(lane_, LOCKED, "changed by the writer\n"))
    rounds.reviewer = lambda: restore(lane_, LOCKED)

    code, value = rounds.start(lane_)

    told = brief(rounds, "reviewer")
    assert LOCKED in told and made[0] in told and "touches forbidden_paths" in told
    assert f"git --literal-pathspecs restore --source={lane_.base} --staged --worktree -- {LOCKED}" in told
    assert "Do not revert the named commits" in told
    assert LOCKED not in brief(rounds, "writer")
    record = finished(value)
    assert code == 0 and not record.get("error") and record["stop_state"] is None
    assert record["verdict"] == "ok" and record["acceptance"]["passed"] and not record["open_items"]
    assert (lane_.worktree / LOCKED).read_text() == FILES[LOCKED]
    git(lane_.worktree, "merge-base", "--is-ancestor", made[0], "HEAD")
    assert git(lane_.worktree, "diff", "--name-only", f"{lane_.base}..HEAD").count(LOCKED) == 0


def test_a_forbidden_file_the_writer_adds_is_gone_once_the_reviewer_has_restored_the_path(tmp_path, rounds):
    lane_ = lane(tmp_path)
    added = "locked/new*.txt"
    rounds.writer = lambda: work(lane_, added, "added by the writer\n")
    rounds.reviewer = lambda: restore(lane_, added)

    code, value = rounds.start(lane_)

    told = brief(rounds, "reviewer")
    assert shlex.quote(added) in told and "removes a path the lane added" in told
    assert not (lane_.worktree / added).exists()
    assert git(lane_.worktree, "ls-files", "--", "locked").split() == ["locked/kept.txt"]
    assert finished(value)["acceptance"]["passed"] and not finished(value).get("error")


def test_a_forbidden_change_the_reviewer_leaves_is_handed_on_and_the_next_round_restores_it(tmp_path, rounds):
    lane_ = lane(tmp_path)
    rounds.writer = lambda: work(lane_, LOCKED, "changed by the writer\n")

    code, value = rounds.start(lane_)

    record = finished(value)
    assert code == 10 and record["verdict"] == "changes-needed" and not record["done"]
    assert "acceptance" not in record and not rounds.accepted
    [item] = [i for i in record["open_items"] if i["source"] == "lane-branch"]
    assert item["path"] == LOCKED and item["object"] and LOCKED in item["finding"] and item["id"] == "1:1"

    rounds.reviewer = lambda: restore(lane_, LOCKED)
    code, value = rounds.start(lane_)

    second = finished(value)
    assert second["roles"] == ["reviewer"] and not second.get("error")
    assert item["id"] in brief(rounds, "reviewer") and item["finding"] in brief(rounds, "reviewer")
    assert second["verdict"] == "ok" and second["acceptance"]["passed"] and code == 0


def test_a_refused_commit_made_outside_any_round_stops_the_round_with_its_own_code(tmp_path, rounds):
    lane_ = lane(tmp_path)
    made = work(lane_, LOCKED, "changed outside a round\n")

    code, value = rounds.start(lane_)

    error = value["error"]
    assert code == 2 and error["code"] == CODE and error["code"] != "round_error"
    assert LOCKED in error["message"] and made in error["message"]
    assert "No answer moves the lane until the branch no longer carries what was found" in error["message"]
    assert "Find out why the branch carries it and correct the branch" in error["message"]
    assert "starts" not in error["message"] and "are told" not in error["message"]
    assert not rounds.briefs

    restore(lane_, LOCKED)
    code, value = rounds.start(lane_)
    assert finished(value)["acceptance"]["passed"]


def test_every_failing_path_is_named_with_the_lane_commits_on_the_far_side_of_a_merge(tmp_path, rounds):
    lane_ = lane(tmp_path)
    git(lane_.worktree, "checkout", "-qb", "side")
    write(lane_.worktree, "other.txt", "the same on both sides\n")
    far = commit(lane_.worktree, "Made on the far side")
    git(lane_.worktree, "checkout", "-q", f"lane/{LANE}")
    write(lane_.worktree, "other.txt", "the same on both sides\n")
    near = commit(lane_.worktree, "Made on the lane")
    second = work(lane_, LOCKED, "changed on the lane\n")
    git(lane_.worktree, "merge", "-q", "--no-ff", "-m", "Merge side", "side")

    code, value = rounds.start(lane_)

    message = value["error"]["message"]
    assert value["error"]["code"] == CODE
    assert LOCKED in message and "other.txt" in message and second in message
    assert far in message and near in message
    assert sorted(item["path"] for item in value["error"]["found"]) == ["locked.txt", "other.txt"]


def test_a_path_that_changed_again_after_it_was_handed_stops_the_next_round(tmp_path, rounds):
    lane_ = lane(tmp_path)
    rounds.writer = lambda: work(lane_, LOCKED, "changed by the writer\n")
    code, value = rounds.start(lane_)
    assert finished(value)["open_items"][0]["source"] == "lane-branch"

    made = work(lane_, LOCKED, "changed again\n")
    code, value = rounds.start(lane_)

    assert code == 2 and value["error"]["code"] == CODE and made in value["error"]["message"]
    assert len(rounds.briefs) == 2


def test_a_reviewer_that_commits_a_forbidden_change_and_reports_it_passed_does_not_pass_the_round(tmp_path, rounds):
    lane_ = lane(tmp_path)
    rounds.reviewer = lambda: work(lane_, LOCKED, "changed by the reviewer\n")

    code, value = rounds.start(lane_)

    record = finished(value)
    assert code == 10 and record["verdict"] == "changes-needed" and not record["done"]
    assert "acceptance" not in record and not rounds.accepted
    assert [item["path"] for item in record["open_items"] if item["source"] == "lane-branch"] == [LOCKED]


def test_the_writer_changing_the_spec_outside_its_execution_notes_is_restored_with_the_notes_kept(tmp_path, rounds):
    lane_ = lane(tmp_path)
    written = "# demo\n\n## Scope\n\n1. Work, and a new requirement.\n\n## Execution notes\n\nThe writer's notes.\n"
    rounds.writer = lambda: work(lane_, SPEC, written)

    def reviewer():
        notes = "\n## Execution notes\n\nThe writer's notes.\n"
        git(lane_.worktree, "--literal-pathspecs", "restore", f"--source={lane_.base}", "--staged", "--worktree",
            "--", SPEC)
        write(lane_.worktree, SPEC, (lane_.worktree / SPEC).read_text() + notes)
        commit(lane_.worktree, "Restore the Spec")
    rounds.reviewer = reviewer

    code, value = rounds.start(lane_)

    told = brief(rounds, "reviewer")
    assert SPEC in told and f"--source={lane_.base}" in told and "Execution notes" in told
    text = (lane_.worktree / SPEC).read_text()
    assert "a new requirement" not in text and "The writer's notes." in text
    assert finished(value)["acceptance"]["passed"] and not finished(value).get("error")


def test_a_writer_that_changes_only_the_execution_notes_is_not_stopped(tmp_path, rounds):
    lane_ = lane(tmp_path)
    rounds.writer = lambda: work(lane_, SPEC, "# demo\n\n## Scope\n\n1. Work.\n\n## Execution notes\n\nNotes.\n")

    code, value = rounds.start(lane_)

    assert "A finding of this round, from the check of the lane branch" not in brief(rounds, "reviewer")
    record = finished(value)
    assert code == 0 and record["verdict"] == "ok" and not record["open_items"]


def stopped_at_a_question(rounds, lane_):
    rounds.asks = True
    made = []
    rounds.writer = lambda: made.append(work(lane_, LOCKED, "changed before the question\n"))
    code, value = rounds.start(lane_)
    assert code == 12 and value["error"]["code"] == "needs_decision"
    return made[0]


def test_a_round_stopped_at_a_question_is_refused_on_resume_until_the_branch_is_corrected(tmp_path, rounds):
    lane_ = lane(tmp_path)
    made = stopped_at_a_question(rounds, lane_)
    record_path = lane_.directory / "round-1.json"
    before = json.loads(record_path.read_text())
    assert before["stop_state"] == "needs_decision"
    write(lane_.directory, "round-1/answer-a1.json", json.dumps(dict(
        answer_id="a1", question_key="q", question_kind="needs_decision", sequence=1,
        answer="THE ANSWER TO THE WORKER'S QUESTION")))

    for _ in range(2):
        code, value = rounds.start(lane_, "--resume")
        assert code == 2 and value["error"]["code"] == CODE
        assert LOCKED in value["error"]["message"] and made in value["error"]["message"]
        assert json.loads(record_path.read_text()) == before

    restore(lane_, LOCKED)
    code, value = rounds.start(lane_, "--resume")

    assert value.get("error", {}).get("code") not in ("round_incomplete", CODE)
    record = json.loads(record_path.read_text())
    assert record["round"] == 1 and record["stop_state"] is None and record["stage"] == "complete"
    assert not (lane_.directory / "round-2.json").exists()
    assert "THE ANSWER TO THE WORKER'S QUESTION" in brief(rounds, "reviewer")


class Item:
    """The Supervisor's item for a refusal, as its farm builds it."""

    def __init__(self, tmp_path, monkeypatch):
        def unused(*args, **kwargs):
            raise AssertionError("not called here")
        self.root = tmp_path / "root"
        self.farm = farm.Farm(tmp_path / "registry", None, notify=unused, enroll=unused, submit=unused, fault=unused,
                              precise_start=unused, row_origin=unused)
        self.farm.store = store.Store(self.farm.directory, serve=True)
        self.escalated = []
        monkeypatch.setattr(self.farm, "escalate", lambda *args: self.escalated.append(args) or dict(
            id=f"item-{len(self.escalated)}", lane="l1", rows=["t"], decision=args[4], answer="ANSWER",
            evidence=args[5]))
        self.monkeypatch = monkeypatch
        monkeypatch.setattr(self.farm, "row_status", lambda root, row: "open")
        monkeypatch.setattr(self.farm, "lane_closed", lambda entry: False)
        self.farm.store.add("requests", dict(kind="adopt", repository=str(self.root), lane="l1", row="t"))

    def refused(self, error, flags):
        """Armed only now: the lane the round ran on is the farm's own `records.lanes` until then."""
        self.monkeypatch.setattr(farm.records, "lanes",
                                 lambda root: [dict(lane="l1", worktree=str(root), base_commit="b")])
        entry = dict(repository=str(self.root), row="t", lane="l1", ctx=dict(flags=flags))
        return self.farm.waiting_item(entry, 2, None, self.root / "round-1.json", dict(error=error))

    def steps(self):
        return [(entry["name"], entry["ctx"].get("flags")) for _, entry in self.farm.store.all("steps")]


@pytest.fixture
def item(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    held = Item(tmp_path, monkeypatch)
    yield held
    held.farm.store.close()


def stop_error(rounds, tmp_path):
    lane_ = lane(tmp_path)
    work(lane_, LOCKED, "changed outside a round\n")
    return rounds.start(lane_)[1]["error"]


def test_the_item_for_the_stop_asks_for_the_branch_to_be_corrected_and_not_for_an_answer(tmp_path, rounds, item):
    error = stop_error(rounds, tmp_path)

    item.refused(error, [])

    [(_, _, condition, text, evidence)] = [(a[0], a[1], a[3], a[4], a[5]) for a in item.escalated]
    assert condition == ["refusal", CODE]
    assert LOCKED in text and "No answer moves the lane" in text and "correct the branch" in text
    assert "the answer starts its next round" not in text and "workers are told" not in text
    assert evidence["resume"] is None


def test_an_answer_to_the_stop_of_a_resume_resumes_the_stopped_round_and_keeps_its_own_answer(
        tmp_path, rounds, item):
    error = stop_error(rounds, tmp_path)

    first = item.refused(error, ["--resume"])
    second = item.refused(error, ["--resume"])

    assert first["evidence"]["resume"] == second["evidence"]["resume"] == "resume-round"
    for given in (first, second):
        item.farm.resume(item.root, given)
        assert item.steps()[-1] == ("round", ["--resume"])
    assert not item.farm.judgments(item.root, "l1").exists()
    assert len(item.steps()) == 2
    assert "resumes that round" in first["decision"]


def test_the_item_of_other_stops_keeps_its_sentence_that_the_answer_starts_the_next_round(tmp_path, item):
    item.refused(dict(code="round_error", message="something else"), [])

    assert "the answer starts its next round" in item.escalated[0][4]


def test_a_path_holding_pattern_characters_is_taken_as_written_by_the_restore_and_the_commit_listing(tmp_path, rounds):
    lane_ = lane(tmp_path)
    pattern = "locked/[new].txt"
    made = work(lane_, pattern, "a path the pattern syntax would not match\n")
    work(lane_, "locked/n.txt", "matched by the pattern, not by the name\n")

    code, value = rounds.start(lane_)

    found = {item["path"]: item for item in value["error"]["found"]}
    assert sorted(found) == sorted([pattern, "locked/n.txt"])
    assert found[pattern]["commits"] == [made]
