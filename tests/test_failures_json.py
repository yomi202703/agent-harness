"""Guards for the owner's failures-json contract (t-ah-20261103-223933).

All trials use disposable repositories, never the migrated historical records.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_failure_records as form

ID = "f-ah-20261103-000001"
REL = "docs/failures/failures.jsonl"


def marker(record_id=ID):
    return f"protected {record_id}: read docs/failures/failures.jsonl id {record_id} for the reason"


def run(repo, *argv, input=None):
    return subprocess.run(argv, cwd=repo, input=input, text=True, capture_output=True)


def git(repo, *args):
    p = run(repo, "git", *args)
    assert p.returncode == 0, p.stdout + p.stderr
    return p.stdout.strip()


def commit(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "fixture")
    return git(repo, "rev-parse", "HEAD")


def record(record_id=ID):
    return dict(id=record_id, premise="the operation is stopped", source="UNKNOWN",
                broke="the operation went through", decision="UNKNOWN",
                provenance="date=2026-11-03; actor=test; model=test; observed=2026-11-03; git=fixture",
                status="recorded")


def write(repo, *rows):
    path = repo / REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def read(repo):
    return [json.loads(line) for line in (repo / REL).read_text().splitlines()]


@pytest.fixture
def repo(tmp_path, monkeypatch):
    for key in list(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key)
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    git(path, "config", "user.name", "fixture")
    git(path, "config", "user.email", "fixture@invalid")
    git(path, "config", "core.hooksPath", str(tmp_path / "no-hooks"))
    git(path, "config", "commit.gpgsign", "false")
    (path / "README.md").write_text("fixture\n")
    write(path, record())
    commit(path)
    return path


def validate(repo):
    return run(repo, sys.executable, str(ROOT / "scripts/check_failure_records.py"), "--root", str(repo))


def trial(repo):
    return run(repo, sys.executable, str(ROOT / "scripts/try_failure.py"), ID)


# A stop trial replays the failing Claude Code operation at tried.before
# through the hooks that commit declares (failure-auto-resolve Finished 8).
OPERATION = json.dumps(dict(hook_event_name="PreToolUse", tool_name="Bash", tool_input=dict(command="danger")))


def hook_config(repo, hooks="version = 1\n"):
    """The hook declarations tried.before is replayed through, and what renders them."""
    (repo / "harness/config").mkdir(parents=True, exist_ok=True)
    (repo / "harness/machines").mkdir(parents=True, exist_ok=True)
    (repo / "harness/config/hooks.toml").write_text(hooks)
    (repo / "harness/config/surfaces.toml").write_text(
        'version = 1\n[surfaces.claude]\nevents = ["PreToolUse"]\n[surfaces.codex]\nevents = []\n')
    (repo / "harness/machines/default.toml").write_text('version = 1\npython = "python3"\n')
    return commit(repo)


def stop(repo, output=None, code=2):
    before = hook_config(repo)
    (repo / "hook.py").write_text(
        "import sys\noperation = sys.stdin.read()\n"
        f"if operation == {OPERATION!r}:\n    print({(output or marker())!r})\n    sys.exit({code})\n")
    sha = commit(repo)
    r = record()
    r.update(check="hook.py", tried=dict(kind="stop", command=["python3", "hook.py"], input=OPERATION, commit=sha,
                                         before=before))
    write(repo, r)
    return r


def fix(repo, test_name="test_guard", green_before=False):
    (repo / "part.py").write_text(f"safe = {green_before!r}\n")
    before = commit(repo)
    (repo / "part.py").write_text("safe = True\n")
    (repo / "test_guard.py").write_text(
        f"def test_guard():\n    from part import safe\n    assert safe\n    print({marker()!r})\n")
    sha = commit(repo)
    r = record()
    r.update(check="test_guard.py", tried=dict(kind="fix", command=["python3", "-m", "pytest", "-q", "-s",
                          "test_guard.py::" + test_name], commit=sha, before=before))
    write(repo, r)
    return r


@pytest.mark.parametrize("code", [0, 2])
def test_stop_uses_stdin_and_marker_not_exit_code(repo, code):
    stop(repo, code=code)
    p = trial(repo)
    assert p.returncode == 0, p.stderr
    r = read(repo)[0]
    assert r["status"] == "enforced"
    assert r["prevented"] == dict(exit_code=code, output=marker() + "\n", before=[])
    # The runner must never print the proof itself.
    assert marker() not in p.stdout + p.stderr
    assert validate(repo).returncode == 0


def test_recorded_pending_trial_and_missing_check_are_valid(repo):
    r = stop(repo)
    r["check"] = "missing.py"
    r["tried"]["command"][1] = r["check"]
    write(repo, r)
    assert validate(repo).returncode == 0


@pytest.mark.parametrize("change", ["argv", "whole-file", "extra-args", "missing-test"])
def test_commands_cannot_bypass_mechanism_or_select_whole_file(repo, change):
    r = fix(repo)
    if change == "argv":
        r["tried"]["command"] = ["python3", "-c", f"print({marker()!r})"]
    elif change == "whole-file":
        r["tried"]["command"][-1] = r["check"]
    elif change == "extra-args":
        r["tried"]["command"].append("test_guard.py::test_guard")
    else:
        r["tried"]["command"][-1] = "test_guard.py::test_absent"
    write(repo, r)
    p = trial(repo)
    assert p.returncode != 0 and "failure trial refused:" in p.stderr, p.stderr
    assert "prevented" not in read(repo)[0]


def test_stop_command_cannot_just_print_proof(repo):
    r = stop(repo)
    r["tried"]["command"] = ["python3", "-c", f"print({marker()!r})"]
    write(repo, r)
    p = trial(repo)
    assert p.returncode != 0 and "stop command" in p.stderr, p.stderr


def test_marker_embedded_in_longer_line_is_not_proof(repo):
    stop(repo, "prefix " + marker())
    p = trial(repo)
    assert p.returncode != 0 and "marker" in p.stderr, p.stderr
    assert read(repo)[0]["status"] == "recorded"


def test_fix_proves_same_test_red_before_green_after_in_clean_checkouts(repo):
    fix(repo)
    # The working tree cannot supply either half of the historical proof.
    (repo / "part.py").write_text("raise RuntimeError('dirty')\n")
    assert trial(repo).returncode == 0
    r = read(repo)[0]
    assert r["prevented"]["exit_code"] == 0
    assert r["prevented"]["before"]["exit_code"] != 0
    assert marker() not in r["prevented"]["before"]["output"].splitlines()
    (repo / "part.py").write_text("safe = True\n")
    assert validate(repo).returncode == 0


def test_fix_already_green_before_is_refused(repo):
    fix(repo, green_before=True)
    p = trial(repo)
    assert p.returncode != 0 and "before trial" in p.stderr, p.stderr


@pytest.mark.parametrize("relation", ["same", "descendant", "unrelated"])
def test_fix_before_must_be_a_strict_ancestor(repo, relation):
    r = fix(repo)
    after = r["tried"]["commit"]
    if relation == "same":
        r["tried"]["before"] = after
    elif relation == "descendant":
        (repo / "later").write_text("later")
        r["tried"]["before"] = commit(repo)
    else:
        git(repo, "checkout", "--orphan", "other")
        (repo / "other").write_text("other")
        r["tried"]["before"] = commit(repo)
        git(repo, "checkout", "--detach", after)
    write(repo, r)
    p = trial(repo)
    assert p.returncode != 0 and "strict ancestor" in p.stderr, p.stderr


@pytest.mark.parametrize("node,accepted", [("test_guard", False), ("test_guard[one]", True), ("TestGuard::test_safe", True)])
def test_fix_selects_one_collected_item_including_class_and_parameter(repo, node, accepted):
    r = fix(repo)
    (repo / "test_guard.py").write_text(
        "import pytest\nfrom part import safe\n"
        "@pytest.mark.parametrize('value', ['one', 'two'])\n"
        f"def test_guard(value):\n    assert safe\n    print({marker()!r})\n"
        f"class TestGuard:\n    def test_safe(self):\n        assert safe\n        print({marker()!r})\n")
    r["tried"]["commit"] = commit(repo)
    r["tried"]["command"][-1] = "test_guard.py::" + node
    write(repo, r)
    p = trial(repo)
    assert (p.returncode == 0) == accepted, p.stderr
    if not accepted:
        assert "exactly one test item" in p.stderr


def test_staged_handwritten_prevented_requires_successful_retrial(repo):
    r = stop(repo)
    r["tried"]["input"] = "harmless"
    r.update(status="enforced", prevented=dict(exit_code=0, output=marker() + "\n", before=[]))
    write(repo, r)
    git(repo, "add", REL)
    # A valid working copy must not hide a forged staged proof.
    write(repo, record())
    p = validate(repo)
    assert p.returncode != 0
    assert "trial" in p.stderr.lower()


def test_staged_retrial_compares_exit_codes_and_marker_presence(repo):
    stop(repo)
    assert trial(repo).returncode == 0
    r = read(repo)[0]
    r["prevented"]["exit_code"] = 9
    write(repo, r)
    git(repo, "add", REL)
    p = validate(repo)
    assert p.returncode != 0 and "trial" in p.stderr, p.stderr


def test_lost_stopping_logic_requires_demotion_but_allows_removal(repo):
    r = stop(repo)
    assert trial(repo).returncode == 0
    commit(repo)
    (repo / "hook.py").write_text(f"# {ID}\n")
    p = validate(repo)
    assert p.returncode != 0
    assert ID in p.stderr and "hook.py" in p.stderr and "reproduce" in p.stderr
    r = read(repo)[0]
    r["status"] = "recorded"
    del r["prevented"]
    (repo / "hook.py").unlink()
    write(repo, r)
    git(repo, "add", "-A")
    assert validate(repo).returncode == 0


@pytest.mark.parametrize("field", ["premise", "source", "broke", "decision", "provenance", "id", "delete", "delete-directory"])
def test_staged_change_keeps_original_fields_and_records(repo, field):
    r = record()
    if field == "delete-directory":
        (repo / REL).unlink()
        (repo / REL).parent.rmdir()
        (repo / "docs").rmdir()
    elif field == "delete":
        write(repo)
    else:
        r[field] = "f-ah-20261103-000002" if field == "id" else "changed"
        write(repo, r)
    git(repo, "add", "-A")
    p = validate(repo)
    assert p.returncode != 0 and ("cannot be changed or removed" in p.stderr or
                                "cannot be deleted" in p.stderr), p.stderr


def test_union_merges_three_parallel_appenders_and_rejects_same_id_edits(repo):
    (repo / ".gitattributes").write_text((ROOT / ".gitattributes").read_text())
    base = commit(repo)
    branches = []
    for n in range(2, 5):
        git(repo, "checkout", "-qB", f"lane-{n}", base)
        write(repo, record(), record(f"f-ah-20261103-00000{n}"))
        branches.append(commit(repo))
    git(repo, "checkout", "-qB", "merged", branches[0])
    for sha in branches[1:]:
        tree = git(repo, "merge-tree", "--write-tree", "HEAD", sha)
        rows = git(repo, "show", f"{tree}:{REL}").splitlines()
        assert len(rows) == len({json.loads(line)["id"] for line in rows})
        git(repo, "merge", "-q", "--no-edit", sha)
    assert len(read(repo)) == 4
    # Both sides change the same record's allowed metadata.
    base = git(repo, "rev-parse", "HEAD")
    for branch, check in [("edit-a", "a.py"), ("edit-b", "b.py")]:
        git(repo, "checkout", "-qB", branch, base)
        rows = read(repo)
        rows[0]["check"] = check
        write(repo, *rows)
        commit(repo)
    tree = git(repo, "merge-tree", "--write-tree", "edit-a", "edit-b")
    git(repo, "read-tree", "--reset", "-u", tree)
    assert validate(repo).returncode != 0
    assert "reused" in validate(repo).stderr


def body():
    return """- premise: the operation is stopped
- source: UNKNOWN
- broke: the operation went through
- decision: UNKNOWN
- provenance: date=2026-11-03; actor=test; model=test
"""


def filer(repo, text=None):
    return run(repo, sys.executable, str(ROOT / "scripts/new_decision.py"), "failure",
               "--prefix", "f-ah-", input=body() if text is None else text)


def prepare_filer(repo):
    (repo / "docs/decisions/units").mkdir(parents=True)
    (repo / "docs/decisions/relations").mkdir()


def test_filing_during_trial_and_two_parallel_filings_keep_every_change(repo):
    prepare_filer(repo)
    ready = repo.parent / "trial-running"
    before = hook_config(repo)
    (repo / "hook.py").write_text(
        f"import time, sys\nfrom pathlib import Path\nassert sys.stdin.read() == {OPERATION!r}\n"
        f"Path({str(ready)!r}).touch()\ntime.sleep(1)\nprint({marker()!r})\n")
    r = record()
    r.update(check="hook.py", tried=dict(kind="stop", command=["python3", "hook.py"], input=OPERATION,
                                         commit=commit(repo), before=before))
    write(repo, r)
    with subprocess.Popen([sys.executable, str(ROOT / "scripts/try_failure.py"), ID], cwd=repo,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as p:
        deadline = time.monotonic() + 10
        while not ready.exists() and p.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert ready.exists(), "trial never reached the mechanism"
        a = subprocess.Popen([sys.executable, str(ROOT / "scripts/new_decision.py"), "failure", "--prefix", "f-ah-"],
                             cwd=repo, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        b = subprocess.Popen([sys.executable, str(ROOT / "scripts/new_decision.py"), "failure", "--prefix", "f-ah-"],
                             cwd=repo, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for job in (a, b):
            job.stdin.write(body())
            job.stdin.close()
            job.stdin = None
        aout = a.communicate(timeout=30)
        bout = b.communicate(timeout=30)
        out = p.communicate(timeout=30)
        assert p.returncode == a.returncode == b.returncode == 0, (out, aout, bout)
    rows = read(repo)
    assert len(rows) == len({r["id"] for r in rows}) == 3
    assert rows[0]["status"] == "enforced"
    assert all("observed=" in r["provenance"] and "git=" in r["provenance"] for r in rows)


def test_defective_filing_costs_no_id_and_legacy_repository_stays_markdown(repo):
    prepare_filer(repo)
    before = git(repo, "status", "--porcelain")
    assert filer(repo, "- premise: incomplete\n").returncode != 0
    assert git(repo, "status", "--porcelain") == before
    assert not (repo / ".git/decision-ids").exists()
    (repo / REL).unlink()
    p = filer(repo)
    assert p.returncode == 0, p.stderr
    assert Path(p.stdout.strip()).suffix == ".md"
    assert not (repo / REL).exists()
    assert validate(repo).returncode == 0


def test_collection_preserves_markdown_identity_across_migration(repo, tmp_path):
    spec = importlib.util.spec_from_file_location("failures_json_collect", ROOT / "skills/leak-check/scripts/collect.py")
    collect = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(collect)
    (repo / REL).unlink()
    r = record()
    md = repo / f"docs/failures/{ID}.md"
    md.write_text(f"# {ID}\n\n" + "".join(f"- {k}: {r[k]}\n" for k in form.FIELDS))
    commit(repo)
    hub = tmp_path / "hub"
    (hub / "docs/failures").mkdir(parents=True)
    scanner = tmp_path / "scanner.sh"
    scanner.write_text("#!/bin/sh\nexit 0\n")
    args = [sys.executable, str(ROOT / "skills/leak-check/scripts/collect.py"), "--hub", str(hub),
            "collect", "--repos", str(repo), "--scanner", str(scanner)]
    assert run(repo, *args).returncode == 0
    log = hub / "docs/failures/collected.jsonl"
    original = log.read_bytes()
    md.unlink()
    write(repo, r)
    commit(repo)
    p = run(repo, *args)
    assert p.returncode == 0, p.stdout + p.stderr
    assert log.read_bytes() == original
    # A fresh hub still receives the structured record's original fields.
    log.unlink()
    assert run(repo, *args).returncode == 0
    assert json.loads(log.read_text())["fields"] == {k: r[k] for k in collect.FIELDS}


def test_markdown_repository_collects_a_new_byte_revision_again(repo, tmp_path):
    # Field identity bridges only a change of storage; markdown repositories
    # keep (repository, id, sha256) reconciliation.
    (repo / REL).unlink()
    r = record()
    md = repo / f"docs/failures/{ID}.md"
    md.write_text(f"# {ID}\n\n" + "".join(f"- {k}: {r[k]}\n" for k in form.FIELDS))
    commit(repo)
    hub = tmp_path / "hub"
    (hub / "docs/failures").mkdir(parents=True)
    scanner = tmp_path / "scanner.sh"
    scanner.write_text("#!/bin/sh\nexit 0\n")
    args = [sys.executable, str(ROOT / "skills/leak-check/scripts/collect.py"), "--hub", str(hub),
            "collect", "--repos", str(repo), "--scanner", str(scanner)]
    assert run(repo, *args).returncode == 0
    md.write_text(md.read_text() + "\n")
    commit(repo)
    p = run(repo, *args)
    assert p.returncode == 0, p.stdout + p.stderr
    log = [json.loads(line) for line in (hub / "docs/failures/collected.jsonl").read_text().splitlines()]
    assert len({e["sha256"] for e in log if e["state"] == "collected"}) == 2


def test_migrated_rescan_follows_a_withheld_verdict_after_collection(repo, tmp_path):
    # Without the markdown blob in history, the field bridge must still take
    # the latest verdict, so a reverted policy rescans a withheld record.
    (repo / REL).unlink()
    r = record()
    md = repo / f"docs/failures/{ID}.md"
    md.write_text(f"# {ID}\n\n" + "".join(f"- {k}: {r[k]}\n" for k in form.FIELDS) + "\n")
    commit(repo)
    hub = tmp_path / "hub"
    (hub / "docs/failures").mkdir(parents=True)
    scanner = tmp_path / "scanner.sh"
    passing = "#!/bin/sh\nexit 0\n"
    scanner.write_text(passing)
    args = [sys.executable, str(ROOT / "skills/leak-check/scripts/collect.py"), "--hub", str(hub),
            "collect", "--repos", str(repo), "--scanner", str(scanner), "--rescan"]
    assert run(repo, *args).returncode == 0
    scanner.write_text("#!/bin/sh\necho '[DENY] x'\nexit 1\n")
    assert run(repo, *args).returncode == 1
    md.unlink()
    write(repo, r)
    git(repo, "checkout", "-q", "--orphan", "migrated")
    commit(repo)
    scanner.write_text(passing)
    p = run(repo, *args)
    assert p.returncode == 0, p.stdout + p.stderr
    log = [json.loads(line) for line in (hub / "docs/failures/collected.jsonl").read_text().splitlines()]
    assert [e["state"] for e in log] == ["collected", "withheld", "collected"]


def test_main_and_two_worktrees_allocate_distinct_ids(repo, tmp_path):
    prepare_filer(repo)
    # Empty ledger directories do not survive checkout; pass their location
    # explicitly in each worktree by creating the same empty fixture there.
    trees = [repo]
    for name in ("lane-one", "lane-two"):
        tree = tmp_path / name
        git(repo, "worktree", "add", "-qb", name, str(tree))
        prepare_filer(tree)
        trees.append(tree)
    jobs = [subprocess.Popen([sys.executable, str(ROOT / "scripts/new_decision.py"), "failure", "--prefix", "f-ah-"],
                             cwd=tree, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for tree in trees]
    for job in jobs:
        job.stdin.write(body())
        job.stdin.close()
        job.stdin = None
    for job in jobs:
        out = job.communicate(timeout=30)
        assert job.returncode == 0, out
    ids = [read(tree)[-1]["id"] for tree in trees]
    assert len(set(ids)) == 3
    assert all(read(tree)[-1]["status"] == "recorded" for tree in trees)


def test_policy_and_staged_guard_allow_only_lossless_markdown_migration(repo):
    import repo_policy
    (repo / REL).unlink()
    r = record()
    md = repo / f"docs/failures/{ID}.md"
    md.write_text(f"# {ID}\n\n" + "".join(f"- {k}: {r[k]}\n" for k in form.FIELDS))
    before = commit(repo)
    md.unlink()
    write(repo, r)
    git(repo, "add", "-A")
    assert validate(repo).returncode == 0
    tree = git(repo, "write-tree")
    repo_policy.integrity(repo, before, tree)
    repo_policy.checkers(repo, before, tree)
    r["premise"] = "rewritten observation"
    write(repo, r)
    git(repo, "add", "-A")
    assert validate(repo).returncode != 0
    with pytest.raises(repo_policy.PolicyError, match="cannot be changed or removed"):
        repo_policy.integrity(repo, before, git(repo, "write-tree"))


def test_policy_preserves_historical_trial_commits_and_checks_staged_mechanism(repo):
    import repo_policy
    before = git(repo, "rev-parse", "HEAD")
    stop(repo)
    assert trial(repo).returncode == 0
    git(repo, "add", "-A")
    repo_policy.checkers(repo, before, git(repo, "write-tree"))
    # Keep the disk safe while staging a mechanism stripped of its logic.
    safe = (repo / "hook.py").read_text()
    (repo / "hook.py").write_text(f"# {ID}\n")
    git(repo, "add", "hook.py")
    (repo / "hook.py").write_text(safe)
    with pytest.raises(repo_policy.PolicyError, match="may reproduce"):
        repo_policy.checkers(repo, before, git(repo, "write-tree"))


@pytest.mark.parametrize("change", ["status", "unknown-field", "boolean-code", "proof-marker", "stop-extra-field"])
def test_validator_refuses_malformed_status_or_proof(repo, change):
    stop(repo)
    assert trial(repo).returncode == 0
    r = read(repo)[0]
    if change == "status":
        r["status"] = "resolved"
    elif change == "unknown-field":
        r["lesson"] = "unwanted"
    elif change == "boolean-code":
        r["prevented"]["exit_code"] = True
    elif change == "proof-marker":
        r["prevented"]["output"] = "prefix " + marker()
    else:
        r["tried"]["free_text"] = "unwanted"
    write(repo, r)
    p = validate(repo)
    assert p.returncode != 0 and ID in p.stderr


@pytest.mark.parametrize("change", ["missing-id", "untracked", "missing-file"])
def test_enforced_check_must_still_exist_be_tracked_and_name_failure(repo, change):
    stop(repo)
    assert trial(repo).returncode == 0
    commit(repo)
    if change == "missing-id":
        (repo / "hook.py").write_text("# mechanism no longer names its failure\n")
    elif change == "untracked":
        git(repo, "rm", "--cached", "hook.py")
    else:
        (repo / "hook.py").unlink()
    p = validate(repo)
    assert p.returncode != 0 and "may reproduce" in p.stderr


@pytest.mark.parametrize("separator", ["\r", "\x0c", "\x1c", " "])
def test_marker_after_a_non_newline_separator_is_inside_a_longer_line(separator):
    # Only "\n" (optionally after "\r") ends a line of the run's output.
    assert not form.has_marker("noise" + separator + marker() + "\n", ID)
    assert form.has_marker("noise\r\n" + marker() + "\r\n", ID)


def test_staged_tried_change_under_kept_prevented_is_retried(repo):
    r = fix(repo)
    assert trial(repo).returncode == 0
    commit(repo)
    green = r["tried"]["commit"]
    (repo / "later").write_text("later\n")
    later = commit(repo)
    r = read(repo)[0]
    # The kept proof is now claimed for a trial whose `before` is already green.
    r["tried"]["before"], r["tried"]["commit"] = green, later
    write(repo, r)
    git(repo, "add", REL)
    p = validate(repo)
    assert p.returncode != 0 and "staged prevented trial refused" in p.stderr, p.stderr


def test_marker_after_a_lone_carriage_return_in_a_trial_is_not_proof(repo):
    # Text-mode capture would turn the lone "\r" into a line end.
    stop(repo, "noise\r" + marker())
    p = trial(repo)
    assert p.returncode != 0 and "marker" in p.stderr, p.stderr
    assert read(repo)[0]["status"] == "recorded"


def test_policy_with_failures_json_still_judges_a_deleted_decision_ledger(repo):
    import repo_policy
    unit = "docs/decisions/units/d-ah-20261028-172119.md"
    (repo / unit).parent.mkdir(parents=True)
    (repo / unit).write_text((ROOT / unit).read_text())
    (repo / "docs/decisions/relations").mkdir(parents=True)
    (repo / "docs/decisions/relations/README.md").write_text("Relations\n")
    before = commit(repo)
    git(repo, "rm", "-rq", "docs/decisions")
    with pytest.raises(repo_policy.PolicyError, match="governance_gate"):
        repo_policy.checkers(repo, before, git(repo, "write-tree"))


def test_single_item_fix_is_accepted_when_the_repository_adds_quiet(repo):
    # Finished 3 counts collected items; addopts=-q silences pytest's count line.
    r = fix(repo)
    (repo / "pytest.ini").write_text("[pytest]\naddopts = -q\n")
    r["tried"]["commit"] = commit(repo)
    write(repo, r)
    p = trial(repo)
    assert p.returncode == 0, p.stderr


def test_staged_markdown_deletion_beside_unchanged_json_needs_its_record(repo):
    other = "f-ah-20261103-000002"
    r = record(other)
    md = repo / f"docs/failures/{other}.md"
    md.write_text(f"# {other}\n\n" + "".join(f"- {k}: {r[k]}\n" for k in form.FIELDS))
    commit(repo)
    md.unlink()
    git(repo, "add", "-A")
    refused = validate(repo)
    assert refused.returncode != 0 and "cannot be changed or removed" in refused.stdout + refused.stderr
    git(repo, "reset", "-q", "--hard")
    write(repo, record(), r)
    commit(repo)
    md.unlink()
    git(repo, "add", "-A")
    assert validate(repo).returncode == 0


def test_trial_rewrite_keeps_the_tracked_file_mode(repo):
    path = repo / "docs/failures/failures.jsonl"
    stop(repo)
    path.chmod(0o644)
    assert trial(repo).returncode == 0
    assert read(repo)[0]["status"] == "enforced"
    assert path.stat().st_mode & 0o777 == 0o644


def test_staged_repair_of_a_committed_reused_id_or_malformed_line_is_allowed(repo):
    other = "f-ah-20261103-000002"
    path = repo / REL
    write(repo, record(), record(other), record(other))
    path.write_text(path.read_text() + "{not json\n")
    commit(repo)
    write(repo, record(), record(other))
    git(repo, "add", "-A")
    p = validate(repo)
    assert p.returncode == 0, p.stdout + p.stderr


def test_policy_integrity_lets_a_staged_change_repair_a_committed_reused_id(repo):
    import repo_policy
    other = "f-ah-20261103-000002"
    path = repo / REL
    write(repo, record(), record(other), record(other))
    path.write_text(path.read_text() + "{not json\n")
    before = commit(repo)
    write(repo, record(), record(other))
    git(repo, "add", "-A")
    repo_policy.integrity(repo, before, git(repo, "write-tree"))
    write(repo, record(), record(other), record(other))
    git(repo, "add", "-A")
    with pytest.raises(repo_policy.PolicyError, match="reused"):
        repo_policy.integrity(repo, before, git(repo, "write-tree"))


def test_collect_reports_a_bad_json_repository_as_invalid_and_collects_the_rest(repo, tmp_path):
    # Finished 9 with Finished 8: a merge may leave two lines with one id; collect
    # reports that repository's records as invalid, as for markdown, and goes on.
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q")
    git(other, "config", "user.name", "fixture")
    git(other, "config", "user.email", "fixture@invalid")
    git(other, "config", "core.hooksPath", str(tmp_path / "no-hooks"))
    git(other, "config", "commit.gpgsign", "false")
    write(other, record("f-ah-20261103-000002"))
    commit(other)
    good = record("f-ah-20261103-000003")
    (repo / REL).write_text("".join(json.dumps(r) + "\n" for r in (record(), record(), good)) + "{not json\n")
    commit(repo)
    hub = tmp_path / "hub"
    (hub / "docs/failures").mkdir(parents=True)
    scanner = tmp_path / "scanner.sh"
    scanner.write_text("#!/bin/sh\nexit 0\n")
    p = run(repo, sys.executable, str(ROOT / "skills/leak-check/scripts/collect.py"), "--hub", str(hub),
            "collect", "--repos", f"{repo},{other}", "--scanner", str(scanner))
    assert p.returncode == 1, p.stdout + p.stderr
    assert "ERROR: invalid:" in p.stdout and "is reused" in p.stdout and "not a JSON record" in p.stdout
    log = [json.loads(line) for line in (hub / "docs/failures/collected.jsonl").read_text().splitlines()]
    assert sorted(e["id"] for e in log if e["state"] == "collected") == ["f-ah-20261103-000002", "f-ah-20261103-000003"]


def test_failure_lock_falls_back_to_msvcrt_without_fcntl(tmp_path, monkeypatch):
    # Native Windows has no fcntl; both writers must still take the lock.
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    calls = []
    fake = type(sys)("msvcrt")
    fake.LK_LOCK, fake.LK_UNLCK = 1, 0
    fake.locking = lambda descriptor, mode, size: calls.append((mode, size))
    monkeypatch.setitem(sys.modules, "fcntl", None)
    monkeypatch.setitem(sys.modules, "msvcrt", fake)
    with form.failure_lock(tmp_path):
        assert calls == [(1, 1)]
    assert calls == [(1, 1), (0, 1)]
    assert (tmp_path / ".git" / "failures-json.lock").exists()


def test_policy_judges_a_root_commit_against_an_empty_baseline(repo):
    # Finished 7: the staged guard compares with the committed baseline; a root
    # commit has none, so the source repository's own HEAD must not stand in.
    import repo_policy
    home = git(repo, "symbolic-ref", "--short", "HEAD")
    git(repo, "checkout", "-q", "--orphan", "side")
    write(repo, record("f-ah-20261103-000002"))
    side = commit(repo)
    git(repo, "checkout", "-q", home)
    repo_policy.checkers(repo, None, side)


@pytest.mark.parametrize("kind", ["stop", "fix"])
def test_trial_and_validation_run_where_the_launcher_is_not_python3(repo, tmp_path, monkeypatch, kind):
    # Finished 3 fixes the stored argv's leading `python3`; WINDOWS.md reads it
    # as `python` / `py`, so the runner must not need a python3 on PATH.
    import shutil
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    os.symlink(os.path.realpath(shutil.which("git")), bin_dir / "git")
    monkeypatch.setenv("PATH", str(bin_dir))
    (stop if kind == "stop" else fix)(repo)
    p = trial(repo)
    assert p.returncode == 0, p.stderr
    assert read(repo)[0]["status"] == "enforced"
    v = validate(repo)
    assert v.returncode == 0, v.stdout + v.stderr


def test_collect_hands_the_hub_json_fields_verbatim(repo, tmp_path):
    # Finished 9: collect reads committed records from failures.jsonl; a blank
    # line or indentation inside a field must not be folded through markdown.
    r = record()
    r.update(premise="first\n\nsecond", broke="line one\n    indented two")
    write(repo, r)
    commit(repo)
    hub = tmp_path / "hub"
    (hub / "docs/failures").mkdir(parents=True)
    scanner = tmp_path / "scanner.sh"
    scanner.write_text("#!/bin/sh\nexit 0\n")
    p = run(repo, sys.executable, str(ROOT / "skills/leak-check/scripts/collect.py"), "--hub", str(hub),
            "collect", "--repos", str(repo), "--scanner", str(scanner))
    assert p.returncode == 0, p.stdout + p.stderr
    fields = json.loads((hub / "docs/failures/collected.jsonl").read_text())["fields"]
    assert (fields["premise"], fields["broke"]) == (r["premise"], r["broke"])


# --- failure-auto-resolve (t-ah-20261029-161110) ---

LINKS = "docs/failures/relations.jsonl"
OTHER = "f-ah-20261103-000002"


def link(subject=OTHER, object_=ID, type_="same-failure"):
    return dict(subject=subject, type=type_, object=object_, provenance="date=2026-11-09; actor=test")


def write_links(repo, *links):
    (repo / LINKS).write_text("".join(json.dumps(x) + "\n" for x in links))


@pytest.mark.parametrize("bad", ["absent", "type"])
def test_links_refuse_an_absent_id_and_any_other_type(repo, bad):
    write(repo, record(), record(OTHER))
    write_links(repo, link(subject="f-ah-20261103-000009") if bad == "absent" else link(type_="supersedes"))
    p = validate(repo)
    assert p.returncode != 0
    assert ("absent from" if bad == "absent" else "is not same-failure") in p.stderr, p.stderr


@pytest.mark.parametrize("change", ["rewrite", "remove", "append"])
def test_staged_change_cannot_rewrite_or_remove_a_committed_link(repo, change):
    third = "f-ah-20261103-000003"
    write(repo, record(), record(OTHER), record(third))
    write_links(repo, link())
    commit(repo)
    if change == "rewrite":
        write_links(repo, link(subject=third))
    elif change == "remove":
        (repo / LINKS).write_text("")
    else:
        write_links(repo, link(), link(subject=third))
    git(repo, "add", LINKS)
    p = validate(repo)
    if change == "append":
        assert p.returncode == 0, p.stderr
    else:
        assert p.returncode != 0 and "committed failure link" in p.stderr, p.stderr


def test_one_trial_resolves_every_record_linked_as_the_same_failure(repo):
    r = stop(repo)
    write(repo, r, record(OTHER))
    write_links(repo, link())
    p = trial(repo)
    assert p.returncode == 0, p.stderr
    first, second = read(repo)
    assert first["status"] == second["status"] == "enforced"
    assert second["prevented"] == first["prevented"] and second["tried"] == first["tried"]
    v = validate(repo)
    assert v.returncode == 0, v.stderr
    # Without the link, the member's proof names another failure.
    (repo / LINKS).write_text("")
    assert validate(repo).returncode != 0


HOOKS_TOML = """version = 1

[[hooks]]
id = "unrelated"
script = "unrelated.py"
claude_events = ["PreToolUse"]

[hooks.matchers]
PreToolUse = "Bash"
"""


@pytest.mark.parametrize("earlier", [0, 2])
def test_stop_counts_only_when_every_earlier_hook_lets_the_operation_through(repo, earlier):
    (repo / "unrelated.py").write_text(f"import sys\nsys.stdin.read()\nsys.exit({earlier})\n")
    before = hook_config(repo, HOOKS_TOML)
    (repo / "hook.py").write_text(f"import sys\nsys.stdin.read()\nprint({marker()!r})\nsys.exit(2)\n")
    r = record()
    r.update(check="hook.py", tried=dict(kind="stop", command=["python3", "hook.py"], input=OPERATION,
                                         commit=commit(repo), before=before))
    write(repo, r)
    p = trial(repo)
    if earlier == 2:
        assert p.returncode != 0 and "stopped the operation at tried.before" in p.stderr, p.stderr
        assert read(repo)[0]["status"] == "recorded"
    else:
        assert p.returncode == 0, p.stderr
        proof = read(repo)[0]["prevented"]
        assert proof["before"] == [dict(hook="unrelated", exit_code=0, output="")]
        assert validate(repo).returncode == 0


def load_collect():
    spec = importlib.util.spec_from_file_location("collect", ROOT / "skills/leak-check/scripts/collect.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_candidate_groups_join_links_and_premise_shape_around_a_recorded_record():
    collect = load_collect()
    rows = [dict(record("f-ah-20261103-00000%d" % n), premise=p, status=s) for n, p, s in [
        (1, "the controller keeps running rounds for lane `a` without the session", "enforced"),
        (2, "the controller keeps running rounds for lane `b` without the session", "recorded"),
        (3, "a quoted heredoc reaches the shell unchanged", "recorded"),
        (4, "codex resume runs in the opened directory", "recorded"),
        (5, "unrelated enforced premise about timeouts", "enforced")]]
    found = collect.candidate_groups(rows, [link("f-ah-20261103-000003", "f-ah-20261103-000004")])
    assert found == [["f-ah-20261103-000001", "f-ah-20261103-000002"],
                     ["f-ah-20261103-000003", "f-ah-20261103-000004"]]


def test_controller_starts_one_worker_per_group_and_at_most_two(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "harness/farm"))
    import controller as C
    root = tmp_path / "hub"
    (root / "docs/failures").mkdir(parents=True)
    (root / "docs").joinpath("TODO.jsonl").write_text("")
    (root / "docs/failures/failures.jsonl").write_text("".join(
        json.dumps(dict(record("f-ah-20261103-00000%d" % n), premise=w)) + "\n"
        for n, w in enumerate(["the resume runs in its directory", "a heredoc reaches the shell",
                               "timeouts stop the probe"], 1)))
    for c in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x", "--no-verify"]):
        subprocess.run(["git", *c], cwd=root, check=True)
    admitted = []
    monkeypatch.setattr(C.V, "admit", lambda root, path, **kw: admitted.append(path) or dict(id=path))
    monkeypatch.setattr(C.V, "release", lambda root, identity: None)
    C.Controller(root).failure_workers()
    assert admitted == ["docs/specs/failure-group-f-ah-20261103-000001.md",
                        "docs/specs/failure-group-f-ah-20261103-000002.md"]
    text = (root / admitted[0]).read_text()
    assert "`f-ah-20261103-000001`" in text and "`f-ah-20261103-000002`" not in text
