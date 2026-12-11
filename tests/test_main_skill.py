"""Guards for docs/specs/main-skill.md: the skill `main`, `scripts/main` and the
hook that runs it, `investigate.py tell` to several investigations, and the
saving of a row's work before its material is removed.

Each test works on repositories it makes, with a home, a Supervisor state
directory and Claude Code and herdr run directories of its own.
"""
from __future__ import annotations

import datetime
import hashlib
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
import site
import yaml

from git_fixtures import configure, reached_without_mark, unmarked
from test_pr_landing import commit, git, write

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "harness/farm")]
import investigate as I  # noqa: E402

MAIN = ROOT / "scripts/main"
HOOK = ROOT / "harness/hooks/main_command.py"
FIRST, SECOND, THIRD = "t-ah-20260101-000001", "t-ah-20260101-000002", "t-ah-20260101-000003"
FAILURE = "f-ah-20260101-000004"
ROWS = {FIRST: "The first matter.", SECOND: "The second matter.", THIRD: "The third matter."}
# Quotes, `$`, `;`, a backslash, double blanks and Japanese text, to arrive as typed.
AWKWARD = """Don't expand $HOME; keep "quotes"  and `ticks` \\n 日本語の理由。"""
# Found from the machine before any test moves HOME: the interpreter's own
# packages, and the made environment the restart test links to, read only.
USER_BASE = site.getuserbase()
MADE_CACHE = Path(os.environ.get("AGENT_HARNESS_CACHE", "~/.cache/agent-harness")).expanduser() / "venv"
WORDS = ("new", "idea", "drop", "reopen", "merge", "split", "discard", "ideas", "ready", "failures",
         "investigate", "tell", "receive", "install", "restart")


@pytest.fixture(autouse=True)
def machine(tmp_path, monkeypatch):
    """Every place the harness finds from the machine is the test's own
    (docs/specs/main-skill.md item 9): with HOME, the list of served
    repositories under ~/harness/agent-harness and the live Supervisor's state."""
    for variable, name in (("HOME", "home"), ("AGENT_SUPERVISOR_STATE_DIR", "supervisor"),
                           ("CLAUDE_CONFIG_DIR", "claude"), ("CLAUDE_CODE_TMPDIR", "claude-tmp"),
                           ("HERDR_OPS_RUNS_ROOT", "herdr-runs"), ("AGENT_HARNESS_INFRA_STATE_DIR", "infrastructure"),
                           ("AGENT_HARNESS_STATE", "harness-state"), ("AGENT_HARNESS_CACHE", "cache"),
                           ("CODEX_HOME", "codex"), ("CODEX_OPS_STATE", "codex-ops"),
                           ("XDG_CONFIG_HOME", "config")):
        monkeypatch.setenv(variable, str(tmp_path / "machine" / name))
    (tmp_path / "machine/claude/projects").mkdir(parents=True)
    (tmp_path / "machine/home").mkdir()
    monkeypatch.setenv("PYTHONUSERBASE", USER_BASE)
    for variable in ("HERDR_SOCKET_PATH", "HERDR_BIN_PATH", "HERDR_SESSION", "HERDR_ENV", "HERDR_TAB_ID",
                     "HERDR_PANE_ID", "HERDR_WORKSPACE_ID",
                     "CLAUDE_CODE_SESSION_ID", "CLAUDE_PROJECT_DIR", "AGENT_SUPERVISOR_LAUNCH_TOKEN"):
        monkeypatch.delenv(variable, raising=False)
    for variable in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(variable, "Main Skill Test")
    for variable in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(variable, "main@example.invalid")


def make_repo(root: Path) -> Path:
    """A local repository with three idea rows, one failure and an empty data/."""
    root.mkdir(parents=True)
    git(root, "init", "-qb", "main")
    git(root, "config", "user.name", "Main Skill Test")
    git(root, "config", "user.email", "main@example.invalid")
    write(root, ".gitignore", "/_dev/\n/data/*\n!/data/README.md\n/outputs/\n")
    configure(root)
    for number, (row, text) in enumerate(ROWS.items(), 1):
        write(root, f"docs/rows/20260101-00000{number}.json", json.dumps(dict(
            id=row, spec=None, status="idea", depends_on=[], reason="", summary=text, summary_date="2026-01-01")))
    write(root, f"docs/failures/records/{FAILURE}.json", json.dumps(dict(
        id=FAILURE, premise="A premise.", source="A source.", broke="It broke.", decision="UNKNOWN",
        provenance="date=2026-01-01; actor=test; model=none; basis=test; observed=2026-01-01; git=0000000")))
    import check_repo_shape
    write(root, check_repo_shape.DATA_README, check_repo_shape.DATA_README_LINE + "\n")
    commit(root)
    for entry in check_repo_shape.DATA_ENTRIES:
        if not (root / entry.rstrip("/")).exists():
            (root / entry.rstrip("/")).mkdir(parents=True)
    return root.resolve()


def script(*args, cwd, stdin=None):
    return subprocess.run([sys.executable, *map(str, args)], cwd=cwd, input=stdin, capture_output=True,
                          text=True, timeout=300)


def main(*args, cwd, stdin=""):
    return script(MAIN, *args, cwd=cwd, stdin=stdin)


def typed(line, cwd):
    return script(MAIN, "--line", cwd, line, cwd=cwd, stdin="")


def todo(root, mode, *args):
    return script(ROOT / "scripts/todo_v3.py", mode, "--root", root, *args, cwd=root, stdin="")


def load_main():
    loader = importlib.machinery.SourceFileLoader("main_command_under_test", str(MAIN))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


def status_of(root, identity):
    import records
    return records.row_states(root)[identity][-1][1]["status"]


def text_of(root, identity):
    """The idea row's text as its latest record holds it."""
    import records
    return records.row_states(root)[identity][-1][1]["summary"]


def everything_recorded(root: Path) -> str:
    texts = []
    for top in ("docs/rows", "docs/failures", "_dev/farm/records"):
        for path in sorted((root / top).rglob("*.json*")):
            texts.append(path.read_text(encoding="utf-8"))
    return "\n".join(texts)


def listing_of(root: Path, *tops) -> list[str]:
    return sorted(str(p.relative_to(root)) for top in tops for p in (root / top).rglob("*"))


# ---------------------------------------------------------------- the skill


def test_the_skill_main_runs_only_on_the_owners_typed_line():
    text = (ROOT / "skills/main/SKILL.md").read_text(encoding="utf-8")
    front = yaml.safe_load(text.split("---")[1])
    assert front["name"] == "main" and front["disable-model-invocation"] is True
    policy = yaml.safe_load((ROOT / "skills/main/agents/openai.yaml").read_text())["policy"]
    assert policy["allow_implicit_invocation"] is False
    assert '[skills.main]\nsource = "skills/main"\nenabled = true' in (ROOT / "registry.toml").read_text()
    ownership = json.loads((ROOT / "skills/main/scripts/script_ownership.json").read_text())
    assert ownership["reviewed_sha256"] == hashlib.sha256(text.encode()).hexdigest()
    for argv in (["scripts/skill_shape/shape_gate.py", "skills/main"], ["scripts/check_skill_lifecycle.py"],
                 ["scripts/non_grill_inventory.py"]):
        done = script(*argv, cwd=ROOT)
        assert done.returncode == 0, done.stdout + done.stderr


def test_both_templates_run_the_hook_on_the_owners_line():
    claude = json.loads((ROOT / "harness/config/claude-settings.json").read_text())["hooks"]
    codex = json.loads((ROOT / "harness/config/codex-hooks.json").read_text())["hooks"]
    expansion, = claude["UserPromptExpansion"]
    assert expansion["matcher"] == "main|agent-harness:main"
    submit, = codex["UserPromptSubmit"]
    assert "matcher" not in submit
    for group in (expansion, submit):
        hook, = group["hooks"]
        assert hook["command"] == "AGENT_HARNESS_HOOK=main-command {python} {root}/harness/hooks/main_command.py"
        assert hook["timeout"] >= 600


# ---------------------------------------------------------------- scripts/main


def test_main_with_no_word_lists_every_word_and_an_unknown_word_is_refused(tmp_path):
    done = main(cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    lines = done.stdout.splitlines()
    for word in WORDS:
        at = next(i for i, line in enumerate(lines) if line.split()[:1] == [word])
        assert lines[at + 1].startswith("      ") and lines[at + 1].strip(), word
    assert typed("", tmp_path).stdout == done.stdout
    refused = main("bogus", cwd=tmp_path)
    assert refused.returncode == 2 and "`bogus`" in refused.stderr
    assert all(word in refused.stderr for word in WORDS)


def normal(text: str, root: Path) -> str:
    """TEXT without what differs between two runs: the repository's path, new ids, times and commits."""
    text = text.replace(str(root), "REPO")
    kept = {*ROWS, FAILURE}
    text = re.sub(r"\b[tf]-ah-[0-9a-f-]{15,}", lambda m: m[0] if m[0] in kept else "ID", text)
    text = re.sub(r"\d{4}-\d\d-\d\d(T[\d:.]+(Z|[+-]\d\d:?\d\d)?)?", "DATE", text)
    text = re.sub(r"\b\d{8}-\d{6}(-\d+)?\b", "STAMP", text)
    return re.sub(r"\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b", "HASH", text)


def records_of(root: Path) -> list[str]:
    found = []
    for top in ("docs/rows", "docs/failures", "_dev/farm/records"):
        found += [normal(p.read_text(encoding="utf-8"), root) for p in (root / top).rglob("*.json*")]
    return sorted(found)


def test_each_row_and_failure_word_does_what_its_command_does(tmp_path):
    direct, through = make_repo(tmp_path / "direct/repo"), make_repo(tmp_path / "through/repo")

    def both(command, typed_line):
        one = todo(direct, *command)
        two = typed(typed_line, through)
        assert one.returncode == two.returncode == 0, (typed_line, one.stderr, two.stdout, two.stderr)
        assert normal(two.stdout, through).endswith(normal(one.stdout, direct)), (typed_line, one.stdout, two.stdout)
        assert records_of(direct) == records_of(through), typed_line
        return one.stdout, two.stdout

    _, out = both(["idea", f"--summary={AWKWARD}"], f"idea {AWKWARD}")
    git(through, "reset", "-q", "--hard", "main")
    assert AWKWARD in text_of(through, json.loads(out.splitlines()[0])["id"])
    both(["ideas"], "ideas")
    both(["ideas", "--row", FIRST], f"ideas {FIRST}")
    both(["ready"], "ready")
    both(["failures"], "failures")
    both(["drop", "--row", FIRST, f"--reason={AWKWARD}"], f"drop {FIRST} {AWKWARD}")
    assert status_of(through, FIRST) == status_of(direct, FIRST) == "dropped"
    both(["reopen", "--row", FIRST, f"--reason={AWKWARD}"], f"reopen {FIRST} {AWKWARD}")
    both(["merge", "--row", FIRST, f"--summary={AWKWARD}"], f"merge {FIRST} {AWKWARD}")
    one, two = both(["merge", "--row", SECOND, "--row", THIRD], f"merge {SECOND} {THIRD}")
    made = [re.findall(r"\bt-ah-[0-9a-f-]{15,}", out) for out in (one, two)]
    new = [next(i for i in found if i not in ROWS) for found in made]
    left = todo(direct, "split", "--row", new[0], "--merged")
    right = typed(f"split {new[1]} --merged", through)
    assert left.returncode == right.returncode == 0, (left.stderr, right.stdout, right.stderr)
    assert normal(right.stdout, through) == normal(left.stdout, direct)
    both(["discard", "--failure", FAILURE, f"--reason={AWKWARD}"], f"discard {FAILURE} {AWKWARD}")


def test_a_text_from_a_shell_is_read_from_standard_input(tmp_path):
    repo = make_repo(tmp_path / "repo")
    text = "First line, with 'quotes' and $HOME.\n\nSecond paragraph."
    done = main("idea", cwd=repo, stdin=text + "\n")
    assert done.returncode == 0, done.stderr
    identity = json.loads(done.stdout.splitlines()[0])["id"]
    assert text in text_of(repo, identity)


def test_new_sets_up_the_path_given_and_not_the_repository_it_is_run_from(tmp_path):
    here = make_repo(tmp_path / "here")
    before = listing_of(here, ".")
    direct, through = tmp_path / "direct/new", tmp_path / "through/new"
    direct.mkdir(parents=True), through.mkdir(parents=True)
    one = script(ROOT / "scripts/setup_repo.py", "--root", direct, "--hosting", "local", cwd=here, stdin="")
    two = typed(f"new {through} --hosting local", here)
    assert one.returncode == two.returncode == 0, (one.stderr, two.stdout, two.stderr)
    assert normal(two.stdout, through.resolve()) == normal(one.stdout, direct.resolve())
    tracked = [normal(git(each, "ls-files"), each.resolve()) for each in (direct, through)]
    assert tracked[0] == tracked[1] and (through / ".agent-harness.json").is_file()
    assert listing_of(here, ".") == before


def test_the_words_on_a_repository_act_on_its_main_checkout_from_a_worktree_too(tmp_path):
    repo = make_repo(tmp_path / "second")
    linked = tmp_path / "linked"
    git(repo, "worktree", "add", "-q", "-b", "side", str(linked))
    original = tmp_path / "original.bin"
    original.write_bytes(bytes(range(256)))
    harness = [listing_of(ROOT, top) if (ROOT / top).is_dir() else [] for top in ("docs/rows", "docs/failures", "data")]

    for number, where in enumerate((repo, linked)):
        done = main("idea", f"An idea from place {number}.", cwd=where)
        assert done.returncode == 0, done.stderr
        identity = json.loads(done.stdout.splitlines()[0])["id"]
        listed = main("ideas", cwd=where)
        assert listed.returncode == 0 and identity in listed.stdout, listed.stderr
        dropped = main("drop", identity, "Given up.", cwd=where)
        assert dropped.returncode == 0, dropped.stderr
        assert status_of(repo, identity) == "dropped"
        day = f"2026010{number + 1}"
        received = main("receive", "--day", day, str(original), cwd=where)
        assert received.returncode == 0, received.stdout + received.stderr
        assert (repo / "data/received" / day / "original.bin").read_bytes() == original.read_bytes()
        assert not (linked / "data/received" / day).exists()
    discarded = main("discard", FAILURE, "Not one.", cwd=linked)
    assert discarded.returncode == 0, discarded.stdout + discarded.stderr
    assert FAILURE not in main("failures", cwd=repo).stdout
    assert harness == [listing_of(ROOT, top) if (ROOT / top).is_dir() else []
                       for top in ("docs/rows", "docs/failures", "data")]


def test_install_and_restart_pass_no_root(tmp_path, monkeypatch):
    module = load_main()
    ran = []
    monkeypatch.setattr(module, "run", lambda path, *args, **kwargs: ran.append((Path(path).name, args)) or 0)
    sys.path.insert(0, str(ROOT))
    assert module.main(["--line", str(tmp_path), "install"]) == 0
    assert module.main(["--line", str(tmp_path), "restart"]) == 0
    assert ran == [("harnessctl.py", ("install",)), ("supervisor.py", ("stop",)), ("supervisor.py", ("start",))]


def test_investigate_starts_with_the_typed_words_and_the_agents_understanding(tmp_path, monkeypatch):
    repo = make_repo(tmp_path / "repo")
    module = load_main()
    ran = []

    def run(path, *args, cwd, **kwargs):
        understanding = Path(args[args.index("--understanding") + 1]).read_text(encoding="utf-8")
        ran.append((Path(path).name, [a for a in args if not a.endswith("understanding.md")], understanding, cwd))
        return 0

    monkeypatch.setattr(module, "run", run)
    monkeypatch.chdir(repo)
    given = f"idea-row: {FIRST}\n## What the owner asked\n\nTheir words.\n"
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(given))
    assert module.main(["investigate", "topic", "split", "from", "other"]) == 0
    assert ran == [("investigate.py",
                    ["start", "--understanding", "--args=topic split from other", "--idea-row", FIRST],
                    "## What the owner asked\n\nTheir words.\n", repo)]


# ---------------------------------------------------------------- install, restart


def tree_copy(target: Path) -> Path:
    """This tree as the install reads it."""
    names = subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard"], cwd=ROOT, env=unmarked(),
                           capture_output=True, check=True).stdout.decode().split("\0")
    for name in names:
        source = ROOT / name
        if not name or name.startswith(("docs/", "contracts/", "tests/", "_dev/")) or not os.path.lexists(source):
            continue
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target / name, follow_symlinks=False)
    return target


def test_install_takes_out_the_links_of_the_retired_skill(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)  # the owner's install is not an agent's git
    tree, home = tree_copy(tmp_path / "tree"), tmp_path / "home"
    home.mkdir()
    registry = (tree / "registry.toml").read_text()
    old = tree / "skills" / "investigate"
    old.mkdir(parents=True)
    (old / "SKILL.md").write_text("---\nname: investigate\ndescription: The earlier skill.\n"
                                  "disable-model-invocation: true\n---\n\n# investigate\n")
    (tree / "registry.toml").write_text(registry + '\n[skills.investigate]\nsource = "skills/investigate"\n'
                                        "enabled = true\n")
    monkeypatch.setenv("HOME", str(home))
    for variable in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "GIT_CONFIG_GLOBAL"):
        monkeypatch.delenv(variable, raising=False)
    links = [home / part / "skills/investigate" for part in (".claude", ".agents")]
    earlier = script(tree / "scripts/harnessctl.py", "install", cwd=tree)
    assert earlier.returncode == 0, earlier.stdout[-2000:] + earlier.stderr[-2000:]
    assert all(link.is_symlink() for link in links)

    shutil.rmtree(old)
    (tree / "registry.toml").write_text(registry)
    # `main install` of that tree: its own scripts/main runs its own harnessctl.py.
    done = script(tree / "scripts/main", "install", cwd=tmp_path)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    assert not any(os.path.lexists(link) for link in links)
    assert all((home / part / "skills/main").is_symlink() for part in (".claude", ".agents"))
    settings = json.loads((home / ".claude/settings.json").read_text())
    assert "main_command.py" in json.dumps(settings["hooks"]["UserPromptExpansion"])
    assert "main_command.py" not in (home / ".codex/hooks.json").read_text()


# What a Supervisor calls on the machine: herdr, the agents, gh, brew, npm,
# launchctl and the notifiers.
STAND_INS = ("herdr", "claude", "codex", "gh", "brew", "npm", "launchctl", "osascript", "terminal-notifier")


def stand_ins(directory: Path):
    """Executables that log each call and refuse it."""
    directory.mkdir(parents=True, exist_ok=True)
    for name in STAND_INS:
        path = directory / name
        path.write_text("#!/bin/sh\nprintf '%s\\n' \"$0 $*\" >> \"$(dirname \"$0\")/calls.log\"\nexit 1\n")
        path.chmod(0o755)


def own_repository(tree: Path) -> Path:
    """TREE made a repository of its own, so that a Supervisor run from it
    serves that copy and no repository of the machine."""
    git(tree, "init", "-qb", "main")
    (tree / ".agent-harness.json").write_text(json.dumps(dict(service="local", main_branch="main",
                                                              landing_mode="pr")) + "\n")
    return tree.resolve()


def running(pid: int) -> bool:
    found = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(found) and not found.startswith("Z")


def test_restart_stops_the_running_supervisor_and_starts_another(tmp_path, monkeypatch):
    """The Supervisors run from a copy of the tree, made a repository of its
    own, with stand-ins first on the PATH they are started with (item 9): one
    run from this tree would serve the farm of its main checkout."""
    sys.path.insert(0, str(ROOT))
    from harness.agent_host import environment
    from harness.supervisor import store
    key = environment.key(ROOT / "harness/requirements.txt")
    made = MADE_CACHE / key
    if not environment.starts(made):
        pytest.skip("the real environment of this tree is not made on this machine and the test makes none")
    cache = Path(os.environ["AGENT_HARNESS_CACHE"]) / "venv"
    cache.mkdir(parents=True)
    (cache / key).symlink_to(made)
    (cache / (key + ".lock")).write_text("")
    stand_ins(Path(os.environ["HOME"]) / ".local/bin")  # first on the PATH a Supervisor is started with
    reached_without_mark(monkeypatch)
    copy = own_repository(tree_copy(tmp_path / "tree"))
    supervisor, state = copy / "harness/supervisor/supervisor.py", Path(os.environ["AGENT_SUPERVISOR_STATE_DIR"])
    started = []

    def process(done):
        assert done.returncode == 0, done.stdout + done.stderr
        started.append(int(re.search(r"Supervisor started: process (\d+)", done.stdout)[1]))
        return started[-1]

    def recorded_start(pid):
        """Wait until the Supervisor PID has recorded its start, which `stop` reads."""
        probe = ("import json, sys; from harness.supervisor.supervisor import Registry; "
                 "r = Registry(sys.argv[1], readonly=True); print(json.dumps((r.state.get('starts') or [{}])[-1]))")
        until = time.monotonic() + 30
        while time.monotonic() < until:
            done = subprocess.run([sys.executable, "-c", probe, str(state)], cwd=copy, capture_output=True, text=True)
            if done.returncode == 0 and json.loads(done.stdout or "{}").get("pid") == pid:
                return
            time.sleep(0.3)
        raise AssertionError(f"Supervisor {pid} recorded no start")

    try:
        first = process(script(supervisor, "start", cwd=copy))
        recorded_start(first)
        done = script(copy / "scripts/main", "restart", cwd=tmp_path)
        second = process(done)
        assert f"Sent SIGTERM to the Supervisor, process {first}" in done.stdout
        assert second != first and not running(first) and running(second) and store.lock_held(state)
    finally:
        # The Python processes run from the copy: its Supervisors and what they started.
        ours = {int(line.split()[0]) for line in subprocess.run(
            ["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout.splitlines()
            if f" {copy}/" in line}
        for pid in ({*started, *ours} - {os.getpid()}):
            if running(pid):
                os.kill(pid, 15)
        until = time.monotonic() + 30
        while any(map(running, started)) and time.monotonic() < until:
            time.sleep(0.2)


# ---------------------------------------------------------------- tell


def hosted_by_herdr(root, name):
    directory = root / "_dev/explore" / name
    (directory / "herdr").mkdir(parents=True)
    ledger = directory / "herdr/ledger.json"
    ledger.write_text(json.dumps({"run_id": name, "created": []}))
    (directory / "status.json").write_text(json.dumps({"herdr": {"ledger": str(ledger)}}))
    return ledger


def deliveries(monkeypatch, fail=()):
    sent = []
    real = subprocess.run

    def run(argv, **kwargs):
        if not any(str(part).endswith("deliver.py") for part in argv):
            return real(argv, **kwargs)
        target = argv[argv.index("--target") + 1]
        sent.append((target, argv[argv.index("--text") + 1]))
        return SimpleNamespace(returncode=int(target in fail), stdout="no pane" if target in fail else "", stderr="")

    monkeypatch.setattr(subprocess, "run", run)
    return sent


def test_tell_delivers_one_text_to_each_investigation_named(tmp_path, monkeypatch, capsys):
    root = make_repo(tmp_path / "repo")
    hosted_by_herdr(root, "alpha"), hosted_by_herdr(root, "beta")
    sent = deliveries(monkeypatch)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["investigate.py", "tell", "--name", "alpha", "--name", "beta",
                                      "--text", AWKWARD])
    assert I.main() == 0
    assert sent == [("alpha", "[main session] " + AWKWARD), ("beta", "[main session] " + AWKWARD)]
    result = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert result == [{"name": "alpha", "delivered": True}, {"name": "beta", "delivered": True}]


def test_tell_sends_nothing_when_one_name_has_no_agent(tmp_path, monkeypatch):
    root = make_repo(tmp_path / "repo")
    hosted_by_herdr(root, "alpha")
    (root / "_dev/explore/bare").mkdir(parents=True)
    (root / "_dev/explore/bare/status.json").write_text("{}")
    hosted_by_herdr(root, "emptied").unlink()
    sent = deliveries(monkeypatch)
    for other in ("bare", "emptied", "absent"):
        with pytest.raises(I.Refused, match=other):
            I.tell(SimpleNamespace(name=["alpha", other], text="hi"), root)
    assert sent == []


def test_tell_says_which_investigation_was_not_reached(tmp_path, monkeypatch):
    root = make_repo(tmp_path / "repo")
    hosted_by_herdr(root, "alpha"), hosted_by_herdr(root, "beta")
    sent = deliveries(monkeypatch, fail={"alpha"})
    result = I.tell(SimpleNamespace(name=["alpha", "beta"], text="hi"), root)
    assert [(each["name"], each["delivered"]) for each in result] == [("alpha", False), ("beta", True)]
    assert "no pane" in result[0]["reason"] and len(sent) == 2


# ---------------------------------------------------------------- the retired skill and the global layer


def test_the_skill_investigate_is_gone_and_no_file_names_it():
    assert not (ROOT / "skills" / "investigate").exists()
    assert "[skills.investigate]" not in (ROOT / "registry.toml").read_text()
    # contracts/ holds the frozen path lists of past lanes, which no lane may edit.
    named = re.compile(r"/investigate(?![\w.\-/])|skills/" + "investigate")
    names = subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard"], cwd=ROOT, env=unmarked(),
                           capture_output=True, check=True).stdout.decode().split("\0")
    found = []
    for name in names:
        path = ROOT / name
        if (not name or name.startswith(("docs/", "_dev/", "contracts/")) or name == "tests/DELETED.jsonl"
                or name == "tests/test_main_skill.py" or path.is_symlink() or not path.is_file()):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if named.search(line):
                found.append(f"{name}:{number}: {line.strip()[:100]}")
    assert not found, "\n".join(found)


def test_the_global_layer_holds_only_what_every_session_needs():
    text = (ROOT / "harness/global/CLAUDE.md").read_text()
    for heading in ("Repository shape", "Failures", "Authoring a rule", "When the always-loaded layer is full",
                    "Authority", "Where the detail is"):
        assert f"## {heading}" not in text, heading
    assert "supervisor.py whoami`" in text.rstrip().splitlines()[-1]
    for argv in (["scripts/render_harness.py", "--check"],
                 ["scripts/check_always_loaded.py", "harness/global/CLAUDE.md"], ["scripts/check_doc_roles.py"],
                 ["scripts/check_doc_pointers.py"]):
        done = script(*argv, cwd=ROOT)
        assert done.returncode == 0, (argv, done.stdout + done.stderr)


def test_a_read_pointer_that_does_not_resolve_is_still_refused(tmp_path):
    import check_doc_pointers
    (tmp_path / "doc.md").write_text("- Read `~/harness/agent-harness/gone.md` when it is needed.\n")
    result = check_doc_pointers.check_docs((Path("doc.md"),), tmp_path)
    assert result.returncode == 1 and "0 target files" in result.violations[0]
    (tmp_path / "gone.md").write_text("here\n")
    assert check_doc_pointers.check_docs((Path("doc.md"),), tmp_path).returncode == 0


# ---------------------------------------------------------------- receive


def test_receive_places_byte_identical_copies_under_the_day(tmp_path, monkeypatch, capsys):
    repo = make_repo(tmp_path / "repo")
    outside = tmp_path / "from them"
    (outside / "a folder/inner").mkdir(parents=True)
    (outside / "a folder/inner/two.bin").write_bytes(b"\0\r\n\xff")
    (outside / "one file.txt").write_bytes("一\r\n".encode())
    (repo / "data/stray").write_text("not placed by this run\n")
    module = load_main()

    class Clock(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2031, 2, 3, 4, 5, 6)

    monkeypatch.setattr(module, "datetime", Clock)
    line = f'receive "{outside}/one file.txt" "{outside}/a folder"'
    code = module.main(["--line", str(repo), line])
    printed = capsys.readouterr().out
    today = repo / "data/received/20310203"
    assert (today / "one file.txt").read_bytes() == (outside / "one file.txt").read_bytes()
    assert (today / "a folder/inner/two.bin").read_bytes() == b"\0\r\n\xff"
    # The second run's findings are printed, and what this run did not place stays.
    assert code == 1 and "data/stray is not drawn in data/" in printed
    assert (repo / "data/stray").is_file()

    (repo / "data/stray").unlink()
    done = main("receive", "--day", "20260704", str(outside / "one file.txt"), cwd=repo)
    assert done.returncode == 0 and "REPO-SHAPE-OK" in done.stdout, done.stdout + done.stderr
    assert (repo / "data/received/20260704/one file.txt").read_bytes() == (outside / "one file.txt").read_bytes()

    changed = tmp_path / "one file.txt"
    changed.write_text("something else\n")
    refused = main("receive", "--day", "20260704", str(changed), cwd=repo)
    assert refused.returncode == 2 and "already holds something else" in refused.stderr
    assert (repo / "data/received/20260704/one file.txt").read_bytes() == (outside / "one file.txt").read_bytes()


def test_receive_moves_only_what_it_placed_to_where_the_check_says(tmp_path, capsys):
    module = load_main()
    for entry in ("data/mine", "data/theirs", "data/received/loose"):
        (tmp_path / entry).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / entry).write_text(entry)
    import check_repo_shape
    git(tmp_path, "init", "-qb", "main")
    findings = "\n".join(check_repo_shape.data_violations(tmp_path))
    module.move_placed(tmp_path, findings, {"data/mine", "data/received/loose"}, "20260704")
    assert (tmp_path / "data/received/20260704/mine").read_text() == "data/mine"
    assert (tmp_path / "data/received/20260704/loose").read_text() == "data/received/loose"
    assert (tmp_path / "data/theirs").is_file() and not (tmp_path / "data/mine").exists()


def test_receive_says_when_the_data_check_cannot_run(tmp_path):
    repo = make_repo(tmp_path / "repo")
    original = tmp_path / "original"
    original.write_text("x")
    (repo / "data/processed").mkdir(exist_ok=True)
    os.chmod(repo / "data/processed", 0)
    try:
        done = main("receive", "--day", "20260704", str(original), cwd=repo)
    finally:
        os.chmod(repo / "data/processed", 0o755)
    assert done.returncode == 1 and "The data check could not run: " in done.stdout, done.stdout + done.stderr
    assert (repo / "data/received/20260704/original").read_text() == "x"


# ---------------------------------------------------------------- the saving of a row's work


def working(tmp_path, repo, name, branch):
    """A worktree holding an uncommitted change, an untracked file and a commit not on main."""
    tree = tmp_path / name
    git(repo, "worktree", "add", "-q", "-b", branch, str(tree), "main")
    write(tree, "committed.txt", "only on the branch\n")
    commit(tree)
    head = git(tree, "rev-parse", "HEAD").strip()
    (tree / ".gitignore").write_text((tree / ".gitignore").read_text() + "# changed, not committed\n")
    (tree / "notes").mkdir()
    (tree / "notes/untracked.txt").write_text("never added\n")
    return tree.resolve(), head


def investigation(repo, name, row, **status):
    directory = repo / "_dev/explore" / name
    directory.mkdir(parents=True)
    (directory / f"{name}.md").write_text(f"# {name}\n\n## Aim\n\nThe draft.\n")
    (directory / "status.json").write_text(json.dumps(dict(
        idea_row=row, spec=f"docs/specs/{name}.md", draft=f"_dev/explore/{name}/{name}.md", runtime="claude",
        **status)))
    return directory


def open_lane(repo, lane, row, tree):
    contract = f'lane = "{lane}"\n'
    write(repo, f"contracts/{lane}.toml", contract)
    write(repo, "docs/lanes/opened/20260102-000001.json", json.dumps(dict(
        lane=lane, row_id=row, worktree=str(tree), contract=f"contracts/{lane}.toml",
        contract_sha256=hashlib.sha256(contract.encode()).hexdigest(),
        base_commit=git(repo, "rev-parse", "HEAD").strip(), opened_at="2026-01-02T00:00:00Z")))
    commit(repo)


def remove(repo, *args):
    env = unmarked()
    return subprocess.run([sys.executable, str(ROOT / "harness/farm/row_material.py"), *args, "--repo", str(repo)],
                          cwd=repo, env=env, capture_output=True, text=True, timeout=300)


def assert_saved(repo, saved: Path, head: str, tmp_path):
    assert "# changed, not committed" in (saved / "uncommitted.patch").read_text()
    assert (saved / "untracked/notes/untracked.txt").read_text() == "never added\n"
    bundle = saved / "commits.bundle"
    git(repo, "bundle", "verify", str(bundle))
    clone = tmp_path / f"clone-{saved.name}"
    git(tmp_path, "clone", "-q", str(repo), str(clone))
    git(clone, "fetch", "-q", str(bundle), "HEAD")
    assert git(clone, "rev-parse", "FETCH_HEAD").strip() == head
    assert git(clone, "show", f"{head}:committed.txt").strip() == "only on the branch"


def test_a_dropped_rows_work_is_named_at_the_drop_and_saved_before_its_removal(tmp_path):
    repo = make_repo(tmp_path / "repo")
    lane = "20260102-000001-1"
    tree, head = working(tmp_path, repo, "lane-tree", f"lane/{lane}")
    open_lane(repo, lane, FIRST, tree)
    investigation(repo, "topic", FIRST)
    saved = repo / "outputs/removed" / FIRST

    done = main("drop", FIRST, "Given up.", cwd=repo)
    assert done.returncode == 0, done.stdout + done.stderr
    before = done.stdout[:done.stdout.index('{')]
    for expected in (f"uncommitted change: {tree}/.gitignore", f"untracked file: {tree}/notes/untracked.txt",
                     f"commit not on main: {head}", f"{repo}/_dev/explore/topic/",
                     f"{repo}/_dev/explore/topic/topic.md", f"{saved}/"):
        assert expected in before, (expected, done.stdout)
    assert status_of(repo, FIRST) == "dropped" and tree.is_dir()

    removal = remove(repo, "remove", "--row", FIRST)
    assert not tree.exists() and not (repo / "_dev/explore/topic").exists(), removal.stderr
    assert_saved(repo, saved / "worktrees" / f"lane-{lane}", head, tmp_path)
    assert "The draft." in (saved / "_dev/explore/topic/topic.md").read_text()
    for expected in (f"saved into {saved}/", "uncommitted.patch", "untracked/notes/untracked.txt", "commits.bundle",
                     "_dev/explore/topic/"):
        assert expected in removal.stderr, (expected, removal.stderr)


def test_what_cannot_be_saved_is_left_and_named(tmp_path):
    repo = make_repo(tmp_path / "repo")
    lane = "20260102-000001-1"
    tree, _ = working(tmp_path, repo, "lane-tree", f"lane/{lane}")
    open_lane(repo, lane, FIRST, tree)
    investigation(repo, "topic", FIRST)
    assert main("drop", FIRST, "Given up.", cwd=repo).returncode == 0
    write(repo, "outputs/removed", "a file where the directory has to be\n")

    removal = remove(repo, "remove", "--row", FIRST)
    assert (tree / "notes/untracked.txt").is_file() and (repo / "_dev/explore/topic/topic.md").is_file()
    assert git(repo, "branch", "--list", f"lane/{lane}").strip()
    assert str(tree) in removal.stderr and "not saved" in removal.stderr, removal.stderr

    (repo / "outputs/removed").unlink()
    again = remove(repo, "remove", "--row", FIRST)
    assert not tree.exists(), again.stderr
    assert (repo / "outputs/removed" / FIRST / "worktrees" / f"lane-{lane}" / "commits.bundle").is_file()


def test_stop_investigation_saves_the_investigations_work(tmp_path):
    repo = make_repo(tmp_path / "repo")
    tree, head = working(tmp_path, repo, "investigation-tree", "investigate/topic")
    investigation(repo, "topic", FIRST, worktree=str(tree), branch="investigate/topic", stopping=True)

    removal = remove(repo, "stop-investigation", "--name", "topic")
    saved = repo / "outputs/removed" / FIRST
    assert not (repo / "_dev/explore/topic").exists(), removal.stdout + removal.stderr
    assert "The draft." in (saved / "_dev/explore/topic/topic.md").read_text()
    assert_saved(repo, saved / "worktrees/investigate-topic", head, tmp_path)
    # This command writes its report to standard output.
    assert f"saved into {saved}/" in removal.stdout and "commits.bundle" in removal.stdout, removal.stdout


# ---------------------------------------------------------------- the hook


def hook(given: dict):
    done = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(given), capture_output=True, text=True,
                          timeout=300)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout.strip() else None


def expansion(cwd, args, name="main"):
    return {"hook_event_name": "UserPromptExpansion", "command_name": name, "command_args": args, "cwd": str(cwd)}


def submit(cwd, prompt):
    return {"hook_event_name": "UserPromptSubmit", "prompt": prompt, "cwd": str(cwd)}


@pytest.mark.parametrize("given", [
    lambda cwd, line: expansion(cwd, line),
    lambda cwd, line: expansion(cwd, line, "agent-harness:main"),
    lambda cwd, line: submit(cwd, "$main " + line),
    lambda cwd, line: submit(cwd, "$agent-harness:main " + line),
], ids=["claude", "claude-plugin", "codex", "codex-plugin"])
def test_the_hook_runs_the_owners_line_as_typed_and_blocks_it(tmp_path, given):
    repo = make_repo(tmp_path / "repo")
    answer = hook(given(repo, f"drop {FIRST} {AWKWARD}"))
    assert answer["decision"] == "block" and FIRST in answer["reason"], answer
    states = [json.loads(p.read_text()) for p in (repo / "_dev/farm/records").rglob("*.json")]
    states += [json.loads(p.read_text()) for p in (repo / "docs/rows").glob("*.json")]
    assert AWKWARD in [s.get("reason") for s in states if s.get("id") == FIRST]
    listed = hook(given(repo, "ideas"))
    assert listed == {"decision": "block", "reason": todo(repo, "ideas").stdout.rstrip()}


@pytest.mark.parametrize("line", ["investigate topic", f"drop {FIRST}", "idea", f"reopen {FIRST}",
                                  f"merge {FIRST}", f"discard {FAILURE}", "tell topic"])
def test_the_hook_lets_a_line_through_that_needs_the_agents_text(tmp_path, line):
    repo = make_repo(tmp_path / "repo")
    before = everything_recorded(repo)
    for given, event in ((expansion(repo, line), "UserPromptExpansion"),
                         (submit(repo, "$main " + line), "UserPromptSubmit")):
        answer = hook(given)
        assert "decision" not in answer, answer
        assert answer["hookSpecificOutput"]["hookEventName"] == event
        said = answer["hookSpecificOutput"]["additionalContext"]
        assert f"{MAIN} {line}" in said and "<<'EOF'" in said, said
    assert everything_recorded(repo) == before


@pytest.mark.parametrize("prompt", ["Run $main ideas", "$mainly this", "ideas", " $main ideas", "/main ideas",
                                    "$agent-harness:mainly this", "$other:main ideas"])
def test_the_hook_passes_every_other_codex_prompt_untouched(tmp_path, prompt):
    assert hook(submit(tmp_path, prompt)) is None


def test_a_codex_agent_of_the_host_shows_what_the_hook_blocked_the_line_with():
    sys.path.insert(0, str(ROOT))
    from harness.agent_host.codex import CodexAdapter
    adapter = CodexAdapter()
    state = adapter.new_state()

    def told(method, **params):
        return adapter.fold({"s": "out", "line": json.dumps({"method": method, "params": params})}, state)

    def turn(identity, status):
        told("turn/started", turn={"id": identity})
        told("hook/completed", run={"eventName": "userPromptSubmit", "status": status,
                                    "entries": [{"kind": "feedback", "text": "the list"}]})
        return told("turn/completed", turn={"id": identity, "status": "completed"})[-1]

    assert turn("one", "blocked")["text"] == "the list"
    assert "text" not in turn("two", "completed")
