from __future__ import annotations

import json
from pathlib import Path
import random
import subprocess
import sys

import pytest

from git_fixtures import configure, unmarked
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_failure_records as form

ID = "f-ah-20261103-000001"
REL = "docs/failures/failures.jsonl"
RECORDS = "docs/failures/records"


def run(repo, *argv, input=None, env=None):
    return subprocess.run(argv, cwd=repo, input=input, text=True, capture_output=True, env=env)


def git(repo, *args):
    p = run(repo, "git", *args, env=unmarked())
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout.strip()


def commit(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "fixture")
    return git(repo, "rev-parse", "HEAD")


def record(record_id=ID):
    return dict(id=record_id, premise="the operation is stopped", source="UNKNOWN",
                broke="the operation went through", decision="UNKNOWN",
                provenance="date=2026-11-03; actor=test; model=test; observed=2026-11-03; git=fixture")


def write(repo, *rows):
    path = repo / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def read(repo):
    return [json.loads(line) for line in (repo / REL).read_text().splitlines()]


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.name", "fixture")
    git(path, "config", "user.email", "fixture@invalid")
    git(path, "config", "commit.gpgsign", "false")
    (path / "README.md").write_text("fixture\n")
    configure(path)
    write(path, record())
    commit(path)
    return path


def validate(repo):
    return run(repo, sys.executable, str(ROOT / "scripts/check_failure_records.py"), "--root", str(repo))


@pytest.mark.parametrize("field", ["premise", "source", "broke", "decision", "provenance", "id", "delete", "delete-directory", "add"])
def test_staged_change_keeps_original_fields_and_records(repo, field):
    r = record()
    if field == "delete-directory":
        (repo / REL).unlink()
        (repo / REL).parent.rmdir()
        (repo / "docs").rmdir()
    elif field == "delete":
        write(repo)
    elif field == "add":
        (repo / "docs/failures/added.json").write_text("{}\n")
    else:
        r[field] = "f-ah-20261103-000002" if field == "id" else "changed"
        write(repo, r)
    git(repo, "add", "-A")
    p = validate(repo)
    assert p.returncode != 0 and "a change staged under docs/failures/ is refused" in p.stderr, p.stderr


CHANGES = ("added", "modified", "deleted", "retyped")


def closed_paths(rng):
    def name():
        return "".join(rng.choice("abcdefgh0123456789-") for _ in range(rng.randint(1, 8))) + "x"

    places = ("discarded/", "status/", "events/", f"{name()}/", f"records/{name()}/")
    return [f"docs/failures/records/f-ah-20261103-{rng.randint(100000, 999999)}.json",
            *(f"docs/failures/{place}{name()}.json" for place in places),
            "docs/failures/collected.jsonl", "docs/failures/failures.jsonl"]


def open_paths(rng):
    def name():
        return "".join(rng.choice("abcdefgh0123456789-") for _ in range(rng.randint(1, 8))) + "x"

    places = ("", "docs/", "docs/rows/", "docs/failures-", "docs/failuresx/", f"{name()}/docs/failures/", "tests/")
    return [f"{place}{name()}.json" for place in places]


def apply(repo, paths, change):
    for path in paths:
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if change == "added":
            target.write_text("added\n")
        elif change == "modified":
            target.write_text(target.read_text() + "\n")
        else:
            target.unlink()
            if change == "retyped":
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to("elsewhere")
    commit(repo)


def test_a_committed_change_under_docs_failures_is_refused_and_no_other_is(repo, capsys):
    rng = random.Random(20261213)
    (repo / REL).unlink()
    (repo / RECORDS).mkdir()
    (repo / RECORDS / f"{ID}.json").write_text(json.dumps(record()) + "\n")
    base = commit(repo)
    closed, outside = closed_paths(rng), open_paths(rng)
    for change in CHANGES:
        git(repo, "checkout", "-qf", "main")
        git(repo, "reset", "-q", "--hard", base)
        if change != "added":
            for path in (*closed, *outside):
                (repo / path).parent.mkdir(parents=True, exist_ok=True)
                (repo / path).write_text(json.dumps(record(Path(path).stem)) + "\n")
            commit(repo)
        git(repo, "checkout", "-qB", "work")
        apply(repo, outside, change)
        code = form.main(["--root", str(repo)])
        assert code == 0, (change, capsys.readouterr().err)
        capsys.readouterr()
        apply(repo, closed, change)
        code = form.main(["--root", str(repo)])
        said = capsys.readouterr().err.splitlines()
        assert code == 1 and sorted(said) == sorted(
            f"{repo.resolve() / path}: a change committed on this branch under docs/failures/ is refused, "
            "so take it out of the branch" for path in closed), (change, said)


def test_what_main_gained_after_the_branch_left_it_is_not_the_branchs_change(repo):
    git(repo, "checkout", "-qb", "work")
    git(repo, "checkout", "-q", "main")
    write(repo, record(), record("f-ah-20261103-000002"))
    commit(repo)
    git(repo, "checkout", "-q", "work")
    passed = validate(repo)
    assert passed.returncode == 0, passed.stderr


def test_a_branch_that_touches_docs_failures_is_not_landed(repo):
    git(repo, "checkout", "-qb", "work")
    write(repo, record(), record("f-ah-20261103-000002"))
    commit(repo)
    done = run(repo, sys.executable, str(ROOT / "scripts/land_records.py"), "--root", str(repo), env=unmarked())
    result = json.loads(done.stdout.splitlines()[-1])
    assert result["landed"] is False and result.get("paths") == [REL], result
