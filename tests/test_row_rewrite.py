from __future__ import annotations

import json
from pathlib import Path
import random
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("scripts", "tests", "harness/farm")]
sys.path.insert(0, str(ROOT))
from test_inv_toolkit import FIRST, SECOND, investigation, repo, status_of
from test_pr_landing import commit
from harness.supervisor import roles, supervisor
import investigate as I
import investigation_send
import investigation_states as states
import records
import todo_v3

GUARD = ROOT / "harness/hooks/spec_guard.py"


def todo(root, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts/todo_v3.py"), *args, "--root", str(root)],
                          cwd=root, capture_output=True, text=True, check=False)


def record_bytes(root):
    return {path.name: path.read_bytes() for path in records.row_files(root)}


def template_spec(name, follow_ups=""):
    text = I.SPEC_TEMPLATE.read_text(encoding="utf-8").replace("{name}", name)
    text = text.replace("{repository}", "~/harness/example")
    start, end = text.index("## Verification\n"), text.index("## Preconditions\n")
    text = text[:start] + "## Verification\n\n- Test: the work holds.\n\n" + text[end:]
    return text.replace("## Scope\n", "## Scope\n\n1. The work.\n") + follow_ups


def test_follow_up_is_no_mode_and_records_no_row(repo):
    investigation(repo.root, "alpha", FIRST)
    before = record_bytes(repo.root)
    done = subprocess.run([sys.executable, str(ROOT / "scripts/inv"), "alpha", "follow-up", "--text", "Later work."],
                          cwd=repo.root, capture_output=True, text=True, check=False)
    assert done.returncode != 0 and "invalid choice: 'follow-up'" in done.stderr, done.stderr
    assert record_bytes(repo.root) == before


def test_a_spec_from_the_template_has_no_follow_ups_and_its_adopt_is_not_held(repo, monkeypatch):
    import adopt
    root = repo.root
    (root / "docs/decisions/units").mkdir(parents=True)
    (root / "docs/decisions/units/d-ah-20260101-000000.md").write_text("# d-ah-20260101-000000\n")
    commit(root, "First decision")
    directory = investigation(root, "alpha", FIRST)
    (directory / "alpha.md").write_text(template_spec("alpha"), encoding="utf-8")
    monkeypatch.setattr(states, "adoption_request", lambda root, name, status: {"kind": "adopt"})
    assert "## Follow-ups" not in I.SPEC_TEMPLATE.read_text(encoding="utf-8")
    assert states.adopt(root, "alpha") == {"state": "adopting"}

    data = status_of(root, "alpha")
    data.update(follow_ups=[{"id": SECOND, "text": "recorded before"}])
    (directory / "status.json").write_text(json.dumps(data))
    (directory / "alpha.md").write_text(template_spec(
        "alpha", f"\n## Follow-ups\n\n- {SECOND}: recorded before\n- One later matter.\n- Another later matter.\n"),
        encoding="utf-8")
    adopt.check(root, "alpha")
    adopt.make_worktree(root, "alpha")
    worktree = I.worktree_of(status_of(root, "alpha"))
    monkeypatch.setattr(supervisor, "caller_identity", lambda: {"session": "main-of-alpha", "runtime": "claude"})
    before = {row["id"] for row in todo_v3.record_rows(worktree)}
    todo_v3.admit(worktree, "docs/specs/alpha.md", why="adopted", investigation="alpha", idea_row=FIRST)
    made = sorted(row["summary"] for row in todo_v3.record_rows(worktree)
                  if row["id"] not in before and row["status"] == "idea")
    assert made == ["From docs/specs/alpha.md: Another later matter.", "From docs/specs/alpha.md: One later matter."]


def test_the_start_brief_holds_the_role_and_names_no_follow_up():
    brief = I.brief_text("alpha", "_dev/explore/alpha/alpha.md", "The owner's words.")
    for part in ("What can be done now you do now, as the main session would",
                 "an act that cannot be undone on the owner's word",
                 "a change to a repository's code still goes through a lane",
                 "Work that is its own matter is started with the owner's `/inv split NEW`",
                 "What waits on an event or cannot be done from this investigation you send to the main session, "
                 "which judges it"):
        assert part in brief
    assert "follow-up" not in brief


def test_send_to_main_needs_no_line_of_the_owner(repo):
    investigation(repo.root, "alpha", FIRST)
    investigation_send.send(SimpleNamespace(name="alpha", to=["main"], text="The release waits."), repo.root)
    [request] = repo.told
    assert request["kind"] == "notice" and request["session"] == "main-of-alpha"
    assert "The release waits." in request["text"]


@pytest.mark.parametrize("repository", ["agent-harness", "another"])
def test_an_investigate_agent_writes_the_main_checkout_but_no_spec_there(tmp_path, repository):
    if repository == "another":
        main = tmp_path.resolve() / "main"
        (main / ".git").mkdir(parents=True)
    else:
        main = records.main_checkout(ROOT).resolve()
    name = "row-rewrite-guard-test"

    def call(tool, **given):
        payload = {"session_id": "named-by-no-ledger", "cwd": str(main), "tool_name": tool, "tool_input": given}
        return subprocess.run([sys.executable, str(GUARD), "--investigation", name, "--main", str(main)],
                              input=json.dumps(payload), capture_output=True, text=True, check=False)

    for passed in (call("Write", file_path=str(main / "notes.md"), content="words"),
                   call("Bash", command="echo words > notes.md")):
        assert passed.returncode == 0, passed.stderr
    for refused in (call("Write", file_path=str(main / "docs/specs/some.md"), content="words"),
                    call("Bash", command="echo words > docs/specs/some.md")):
        assert refused.returncode == 2 and "docs/specs/some.md, a Spec" in refused.stderr, refused.stderr
    large = call("Write", file_path=str(main / f"_dev/explore/{name}/{name}.md"), content="x" * 20_481)
    assert large.returncode == 2 and "over the limit of 20,480" in large.stderr, large.stderr


def test_a_claude_investigate_agent_starts_in_the_permission_mode_of_a_main_session(tmp_path):
    found = roles.start_of("investigate", "claude", "opus", "high", investigation="demo", checkout=str(tmp_path))
    assert found["permission_mode"] == roles.start_of("main", "claude")["permission_mode"] == "auto"
    assert "bypassPermissions" not in json.dumps(found)


def test_rewrite_keeps_the_id_and_the_earlier_record_and_refuses_a_row_that_is_no_idea(repo):
    root = repo.root
    before = record_bytes(root)
    done = todo(root, "rewrite", "--row", FIRST, "--summary", "What holds now.\n\nAnd why.")
    assert done.returncode == 0, done.stderr
    listed = todo(root, "ideas", "--row", FIRST)
    line = json.loads(listed.stdout)
    assert line["id"] == FIRST
    assert [part["text"] for part in line["paragraphs"]] == ["What holds now.", "And why."]
    after = record_bytes(root)
    assert {name: after[name] for name in before} == before

    dropped = todo(root, "drop", "--row", SECOND, "--reason", "given up")
    assert dropped.returncode == 0, dropped.stderr
    held = record_bytes(root)
    refused = todo(root, "rewrite", "--row", SECOND, "--summary", "Other words.")
    assert refused.returncode == 1 and f"the status of {SECOND} is dropped" in refused.stderr, refused.stderr
    assert record_bytes(root) == held


def generated_text(chance):
    words = ["row", "premise", "owner", "lane", "変わった", "決定", "`code`", "--flag", "a: b", "- item", "## Head",
             "2026-01-01:", "From docs/specs/x.md:"]

    def line():
        return " ".join(chance.choice(words) for _ in range(chance.randint(1, 6)))

    return "\n\n".join("\n".join(line() for _ in range(chance.randint(1, 3)))
                       for _ in range(chance.randint(1, 4)))


def test_after_any_rewrite_the_text_is_the_new_one_and_the_earlier_records_are_unchanged(repo):
    root, chance = repo.root, random.Random(20261212)
    for _ in range(30):
        new = generated_text(chance)
        before = record_bytes(root)
        todo_v3.rewrite(root, FIRST, new)
        [row] = [each for each in todo_v3.record_rows(root) if each["id"] == FIRST]
        assert todo_v3.idea_text(row)[1] == new and row["status"] == "idea"
        after = record_bytes(root)
        assert {name: after[name] for name in before} == before


def test_the_agent_of_a_rewritten_row_is_told_the_whole_new_text(repo):
    root = repo.root
    investigation(root, "alpha", FIRST)
    new = "The first matter.\n\nIts premise has changed."
    todo_v3.rewrite(root, FIRST, new)
    [message] = [each for each in status_of(root, "alpha")["messages"] if each["kind"] == "row"]
    text = Path(message["file"]).read_text(encoding="utf-8")
    assert text.startswith("[row] ") and new in text
    assert repo.told[-1] == states.watch_request(root, "alpha")
