import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/workers/scripts", "harness/farm", "tests")]
import cleanup as worker_cleanup
import codex_client
import investigate
import row_material
from test_supervisor import S, session
from test_supervisor import engine as engine  # pytest discovers the imported fixture by name.
from git_fixtures import configure, reached_without_mark, unmarked


@pytest.fixture(autouse=True)
def without_mark(monkeypatch):
    # investigate.py and row_material.py remove the mark as they start.
    reached_without_mark(monkeypatch)


def commit_all(repo):
    """Make REPO a repository whose HEAD holds its files."""
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    subprocess.run(["git", "-C", str(repo), "add", "-A", "--", "."], check=True, env=unmarked())
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "Initial", "--allow-empty"], check=True, env=unmarked())
    configure(repo)


def test_row_cleanup_removes_interrupted_codex_review(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    investigation = repo / "_dev/explore/example"
    investigation.mkdir(parents=True)
    (investigation / "status.json").write_text('{"idea_row": "test-row"}')
    scratch = tmp_path / "external"
    scratch.mkdir()
    observed = tmp_path / "review-paths.json"
    commit_all(repo)

    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import json
import os
from pathlib import Path
import sys

sys.path[:0] = ["scripts", "harness/workers/scripts"]
import codex_client
import investigate

def interrupted(argv, *, cwd, env, timeout, input):
    transcript = Path(env["CODEX_HOME"]) / "session.jsonl"
    transcript.write_bytes(input)
    Path(sys.argv[2]).write_text(json.dumps([cwd, str(transcript)]))
    os._exit(0)  # The stopped review cannot run its context managers' cleanup.

codex_client.check_version = lambda bin: None
codex_client._subprocess_runner = interrupted
investigate.providers.committed_choice = lambda role, root=None: {
    "provider": "codex", "model": "gpt-5.6-sol", "effort": "high"}
investigate.providers.require_offered = lambda *args, **kwargs: None
investigation = Path(sys.argv[1])
investigate.selected_main = lambda root: "HEAD"
investigate.bare_check(investigation, "docs/specs/example.md", b"## Scope\\n")
""",
            str(investigation),
            str(observed),
        ],
        cwd=ROOT,
        env=dict(os.environ, TMPDIR=str(scratch)),
        check=True,
        timeout=30,
    )
    work, transcript = map(Path, json.loads(observed.read_text()))
    assert work.is_dir()
    assert transcript.is_file()

    cleanup = row_material.Removal(repo, "test-row")
    monkeypatch.setattr(cleanup, "held", lambda path: None)
    cleanup.investigation_material(investigation)

    assert not investigation.exists()
    assert not work.exists(), "row cleanup left the Codex working directory"
    assert not transcript.exists()


def test_codex_review_omits_checkout_skills_with_project_tmpdir(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    skill = repo / ".agents/skills/test-skill"
    skill.mkdir(parents=True)
    marker = "SYNTHETIC_PROJECT_SKILL_MARKER"
    (skill / "SKILL.md").write_text(
        f"---\nname: test-skill\ndescription: {marker}\n---\nTest.\n"
    )
    (repo / "docs/specs").mkdir(parents=True)
    (repo / "docs/specs/earlier.md").write_text("# earlier\n")
    commit_all(repo)
    local_tmp = repo / "tmp"
    local_tmp.mkdir()
    monkeypatch.setattr(investigate.tempfile, "tempdir", str(local_tmp))
    owner = tmp_path / "owner-codex"
    owner.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(owner))
    investigation = repo / "_dev/explore/example"
    investigation.mkdir(parents=True)
    (investigation / "status.json").write_text("{}")

    def review(argv, *, cwd, env, timeout, input):
        assert sorted(path.relative_to(cwd).as_posix() for path in Path(cwd).rglob("*")) == [
            "adopted", "adopted/earlier.md", "drafts"]
        prompt = subprocess.check_output(
            [argv[0], "-c", "project_doc_max_bytes=0", "--disable", "plugins",
             "--disable", "apps", "debug", "prompt-input", input.decode()],
            cwd=cwd, env=env, text=True, timeout=30,
        )
        assert marker not in prompt, "Codex added a checkout skill to the prompt"
        Path(argv[argv.index("-o") + 1]).write_text('{"findings": [], "checked": []}')
        events = [{"type": "thread.started", "thread_id": "test-review"}, {"type": "turn.completed"}]
        return 0, "\n".join(map(json.dumps, events)), ""

    monkeypatch.setattr(codex_client, "_subprocess_runner", review)
    monkeypatch.setattr(investigate.providers, "committed_choice", lambda role, root=None: {
        "provider": "codex", "model": "gpt-5.6-sol", "effort": "high"})
    monkeypatch.setattr(investigate.providers, "require_offered", lambda *args, **kwargs: None)
    monkeypatch.setattr(investigate, "selected_main", lambda root: "HEAD")
    record, _ = investigate.bare_check(investigation, "docs/specs/example.md", b"## Scope\n")
    assert record["state"] == "completed", record


def test_row_cleanup_prunes_unused_investigation_files_and_retries_held_codex_scratch(
    tmp_path, monkeypatch
):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "commit", "-qm", "Initial", "--allow-empty"],
        check=True, env=unmarked())
    branch = "investigate/example"
    worktree = tmp_path / "worktree"
    subprocess.run(
        ["git", "-C", str(repo), "worktree", "add", "-qb", branch, str(worktree)], check=True, env=unmarked())

    row = "test-row"
    investigation = repo / "_dev/explore/example"
    investigation.mkdir(parents=True)
    status = investigation / "status.json"
    status.write_text(json.dumps({"idea_row": row, "worktree": str(worktree), "branch": branch}))
    scratch, unused_scratch = tmp_path / "held-scratch", tmp_path / "unused-scratch"
    scratch.mkdir()
    unused_scratch.mkdir()
    transcript = scratch / "transcript.jsonl"
    transcript.write_text("Review transcript")
    index = investigation / "bare-codex-scratch.txt"
    index.write_text(f"{scratch}\n{unused_scratch}\n")
    nested = investigation / "logs"
    nested.mkdir()
    held_log = nested / "active.log"
    held_log.write_text("Live log")
    held_report = investigation / "report.md"
    held_report.write_text("Live report")
    disposable = [
        investigation / "bare-brief.md",
        investigation / "bare-history.json",
        investigation / "bare-findings.json",
        nested / "old.log",
    ]
    for path in disposable:
        path.write_text("Unused investigation material")

    open_paths = [transcript, held_log, held_report]
    monkeypatch.setattr(row_material, "open_files",
                        lambda: [(12345, str(path.resolve())) for path in open_paths])
    monkeypatch.setattr(row_material, "process_table", lambda: {})
    monkeypatch.setattr(row_material, "row_status", lambda main, row_id: "done")

    cleanup = row_material.Removal(repo, row).run()

    assert not worktree.exists()
    assert subprocess.run(
        ["git", "-C", str(repo), "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], env=unmarked()).returncode == 1
    assert all(path.exists() for path in (status, index, transcript, held_log, held_report))
    assert not unused_scratch.exists()
    assert not any(path.exists() for path in disposable), "cleanup left unused investigation files"
    assert {str(scratch), str(held_log), str(held_report)} <= {item["path"] for item in cleanup.kept}
    assert (repo / row_material.LEFTOVER / f"{row}.json").is_file()

    open_paths.clear()
    retried, = row_material.retry(repo)
    assert not retried.kept
    assert not scratch.exists()
    assert not investigation.exists()
    assert not (repo / row_material.LEFTOVER / f"{row}.json").exists()


@pytest.mark.parametrize("hold_scratch_through_first_retry", [False, True])
def test_row_cleanup_retries_tab_closure_for_investigation_with_codex_scratch(
    tmp_path, monkeypatch, hold_scratch_through_first_retry
):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)
    row = "test-row"
    investigation = repo / "_dev/explore/example"
    workers = investigation / "herdr"
    workers.mkdir(parents=True)
    ledger = workers / "ledger.json"
    ledger.write_text('{"created": [{"attempt_id": "test-worker"}]}')
    status = investigation / "status.json"
    status.write_text(json.dumps({"idea_row": row}))
    unused = [investigation / "bare-history.json", workers / "unused.log"]
    for path in unused:
        path.write_text("Unused")
    scratch = tmp_path / "codex-scratch"
    scratch.mkdir()
    (investigation / row_material.BARE_CODEX_SCRATCH).write_text(f"{scratch}\n")
    held_paths = [(12345, str(scratch.resolve()))]
    closure_attempts = []
    dropped_ids = []
    run = subprocess.run

    def simulate_tab_closure(argv, *args, **kwargs):
        if argv[1:2] == [str(row_material.HERDR_OPS / "cleanup.py")]:
            closure_attempts.append(Path(argv[argv.index("--created-file") + 1]).read_text())
            failed = len(closure_attempts) < 3
            stdout = "tab still live" if failed else '{"result": {"refused_self": []}}'
            return subprocess.CompletedProcess(argv, int(failed), stdout, "")
        return run(argv, *args, **kwargs)

    def drop_supervisor_work(removal):
        dropped_ids.extend(removal.supervisor_ids)

    monkeypatch.setattr(row_material.subprocess, "run", simulate_tab_closure)
    monkeypatch.setattr(row_material, "open_files", lambda: held_paths)
    monkeypatch.setattr(row_material, "process_table", lambda: {})
    monkeypatch.setattr(row_material, "row_status", lambda main, row_id: "done")
    monkeypatch.setattr(row_material.Removal, "drop_supervisor_work", drop_supervisor_work)

    cleanup = row_material.Removal(repo, row).run()
    assert {item["path"] for item in cleanup.kept} >= {str(ledger), str(scratch)}
    assert ledger.is_file(), "failed tab closure lost its retry ledger while Codex scratch was held"
    assert status.is_file()
    assert not any(path.exists() for path in unused)

    if not hold_scratch_through_first_retry:
        held_paths.clear()
    retried, = row_material.retry(repo)
    assert len(closure_attempts) == 2
    assert str(ledger) in {item["path"] for item in retried.kept}
    assert ledger.is_file(), "failed tab closure lost its retry ledger on the next pass"
    assert status.is_file()
    assert scratch.exists() == hold_scratch_through_first_retry

    held_paths.clear()
    retried, = row_material.retry(repo)
    assert len(closure_attempts) == 3
    assert len(set(closure_attempts)) == 1
    assert "test-worker" in dropped_ids
    assert not retried.kept
    assert not scratch.exists()
    assert not investigation.exists()
    assert not (repo / row_material.LEFTOVER / f"{row}.json").exists()


@pytest.mark.parametrize("release_scratch_first", [True, False])
@pytest.mark.parametrize(("pending_result", "late_scratch"), [
    pytest.param("refused_self", False, id="refused_self"),
    pytest.param("predates_reboot", False, id="predates_reboot"),
    pytest.param("refused_self", True, id="refused_self_late_scratch"),
])
def test_row_cleanup_retries_investigation_until_tab_is_closed_or_absent(
    tmp_path, monkeypatch, capsys, engine, release_scratch_first, pending_result, late_scratch
):
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=unmarked())
    configure(repo)

    def git(*args):
        return subprocess.run(["git", "-C", str(repo), *args], check=True, env=unmarked())

    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "commit", "-qm", "Initial", "--allow-empty")
    branch = "investigate/example"
    worktree = tmp_path / "worktree"
    git("worktree", "add", "-qb", branch, str(worktree))
    branch_ref = f"refs/heads/{branch}"
    row = "test-row"
    investigation = repo / "_dev/explore/example"
    ledger = investigation / "herdr/ledger.json"
    ledger.parent.mkdir(parents=True)
    tab = "investigate-tab"
    session(engine)
    worker = engine.s["work"]["worker-one"]
    worker.update(role="investigate", row=row, ledger=str(ledger))
    ledger.write_text(json.dumps({"created": [
        {"tab_id": tab, "attempt_id": worker["id"], "boot_id": "original-boot"}
    ]}))
    status = investigation / "status.json"
    status.write_text(json.dumps({"idea_row": row, "worktree": str(worktree), "branch": branch}))
    unused = investigation / "bare-history.json"
    unused.write_text("Unused")
    scratch = tmp_path / "codex-scratch"
    index = investigation / row_material.BARE_CODEX_SCRATCH

    def register_scratch():
        index.write_text(f"{scratch}\n")
        scratch.mkdir()

    if not late_scratch:
        register_scratch()
    tab_pid, review_pid = 12345, 23456
    processes = {os.getpid(): (tab_pid, "cleanup"), tab_pid: (1, "investigate agent")}
    if late_scratch:
        processes[review_pid] = (1, "python3 scripts/investigate.py bare --name example")

        def stop_review(pids):
            assert pids == {review_pid}
            register_scratch()
            del processes[review_pid]
            return []

        monkeypatch.setattr(row_material, "stop", stop_review)

    held_paths = [(tab_pid, str(worktree.resolve())), (review_pid, str(scratch.resolve()))]
    live = {tab: {}}
    responses = []
    run = subprocess.run

    def close_tab(tab_id):
        del live[tab_id]
        held_paths.remove((tab_pid, str(worktree.resolve())))
        return {"exit": 0, "json": {"result": {"type": "ok"}}}

    def simulate_cleanup(argv, *args, **kwargs):
        if argv[1:2] != [str(row_material.HERDR_OPS / "cleanup.py")]:
            return run(argv, *args, **kwargs)
        with pytest.raises(SystemExit) as exited:
            worker_cleanup.main(argv[2:])
        out = capsys.readouterr()
        responses.append(json.loads(out.out)["result"])
        return subprocess.CompletedProcess(argv, exited.value.code, out.out, out.err)

    monkeypatch.setenv("HERDR_ENV", "1")
    monkeypatch.setenv("HERDR_TAB_ID", tab if pending_result == "refused_self" else "controller-tab")
    monkeypatch.setattr(worker_cleanup.C, "set_trace_path", lambda path: None)
    monkeypatch.setattr(worker_cleanup.C, "_output_trace", lambda *args: None)
    monkeypatch.setattr(worker_cleanup.C, "write_ledger", worker_cleanup.C._write_ledger)
    monkeypatch.setattr(worker_cleanup.P, "current_boot_id",
                        lambda: "later-boot" if pending_result == "predates_reboot" else "original-boot")
    monkeypatch.setattr(worker_cleanup.P, "recorded_reboots", lambda: [])
    monkeypatch.setattr(worker_cleanup, "list_tabs", lambda workspace: (live, None))
    monkeypatch.setattr(worker_cleanup, "owned_tab", lambda entry, observed: True)
    monkeypatch.setattr(worker_cleanup, "close_tab", close_tab)
    monkeypatch.setattr(worker_cleanup, "sweep_runs", lambda path: None)
    monkeypatch.setattr(row_material.subprocess, "run", simulate_cleanup)
    monkeypatch.setattr(row_material, "open_files", lambda: held_paths)
    monkeypatch.setattr(row_material, "process_table", lambda: processes)
    monkeypatch.setattr(row_material, "row_status", lambda main, row_id: "done")
    monkeypatch.setattr(S, "submit", lambda message: engine.handle(message))

    first = row_material.Removal(repo, row).run()
    assert responses[-1][pending_result] == [tab]
    assert ledger.is_file(), "cleanup lost the ledger of its still-live investigation tab"
    assert worktree.is_dir(), "cleanup removed its still-live investigation tab's worktree"
    git("show-ref", "--verify", "--quiet", branch_ref)
    assert {str(ledger), str(scratch), str(worktree), f"branch {branch}"} <= {
        item["path"] for item in first.kept
    }
    assert all(path.exists() for path in (status, index, scratch))
    assert not unused.exists()
    identity = engine.whoami(12)
    assert "role: investigate" in identity, identity
    assert f"row: {row}" in identity

    if release_scratch_first:
        held_paths.remove((review_pid, str(scratch.resolve())))
        retried, = row_material.retry(repo)
        assert responses[-1][pending_result] == [tab]
        assert all(path.exists() for path in (ledger, status, index, worktree))
        git("show-ref", "--verify", "--quiet", branch_ref)
        assert {str(ledger), str(worktree), f"branch {branch}"} <= {
            item["path"] for item in retried.kept
        }
        assert not scratch.exists()
        assert worker["id"] in engine.s["work"]

    monkeypatch.setenv("HERDR_TAB_ID", "controller-tab")
    if pending_result == "predates_reboot":
        live.clear()
        held_paths.remove((tab_pid, str(worktree.resolve())))
    retried, = row_material.retry(repo)
    completed_result = "already_gone" if pending_result == "predates_reboot" else "closed"
    assert responses[-1][completed_result] == [tab]
    assert worker["id"] not in engine.s["work"]
    assert not worktree.exists()
    assert run(["git", "-C", str(repo), "show-ref", "--verify", "--quiet", branch_ref], env=unmarked()).returncode == 1
    if not release_scratch_first:
        assert str(scratch) in {item["path"] for item in retried.kept}
        assert all(path.exists() for path in (status, index, scratch))
        held_paths.clear()
        retried, = row_material.retry(repo)
    assert not retried.kept
    assert not scratch.exists()
    assert not investigation.exists()
    assert not (repo / row_material.LEFTOVER / f"{row}.json").exists()
