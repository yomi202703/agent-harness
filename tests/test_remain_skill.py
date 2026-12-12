"""Guards for docs/specs/remain-skill.md: `main sort` and `main ready`, which
hand the agent a file to read, the one records PR of the merges and discards an
answer names, and the WORD `inv`.

Each test works on repositories it makes, on the machine `test_main_skill.machine`
gives it. The hosting service is a bare repository and a stand-in `gh`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import random
import re
import shlex
import subprocess
import sys

import pytest

from git_fixtures import configure, reached_without_mark, unmarked
from test_main_skill import (AGENT_WRITES, AWKWARD, FAILURE, FIRST, MAIN, ROOT, SECOND, THIRD, WORDS,
                             expansion, hook, investigation, listed_file, machine,  # noqa: F401
                             main, make_repo, script, status_of, submit, todo, typed, working)
from test_pr_landing import commit, git, write

import row_save  # test_main_skill put harness/farm on the path
import todo_v3

FOURTH, FIFTH = "t-ah-20260101-000005", "t-ah-20260101-000006"
TAKEN, LOOSE = "f-ah-20260101-000007", "f-ah-20260101-000008"
REPLACED = ("ideas", "failures", "merge", "discard", "drop", "split", "reopen")
# What `sort` adds to what `todo_v3.py ideas --row` prints of a row.
ADDED = ("held_lines", "drop_saves_into")


def failure(repo, identity, premise="A premise.", broke="It broke."):
    write(repo, f"docs/failures/records/{identity}.json", json.dumps(dict(
        id=identity, premise=premise, source="A source.", broke=broke, decision="UNKNOWN",
        provenance="date=2026-01-01; actor=test; model=none; basis=test; observed=2026-01-01; git=0000000"),
        ensure_ascii=False))


def idea_row(identity, text, **more):
    return dict(id=identity, spec=None, status="idea", depends_on=[], reason="", summary=text,
                summary_date="2026-01-01", **more)


def open_row(repo, identity, name, title, **more):
    write(repo, f"docs/specs/{name}.md", f"# {title}\n\n## Scope\n\nSomething.\n")
    return {**dict(id=identity, spec=f"docs/specs/{name}.md", status="open", depends_on=[], reason=""), **more}


def record_row(repo, stamp, row):
    write(repo, f"docs/rows/{stamp}.json", json.dumps(row, ensure_ascii=False))


def printed(repo, mode, *args) -> list[dict]:
    done = todo(repo, mode, *args)
    assert done.returncode == 0, done.stderr
    return [json.loads(line) for line in done.stdout.splitlines()]


def everything_in(repo: Path):
    """Every file of the checkout with its bytes, its HEAD and its refs."""
    files = {str(path.relative_to(repo)): path.read_bytes() for path in repo.rglob("*")
             if path.is_file() and ".git" not in path.relative_to(repo).parts}
    return files, git(repo, "rev-parse", "HEAD"), git(repo, "for-each-ref")


def assert_holds_what_todo_prints(content: dict, repo: Path):
    identities = [row["id"] for row in printed(repo, "ideas")]
    assert [row["id"] for row in content["idea_rows"]] == identities
    if identities:
        whole = printed(repo, "ideas", *(word for row in identities for word in ("--row", row)))
        assert [{k: v for k, v in row.items() if k not in ADDED} for row in content["idea_rows"]] == whole
    assert content["failures"] == printed(repo, "failures")
    assert set(content) == {"repository", "idea_rows", "failures"}


# ---------------------------------------------------------------- sort


def sortable(root: Path) -> Path:
    """Idea rows with paragraphs longer than the listing cuts at, one of them
    holding a failure, one an investigation with a draft Spec, and two failures
    no row has taken up."""
    repo = make_repo(root)
    long = "A long paragraph. " * 20 + AWKWARD
    record_row(repo, "20260102-000001", idea_row(FIRST, f"{long}\n\n{'長い段落。' * 80}\n\nShort.", failures=[TAKEN]))
    failure(repo, TAKEN, "A taken premise.")
    failure(repo, LOOSE, "Another premise " + "x" * 400, "It broke\nover two lines.")
    commit(repo)
    investigation(repo, "topic", SECOND)
    return repo


def test_sort_writes_every_idea_row_and_loose_failure_whole_and_changes_nothing(tmp_path):
    repo = sortable(tmp_path / "repo")
    before = everything_in(repo)
    done = typed("sort", repo)
    assert done.returncode == AGENT_WRITES, done.stdout + done.stderr
    content = listed_file(done.stdout)
    assert content["repository"] == str(repo)
    assert_holds_what_todo_prints(content, repo)
    rows = {row["id"]: row for row in content["idea_rows"]}
    assert max(len(part["text"]) for part in rows[FIRST]["paragraphs"]) > todo_v3.IDEA_CUT
    assert rows[FIRST]["failures"] == [TAKEN]
    assert sorted(each["id"] for each in content["failures"]) == [FAILURE, LOOSE]
    assert rows[SECOND]["investigation"] == "topic"
    assert rows[SECOND]["held_lines"] == row_save.held_lines(repo, SECOND)
    assert any("_dev/explore/topic/topic.md" in line for line in rows[SECOND]["held_lines"])
    assert rows[SECOND]["drop_saves_into"] == f"{repo}/outputs/removed/{SECOND}/"
    assert all(not set(ADDED) & set(rows[each]) for each in (FIRST, THIRD))
    name, = [line for line in done.stdout.splitlines() if line.endswith(".json")]
    assert not Path(name).resolve().is_relative_to(repo)
    for command in ("merge", "discard", "drop"):
        assert f"todo_v3.py {command} --root {repo} " in done.stdout, command
    assert everything_in(repo) == before
    # Each run writes a file of its own, with a batch of its own.
    again = typed("sort", repo).stdout
    assert name not in again and re.findall(r"--batch (\S+)", again)[0] != re.findall(r"--batch (\S+)", done.stdout)[0]


def test_sort_from_a_linked_worktree_lists_the_main_checkout(tmp_path):
    repo = sortable(tmp_path / "repo")
    linked = tmp_path / "linked"
    git(repo, "worktree", "add", "-q", "-b", "side", str(linked))
    record_row(repo, "20260103-000001", idea_row(FOURTH, "Only in the main checkout."))
    commit(repo)
    done = typed("sort", linked)
    assert done.returncode == AGENT_WRITES, done.stdout + done.stderr
    content = listed_file(done.stdout)
    assert content["repository"] == str(repo) and f"--root {repo} " in done.stdout
    assert FOURTH in [row["id"] for row in content["idea_rows"]]
    assert_holds_what_todo_prints(content, repo)


@pytest.mark.parametrize("given, event", [
    (lambda cwd: expansion(cwd, "sort"), "UserPromptExpansion"),
    (lambda cwd: submit(cwd, "$main sort"), "UserPromptSubmit"),
], ids=["claude", "codex"])
def test_the_hook_lets_sort_through_with_its_note(tmp_path, given, event):
    repo = make_repo(tmp_path / "repo")
    answer = hook(given(repo))
    assert "decision" not in answer, answer
    assert answer["hookSpecificOutput"]["hookEventName"] == event
    note = answer["hookSpecificOutput"]["additionalContext"]
    assert listed_file(note)["repository"] == str(repo) and "todo_v3.py merge" in note


def test_main_lists_sort_and_refuses_the_seven_words_it_replaced(tmp_path):
    listing = main(cwd=tmp_path).stdout
    usages = [line.split()[0] for line in listing.splitlines()[1:] if not line.startswith("      ")]
    assert usages == list(WORDS) and "sort" in usages and not set(REPLACED) & set(usages)
    repo = make_repo(tmp_path / "repo")
    before = everything_in(repo)
    for word in REPLACED:
        refused = typed(f"{word} {FIRST} A reason.", repo)
        assert refused.returncode == 2 and f"`{word}` is no WORD of main" in refused.stderr, refused.stderr
        assert refused.stderr.strip().endswith(", ".join(WORDS))
        blocked = hook(expansion(repo, word))
        assert blocked["decision"] == "block" and f"`{word}` is no WORD of main" in blocked["reason"]
    for line in ("sort now", "ready all"):
        refused = typed(line, repo)
        assert refused.returncode == 2 and "usage: main " in refused.stderr, line
    assert everything_in(repo) == before


# ---------------------------------------------------------------- one answer's acts


# `gh api` as the landing of records calls it, over the bare repository: a PR
# is opened, read, listed and merged. While `refuse` stands beside the state,
# the service refuses a merge.
GH = '''#!@PYTHON@
import json, subprocess, sys
from pathlib import Path
STATE, BARE = Path(@STATE@), @BARE@
prs = json.loads(STATE.read_text()) if STATE.exists() else []

def git(*args):
    return subprocess.run(["git", "-C", BARE, "-c", "user.name=Host", "-c", "user.email=host@example.invalid",
                           *args], capture_output=True, text=True, check=True).stdout.strip()

def shown(pr):
    repo = dict(full_name="example/repo")
    return dict(pr, html_url=f"https://github.com/example/repo/pull/{pr['number']}",
                head=dict(ref=pr["head"], sha=pr["sha"], repo=repo), base=dict(ref="main", repo=repo))

argv, method, path, fields = sys.argv[2:], None, None, {}
while argv:
    word = argv.pop(0)
    if word == "--method":
        method = argv.pop(0)
    elif word == "-f":
        key, _, value = argv.pop(0).partition("=")
        fields[key] = value
    else:
        path = word
method = method or ("POST" if fields else "GET")
parts = path.split("/")[3:]
if parts == ["pulls"] and method == "POST":
    prs.append(dict(number=len(prs) + 1, title=fields["title"], body=fields["body"], head=fields["head"],
                    sha=git("rev-parse", "refs/heads/" + fields["head"]), state="open", merged=False))
    out = shown(prs[-1])
elif parts == ["pulls"]:
    head = fields.get("head", ":").split(":", 1)[1]
    out = [shown(pr) for pr in prs if fields["state"] in ("all", pr["state"])
           and (pr["head"] == head if head else fields.get("base") == "main")]
elif parts[-1] == "merge":
    if STATE.with_name("refuse").exists():
        sys.exit("gh: the merge is refused (HTTP 409)")
    pr = prs[int(parts[1]) - 1]
    tree = git("merge-tree", "--write-tree", "main", pr["sha"]).splitlines()[0]
    git("update-ref", "refs/heads/main",
        git("commit-tree", tree, "-p", "main", "-p", pr["sha"], "-m", f"Merge pull request #{pr['number']}"))
    pr.update(state="closed", merged=True)
    out = dict(merged=True)
else:
    out = shown(prs[int(parts[1]) - 1])
STATE.write_text(json.dumps(prs))
print(json.dumps(out))
'''


def landing_of(done) -> dict:
    """The result `land` prints, after what the publication scan printed."""
    return json.loads(done.stdout.splitlines()[-1])


class Hosted:
    """A repository of five idea rows and two failures, whose remote the test
    makes, with the commands the note of its `sort` gives."""

    def __init__(self, tmp_path: Path, monkeypatch):
        reached_without_mark(monkeypatch)
        # The stand-in's path names the hosted repository, as its remote URL has to.
        self.bare = tmp_path / "github.com/example/repo.git"
        self.state = tmp_path / "service/prs.json"
        self.state.parent.mkdir()
        self.repo = repo = make_repo(tmp_path / "repo")
        write(repo, ".agent-harness.json", json.dumps(dict(
            service="github", repository="example/repo", remote="origin", main_branch="main")) + "\n")
        record_row(repo, "20260101-000005", idea_row(FOURTH, "The fourth matter."))
        record_row(repo, "20260101-000006", idea_row(FIFTH, "The fifth matter."))
        failure(repo, LOOSE)
        commit(repo)
        self.bare.parent.mkdir(parents=True)
        git(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.bare))
        git(repo, "remote", "add", "origin", str(self.bare))
        git(repo, "push", "-q", "origin", "main")
        gh = tmp_path / "bin/gh"
        gh.parent.mkdir()
        gh.write_text(GH.replace("@PYTHON@", sys.executable).replace("@STATE@", repr(str(self.state)))
                      .replace("@BARE@", repr(str(self.bare))))
        gh.chmod(0o755)
        monkeypatch.setenv("PATH", f"{gh.parent}{os.pathsep}{os.environ['PATH']}")

    def sort(self):
        done = typed("sort", self.repo)
        assert done.returncode == AGENT_WRITES, done.stdout + done.stderr
        self.commands = {}
        for found in re.finditer(r"python3 \S*todo_v3\.py (merge|discard|land|drop) .*", done.stdout):
            words = shlex.split(found[0])
            filled = next((i for i, word in enumerate(words) if word in ("--row", "--failure", "--reason")),
                          len(words))
            self.commands[found[1]] = [sys.executable, *words[1:filled]]
        assert set(self.commands) == {"merge", "discard", "land", "drop"}, done.stdout

    def run(self, act, *args):
        return subprocess.run([*self.commands[act], *args], cwd=self.repo, capture_output=True, text=True,
                              timeout=300)

    def done(self, act, *args):
        result = self.run(act, *args)
        assert result.returncode == 0, (act, result.stdout, result.stderr)
        return result

    def land(self) -> dict:
        return landing_of(self.done("land"))

    def prs(self) -> list[dict]:
        return json.loads(self.state.read_text()) if self.state.exists() else []

    def listed(self, pr) -> list[str]:
        """The acts a records PR's body lists."""
        return [line[2:] for line in pr["body"].splitlines() if line.startswith("- ")]

    def head(self) -> str:
        return git(self.bare, "rev-parse", "main")

    def on_main(self, directory) -> list[dict]:
        names = git(self.bare, "ls-tree", "--name-only", "main", f"{directory}/").splitlines()
        return [json.loads(git(self.bare, "show", f"main:{name}")) for name in sorted(names)]

    def state_on_main(self, row) -> str:
        return [each["status"] for each in self.on_main("docs/rows") if each["id"] == row][-1]


def test_the_merges_and_discard_of_one_answer_land_as_one_records_pr(tmp_path, monkeypatch):
    host = Hosted(tmp_path, monkeypatch)
    host.sort()
    base = host.head()
    host.done("merge", "--row", FIRST, "--row", SECOND)
    # A drop in the middle of the answer, so that a later act could pick it up.
    host.done("drop", "--row", FIFTH, f"--reason=Not wanted.\n{AWKWARD}")
    host.done("merge", "--row", THIRD, "--failure", LOOSE)
    host.done("discard", "--failure", FAILURE, f"--reason={AWKWARD}")
    assert host.prs() == [] and host.head() == base, "nothing lands before `land`"
    # What they hold is on one branch, the batch's, and on no branch of its own.
    held = git(host.repo, "for-each-ref", "--format=%(refname:short)", "refs/heads/records").split()
    assert len(held) == 1 and held[0].startswith("records/sort-"), held

    landing = host.land()
    assert landing["landed"], landing
    pr, = host.prs()
    third, second, first = host.listed(pr)  # the body lists the newest first
    assert first.startswith(f"Merge idea rows {FIRST}, {SECOND} into t-ah-")
    assert second == f"Add to idea row {THIRD}"
    assert third.startswith("Discard 1 failure on the owner's word")
    assert host.state_on_main(FIRST) == host.state_on_main(SECOND) == "dropped"
    assert [row.get("failures") for row in host.on_main("docs/rows") if row["id"] == THIRD][-1] == [LOOSE]
    assert [each["failures"] for each in host.on_main("docs/failures/discarded")] == [[FAILURE]]
    assert git(host.repo, "rev-parse", "main") == host.head()
    # The drop is in the main checkout's store, and in nothing the PR brought to main.
    assert status_of(host.repo, FIFTH) == "dropped" and host.state_on_main(FIFTH) == "idea"
    stored = [json.loads(p.read_text()) for p in (host.repo / "_dev/farm/records/docs/rows").glob("*.json")]
    assert [s["reason"] for s in stored if s["id"] == FIFTH] == [f"Not wanted.\n{AWKWARD}"]


def test_a_refused_merge_is_left_out_of_the_one_pr_and_the_rest_land(tmp_path, monkeypatch):
    host = Hosted(tmp_path, monkeypatch)
    investigation(host.repo, "topic", THIRD)
    host.sort()
    host.done("merge", "--row", FIRST, "--row", SECOND)
    refused = host.run("merge", "--row", THIRD, "--row", FOURTH)
    assert refused.returncode == 1 and f"{THIRD} has investigation topic" in refused.stderr, refused.stderr
    host.done("discard", "--failure", FAILURE, "--reason=Not one.")
    assert host.land()["landed"]
    pr, = host.prs()
    assert len(host.listed(pr)) == 2 and THIRD not in pr["body"] and FOURTH not in pr["body"]
    assert host.state_on_main(FIRST) == "dropped" and host.state_on_main(THIRD) == host.state_on_main(FOURTH) == "idea"
    assert status_of(host.repo, THIRD) == status_of(host.repo, FOURTH) == "idea"
    assert [each["failures"] for each in host.on_main("docs/failures/discarded")] == [[FAILURE]]


def test_where_the_one_pr_does_not_land_carry_takes_the_merges_to_main(tmp_path, monkeypatch):
    host = Hosted(tmp_path, monkeypatch)
    host.sort()
    assert host.land() == dict(landed=False, reason=f"no merge or discard is held on records/sort-"
                                                    f"{host.commands['land'][-1]}")
    assert host.prs() == []
    host.state.with_name("refuse").touch()
    base = host.head()
    host.done("merge", "--row", FIRST, "--row", SECOND)
    host.done("discard", "--failure", FAILURE, "--reason=Not one.")
    failed = host.done("land")
    assert landing_of(failed)["landed"] is False and host.head() == base
    assert "records.py carry" in failed.stderr, failed.stderr
    host.state.with_name("refuse").unlink()

    carried = script(ROOT / "scripts/records.py", "carry", "--root", host.repo, cwd=host.repo)
    assert carried.returncode == 0, carried.stderr
    assert host.state_on_main(FIRST) == host.state_on_main(SECOND) == "dropped"
    # The discard is on the batch's branch alone, until that lands.
    assert host.on_main("docs/failures/discarded") == []
    assert host.land()["landed"]
    assert [each["failures"] for each in host.on_main("docs/failures/discarded")] == [[FAILURE]]


# ---------------------------------------------------------------- ready, inv


def test_ready_writes_the_rows_todo_ready_lists_with_their_specs_titles(tmp_path):
    repo = make_repo(tmp_path / "repo")
    titles = {FOURTH: "The first ready one", FIFTH: "二つ目の \"ready\" one"}
    record_row(repo, "20260102-000001", open_row(repo, FOURTH, "one", titles[FOURTH]))
    record_row(repo, "20260102-000002", open_row(repo, FIFTH, "two", titles[FIFTH]))
    record_row(repo, "20260102-000003", open_row(repo, "t-ah-20260101-000007", "held", "Held", hold=True))
    record_row(repo, "20260102-000004", open_row(repo, "t-ah-20260101-000008", "waits", "Waits",
                                                 depends_on=[FOURTH]))
    commit(repo)
    before = everything_in(repo)
    done = typed("ready", repo)
    assert done.returncode == AGENT_WRITES, done.stdout + done.stderr
    content = listed_file(done.stdout)
    assert content["repository"] == str(repo)
    assert [{k: v for k, v in row.items() if k != "title"} for row in content["ready"]] == printed(repo, "ready")
    assert {row["id"]: row["title"] for row in content["ready"]} == titles
    assert everything_in(repo) == before
    answer = hook(expansion(repo, "ready"))
    assert listed_file(answer["hookSpecificOutput"]["additionalContext"]) == content


def test_inv_is_the_word_that_starts_an_investigation(tmp_path):
    repo = make_repo(tmp_path / "repo")
    done = typed("inv topic split from other", repo)
    assert done.returncode == AGENT_WRITES, done.stdout + done.stderr
    assert f"{MAIN} inv topic split from other <<'EOF'\nidea-row: ID" in done.stdout
    # Run as the note says, it reaches the start's reading of standard input.
    refused = main("inv", "topic", cwd=repo, stdin="no first line\n")
    assert refused.returncode == 2 and "standard input holds a first line `idea-row: ID`" in refused.stderr
    old = typed("investigate topic", repo)
    assert old.returncode == 2 and "`investigate` is no WORD of main" in old.stderr


def test_no_file_names_the_word_investigate_of_main():
    named = re.compile(r"(?:/main|scripts/main) +" + "investigate")
    names = subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard"], cwd=ROOT, env=unmarked(),
                           capture_output=True, check=True).stdout.decode().split("\0")
    found = []
    for name in names:
        path = ROOT / name
        if not name or name.startswith(("docs/", "_dev/", "contracts/")) or path.is_symlink() or not path.is_file():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if named.search(line):
                found.append(f"{name}:{number}: {line.strip()[:100]}")
    assert not found, "\n".join(found)


def test_the_skills_table_has_sort_and_it_says_where_a_drops_material_goes():
    text = (ROOT / "skills/main/SKILL.md").read_text(encoding="utf-8")
    table = text.split("## Commands")[1].split("\n## ")[0]
    words = [line.split("`")[1].split()[0] for line in table.splitlines() if line.startswith("| `")]
    assert words == list(WORDS) and not set(REPLACED) & set(words)
    flat = " ".join(text.split())
    assert "this material leaves the main checkout" in flat and "saved into `outputs/removed/`" in flat
    kept = re.compile(r"\b(material|draft|held_lines|_dev/explore)\b[^.]*\b(stays?|remains?|kept|is left|survives?)\b",
                      re.I)
    assert not [sentence for sentence in re.split(r"(?<=\.)\s+", flat) if kept.search(sentence)]


# ---------------------------------------------------------------- over generated repositories


CHARACTERS = ["a", "b", " ", "  ", "'", '"', "`", "\\", "$", "{", "}", ":", "…", "\n", "\t", "日", "本", "語", "。",
              "「", "」", "# "]


def passage(rng: random.Random) -> str:
    """A paragraph, some shorter and some longer than the listing cuts at."""
    length = rng.choice([1, 3, 40, 149, 150, 151, 400, 1500])
    text = "".join(rng.choice(CHARACTERS) for _ in range(length))
    return re.sub(r"\n\s*\n", "\n", text).strip() or "x"


def generated(base: Path, seed: int) -> tuple[Path, set[str]]:
    """A repository drawn from SEED, and which kinds of thing it holds."""
    rng = random.Random(seed)
    repo = base / f"seed-{seed}"
    repo.mkdir(parents=True)
    git(repo, "init", "-qb", "main")
    git(repo, "config", "user.name", "Generated")
    git(repo, "config", "user.email", "generated@example.invalid")
    write(repo, ".gitignore", "/_dev/\n/outputs/\n")
    configure(repo)
    holds = set()
    failures = [f"f-ah-20260101-{number:06d}" for number in range(rng.randint(0, 7))]
    for identity in failures:
        failure(repo, identity, passage(rng), passage(rng))
    if failures and rng.random() < 0.5:
        write(repo, "docs/failures/discarded/20260101-000000.json",
              json.dumps(dict(failures=[rng.choice(failures)], reason="No.", date="2026-01-01")))
        holds.add("discarded")
    rows = []
    for number in range(rng.randint(1, 7)):
        identity = f"t-ah-20260101-{number:06d}"
        kind = rng.choice(["idea", "idea", "idea", "dropped", "open"])
        if kind == "open":
            row = open_row(repo, identity, f"spec-{number}", f"Title {number} 「{rng.random():.3f}」",
                           **({"hold": True} if rng.random() < 0.3 else {}))
        else:
            parts = [passage(rng) for _ in range(rng.randint(1, 5))]
            row = idea_row(identity, "\n\n".join(parts))
            if kind == "dropped":
                row.update(status="dropped", reason="Gone.")
            holds |= {"long"} if any(len(part) > todo_v3.IDEA_CUT for part in parts) else set()
        if failures and rng.random() < 0.5:
            row["failures"] = rng.sample(failures, rng.randint(1, min(2, len(failures))))
            holds.add(f"failures of an {kind} row" if kind == "idea" else f"failures of a {kind} row")
        record_row(repo, f"20260101-{number:06d}", row)
        rows.append((number, identity, kind))
    commit(repo)
    lanes = []
    for number, identity, kind in rows:
        if kind != "dropped" and rng.random() < 0.35:
            investigation(repo, f"topic-{number}", identity)
            holds.add(f"investigation on {kind}")
        if kind != "dropped" and rng.random() < 0.3:
            lane = f"20260102-{number:06d}-1"
            tree = working(base, repo, f"tree-{seed}-{number}", f"lane/{lane}")[0] if rng.random() < 0.5 else None
            lanes.append((number, lane, identity, tree))
            holds.add(f"lane on {kind}")
    for number, lane, identity, tree in lanes:
        write(repo, f"contracts/{lane}.toml", f'lane = "{lane}"\nrow_id = "{identity}"\n')
        write(repo, f"docs/lanes/opened/20260102-{number:06d}.json", json.dumps(dict(
            lane=lane, row_id=identity, worktree=str(tree or base / "gone"), contract=f"contracts/{lane}.toml")))
    if lanes:
        commit(repo)
    return repo.resolve(), holds


def test_over_generated_repositories_the_files_hold_what_todo_prints_and_no_more(tmp_path):
    held = set()
    for seed in range(10):
        repo, holds = generated(tmp_path, seed)
        held |= holds
        sorted_ = typed("sort", repo)
        assert sorted_.returncode == AGENT_WRITES, (seed, sorted_.stdout, sorted_.stderr)
        content = listed_file(sorted_.stdout)
        assert_holds_what_todo_prints(content, repo)
        for row in content["idea_rows"]:
            if row["investigation"] or row["lane"]:
                assert row["held_lines"] == row_save.held_lines(repo, row["id"]), (seed, row["id"])
                held |= {"held lines"} if row["held_lines"] else set()
            else:
                assert not set(ADDED) & set(row), (seed, row["id"])
        ready = typed("ready", repo)
        assert ready.returncode == AGENT_WRITES, (seed, ready.stdout, ready.stderr)
        listed = listed_file(ready.stdout)["ready"]
        assert [row["id"] for row in listed] == [row["id"] for row in printed(repo, "ready")], seed
        held |= {"ready"} if listed else set()
    # The seeds reach every kind of thing the files have to tell apart.
    assert held >= {"long", "discarded", "failures of an idea row", "failures of a dropped row",
                    "failures of a open row", "investigation on idea", "lane on idea", "lane on open",
                    "held lines", "ready"}, held
