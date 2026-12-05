#!/usr/bin/env python3
"""Run one investigation review in a fresh session of the provider the `bare` role is chosen on.

scripts/investigate.py calls this in its own process: `investigation_prompt`
builds what is sent, `write_specs` fills the reviewer's working directory and
`check_investigation` runs the review on the `bare` choice it passes.
scripts/investigation_review.py gathers the Specs both take. The prompt is the
"Investigation review" part of harness/barecheck/reference/check.md, for a
doubting review followed by its "Doubting the premises" part, then the
checklist of harness/barecheck/reference/checklist.md, the Spec writing rules,
the lists of the files given, for a doubting review the findings of the earlier
doubting ones, and the current Spec with its lines numbered, sent in one fresh
turn with an answer form of two lists, `findings` and `checked`.

The reviewer's working directory holds Specs and nothing else: `adopted`, the
Specs adopted before the one under review, and `drafts`, those of the
investigations that run beside it. It lists, searches and reads them and
searches and opens web pages; it writes nothing and reads no other file.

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
    """The checklist an investigation's review judges a Spec by."""
    return CHECKLIST.read_text(encoding="utf-8").strip()


def _part(text, heading):
    """The part of check.md under `## HEADING`."""
    return text.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0].strip() + "\n"


def investigation_prompt(spec, content, rules, files, *, doubting=False, earlier=()):
    """The investigation review text, checklist, Spec rules, the lists of FILES
    (`{directory: [(name, content)]}`, each in the order it is listed) and the
    complete current Spec, its lines numbered from 1. A doubting review also
    holds the part that asks for doubts, and EARLIER, the sentences of the
    findings of the doubting reviews before it."""
    text = CHECK.read_text(encoding="utf-8")
    review = _part(text, "Investigation review")
    if doubting:
        review += "\n" + _part(text, "Doubting the premises")

    def listed(directory):
        return "".join(f"- {directory}/{name}\n" for name, _ in files[directory]) or "(none)\n"

    return (review + "\n# The checklist\n\n" + checklist() + "\n\n# The Spec writing rules\n\n" + rules
            + "\n\n# The files of `adopted`, the one adopted last first\n\n" + listed("adopted")
            + "\n# The files of `drafts`\n\n" + listed("drafts")
            + ("\n# The findings of the earlier doubting reviews\n\n"
               + "".join(f"- {sentence}\n" for sentence in earlier) if doubting and earlier else "")
            + f"\n# The current Spec at {spec}\n\nEach line below begins with its number and a tab; the "
            "numbers are not part of the Spec.\n\n"
            + "".join(f"{number}\t{line}\n" for number, line in enumerate(content.splitlines(), 1)))


def write_specs(work, files):
    """Write FILES, as `investigation_prompt` takes them, into WORK, the
    reviewer's working directory: each directory, also when it holds none."""
    for directory, entries in files.items():
        place = Path(work) / directory
        place.mkdir()
        for name, content in entries:
            with (place / name).open("xb") as stream:
                stream.write(content)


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
