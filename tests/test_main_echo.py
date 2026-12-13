"""Guards for docs/specs/main-echo.md: the skill `main` is one the agent uses
itself, no hook runs the owner's line, and `scripts/main` run by the agent says
in its own output what it did or what it needs.

Each test works on repositories it makes, on the machine `test_main_skill.machine`
gives it.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import random
import shlex
import subprocess
import sys

import yaml

from git_fixtures import reached_without_mark
from test_main_skill import (FIRST, MAIN, ROOT, WORDS, everything_recorded, load_main, machine,  # noqa: F401
                             main, make_repo, script, text_of, tree_copy)

TEMPLATES = ("harness/config/claude-settings.json", "harness/config/codex-hooks.json")
# The hook an earlier install wrote into ~/.claude/settings.json, from this template entry.
EARLIER_HOOK = dict(type="command", timeout=1800,
                    command="AGENT_HARNESS_HOOK=main-command {python} {root}/harness/hooks/main_command.py")


def test_the_skill_main_is_the_agents_to_use_and_no_hook_runs_its_line():
    text = (ROOT / "skills/main/SKILL.md").read_text(encoding="utf-8")
    front = yaml.safe_load(text.split("---")[1])
    assert front["name"] == "main" and "disable-model-invocation" not in front
    assert "/main WORD ARGS" in front["description"] and "$main WORD ARGS" in front["description"]
    policy = yaml.safe_load((ROOT / "skills/main/agents/openai.yaml").read_text())["policy"]
    assert policy["allow_implicit_invocation"] is True
    assert not (ROOT / "harness/hooks/main_command.py").exists()
    for template in TEMPLATES:
        held = (ROOT / template).read_text(encoding="utf-8")
        assert "main-command" not in held and "main_command" not in held, template
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    section = readme.split("## The main session's commands")[1].split("\n## ")[0]
    assert "main_command" not in readme and "hook" not in section.lower()
    assert '[skills.main]\nsource = "skills/main"\nenabled = true' in (ROOT / "registry.toml").read_text()
    ownership = json.loads((ROOT / "skills/main/scripts/script_ownership.json").read_text())
    assert ownership["reviewed_sha256"] == hashlib.sha256(text.encode()).hexdigest()
    for argv in (["scripts/skill_shape/shape_gate.py", "skills/main"], ["scripts/check_skill_lifecycle.py"],
                 ["scripts/non_grill_inventory.py"]):
        done = script(*argv, cwd=ROOT)
        assert done.returncode == 0, done.stdout + done.stderr


def marked(settings: dict) -> dict[str, list[str]]:
    """Each event's commands of the settings that the harness marks as its own."""
    found = {}
    for event, groups in settings.get("hooks", {}).items():
        commands = [hook["command"] for group in groups for hook in group["hooks"]
                    if "AGENT_HARNESS_HOOK=" in hook["command"]]
        if commands:
            found[event] = commands
    return found


def test_an_install_takes_out_the_hook_an_earlier_install_wrote(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)  # the owner's install is not an agent's git
    tree, home = tree_copy(tmp_path / "tree"), tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for variable in ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "GIT_CONFIG_GLOBAL"):
        monkeypatch.delenv(variable, raising=False)
    template = tree / TEMPLATES[0]
    now = template.read_text(encoding="utf-8")
    earlier = json.loads(now)
    earlier["hooks"]["UserPromptExpansion"] = [dict(matcher="main|agent-harness:main", hooks=[EARLIER_HOOK])]
    template.write_text(json.dumps(earlier))
    stub = tree / "harness/hooks/main_command.py"  # the install refuses a hook whose script is missing
    made = not stub.exists()
    if made:
        stub.write_text("")

    def install():
        done = script(tree / "scripts/harnessctl.py", "install", cwd=tree)
        assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
        return json.loads((home / ".claude/settings.json").read_text())

    before = install()
    assert "main-command" in json.dumps(before["hooks"]["UserPromptExpansion"])
    template.write_text(now, encoding="utf-8")
    if made:
        stub.unlink()
    after = install()
    assert "main-command" not in json.dumps(after)
    kept = {event: [c for c in commands if "main-command" not in c] for event, commands in marked(before).items()}
    assert marked(after) == {event: commands for event, commands in kept.items() if commands}
    assert marked(after), "the other marked hooks of the template stay"


def test_no_word_exits_as_a_line_the_hook_handed_on(tmp_path, monkeypatch, capfd):
    repo = make_repo(tmp_path / "repo")
    original = tmp_path / "original"
    original.write_text("x")
    (tmp_path / "new").mkdir()
    module = load_main()
    words = [word for word, _, _ in module.WORDS]
    assert words == list(WORDS)
    # What acts on the machine or starts an agent is recorded and not run.
    ran = []
    real = module.run
    monkeypatch.setattr(module, "run", lambda path, *args, cwd: (
        ran.append(Path(path).name) or 0) if Path(path).name in (
            "harnessctl.py", "supervisor.py", "investigate.py") else real(path, *args, cwd=cwd))
    monkeypatch.chdir(repo)
    sys.path.insert(0, str(ROOT))
    calls = {
        "new": ["new", str(tmp_path / "new"), "--hosting", "local"],
        "idea": ["idea", "An idea."],
        "sort": ["sort"],
        "ready": ["ready"],
        "inv": ["inv", "topic"],
        "tell": ["tell", "topic", "A message."],
        "resume": ["resume", "topic"],
        "receive": ["receive", str(original)],
        "install": ["install"],
        "restart": ["restart"],
    }
    assert list(calls) == words
    given = tmp_path / "given"
    for word, argv in calls.items():
        # A file, since scripts/main reads standard input only from a pipe or a file.
        given.write_text(f"idea-row: {FIRST}\nAn understanding.\n" if word == "inv" else "")
        stdin = given.open()
        monkeypatch.setattr(sys, "stdin", stdin)
        with stdin:
            code = module.main(argv)
        printed = capfd.readouterr()
        assert code == 0, (word, printed.out, printed.err)
    assert ran == ["investigate.py", "investigate.py", "investigate.py", "harnessctl.py", "supervisor.py",
                   "supervisor.py"]


def test_what_the_hook_handed_the_agent_is_now_printed(tmp_path):
    repo = make_repo(tmp_path / "repo")
    before = everything_recorded(repo)
    command = shlex.join([str(MAIN)])
    for argv, what, form in (
            (["idea"], "the idea row's summary", "<the text>"),
            (["tell", "topic"], "the message", "<the text>"),
            (["inv", "topic"], "the idea row and your understanding of the topic",
             "idea-row: ID          (or `summary: TEXT`, to record a new idea row)\n<your understanding>")):
        done = main(*argv, cwd=repo)
        line = " ".join(argv)
        assert done.returncode == 0, (argv, done.stderr)
        assert done.stdout == (
            f"The owner's `main {line}` needs a text only you can write: {what}. Write it from the conversation "
            f"and run this once, and nothing else for it:\n\n{command} {line} <<'EOF'\n{form}\nEOF\n")
    for word in ("sort", "ready"):
        done = main(word, cwd=repo)
        assert done.returncode == 0, done.stderr
        assert done.stdout.startswith(f"The owner's `main {word}`"), done.stdout
    assert everything_recorded(repo) == before


CHARACTERS = ["a", "b", " ", "  ", "'", '"', "$", "$HOME", "$(id)", ";", "\\", "\\n", "`", "\n", "\n\n", "日",
              "本", "語", "。", "「", "」", "EOF"]


def typed_text(rng: random.Random) -> str:
    text = "".join(rng.choice(CHARACTERS) for _ in range(rng.randint(1, 80))).strip()
    # A line that is the delimiter alone would end the here-document.
    return "\n".join(line + "." if line == "EOF" else line for line in text.split("\n")) or "x"


def test_idea_records_a_text_given_through_a_quoted_here_document_as_given(tmp_path):
    repo = make_repo(tmp_path / "repo")
    rng = random.Random(20261212)
    texts = [typed_text(rng) for _ in range(12)]
    held = "".join(texts)
    assert all(each in held for each in ("'", '"', "$", ";", "\\", "\n", "語"))
    for text in texts:
        line = f"{shlex.join([sys.executable, str(MAIN), 'idea'])} <<'EOF'\n{text}\nEOF\n"
        done = script_shell(line, repo)
        assert done.returncode == 0, (text, done.stderr)
        assert text_of(repo, json.loads(done.stdout.splitlines()[0])["id"]) == text


def script_shell(line: str, cwd: Path):
    """LINE as the agent's Bash tool gives it to a shell."""
    return subprocess.run(["bash", "-c", line], cwd=cwd, capture_output=True, text=True, timeout=300)
