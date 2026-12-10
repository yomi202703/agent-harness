"""The size limit of a Spec draft (docs/specs/review-rethink.md item 10): the
guard refuses an investigate agent's write that takes its draft over 20,480
bytes and larger than it is, and lets one through that leaves it smaller."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[1] / "harness/hooks/spec_guard.py"
NAME = "sizing"
SESSION = "11111111-2222-3333-4444-555555555555"
DRAFT = f"_dev/explore/{NAME}/{NAME}.md"
TOOLS = ("Write", "Edit", "MultiEdit", "apply_patch", "apply_patch in the shell")


def checkout(tmp_path):
    """A main checkout holding investigation NAME, whose agent is SESSION."""
    main = tmp_path / "main"
    (main / ".git").mkdir(parents=True)
    herdr = main / "_dev/explore" / NAME / "herdr"
    herdr.mkdir(parents=True)
    ledger = {"created": [{"agent_session": {"value": SESSION}}]}
    (herdr / "ledger.json").write_text(json.dumps(ledger), encoding="utf-8")
    return main


def call(tool, main, target, old, new, cwd=None):
    """The hook's payload and arguments for `tool` replacing the text `old` at
    the start of `target` with `new`, as Claude (Write, Edit, MultiEdit) or a
    Codex investigate agent (apply_patch) sends it."""
    cwd = str(cwd or main)
    if tool in {"Write", "Edit", "MultiEdit"}:
        if tool == "Write":
            given = {"file_path": str(target), "content": new + target.read_text(encoding="utf-8")[len(old):]}
        elif tool == "Edit":
            given = {"file_path": str(target), "old_string": old, "new_string": new}
        else:
            given = {"file_path": str(target), "edits": [{"old_string": old, "new_string": new}]}
        payload = {"session_id": SESSION, "cwd": cwd, "tool_name": tool, "tool_input": given}
        return payload, [], {"CLAUDE_PROJECT_DIR": str(main)}
    lines = [f"-{line}" for line in old.splitlines()] + [f"+{line}" for line in new.splitlines()]
    path = os.path.relpath(target, cwd)
    patch = "\n".join(["*** Begin Patch", f"*** Update File: {path}", "@@", *lines, "*** End Patch"])
    if tool == "apply_patch":
        payload = {"cwd": cwd, "tool_name": "apply_patch", "tool_input": {"command": patch}}
    else:
        command = f"apply_patch <<'PATCH'\n{patch}\nPATCH"
        payload = {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": command}}
    return payload, ["--codex", "--investigation", NAME, "--main", str(main)], {}


def run(payload, args, env):
    environment = {key: value for key, value in os.environ.items() if key != "CLAUDE_PROJECT_DIR"}
    return subprocess.run([sys.executable, str(GUARD), *args], input=json.dumps(payload),
                          capture_output=True, text=True, env={**environment, **env}, timeout=30)


def limit_text(after, now):
    return (f"`{DRAFT}` would be {after:,} bytes, over the limit of 20,480 (it is {now:,} now): delete other "
            "parts of the Spec first, cutting the files, functions and steps the worker finds in the code and "
            "the cases a rule lists, and move nothing you cut into another file")


@pytest.mark.parametrize("tool", TOOLS)
def test_a_write_that_takes_a_draft_of_20000_bytes_to_21000_is_refused_and_the_draft_is_unchanged(tmp_path, tool):
    main = checkout(tmp_path)
    draft = main / DRAFT
    draft.write_text("line\n" * 4000, encoding="utf-8")
    before = draft.read_bytes()
    assert len(before) == 20_000
    payload, args, env = call(tool, main, draft, "line\n", "line\n" + "y" * 999 + "\n")

    result = run(payload, args, env)

    assert result.returncode == 2, result.stderr
    assert result.stderr.strip() == limit_text(21_000, 20_000)
    assert draft.read_bytes() == before


@pytest.mark.parametrize("tool", TOOLS)
def test_a_write_that_takes_a_draft_of_30000_bytes_to_25000_passes(tmp_path, tool):
    main = checkout(tmp_path)
    draft = main / DRAFT
    draft.write_text("line\n" * 6000, encoding="utf-8")
    payload, args, env = call(tool, main, draft, "line\n" * 1000, "")

    result = run(payload, args, env)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


@pytest.mark.parametrize("tool", TOOLS)
def test_a_write_onto_an_adopted_spec_in_a_lane_worktree_is_not_judged_by_size(tmp_path, tool):
    main = checkout(tmp_path)
    lane = tmp_path / "lane"
    (lane / "docs/specs").mkdir(parents=True)
    (lane / ".git").write_text(f"gitdir: {main}/.git/worktrees/lane\n", encoding="utf-8")
    spec = lane / "docs/specs" / f"{NAME}.md"
    spec.write_text("line\n" * 4000, encoding="utf-8")
    payload, args, env = call(tool, main, spec, "line\n", "line\n" + "y" * 999 + "\n", cwd=lane)

    result = run(payload, args, env)

    assert result.returncode == 0, result.stderr
    assert result.stderr == ""


@pytest.mark.parametrize("case", [
    "an Edit whose old_string is not in the draft",
    "a patch whose hunk does not match the draft",
    "a patch with a line apply_patch does not read",
    "an Edit of a draft that is not UTF-8",
])
def test_a_draft_write_whose_size_after_cannot_be_judged_is_refused(tmp_path, case):
    main = checkout(tmp_path)
    draft = main / DRAFT
    draft.write_text("# sizing\n\nshort\n", encoding="utf-8")
    if case == "an Edit of a draft that is not UTF-8":
        draft.write_bytes(b"# sizing\n\xff\xfe\n")
    if "Edit" in case:
        old = "short" if "UTF-8" in case else "absent"
        payload = {"session_id": SESSION, "cwd": str(main), "tool_name": "Edit",
                   "tool_input": {"file_path": str(draft), "old_string": old, "new_string": "longer"}}
        args, env = [], {"CLAUDE_PROJECT_DIR": str(main)}
    else:
        body = "-absent\n+longer" if "hunk" in case else "?short\n+longer"
        patch = f"*** Begin Patch\n*** Update File: {draft}\n@@\n{body}\n*** End Patch"
        payload = {"cwd": str(main), "tool_name": "apply_patch", "tool_input": {"command": patch}}
        args, env = ["--codex", "--investigation", NAME, "--main", str(main)], {}
    before = draft.read_bytes()

    result = run(payload, args, env)

    assert result.returncode == 2, result.stderr
    assert result.stderr.startswith(f"spec-guard: blocked, as the size of `{DRAFT}` after this write cannot be judged, since ")
    assert "\n" not in result.stderr.strip()
    assert draft.read_bytes() == before


@pytest.mark.parametrize("codex", [False, True])
def test_a_shell_redirection_onto_the_draft_is_not_judged_by_size(tmp_path, codex):
    main = checkout(tmp_path)
    draft = main / DRAFT
    draft.write_text("line\n" * 4000, encoding="utf-8")
    payload = {"cwd": str(main), "tool_name": "Bash",
               "tool_input": {"command": f"python3 -c 'print(\"y\" * 30000)' >> {DRAFT}"}}
    if codex:
        args, env = ["--codex", "--investigation", NAME, "--main", str(main)], {}
    else:
        payload["session_id"] = SESSION
        args, env = [], {"CLAUDE_PROJECT_DIR": str(main)}

    result = run(payload, args, env)

    assert result.returncode == 0, result.stderr
