import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "harness/workers/scripts")]
import _common as common
import _start as start
import codex_client
import investigate
import outside_check
import round as lane_round


def test_codex_workflow_pins_high_for_fresh_and_resumed_reviews(tmp_path, monkeypatch):
    commands = []

    def run(argv, **kwargs):
        commands.append(argv)
        answer = {"findings": []} if len(commands) <= 2 else {"complete": True, "read": [], "findings": []}
        Path(argv[argv.index("-o") + 1]).write_text(json.dumps(answer))
        events = [{"type": "thread.started", "thread_id": "review-thread"},
                  {"type": "turn.completed"}]
        return 0, "\n".join(map(json.dumps, events)), ""

    monkeypatch.setattr(codex_client, "check_version", lambda bin: None)
    monkeypatch.setattr(codex_client, "_subprocess_runner", run)
    earlier = [{"check": "previous", "findings": []}]
    assert investigate.barecheck.check(tmp_path, "target", "authority", 30,
                                       runtime="codex", earlier=earlier) == []
    session = {"directory": str(tmp_path)}
    for _ in range(2):
        outside_check.ask_codex("Review the change.", tmp_path, session)
    assert len(commands) == 4
    assert [command[1:4] for command in commands[1::2]] == [["exec", "resume", "review-thread"]] * 2
    assert all("model_reasoning_effort=high" in command for command in commands)
    assert "model_reasoning_effort=high" in codex_client.tui_args()
    assert "model_reasoning_effort=medium" in codex_client.exec_argv(
        "ordinary work", access=codex_client.READ_ONLY, cwd=tmp_path)


def test_codex_start_waits_for_herdr_to_leave_blocked(monkeypatch):
    now = 0
    process = {"pid": 123}

    def sleep(seconds):
        nonlocal now
        now += seconds

    def run_herdr(argv, timeout):
        status = "blocked" if now < 20 else "working"
        agent = {"agent": "codex", "pane_id": "pane", "agent_status": status}
        return {"exit": 0, "json": {"result": {"agent": agent}}}

    monkeypatch.setattr(start.time, "monotonic", lambda: now)
    monkeypatch.setattr(common, "sleep", sleep)
    monkeypatch.setattr(common, "run_herdr", run_herdr)
    monkeypatch.setattr(start, "launched_process", lambda *args: (process, True))
    result = start.observe("pane", "codex", "name", "bootstrap", lambda: False)
    assert result["state"] == "confirmed"
    assert now == 20


def test_codex_workflow_keeps_all_roles_on_codex(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

    git("init", "--initial-branch=main", "--quiet")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    (repo / ".agent-harness.json").write_text(
        '{"service":"github","repository":"example/fixture","remote":"origin","main_branch":"main"}'
    )
    unit = repo / "docs/decisions/units/d-ah-20260101-001.json"
    unit.parent.mkdir(parents=True)
    unit.write_text('{"id": "d-ah-20260101-001", "choice": "x", "rejected": []}\n')
    git("add", ".agent-harness.json", "docs")
    git("commit", "--quiet", "-m", "base")
    git("config", "--local", "agent-harness.workflowRuntime", "codex")
    base = git("rev-parse", "HEAD")

    pause = tmp_path / "codex-paused"
    pause.touch()
    monkeypatch.setattr(common, "CODEX_PAUSE", pause)
    monkeypatch.setenv("HERDR_ENV", "1")
    calls = []

    def dispatch(script, argv, cwd):
        calls.append((script, argv))
        return {"attempt_id": "test-attempt"}

    idea = {"id": "idea", "status": "idea", "summary": "Review the Spec."}
    monkeypatch.setattr(investigate.records, "current_rows", lambda root: [idea])
    monkeypatch.setattr(investigate, "selected_main", lambda root: base)
    monkeypatch.setattr(investigate, "row_failures", lambda root, row: [])
    monkeypatch.setattr(investigate, "herdr_call", dispatch)
    monkeypatch.setattr(investigate, "bind_session", lambda *args, **kwargs: None)
    understanding = tmp_path / "understanding.md"
    understanding.write_text("Review the Spec.")
    started = investigate.start(SimpleNamespace(args="example", idea_row="idea", understanding=understanding), repo)
    assert calls[0][0] == "spawn.py"
    assert calls[0][1][-2:] == ["--kind", "codex"]
    assert calls[1][0] == "deliver.py"
    relative_spec = Path("docs/specs/example.md")
    spec = Path(started["worktree"]) / relative_spec
    spec.write_text(spec.read_text().replace("## Scope\n\n", "## Scope\n\nFirst version.\n\n"))

    owner_home = tmp_path / "owner-codex"
    owner_home.mkdir()
    (owner_home / "AGENTS.md").write_text("Other repository material.")
    (owner_home / "auth.json").write_text("{}")
    monkeypatch.setenv("CODEX_HOME", str(owner_home))
    turns = []

    def check(argv, *, cwd, env, timeout, input):
        review_home = Path(env["CODEX_HOME"])
        assert not (review_home / "AGENTS.md").exists(), "review discovers global AGENTS.md"
        assert (review_home / "auth.json").resolve() == owner_home / "auth.json"
        if "-p" in argv:
            # The ledger review: an isolated run over a copy of docs/decisions/.
            assert "docs/decisions/units/d-ah-20260101-001.json" in {
                path.relative_to(cwd).as_posix() for path in Path(cwd).rglob("*.json")}
            assert 'web_search="disabled"' in argv and ("--disable", "shell_tool") not in zip(argv, argv[1:])
            Path(argv[argv.index("-o") + 1]).write_text('{"findings": []}')
            events = [{"type": "thread.started", "thread_id": "ledger-thread"}, {"type": "turn.completed"}]
            return 0, "\n".join(map(json.dumps, events)), ""
        assert not list(Path(cwd).iterdir())
        assert input.decode().endswith(spec.read_text())
        assert {"--ignore-rules", 'web_search="live"'} <= set(argv)
        assert {("--disable", "shell_tool"), ("--disable", "view_image")} <= set(zip(argv, argv[1:]))
        assert "resume" not in argv
        turns.append(review_home)
        Path(argv[argv.index("-o") + 1]).write_text('{"findings": []}')
        events = [{"type": "thread.started", "thread_id": "bare-thread"}, {"type": "turn.completed"}]
        return 0, "\n".join(map(json.dumps, events)), ""

    notifications = []
    monkeypatch.setattr(codex_client, "check_version", lambda bin: None)
    monkeypatch.setattr(codex_client, "_subprocess_runner", check)
    monkeypatch.setattr(investigate, "notify", lambda *args: notifications.append(args[-1]))
    record = investigate.bare(SimpleNamespace(name="example"), repo)["bare"]
    assert record["state"] == "completed", record
    spec.write_text(spec.read_text().replace("First version.", "Second version."))
    assert investigate.bare(SimpleNamespace(name="example"), repo)["bare"]["state"] == "completed"
    assert len(set(turns)) == 2
    assert notifications == [[], []]

    def worker_call(script, *argv):
        if script == "spawn.py":
            calls.append((script, argv[argv.index("--kind") + 1]))
            return {}
        assert script == "outside_check.py"
        calls.append((script, argv[argv.index("--client") + 1]))
        return {"complete": True, "commit": base, "findings": [], "client": "codex"}

    def run(args, previous, record, save, resume):
        directory = Path(record["paths"]["directory"])
        directory.mkdir()
        for role in record["roles"]:
            lane_round.spawn_worker(args, record, role, role, directory / "ledger.json")
        lane_round.outside_check(args, record, save)

    monkeypatch.setattr(lane_round, "call", worker_call)
    monkeypatch.setattr(lane_round, "run", run)
    rounds = tmp_path / "rounds"
    rounds.mkdir()
    args = SimpleNamespace(lane=None, branch="main", base=base, row="idea", worktree=str(repo),
                           writer_kind="codex", resume=False)
    record = lane_round.drive(args, rounds)
    assert record["writer"]["kind"] == record["reviewer"]["kind"] == "codex"
    assert calls[2:] == [
        ("spawn.py", "codex"), ("spawn.py", "codex"),
        ("outside_check.py", "codex"), ("outside_check.py", "codex"),
    ]
