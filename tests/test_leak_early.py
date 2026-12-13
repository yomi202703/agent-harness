"""A private home path in a lane is found when it enters the lane's commits or records (leak-early)."""
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from git_fixtures import reached_without_mark
from test_pr_landing import address, commit, git, load_integrate, write
from test_test_kinds import StandInGitHub, round_record

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/workers/scripts", "harness/farm")]
import records
import round as lane_round

LANE = "demo"
ROW = "t-ah-" + "0" * 32
SPEC = "docs/specs/demo.md"
FAILED = "publication history leak scan failed"


def home_line():
    return f"cd {Path.home()}/somewhere\n"


def lane_of(tmp_path, service="github", forbidden=(), files=None):
    repo, worktree, checks = tmp_path / "repo", tmp_path / "lane", tmp_path / "checks"
    repo.mkdir(parents=True)
    git(repo, "init", "-qb", "main")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", address("test", "example.invalid"))
    config = dict(service=service, main_branch="main")
    if service != "local":
        config.update(repository="example/repo", remote="origin")
    write(repo, ".agent-harness.json", json.dumps(config) + "\n")
    write(repo, ".agent-harness-check", f"echo ran >> '{checks}'\n")
    write(repo, ".gitignore", "/_dev/farm/\n/_dev/explore/\n")
    write(repo, SPEC, "# demo\n\n## Scope\n\n1. Work.\n")
    for path, content in (files or {}).items():
        write(repo, path, content)
    write(repo, "docs/rows/20261212-100000.json",
          json.dumps(dict(id=ROW, spec=SPEC, status="open", depends_on=[], reason="")))
    base = commit(repo)
    if service != "local":
        remote = tmp_path / "remote.git"
        git(repo, "init", "-q", "--bare", str(remote))
        git(repo, "remote", "add", "origin", str(remote))
        git(repo, "push", "-q", "origin", "main")
        git(repo, "update-ref", "refs/remotes/origin/main", base)
        git(repo, "config", "agent-harness.publicationBase", base)
    git(repo, "worktree", "add", "-qb", f"lane/{LANE}", str(worktree))
    integrate = load_integrate()
    contract = f"contracts/{LANE}.toml"
    written = (f'lane = "{LANE}"\nrow_id = "{ROW}"\nspec = "{SPEC}"\nforbidden_paths = {json.dumps(list(forbidden))}\n'
               'on_deviation = "stop_and_report"\n[[acceptance]]\nname = "holds"\ncommand = ["true"]\n')
    write(worktree, contract, written)
    write(repo, f"{records.STORE}/{contract}", written)
    opened = dict(lane=LANE, worktree=str(worktree), contract=contract, base_commit=base,
                  contract_sha256=integrate._load("contract").sha256_of(worktree / contract),
                  opened_at="2026-12-12T10:00:00Z", row_id=ROW, spec=SPEC)
    for place, path in ((worktree, ""), (repo, records.STORE)):
        write(place, f"{path or '.'}/docs/lanes/opened/20261212-100000.json", json.dumps(opened))
    commit(worktree, "farm: open demo")
    return SimpleNamespace(repo=repo, worktree=worktree, base=base, checks=checks, integrate=integrate,
                           directory=repo / "_dev/farm/rounds" / LANE)


def check_runs(lane):
    return len(lane.checks.read_text().splitlines()) if lane.checks.exists() else 0


def work(lane, path, content):
    write(lane.worktree, path, content)
    return commit(lane.worktree, f"Change {path}")


def held_answer(lane):
    """An input answer of the lane that holds the home path, as one stored before the check on writing."""
    for directory, record in ((records.INPUT_ITEMS, dict(id="held", lane=LANE, rows=[ROW])),
                              (records.INPUT_ANSWERS, dict(input="held", answer=home_line()))):
        write(lane.repo, f"{records.STORE}/{directory}/20261212-110000.json", json.dumps(record))


@pytest.fixture
def rounds(monkeypatch):
    """Drive round.py itself; only the worker processes and the lane tests are stood in for."""
    reached_without_mark(monkeypatch)
    lane_tests_run = []
    kept = dict(investigation="demo", amendments=[], stop=None, tests="made", restore=False,
                returned={}, accepted=[])
    monkeypatch.setattr(lane_round.lane_stage, "lane",
                        lambda args: (records.main_checkout(Path(args.worktree)), kept))
    monkeypatch.setattr(lane_round.lane_stage.T, "place_references", lambda *args: None)
    monkeypatch.setattr(lane_round.lane_stage, "tested", lambda *args: lane_tests_run.append(True))
    monkeypatch.setattr(lane_round.S, "landing_input", lambda *args: None)
    monkeypatch.setattr(lane_round, "wait", lambda *args: 1)

    def drive(lane, writer=lambda: None, reviewer=lambda: None):
        briefs = {}

        def call(script, *args):
            options = dict(zip(args, args[1:]))
            if script == "spawn.py":
                name = options["--name"]
                return dict(attempt_id=name, pane_id=name, model=options["--model"],
                            report=str(lane.directory / f"{name}.md"))
            if script == "deliver.py" and "--task-file" in options:
                role = "writer" if "--writer" in args else "reviewer"
                briefs[role] = Path(options["--task-file"]).read_text(encoding="utf-8")
                {"writer": writer, "reviewer": reviewer}[role]()
            if script == "review_summary.py":
                return dict(closed_items=[])
            return {}

        monkeypatch.setattr(lane_round, "call", call)
        lane.directory.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        record = lane_round.drive(SimpleNamespace(
            lane=LANE, branch=f"lane/{LANE}", base=lane.base, row=ROW, worktree=str(lane.worktree),
            resume=False, round_dir=str(lane.directory), judgments=""), lane.directory)
        record["seconds"] = time.monotonic() - started
        return record, briefs

    return SimpleNamespace(drive=drive, lane_tests_run=lane_tests_run)


def scans(record):
    return [(scan["after"], scan["passed"]) for scan in record.get("publication_scans", [])]


def test_a_home_path_the_writer_commits_is_handed_to_the_rounds_reviewer(tmp_path, rounds):
    lane, local = lane_of(tmp_path / "hosted"), lane_of(tmp_path / "local", "local")
    leaked = []

    record, briefs = rounds.drive(lane, writer=lambda: leaked.append(work(lane, "tool.sh", home_line())),
                                  reviewer=lambda: work(lane, "tool.sh", "cd ~/somewhere\n"))

    assert "publication-scan" not in briefs["writer"]
    assert "publication-scan" in briefs["reviewer"] and "tool.sh" in briefs["reviewer"]
    assert str(Path.home()) not in briefs["reviewer"].split("A finding of this round")[1]
    assert scans(record) == [("writer", False), ("reviewer", True)]
    assert record["verdict"] == "ok" and record["acceptance"]["passed"] and check_runs(lane) == 1
    git(lane.worktree, "merge-base", "--is-ancestor", leaked[0], "HEAD")

    record, briefs = rounds.drive(local, writer=lambda: work(local, "tool.sh", home_line()))

    assert "publication_scans" not in record and "publication-scan" not in briefs["reviewer"]
    assert record["verdict"] == "ok" and check_runs(local) == 1


def test_a_home_path_the_reviewer_commits_ends_the_round_unjudged_and_the_next_one_fixes_it(tmp_path, rounds):
    lane = lane_of(tmp_path)

    record, _ = rounds.drive(lane, writer=lambda: work(lane, "tool.sh", "true\n"),
                             reviewer=lambda: work(lane, "tool.sh", home_line()))

    assert scans(record) == [("writer", True), ("reviewer", False)]
    assert record["verdict"] == "changes-needed" and not record["done"]
    assert "acceptance" not in record and check_runs(lane) == 0 and not rounds.lane_tests_run
    assert [item["source"] for item in record["open_items"]] == ["publication-scan"]
    assert "tool.sh" in record["open_items"][0]["finding"]
    assert str(Path.home()) not in json.dumps(record["open_items"])

    second, briefs = rounds.drive(lane, reviewer=lambda: work(lane, "tool.sh", "cd ~/somewhere\n"))

    assert second["roles"] == ["reviewer"]
    assert record["open_items"][0]["id"] in briefs["reviewer"] and "tool.sh" in briefs["reviewer"]
    assert scans(second) == [("reviewer", True)]
    assert second["verdict"] == "ok" and check_runs(lane) == 1 and rounds.lane_tests_run


def test_a_home_path_in_an_input_record_stops_the_round_before_acceptance(tmp_path, rounds):
    lane = lane_of(tmp_path)
    held_answer(lane)

    with pytest.raises(lane_round.Refusal) as stopped:
        rounds.drive(lane, writer=lambda: work(lane, "tool.sh", "true\n"))

    message = stopped.value.error["message"]
    assert FAILED in message and records.INPUT_ANSWERS in message and str(Path.home()) not in message
    assert check_runs(lane) == 0


def test_a_landing_scans_what_it_will_publish_before_it_tests_and_reads_no_history(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    lane = lane_of(tmp_path)
    work(lane, "tool.sh", home_line())
    head = work(lane, "tool.sh", "cd ~/somewhere\n")
    held_answer(lane)
    host = StandInGitHub()
    monkeypatch.setattr(lane.integrate, "hosting", lambda repo, config: host)

    with pytest.raises(ValueError, match=FAILED):
        lane.integrate._publish_ready(lane.repo, LANE, round_record(head), fetch=False)

    assert check_runs(lane) == 0 and not host.opened

    (lane.repo / records.STORE / records.INPUT_ANSWERS / "20261212-110000.json").unlink()
    lane.integrate._publish_ready(lane.repo, LANE, round_record(head), fetch=False)

    assert len(host.opened) == 1 and check_runs(lane) >= 1


def generated_value(chance, home, depth=0):
    near = [home, f"a {home}/b", home[:-1], str(Path(home).parent), "~/b", "", "日本語", 'a "q" \\ b', "two\nlines"]
    kind = chance.choice(("text", "text", "number", "list", "dict") if depth < 3 else ("text", "number"))
    if kind == "text":
        return chance.choice(near)
    if kind == "number":
        return chance.choice((0, 1.5, None, True))
    if kind == "list":
        return [generated_value(chance, home, depth + 1) for _ in range(chance.randint(0, 3))]
    return {chance.choice(near) + str(number): generated_value(chance, home, depth + 1)
            for number in range(chance.randint(0, 3))}


@pytest.mark.parametrize("name", ("home", "ho me 日本"))
def test_writing_a_record_refuses_exactly_the_ones_that_hold_the_home_path(tmp_path, monkeypatch, name):
    home = str(tmp_path.resolve() / name)
    monkeypatch.setenv("HOME", home)
    root = tmp_path / "tree"
    root.mkdir()
    writers = [(directory, lambda record, number, directory=directory: records.write(root, directory, record))
               for directory in records.CLOCK_DIRS]
    writers += [(directory, lambda record, number, directory=directory:
                 records.write_named(root, directory, f"n{number}", record)) for directory in records.ALL_DIRS]
    seen = set()

    for number in range(600):
        chance = random.Random(number)
        directory, writes = writers[number % len(writers)]
        record = generated_value(chance, home, depth=1)
        record = record if isinstance(record, dict) else {chance.choice(("field", home)): record}
        holds = os.fsencode(home) in records.dump(record).encode()
        seen.add(holds)
        if holds:
            with pytest.raises(records.RecordError) as refused:
                writes(record, number)
            assert "`~`" in str(refused.value)
            assert any(repr(field) in str(refused.value) or "a field's name" in str(refused.value)
                       for field in record)
            assert not (root / directory / f"n{number}.json").exists()
        else:
            path = writes(record, number)
            assert records.read(path) == record
            path.unlink()
    assert seen == {True, False}


def test_a_landed_item_for_a_repository_under_the_home_folder_is_written(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    home = tmp_path.resolve() / "home"
    monkeypatch.setenv("HOME", str(home))
    integrate = load_integrate()
    pieces = ("repo", "a b", "it's", 'say "x"', "$HOME", "日本", "-x", "~", "a;b", "*")

    for number in range(40):
        chance = random.Random(number)
        repo = home.joinpath(*(chance.choice(pieces) for _ in range(chance.randint(0, 3)))) / f"r{number}"
        repo.mkdir(parents=True)
        git(repo, "init", "-qb", "main")
        git(repo, "-c", "user.name=Test", "-c", f"user.email={address('test', 'example.invalid')}",
            "commit", "-qm", "base", "--allow-empty")
        head = git(repo, "rev-parse", "HEAD")

        integrate.write_landed(repo, head, head, [LANE])

        [item] = [record for _, record in records.listing(repo, records.INPUT_ITEMS)]
        assert str(home) not in item["decision"]
        command = item["decision"].split("`")[1]
        changed = command.split(" && ")[0]
        done = subprocess.run(["sh", "-c", f"{changed} && pwd -P"], capture_output=True, text=True, check=True)
        assert done.stdout == f"{repo}\n"
    assert integrate.home_word(home) == "~"
    assert integrate.home_word(tmp_path / "out side") == f"'{tmp_path / 'out side'}'"
