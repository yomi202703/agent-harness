#!/usr/bin/env python3
"""Run one investigation review in a fresh session of the provider the `bare` role is chosen on.

scripts/investigate.py calls this in its own process: `investigation_prompt`
builds what is sent and `check_investigation` runs it on the `bare` choice it
passes. The prompt is the "Investigation review" part of
harness/barecheck/reference/check.md followed by the checklist of
harness/barecheck/reference/checklist.md, the Spec writing rules and the current
Spec, sent in one fresh turn with web tools and an answer form whose findings
hold their sentence and passage.

Claude runs the chosen model and effort, named by `--model` and `--effort`, with
the owner's settings, MCP servers, instruction discovery and slash commands off
and the settings every Claude role carries (fast mode, ultrathink and workflows
off, no model switch on a flagged request), and uses WebSearch and WebFetch. The
session's transcript under ~/.claude/projects is removed when the review ends.
Codex runs the chosen model and effort at standard speed through the shared
client's web-only access: live web search, an isolated Codex home, and the
shell and local image reads disabled.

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
TOOLS = ["WebSearch", "WebFetch"]


PASSAGE = {"type": "object", "additionalProperties": False, "required": ["path", "line", "text"],
           "properties": {"path": {"type": "string", "description": "the Spec's supplied path"},
                          "line": {"type": "integer", "minimum": 1, "description": "one-based line"},
                          "text": {"type": "string", "description": "the literal text at that line"}},
           "description": "where the finding applies or, for something missing, the place it belongs"}
INVESTIGATION_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["findings"], "properties": {
    "findings": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["finding", "passage"],
        "properties": {"finding": {"type": "string", "description": "one sentence stating the finding"},
                       "passage": PASSAGE}}}}}


class Failed(Exception):
    """A call that did not complete: no process, a timeout, an exit or an error result."""


class Unreadable(Exception):
    """A call that completed with no answer in the answer form."""


def checklist():
    """The checklist an investigation's agent and review judge a Spec by."""
    return CHECKLIST.read_text(encoding="utf-8").strip()


def investigation_prompt(spec, content, rules):
    """The investigation review text, checklist, Spec rules and complete current Spec."""
    review = CHECK.read_text(encoding="utf-8").split("\n## Investigation review\n", 1)[1].strip() + "\n"
    return (review + "\n# The checklist\n\n" + checklist() + "\n\n# The Spec writing rules\n\n" + rules
            + f"\n\n# The current Spec at {spec}\n\n" + content)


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
            "--tools", ",".join(TOOLS), "--allowedTools", *TOOLS,
            "--permission-mode", "dontAsk", "--settings", json.dumps(flags.claude_role_settings()),
            "--session-id", session]


def findings_of(answer):
    """The answer's findings, or Unreadable when it is not the answer form."""
    def passage(source):
        return (isinstance(source, dict) and set(source) == {"path", "line", "text"}
                and isinstance(source["path"], str) and isinstance(source["text"], str)
                and type(source["line"]) is int and source["line"] > 0)

    if not isinstance(answer, dict) or set(answer) != {"findings"} or not isinstance(answer["findings"], list):
        raise Unreadable("the answer must hold only a findings list")
    for finding in answer["findings"]:
        if (not isinstance(finding, dict) or set(finding) != {"finding", "passage"}
                or not isinstance(finding["finding"], str) or not finding["finding"].strip()
                or not passage(finding["passage"])):
            raise Unreadable("a finding lacks its sentence, passage")
    return answer["findings"]


def claude_check(work, prompt, timeout, *, choice):
    """One `claude -p` turn; its findings."""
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
        return findings_of(answer)
    finally:
        providers.forget_claude_session(session)


def codex_check(work, prompt, timeout, *, choice):
    cx = providers.cx
    try:
        run = cx.run_exec(prompt, access=cx.WEB_ONLY, cwd=work, schema=INVESTIGATION_SCHEMA,
                          resume=None, timeout=timeout, load_user_config=False,
                          scratch_dir=Path(work).parent, choice=choice)
    except cx.CodexOpsError as exc:
        raise Failed(f"Codex {exc}. {exc.next}") from exc
    except OSError as exc:
        raise Failed(f"Codex could not start: {exc}") from exc
    if not run.thread_id:
        raise Failed("Codex did not confirm the bare-check thread")
    return findings_of(run.payload)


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
