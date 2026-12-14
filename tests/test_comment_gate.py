import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys

import pytest

from git_fixtures import unmarked
from test_pr_landing import address, commit, git, write
from test_test_kinds import LANE, copy_of_this_tree, ready_lane

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "scripts/comment_gate.py"
sys.path.insert(0, str(ROOT / "scripts"))
import setup_repo
import todo_v3

MARK = "leak" + "-ok"
SKIP = "skills/xlsx-router/converter"
LINE = re.compile(r"^(?P<path>.+):(?P<line>\d+): (?P<kind>comment|docstring|description|help)$")


@pytest.fixture(autouse=True)
def identity(monkeypatch):
    for variable in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(variable, "Gate Test")
    for variable in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(variable, address("gate", "example.invalid"))


def repository(path, files):
    path.mkdir(parents=True)
    git(path, "init", "-qb", "main")
    for name, content in files.items():
        write(path, name, content)
    return path, commit(path, "Base")


def gate(root, *options, base=None):
    argv = [sys.executable, str(GATE), "--root", str(root), *options]
    if base:
        argv += ["--base", base]
    done = subprocess.run(argv, capture_output=True, text=True, env=unmarked())
    named = [LINE.match(line).groupdict() for line in done.stdout.splitlines()]
    return done.returncode, [(item["path"], int(item["line"]), item["kind"]) for item in named], done.stderr


def stage(root):
    git(root, "add", "-A")


def python_block(rng, index, items):
    lines = [f"def f{index}(value):"]
    if items and rng.random() < 0.7:
        lines.append(f'    """doc {index} {rng.randint(0, 10**6)}"""')
    if items and rng.random() < 0.7:
        lines.append(f"    # note {index} {rng.randint(0, 10**6)}")
    lines += [f"    total = value + {index}", f"    return total * {rng.randint(2, 9)}", ""]
    return "\n".join(lines)


def shell_block(rng, index, items):
    lines = [f"step{index}() {{"]
    if items and rng.random() < 0.7:
        lines.append(f"  # shell note {index} {rng.randint(0, 10**6)}")
    lines += [f"  echo step {index} \"$#\" \"${{#PATH}}\"", "}", ""]
    return "\n".join(lines)


def generated(seed):
    rng = random.Random(seed)
    files = {}
    for number in range(rng.randint(2, 4)):
        blocks = [python_block(rng, number * 10 + each, True) for each in range(rng.randint(2, 4))]
        files[f"pkg/m{number}.py"] = "\n".join(["import argparse", "", *blocks])
    for number in range(rng.randint(1, 2)):
        blocks = [shell_block(rng, number * 10 + each, True) for each in range(rng.randint(2, 3))]
        files[f"bin/s{number}.sh"] = "\n".join(["#!/bin/bash", "", *blocks])
    return files


def added_item(rng, name, text, number):
    lines = text.split("\n")
    if name.endswith(".py"):
        kind = rng.choice(("comment", "trailing", "docstring", "help", "description"))
        if kind == "comment":
            lines.insert(0, f"# added {number}")
            return "\n".join(lines), (1, "comment")
        if kind == "trailing":
            lines.append(f"extra = 1  # added {number}")
            return "\n".join(lines), (len(lines), "comment")
        if kind == "docstring":
            lines += [f"def added{number}():", f'    """added {number}"""', "    return 1", ""]
            return "\n".join(lines), (len(lines) - 2, "docstring")
        if kind == "help":
            lines += ["parser = argparse.ArgumentParser()", f'parser.add_argument("--x", help="added {number}")', ""]
            return "\n".join(lines), (len(lines) - 1, "help")
        lines += [f'parser = argparse.ArgumentParser(description="added {number}")', ""]
        return "\n".join(lines), (len(lines) - 1, "description")
    lines.append(f"echo done # added {number}")
    return "\n".join(lines), (len(lines), "comment")


@pytest.mark.parametrize("seed", range(10))
def test_generated_files_name_what_a_change_adds_and_nothing_a_change_moves_or_removes(tmp_path, seed):
    rng = random.Random(seed)
    files = generated(seed)
    repo, base = repository(tmp_path / "repo", files)

    assert gate(repo, base=base) == (0, [], "")

    for name in files:
        write(repo, name, files[name] + "\nTAIL = 1\n" if name.endswith(".py") else files[name] + "\ntrue\n")
    assert gate(repo, base=base) == (0, [], "")
    for name, text in files.items():
        write(repo, name, text)

    name = rng.choice(sorted(files))
    text, (line, kind) = added_item(rng, name, files[name], seed)
    write(repo, name, text)
    assert gate(repo, base=base) == (1, [(name, line, kind)], "")
    write(repo, name, files[name])

    for name, text in files.items():
        stripped = [line for line in text.split("\n") if not line.lstrip().startswith(("#", '"""'))
                    or line.startswith("#!")]
        write(repo, name, "\n".join(stripped))
    assert gate(repo, base=base) == (0, [], "")


@pytest.mark.parametrize("seed", range(6))
def test_moving_reordering_and_renaming_add_nothing(tmp_path, seed):
    rng = random.Random(seed)
    files = generated(seed)
    repo, base = repository(tmp_path / "repo", files)
    git(repo, "config", "diff.renameLimit", "1")
    python = sorted(name for name in files if name.endswith(".py"))

    blocks = files[python[0]].split("\n\n")
    rng.shuffle(blocks)
    write(repo, python[0], "\n\n".join(blocks))
    assert gate(repo, base=base) == (0, [], "")

    if len(python) > 1:
        first, second = files[python[0]], files[python[1]]
        moved = first.split("\n\n")[-1]
        write(repo, python[0], "\n\n".join(first.split("\n\n")[:-1]))
        write(repo, python[1], second + "\n\n" + moved)
        assert gate(repo, base=base) == (0, [], "")

    for name in files:
        write(repo, name, files[name])
    for name in sorted(files):
        git(repo, "mv", name, name.replace("/", "/renamed_"))
        extension = ".py" if name.endswith(".py") else ".sh"
        write(repo, name.replace("/", "/renamed_"),
              files[name] + ("\nREWRITTEN = 1\n" if extension == ".py" else "\ntrue\n"))
    stage(repo)
    assert gate(repo, base=base) == (0, [], "")


def test_an_added_mark_after_code_is_named_with_every_other_item_of_its_file(tmp_path):
    repo, base = repository(tmp_path / "repo", {"tool.py": "value = 1\n"})
    write(repo, "tool.py", f'value = 1  # {MARK}\n"""not a docstring"""\n# alone\ndef f():\n    """doc"""\n')
    code, found, _ = gate(repo, base=base)
    assert code == 1
    assert found == [("tool.py", 1, "comment"), ("tool.py", 3, "comment"), ("tool.py", 5, "docstring")]


KEPT = '''import argparse
text = "a # b"
more = """
# not a comment
"""
parser = argparse.ArgumentParser(prog="p", epilog="printed")
parser.add_argument("--hidden", help=argparse.SUPPRESS)
help_text = "printed to the user"
cli_help_text = "printed to the user too"
'''
SHELL_KEPT = '''#!/bin/bash
name=value
echo "$#" "${#name}" "a # b"
cat <<EOF
# inside a heredoc
EOF
'''


def test_text_a_program_prints_and_hashes_inside_strings_are_not_named(tmp_path):
    repo, base = repository(tmp_path / "repo", {"keep.txt": "x\n"})
    write(repo, "tool.py", KEPT)
    write(repo, "tool.sh", SHELL_KEPT)
    stage(repo)
    assert gate(repo, base=base) == (0, [], "")


@pytest.mark.parametrize("name, text, expected", [
    ("a.py", "value = 1  # noqa: F401\n", [("a.py", 1, "comment")]),
    ("a.py", "value = 1  # type: ignore\n", [("a.py", 1, "comment")]),
    ("a.py", f"value = 1  # {MARK}\n", [("a.py", 1, "comment")]),
    ("a.py", f"# {MARK}\nvalue = 1\n", [("a.py", 1, "comment")]),
    ("a.py", "# -*- coding: utf-8 -*-\nvalue = 1\n", [("a.py", 1, "comment")]),
    ("a.sh", "#!/bin/bash\n# shellcheck disable=SC2086\ntrue\n", [("a.sh", 2, "comment")]),
    ("a.sh", f"#!/bin/bash\ntrue # {MARK}\n", [("a.sh", 2, "comment")]),
    ("a.py", "import argparse\np = argparse.ArgumentParser()\nsub = p.add_subparsers(help='h', description='d')\n",
     [("a.py", 3, "description"), ("a.py", 3, "help")]),
])
def test_a_comment_a_tool_reads_is_an_item_like_any_other(tmp_path, name, text, expected):
    repo, base = repository(tmp_path / "repo", {"keep.txt": "x\n"})
    write(repo, name, text)
    stage(repo)
    code, found, _ = gate(repo, base=base)
    assert (code, sorted(found)) == (1, sorted(expected))


def test_a_file_that_does_not_parse_or_is_not_utf8_is_named(tmp_path):
    repo, base = repository(tmp_path / "repo", {"keep.txt": "x\n"})
    write(repo, "broken.py", "def f(:\n")
    write(repo, "latin.py", b"# coding: latin-1\nvalue = '\xe9'\n")
    stage(repo)
    code, found, error = gate(repo, base=base)
    assert code == 1 and found == []
    assert "broken.py" in error and "latin.py" in error


def test_skipped_paths_are_not_judged(tmp_path):
    repo, base = repository(tmp_path / "repo", {"keep.txt": "x\n"})
    write(repo, f"{SKIP}/tool.py", "# kept\n")
    write(repo, "tool.py", "# judged\n")
    stage(repo)
    assert gate(repo, "--skip", SKIP, base=base) == (1, [("tool.py", 1, "comment")], "")


def hosted(tmp_path):
    repo, base = repository(tmp_path / "repo", {"tool.py": "value = 1\n", "other.py": "other = 1\n"})
    write(repo, ".agent-harness.json", json.dumps(dict(
        service="github", repository="example/repo", remote="origin", main_branch="main")) + "\n")
    commit(repo, "Config")
    remote = tmp_path / "remote.git"
    git(repo, "init", "-q", "--bare", str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    return repo, remote


def state(repo, remote):
    return (git(repo, "for-each-ref"), git(repo, "rev-list", "--objects", "--all"),
            git(remote, "for-each-ref"), git(remote, "count-objects", "-v"))


def test_without_a_base_the_gate_judges_from_the_merge_base_with_the_selected_main_and_changes_nothing(tmp_path):
    repo, remote = hosted(tmp_path)
    git(repo, "switch", "-qc", "lane/x")
    write(repo, "tool.py", "# added on the lane\nvalue = 1\n")
    commit(repo, "Lane")
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", "main", str(remote), str(other))
    write(other, "other.py", "# added on the moved main\nother = 1\n")
    commit(other, "Moved")
    git(other, "push", "-q", "origin", "main")
    before = state(repo, remote)

    assert gate(repo) == (1, [("tool.py", 1, "comment")], "")
    assert state(repo, remote) == before


def test_a_lane_that_adds_prose_is_not_landed_and_lands_once_it_is_taken_out(tmp_path):
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    refused = ready_lane(tmp_path / "one", "local", changes={"tool.py": "# a comment\nvalue = 1\n"})
    integrate = refused.integrate
    _, candidate = integrate.build_candidate(refused.repo, LANE, refused.base, refused.head)
    with pytest.raises(ValueError) as stopped:
        integrate.check_merge_candidate(refused.repo, candidate, refused.base)
    assert "tool.py:1: comment" in str(stopped.value)

    clean = ready_lane(tmp_path / "two", "local", changes={"tool.py": "value = 1\n"})
    _, candidate = clean.integrate.build_candidate(clean.repo, LANE, clean.base, clean.head)
    clean.integrate.check_merge_candidate(clean.repo, candidate, clean.base)


COMMON = todo_v3.COMMON_CHECK
OTHERS = 'python3 "$HOME/harness/agent-harness/scripts/comment_gate.py" --root .'


def test_the_check_command_of_a_repository_is_its_line_then_the_gate(tmp_path):
    repo, base = repository(tmp_path / "repo", {"keep.txt": "x\n"})
    assert todo_v3.check_command(repo) == f"{COMMON} && {OTHERS}"
    assert todo_v3.main_check_command(repo, "main") == f"{COMMON} && {OTHERS}"
    write(repo, ".agent-harness-check", "echo own line\n")
    commit(repo, "Check")
    assert todo_v3.check_command(repo) == f"echo own line && {OTHERS}"
    assert todo_v3.main_check_command(repo, "main") == f"echo own line && {OTHERS}"


def test_in_agent_harness_the_gate_runs_from_the_tree_itself_and_skips_the_converter(tmp_path, monkeypatch):
    from harness.farm import home
    repo, base = repository(tmp_path / "repo", {".agent-harness-check": "echo own line\n"})
    monkeypatch.setattr(home, "home_checkout", lambda: repo.resolve())
    own = f"python3 scripts/comment_gate.py --root . --skip {SKIP}"
    assert todo_v3.check_command(repo) == f"echo own line && {own}"
    assert todo_v3.main_check_command(repo, "main") == f"echo own line && {own}"


def test_no_other_script_of_agent_harness_runs_the_gate():
    listed = git(ROOT, "ls-files", "-z").split("\0")
    holders = []
    for name in filter(None, listed):
        path = ROOT / name
        if not path.is_file() or name.startswith(("_dev/", "docs/", "data/", "tests/")):
            continue
        if name.endswith((".py", ".sh")) and "comment_gate" in path.read_text(encoding="utf-8", errors="replace"):
            holders.append(name)
    assert holders == ["scripts/todo_v3.py"]


def test_the_check_command_runs_the_gate_in_a_repository_it_checks(tmp_path):
    repo, base = repository(tmp_path / "repo", {".agent-harness-check": "true\n", "keep.txt": "x\n"})
    write(repo, ".agent-harness.json", json.dumps(dict(service="local", main_branch="main")) + "\n")
    commit(repo, "Config")
    git(repo, "switch", "-qc", "lane/x")
    write(repo, "tool.py", "# a comment\nvalue = 1\n")
    commit(repo, "Lane")
    command = todo_v3.check_command(repo)
    done = subprocess.run(command, shell=True, cwd=repo, capture_output=True, text=True, env=unmarked())
    assert done.returncode == 1 and "tool.py:1: comment" in done.stdout, done.stdout + done.stderr
    write(repo, "tool.py", "value = 1\n")
    commit(repo, "Taken out")
    done = subprocess.run(command, shell=True, cwd=repo, capture_output=True, text=True, env=unmarked())
    assert done.returncode == 0, done.stdout + done.stderr


def test_setup_replaces_the_old_fifth_rule_once_and_writes_the_new_one_where_there_is_none(tmp_path):
    old = tmp_path / "old"
    write(old, "CONTRIBUTING.md", setup_repo.CONTRIBUTING + setup_repo.OLD_CHECK_RULE)
    setup_repo.check_file(old)
    text = (old / "CONTRIBUTING.md").read_text()
    assert text.count(setup_repo.CHECK_RULE) == 1 and setup_repo.OLD_CHECK_RULE not in text
    setup_repo.check_file(old)
    assert (old / "CONTRIBUTING.md").read_text() == text

    fresh = tmp_path / "fresh"
    write(fresh, "CONTRIBUTING.md", setup_repo.CONTRIBUTING)
    setup_repo.check_file(fresh)
    assert (fresh / "CONTRIBUTING.md").read_text().count(setup_repo.CHECK_RULE) == 1
    assert "comment gate" in setup_repo.CHECK_RULE


def test_a_repository_set_up_with_local_hosting_refuses_added_prose_and_accepts_it_taken_out(tmp_path):
    home = tmp_path / "home"
    copy_of_this_tree(home / "harness/agent-harness")
    cache = os.environ.get("AGENT_HARNESS_CACHE", str(Path.home() / ".cache/agent-harness"))
    env = unmarked(dict(os.environ, HOME=str(home), AGENT_HARNESS_CACHE=cache,
                        GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL=address("test", "example.invalid"),
                        GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL=address("test", "example.invalid")))
    root = tmp_path / "new"
    root.mkdir()
    made = subprocess.run([sys.executable, str(home / "harness/agent-harness/scripts/setup_repo.py"),
                           "--root", str(root), "--hosting", "local"], capture_output=True, text=True, env=env)
    assert made.returncode == 0, made.stdout + made.stderr
    git(root, "switch", "-qc", "lane/x")
    write(root, "tool.py", "# a comment\nvalue = 1\n")
    commit(root, "Adds prose")
    command = todo_v3.check_command(root)
    refused = subprocess.run(command, shell=True, cwd=root, capture_output=True, text=True, env=env)
    assert refused.returncode == 1 and "tool.py:1: comment" in refused.stdout, refused.stdout + refused.stderr
    write(root, "tool.py", "value = 1\n")
    commit(root, "Takes it out")
    accepted = subprocess.run(command, shell=True, cwd=root, capture_output=True, text=True, env=env)
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
