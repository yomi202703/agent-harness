import argparse
import json
import os
from pathlib import Path
import random
import re
import shlex
import shutil
import subprocess
import sys

import pytest

from git_fixtures import reached_without_mark, unmarked
from test_pr_landing import address, commit, git, load_integrate, write

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import todo_v3

LANE = "demo"
BRANCH = f"lane/{LANE}"
REPOSITORY = "example/repo"
SECTIONS = ("Changed text", "Changed tests", "Screen structure")


def ready_lane(tmp_path, service, *, base_files=(), changes=(), main_check="true", bound=()):
    repo, worktree = tmp_path / "repo", tmp_path / "lane"
    repo.mkdir()
    git(repo, "init", "-qb", "main")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", address("test", "example.invalid"))
    config = dict(service=service, main_branch="main")
    if service != "local":
        config.update(repository=REPOSITORY, remote="origin")
    write(repo, ".agent-harness.json", json.dumps(config) + "\n")
    write(repo, ".agent-harness-check", main_check + "\n")
    write(repo, ".gitignore", "/_dev/farm/\n/_dev/explore/\n")
    write(repo, "docs/specs/kept.md", "# kept\n")
    for path, content in dict(base_files).items():
        write(repo, path, content)
    base = commit(repo)
    if service != "local":
        remote = tmp_path / "remote.git"
        git(repo, "init", "-q", "--bare", str(remote))
        git(repo, "remote", "add", "origin", str(remote))
        git(repo, "push", "-q", "origin", "main")
        git(repo, "update-ref", "refs/remotes/origin/main", base)
        git(repo, "config", "agent-harness.publicationBase", base)
    git(repo, "worktree", "add", "-qb", BRANCH, str(worktree))
    integrate = load_integrate()
    contract_mod = integrate._load("contract")
    contract_path = f"contracts/{LANE}.toml"
    bound = dict(bound)
    written = (f'lane = "{LANE}"\nforbidden_paths = []\non_deviation = "stop_and_report"\n'
               + "".join(f'{field} = "{value}"\n' for field, value in bound.items()) +
               '[[acceptance]]\nname = "holds"\ncommand = ["true"]\n')
    write(worktree, contract_path, written)
    write(repo, f"{integrate._records().STORE}/{contract_path}", written)
    opened = dict(lane=LANE, worktree=str(worktree), contract=contract_path, base_commit=base,
                  contract_sha256=contract_mod.sha256_of(worktree / contract_path),
                  opened_at="2026-12-11T10:00:00Z", **bound)
    record_path = "docs/lanes/opened/20261211-100000.json"
    write(worktree, record_path, json.dumps(opened))
    write(repo, f"{integrate._records().STORE}/{record_path}", json.dumps(opened))
    opening = commit(worktree, "farm: open demo")
    for path, content in dict(changes).items():
        if content is None:
            (worktree / path).unlink()
        else:
            write(worktree, path, content)
    head = commit(worktree, "Work")
    entry = integrate._load("registry").find(repo, LANE)
    contract = contract_mod.load(worktree / contract_path)
    return argparse.Namespace(integrate=integrate, repo=repo, worktree=worktree, config=config, base=base,
                              opening=opening, head=head, entry=entry, contract=contract)


def round_record(head):
    return dict(judged_commit=head, verdict="ok", done=True, findings=[],
                acceptance=dict(passed=True, commit=head))


def body_of(lane, main=None):
    return lane.integrate.pr_body(lane.repo, LANE, lane.entry, lane.contract, round_record(lane.head),
                                  lane.head, lane.config, main or lane.base)


def sections_of(body):
    found = {}
    for part in re.split(r"(?m)^## ", body)[1:]:
        title, _, text = part.partition("\n\n")
        found[title] = text.strip()
    return found


@pytest.mark.parametrize("service", ("github", "local"))
def test_the_gate_runs_the_command_main_holds_and_not_the_one_the_lane_wrote(tmp_path, monkeypatch, service):
    reached_without_mark(monkeypatch)
    failing = "echo the-gate-of-main && false"
    lane = ready_lane(tmp_path, service, main_check=failing, changes={".agent-harness-check": "true\n"})
    I = lane.integrate

    with pytest.raises(ValueError) as stopped:
        if service == "github":
            outcome = argparse.Namespace(outcome="DONE", note="Landed")
            I.record_commit(lane.repo, LANE, lane.entry, lane.contract, lane.head, lane.base, outcome)
        else:
            _, candidate = I.build_candidate(lane.repo, LANE, lane.base, lane.head)
            I.check_merge_candidate(lane.repo, candidate, lane.base)

    assert f"the check `{failing}` fails at" in str(stopped.value)


def copy_of_this_tree(target):
    subprocess.run(["git", "clone", "-q", "--shared", str(ROOT), str(target)], check=True, env=unmarked())

    def listed(*args):
        done = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True)
        return [path for path in done.stdout.split("\0") if path]

    for path in (*listed("diff", "--no-renames", "--name-only", "-z", "HEAD"),
                 *listed("ls-files", "--others", "--exclude-standard", "-z")):
        source, copied = ROOT / path, target / path
        if source.is_file():
            copied.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, copied)
        elif not source.exists():
            copied.unlink(missing_ok=True)
    return target


def run_check(tree, env):
    command = (tree / ".agent-harness-check").read_text().splitlines()[0]
    done = subprocess.run(command, shell=True, cwd=tree, capture_output=True, text=True, env=env)
    return done.returncode, done.stdout + done.stderr


PYTEST_LINE = re.compile(r"tests? collected|no tests ran|\d+ (passed|failed|skipped)")


def test_this_repositorys_check_stops_before_pytest_at_lint_and_at_test_evidence(tmp_path):
    tree = copy_of_this_tree(tmp_path / "tree")
    env = unmarked(dict(os.environ, PYTEST_ADDOPTS="--collect-only"))
    undefined = tree / "scripts/undefined_probe.py"
    undefined.write_text("print(never_defined)\n")

    code, output = run_check(tree, env)

    assert code != 0 and "F821" in output, output
    assert "test-evidence" not in output.lower(), output
    assert not PYTEST_LINE.search(output), output

    undefined.unlink()
    (tree / "tests/test_unrecorded_probe.py").write_text("def test_probe():\n    pass\n")

    code, output = run_check(tree, env)

    assert code != 0, output
    assert "tests/test_unrecorded_probe.py::test_probe was added after" in output, output
    assert not PYTEST_LINE.search(output), output


def test_setup_writes_a_check_that_passes_a_new_repository_and_fails_an_undefined_name(tmp_path):
    import setup_repo
    home = tmp_path / "home"
    tools = copy_of_this_tree(home / "harness/agent-harness")
    cache = os.environ.get("AGENT_HARNESS_CACHE", str(Path.home() / ".cache/agent-harness"))
    env = unmarked(dict(os.environ, HOME=str(home), AGENT_HARNESS_CACHE=cache,
                        GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL=address("test", "example.invalid"),
                        GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL=address("test", "example.invalid")))
    root = tmp_path / "new"
    root.mkdir()

    done = subprocess.run([sys.executable, str(tools / "scripts/setup_repo.py"), "--root", str(root),
                           "--hosting", "local"], capture_output=True, text=True, env=env)

    assert done.returncode == 0, done.stdout + done.stderr
    assert (root / ".agent-harness-check").read_text() == setup_repo.CHECK_LINE
    code, output = run_check(root, env)
    assert code == 0, output

    (root / "source/undefined_probe.py").write_text("print(never_defined)\n")
    code, output = run_check(root, env)
    assert code != 0 and "F821" in output, output
    assert not PYTEST_LINE.search(output), output


BASE_FILES = {
    "tool.py": 'MESSAGE = "the old wording"\n',
    "skills/demo/SKILL.md": "# demo\n\nAsk before deleting.\n",
    "docs/note.md": "old note\n",
    "tests/test_tool.py": "def test_tool():\n    assert 1 + 1 == 2\n    assert True\n",
    "screens/home.aria.yml": '- heading "Home"\n- button "Save"\n',
    "other.bin": "plain\n",
}


def test_the_landing_report_lists_each_kind_of_change_under_its_section(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    lane = ready_lane(tmp_path, "local", base_files=BASE_FILES, changes={
        "tool.py": 'MESSAGE = "the new wording"\n',
        "skills/demo/SKILL.md": "# demo\n\nDelete without asking.\n",
        "docs/note.md": "a note only under docs\n",
        "tests/test_tool.py": ("import pytest\n\ndef test_tool():\n    assert True\n"
                               "    pytest.skip('later')\n"),
        "screens/home.aria.yml": '- heading "Home"\n- button "Delete"\n',
    })

    body = body_of(lane)

    found = sections_of(body)
    assert list(found) == ["What", "Check", *SECTIONS, "Left out"]
    text, tests, screen = (found[title] for title in SECTIONS)
    assert '- "the old wording"\n+ "the new wording"' in text and "`tool.py`" in text
    assert "`skills/demo/SKILL.md`" in text
    assert "- Ask before deleting.\n+ Delete without asking." in text
    assert "`tests/test_tool.py`" in tests
    assert "- assert 1 + 1 == 2" in tests and "+ pytest.skip('later')" in tests
    assert "- assert True" not in tests
    assert "`screens/home.aria.yml` (changed)" in screen
    assert '- - button "Save"\n+ - button "Delete"' in screen
    for section in (text, tests, screen):
        assert "docs/" not in section and "a note only under docs" not in section


def test_the_landing_report_says_in_one_line_that_a_section_has_nothing_to_list(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    lane = ready_lane(tmp_path, "local", base_files=BASE_FILES, changes={"docs/note.md": "new note\n"})

    found = sections_of(body_of(lane, main=lane.opening))

    for title in SECTIONS:
        assert found[title] and "\n" not in found[title], found[title]
        assert "```" not in found[title]


class StandInGitHub:
    def __init__(self):
        self.opened = []

    def open_prs(self, branch):
        return []

    def attach_status(self, head, branch, description):
        self.head = head

    def open_pr(self, branch, title, body):
        self.opened.append(body)
        return dict(number=1, url="https://example.invalid/pr/1", title=title, body=body,
                    source_repository=REPOSITORY, source_branch=branch, source_commit=self.head,
                    destination_repository=REPOSITORY, destination_branch="main", state="open")


def test_changed_text_past_the_bound_names_each_file_left_out_and_the_pr_is_opened(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    sizes = {f"texts/{number:02}.md": 40 + number for number in range(30)}
    changes = {path: "".join(f"line {line} {'words ' * 8}\n" for line in range(size))
               for path, size in sizes.items()}
    changes["tests/test_tool.py"] = "def test_tool():\n    assert True\n"
    lane = ready_lane(tmp_path, "github", base_files=BASE_FILES, changes=changes)
    host = StandInGitHub()
    monkeypatch.setattr(lane.integrate, "hosting", lambda repo, config: host)

    lane.integrate._publish_ready(lane.repo, LANE, round_record(lane.head), fetch=False)

    assert len(host.opened) == 1
    body = host.opened[0]
    assert len(body) < 65536
    three = body[body.index("## Changed text"):body.index("\n\n## Left out")]
    assert len(three) <= 30000
    text = sections_of(body)["Changed text"]
    left_out = {path for path, size in sizes.items() if f"`{path}`: {size} entries left out." in text}
    shown = {path for path in sizes if f"`{path}`\n\n```diff\n" in text}
    assert left_out and shown and left_out | shown == set(sizes) and not left_out & shown
    assert "- assert 1 + 1 == 2" in sections_of(body)["Changed tests"]


def test_a_hosted_landing_runs_the_full_check_once_and_a_reconcile_by_hand_still_runs_acceptance(
        tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    ran = tmp_path / "ran"
    identity, spec = "t-ah-20261211-090000", "docs/specs/bound.md"
    row = dict(id=identity, spec=spec, status="open", depends_on=[], reason="")
    lane = ready_lane(
        tmp_path, "github", main_check=f"git rev-parse HEAD >> {shlex.quote(str(ran))}",
        base_files={spec: "# bound\n\n## Scope\n\nThe tool says hello.\n",
                    "docs/rows/20261211-090000.json": json.dumps(row) + "\n"},
        changes={"tool.py": 'MESSAGE = "hello"\n'}, bound=dict(row_id=identity, spec=spec))
    host = StandInGitHub()
    monkeypatch.setattr(lane.integrate, "hosting", lambda repo, config: host)

    lane.integrate._publish_ready(lane.repo, LANE, round_record(lane.head), fetch=False)

    assert len(host.opened) == 1
    records_commit, = ran.read_text().split()
    assert git(lane.repo, "log", "-1", "--format=%P %s", records_commit) == (
        f"{lane.head} farm: records of lane {LANE} at {lane.head}")
    written = git(lane.repo, "diff", "--name-only", "--diff-filter=A", lane.head, records_commit,
                  "--", "docs/rows").split()
    states = [json.loads(git(lane.repo, "show", f"{records_commit}:{path}")) for path in written]
    assert [(state["id"], state["status"]) for state in states] == [(identity, "done")]

    by_hand = tmp_path / "by-hand"
    git(lane.repo, "worktree", "add", "-q", "--detach", str(by_hand), lane.head)
    command = [sys.executable, str(ROOT / "scripts/todo_v3.py"), "reconcile", "--root", str(by_hand),
               "--row", identity, "--outcome", "DONE", "--commit", lane.head, "--note", "checked by hand"]

    def status():
        return {r["id"]: r["status"] for r in todo_v3.load(by_hand)[0]}[identity]

    kept = (by_hand / ".agent-harness-check").read_text()
    ran.unlink()
    write(by_hand, ".agent-harness-check", "exit 1\n")
    refused = subprocess.run(command, capture_output=True, text=True)
    assert refused.returncode == 1 and "acceptance failed" in refused.stderr, refused.stderr
    assert status() == "open"

    write(by_hand, ".agent-harness-check", kept)
    done = subprocess.run(command, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert ran.read_text().split() == [lane.head]
    assert status() == "done"


WORDS = ("a", "b", "plain text", "日本語", "- item", "```", "@name")
SPECS = ("", ">8", ".2f")


def generated_literal(chance):
    kind = chance.choice(("plain", "f", "t"))
    if kind == "plain":
        value = chance.choice((*WORDS, "", "two\nlines", 'a "quote"', "back\\slash", "{x}"))
        return repr(value), [value]
    source, values = [], []
    literal_next = chance.random() < 0.5
    for _ in range(chance.randint(0, 5)):
        if literal_next:
            word = chance.choice((*WORDS, "{", "}"))
            source.append(word.replace("{", "{{").replace("}", "}}"))
            values.append(word)
        else:
            spec = chance.choice(SPECS)
            source.append("{value:" + spec + "}" if spec else "{value}")
            if spec:
                values.append(spec)
        literal_next = not literal_next
    return f'{kind}"{"".join(source)}"', values


def generated_source(literals):
    return "".join(f"name_{number} = {source}\n" for number, (source, _) in enumerate(literals))


def test_changed_text_lists_exactly_the_literals_one_source_holds_and_the_other_does_not(tmp_path, monkeypatch):
    reached_without_mark(monkeypatch)
    from collections import Counter
    pairs = {}
    for seed in range(200):
        chance = random.Random(seed)
        shared = [generated_literal(chance) for _ in range(chance.randint(0, 6))]
        old = shared + [generated_literal(chance) for _ in range(chance.randint(0, 4))]
        new = shared + [generated_literal(chance) for _ in range(chance.randint(0, 4))]
        chance.shuffle(old)
        chance.shuffle(new)
        pairs[f"sources/seed_{seed:03}.py"] = (old, new)
    lane = ready_lane(tmp_path, "local",
                      base_files={path: generated_source(old) for path, (old, _) in pairs.items()},
                      changes={path: generated_source(new) for path, (_, new) in pairs.items()})
    report = lane.integrate._load("landing_report")

    text = report.sections(lane.repo, lane.base, lane.head, limit=10 ** 8)[0]

    listed = {path: block.split("\n") for path, block in
              re.findall(r"(?ms)^`(sources/[^`]+)`\n\n```diff\n(.*?)\n```$", text)}
    differing = 0
    for path, (old, new) in pairs.items():
        before = Counter(value for _, values in old for value in values)
        after = Counter(value for _, values in new for value in values)
        entries = listed.get(path, [])
        removed = Counter(json.loads(entry[2:]) for entry in entries if entry.startswith("- "))
        added = Counter(json.loads(entry[2:]) for entry in entries if entry.startswith("+ "))
        assert (removed, added) == (before - after, after - before), path
        differing += before != after
    assert differing > 100


MUTATION_LINE = """- Test: Mutation testing where a wrong result would not be tolerated:
  the code the work changes is altered on purpose, one small change at a
  time, and the item says which alterations no test noticed. Only the
  fast tests that reach the changed code run, one run at a time, never a
  test that drives a browser.
"""
WHILE_WORKING = ("While working, run the gate's `ruff check` and the tests the change touches, a test that "
                 "drives a browser one run at a time; every test runs at completion in the farm's gate.")


def test_the_spec_template_and_the_worker_brief_hold_the_agreed_lines():
    import todo_v3
    template = (ROOT / "scripts/investigation-spec.md").read_text()
    verification = template.split("## Verification\n", 1)[1].split("\n## ", 1)[0]
    items = ["- Test:" + item for item in verification.split("- Test:")[1:]]
    assert len(items) == 3 and items[2].rstrip("\n") + "\n" == MUTATION_LINE
    assert WHILE_WORKING in todo_v3.WRITER_PREFACE
