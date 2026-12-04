#!/usr/bin/env python3
"""Run one investigation review in a fresh session of the provider the `bare` role is chosen on.

scripts/investigate.py calls this in its own process: `investigation_prompt`
builds what is sent, `copy_repository` makes the copy the reviewer reads and
`check_investigation` runs the review on the `bare` choice it passes. The
prompt is the "Investigation review" part of
harness/barecheck/reference/check.md followed by the checklist of
harness/barecheck/reference/checklist.md, the Spec writing rules and the current
Spec with its lines numbered, sent in one fresh turn with an answer form of two
lists, `findings` and `checked`.

The reviewer's working directory holds `repository`, the tracked files of one
commit without `docs/`, `_dev/`, `AGENTS.md` and `CLAUDE.md` of the root and
without git data. It lists, searches and reads that copy and searches and opens
web pages; it writes nothing and reads no other file.

Claude runs the chosen model and effort, named by `--model` and `--effort`, with
the owner's settings, MCP servers, instruction discovery and slash commands off
and the settings every Claude role carries (fast mode, ultrathink and workflows
off, no model switch on a flagged request). Its tools are Read, Grep, Glob,
WebSearch and WebFetch, of which only the web tools are allowed outright; under
`--permission-mode dontAsk` the reading tools reach only the working directory.
The session's transcript under ~/.claude/projects is removed when the review
ends. Codex runs the chosen model and effort at standard speed through the
shared client's read-cwd-web access: a permissions profile that reads the
working directory only and writes nothing, live web search, an isolated Codex
home and local image reads disabled.

A call that does not complete raises Failed. An answer that does not match
the answer form raises Unreadable.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "harness/workers/scripts"))
import flags  # noqa: E402
import providers  # noqa: E402

CHECK = Path(__file__).resolve().parents[1] / "reference/check.md"
CHECKLIST = CHECK.with_name("checklist.md")
TOOLS = ["Read", "Grep", "Glob", "WebSearch", "WebFetch"]
# The reading tools are left to `dontAsk`, which keeps them to the working directory.
ALLOWED_TOOLS = ["WebSearch", "WebFetch"]
# What the copy of the repository lacks at its root.
LEFT_OUT_DIRECTORIES = (b"docs/", b"_dev/")
LEFT_OUT_FILES = (b"AGENTS.md", b"CLAUDE.md")


def _object(**properties):
    return {"type": "object", "additionalProperties": False, "required": list(properties),
            "properties": properties}


def _line(description):
    return {"type": "integer", "minimum": 1, "description": description}


INVESTIGATION_SCHEMA = _object(
    findings={"type": "array", "items": _object(
        finding={"type": "string", "description": "one sentence stating the finding"},
        line=_line("the number of the line of the Spec where the finding applies or, for something "
                   "missing, where it belongs"))},
    checked={"type": "array", "description": "each statement of the Spec about an outside tool or service",
             "items": _object(
                 line=_line("the number of the line of the Spec holding the statement"),
                 url={"type": ["string", "null"], "description": "the address of the official page it was "
                                                                 "checked against, or null when none was found"})})


class Failed(Exception):
    """A call that did not complete: no process, a timeout, an exit or an error result."""


class Unreadable(Exception):
    """A call that completed with no answer in the answer form."""


def checklist():
    """The checklist an investigation's agent and review judge a Spec by."""
    return CHECKLIST.read_text(encoding="utf-8").strip()


def investigation_prompt(spec, content, rules):
    """The investigation review text, checklist, Spec rules and complete current
    Spec, its lines numbered from 1."""
    review = CHECK.read_text(encoding="utf-8").split("\n## Investigation review\n", 1)[1].strip() + "\n"
    return (review + "\n# The checklist\n\n" + checklist() + "\n\n# The Spec writing rules\n\n" + rules
            + f"\n\n# The current Spec at {spec}\n\nEach line below begins with its number and a tab; the "
            "numbers are not part of the Spec.\n\n"
            + "".join(f"{number}\t{line}\n" for number, line in enumerate(content.splitlines(), 1)))


def copy_repository(root, commit, destination):
    """Write into DESTINATION the tracked files of COMMIT of the repository at
    ROOT, without LEFT_OUT_* and without git data."""
    destination = Path(destination)
    destination.mkdir()
    with tempfile.TemporaryDirectory(prefix="index-", dir=destination.parent.parent) as scratch:
        env = {k: v for k, v in os.environ.items()
               if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY")}
        # An index of its own: the repository's is left as it is.
        env["GIT_INDEX_FILE"] = str(Path(scratch) / "index")

        def git(*args, input=None):
            done = subprocess.run(["git", "-C", str(root), *args], env=env, input=input, capture_output=True,
                                  check=False)
            if done.returncode:
                raise Failed(f"the copy of the repository cannot be made: git {args[0]} exited "
                             f"{done.returncode}: {done.stderr.decode(errors='replace').strip()[-500:]}")
            return done.stdout

        git("read-tree", commit)
        names = [name for name in git("ls-files", "-z").split(b"\0")
                 if name and name not in LEFT_OUT_FILES and not name.startswith(LEFT_OUT_DIRECTORIES)]
        git("checkout-index", "-z", "--stdin", f"--prefix={destination}{os.sep}",
            input=b"".join(name + b"\0" for name in names))
    _close_links(destination, [destination / os.fsdecode(name) for name in names])


def _close_links(destination, paths):
    """A symlink leading out of the copy becomes a file holding its target's
    text, so nothing in the copy leads to another file of the disk."""
    inside = os.path.realpath(destination)
    # All judged before any is replaced, since one link may lead through another.
    leaving = [(path, os.readlink(path)) for path in paths if path.is_symlink()
               and not Path(os.path.realpath(path)).is_relative_to(inside)]
    for path, target in leaving:
        path.unlink()
        path.write_bytes(os.fsencode(target))


def argv(session, choice):
    # Settings are off, so the owner's effortLevel does not reach this call;
    # it names its model and effort (owner, 2026-11-13; docs/specs/model-choice.md).
    # --safe-mode keeps CLAUDE.md, skills, plugins, hooks and MCP servers from
    # loading (https://code.claude.com/docs/en/cli-reference). `--setting-sources ""`
    # loads no settings file, so the settings every Claude role carries (fast
    # mode off, ultrathink and workflows off, no model switch on a flagged
    # request) come by --settings.
    return ["claude", "-p", *providers.CLAUDE_ISOLATING, "--output-format", "json",
            "--json-schema", json.dumps(INVESTIGATION_SCHEMA, separators=(",", ":")),
            "--model", choice["model"], "--effort", choice["effort"],
            "--tools", ",".join(TOOLS), "--allowedTools", *ALLOWED_TOOLS,
            "--permission-mode", "dontAsk", "--settings", json.dumps(flags.claude_role_settings()),
            "--session-id", session]


def answer_of(answer):
    """The answer, or Unreadable when it is not the answer form."""
    def line(value):
        return type(value) is int and value > 0

    if (not isinstance(answer, dict) or set(answer) != {"findings", "checked"}
            or not all(isinstance(answer[key], list) for key in answer)):
        raise Unreadable("the answer must hold only a findings list and a checked list")
    for finding in answer["findings"]:
        if (not isinstance(finding, dict) or set(finding) != {"finding", "line"}
                or not isinstance(finding["finding"], str) or not finding["finding"].strip()
                or not line(finding["line"])):
            raise Unreadable("a finding lacks its sentence or its line")
    for entry in answer["checked"]:
        if (not isinstance(entry, dict) or set(entry) != {"line", "url"} or not line(entry["line"])
                or not (entry["url"] is None or isinstance(entry["url"], str) and entry["url"].strip())):
            raise Unreadable("a checked entry lacks its line or its url")
    return answer


def claude_check(work, prompt, timeout, *, choice):
    """One `claude -p` turn; its answer."""
    session = str(uuid.uuid4())
    # The tree may sit inside another repository; git stops at it.
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(Path(work).resolve().parent)}
    try:
        try:
            result = subprocess.run(argv(session, choice), input=prompt, cwd=work, env=env,
                                    capture_output=True, text=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            raise Failed(f"Claude gave no answer within {timeout:.0f}s") from None
        except OSError as exc:
            raise Failed(f"Claude could not start: {exc}") from None
        if result.returncode:
            raise Failed(f"Claude exited {result.returncode}: {result.stderr.strip()[-500:]}")
        try:
            data = json.loads(result.stdout)
        except ValueError:
            raise Unreadable("Claude printed no JSON result") from None
        if isinstance(data, list):
            data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("type") == "result"), None)
        if not isinstance(data, dict):
            raise Unreadable("Claude printed no result object")
        if data.get("is_error"):
            raise Failed("Claude returned an error result")
        if data.get("session_id") != session:
            raise Failed("Claude did not confirm the requested session id")
        answer = data.get("structured_output")
        if not isinstance(answer, dict):
            try:
                answer = json.loads(data["result"])
            except (KeyError, TypeError, ValueError):
                raise Unreadable("Claude's result carries no JSON object") from None
        return answer_of(answer)
    finally:
        providers.forget_claude_session(session)


def codex_check(work, prompt, timeout, *, choice):
    cx = providers.cx
    try:
        run = cx.run_exec(prompt, access=cx.READ_CWD_WEB, cwd=work, schema=INVESTIGATION_SCHEMA,
                          resume=None, timeout=timeout, load_user_config=False,
                          scratch_dir=Path(work).parent, choice=choice)
    except cx.CodexOpsError as exc:
        raise Failed(f"Codex {exc}. {exc.next}") from exc
    except OSError as exc:
        raise Failed(f"Codex could not start: {exc}") from exc
    if not run.thread_id:
        raise Failed("Codex did not confirm the bare-check thread")
    return answer_of(run.payload)


def check_investigation(work, prompt, timeout, *, choice):
    """Review the current Spec in one fresh turn by the provider the choice
    names, as its entry of the provider table runs it."""
    entry = providers.PROVIDERS.get(choice.get("provider"))
    runner = entry.checks.get("bare") if entry else None
    if runner is None:
        raise Failed(f"The provider table holds no bare check for provider {choice.get('provider')!r}")
    return runner(work, prompt, timeout, choice=choice)


providers.register_check("claude", "bare", claude_check)
providers.register_check("codex", "bare", codex_check)
