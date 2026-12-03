#!/usr/bin/env python3
"""Run one bare check in a fresh session of the provider the `bare` role is chosen on.

    python3 bare.py --tree DIR --target-file FILE --authority-file FILE
                    [--read PATH ...] [--earlier-file FILE] [--timeout S] [--record-dir DIR]

The command line takes no provider, model or effort: a check run from it reads
the `bare` choice from harness/config/models.toml as committed on the local
main of this checkout (providers.py), so nobody who runs it chooses a model.
Callers in their own process (scripts/investigate.py, outside_check.py) pass
the choice to `check` and `check_investigation` themselves: the `bare` choice
and the round's `outside` choice.

For implementation verification, the caller prepares a read-only copy of the
repository the target changes and hands a statement of the target, the
authority (text and the tree's files to read), a timeout and any earlier
findings, as groups `[{"check": LABEL, "findings": [...]}]`.

The first prompt is the "Checking" part of harness/barecheck/reference/check.md
followed by the target and authority, sent to a new session. With earlier
findings, that session is resumed once with the
"Reconsidering" part followed by those findings, verbatim and grouped by
check; the second answer is the check's answer. Each call gets the whole
timeout; a timeout of None runs each call until it ends (the outside check
passes None, docs/specs/escalation.md item 10).

An investigation review sends the "Investigation review" part followed by
the Spec writing rules and the current Spec, in one fresh turn with web
tools and an answer form whose findings carry no kind and no sources.

Claude runs the chosen model and effort, named by `--model` and `--effort`, with
the owner's settings, MCP servers, instruction discovery and slash commands off
and the settings every Claude role carries (fast mode, ultrathink and workflows
off, no model switch on a flagged request). The investigation review uses WebSearch and
WebFetch, as does implementation verification, which also uses Read and Glob.
The session's transcript under ~/.claude/projects is removed when the check
ends. Codex uses the shared read-only client with live web search, on the
chosen model and effort at standard speed. The
investigation review also isolates the Codex home and disables the shell and
local image reads.

A call that does not complete raises Failed. An answer that does not match
its review's answer form raises Unreadable. The CLI prints the findings as JSON.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "harness/workers/scripts"))
import flags  # noqa: E402
import providers  # noqa: E402

CHECK = Path(__file__).resolve().parents[1] / "reference/check.md"
WEB_TOOLS = ["WebSearch", "WebFetch"]
TOOLS = ["Read", "Glob", *WEB_TOOLS]
KINDS = ["contradiction", "unworkable", "design-gap"]
WEB_URL = r"^https?://[^/\s]+"


def file_source(path):
    return {"type": "object", "additionalProperties": False, "required": ["path", "line", "text"],
            "properties": {"path": {"type": "string", "description": path},
                           "line": {"type": "integer", "minimum": 1, "description": "one-based line"},
                           "text": {"type": "string", "description": "the literal text at that line"}}}


def web_source(page):
    return {"type": "object", "additionalProperties": False, "required": ["url", "quote"],
            "properties": {"url": {"type": "string", "pattern": WEB_URL,
                                   "description": f"the {page} page's http or https URL"},
                           "quote": {"type": "string", "description": "the text relied on"}}}


def answer_schema(kinds, file, web, subject, passage):
    """`kinds` None gives findings with no kind field and no sources: an
    investigation's finding holds its sentence and passage only."""
    fields = {"kind": {"type": "string", "enum": kinds}} if kinds else {}
    sources = ({"sources": {"type": "array", "items": {"anyOf": [file, web]},
                            "description": "every source the finding rests on"}} if kinds else {})
    return {"type": "object", "additionalProperties": False, "required": ["findings"], "properties": {
        "findings": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": [*fields, "finding", "passage", *sources],
            "properties": {
                **fields,
                "finding": {"type": "string", "description": f"one sentence stating the {subject}"},
                "passage": {**file, "description": passage},
                **sources}}}}}


ANSWER_SCHEMA = answer_schema(KINDS, file_source("path relative to the tree to check"),
                              web_source("official"), "defect",
                              "where the defect is in the tree to check or, for "
                              "something missing, the place it belongs")
INVESTIGATION_SCHEMA = answer_schema(None, file_source("the Spec's supplied path"),
                                     None, "finding",
                                     "where the finding applies or, for something missing, "
                                     "the place it belongs")


class Failed(Exception):
    """A call that did not complete: no process, a timeout, an exit or an error result."""


class Unreadable(Exception):
    """A call that completed with no answer in the answer form."""

    def __init__(self, message, answered=True):
        # Without a result envelope no answer arrived, so an outage may hold it.
        self.answered = answered
        super().__init__(message)


def parts():
    """Implementation checking, reconsideration and investigation review text."""
    text = CHECK.read_text(encoding="utf-8")
    checking = text.split("\n## Checking\n", 1)[1]
    checking, rest = checking.split("\n## Reconsidering\n", 1)
    reconsidering, investigation = rest.split("\n## Investigation review\n", 1)
    return tuple(part.strip() + "\n" for part in (checking, reconsidering, investigation))


def first_prompt(target, authority, files=()):
    """The defect text, then the target and its authority."""
    text = parts()[0] + "\n# The target\n\n" + target.rstrip("\n") + "\n\n# The authority\n\n" + authority.rstrip("\n") + "\n"
    if files:
        text += "\nFiles of the authority to read in the tree:\n" + "".join(f"- {path}\n" for path in files)
    return text


def investigation_prompt(spec, content, rules):
    """The investigation review text, Spec rules and complete current Spec."""
    return (parts()[2] + "\n# The Spec writing rules\n\n" + rules
            + f"\n\n# The current Spec at {spec}\n\n" + content)


def reconsider_prompt(earlier):
    """The reconsider message, then each earlier check's findings verbatim."""
    text = parts()[1]
    for group in earlier:
        text += f"\n## {group['check']}\n\n"
        text += "".join((finding if isinstance(finding, str) else json.dumps(finding, ensure_ascii=False)) + "\n"
                        for finding in group["findings"]) or "No findings.\n"
    return text


def argv(claude, session, schema, tools, choice):
    # Settings are off, so the owner's effortLevel does not reach this call;
    # it names its model and effort (owner, 2026-11-13; docs/specs/model-choice.md).
    # --safe-mode keeps CLAUDE.md, skills, plugins, hooks and MCP servers from
    # loading (https://code.claude.com/docs/en/cli-reference). `--setting-sources ""`
    # loads no settings file, so the settings every Claude role carries (fast
    # mode off, ultrathink and workflows off, no model switch on a flagged
    # request) come by --settings.
    return [claude, "-p", *providers.CLAUDE_ISOLATING, "--output-format", "json",
            "--json-schema", json.dumps(schema, separators=(",", ":")),
            "--model", choice["model"], "--effort", choice["effort"],
            "--tools", ",".join(tools), "--allowedTools", *tools,
            "--permission-mode", "dontAsk", "--settings", json.dumps(flags.claude_role_settings()), *session]


def findings_of(answer, kinds):
    """The answer's findings, or Unreadable when it is not the answer form.
    `kinds` None is a finding with no kind."""
    def file(source):
        return (isinstance(source, dict) and set(source) == {"path", "line", "text"}
                and isinstance(source["path"], str) and isinstance(source["text"], str)
                and type(source["line"]) is int and source["line"] > 0)

    def web(source):
        return (isinstance(source, dict) and set(source) == {"url", "quote"}
                and isinstance(source["url"], str) and isinstance(source["quote"], str)
                and re.match(WEB_URL, source["url"]) is not None)
    fields = {"finding", "passage"} | ({"kind", "sources"} if kinds else set())
    if not isinstance(answer, dict) or set(answer) != {"findings"} or not isinstance(answer["findings"], list):
        raise Unreadable("the answer must hold only a findings list")
    for finding in answer["findings"]:
        if (not isinstance(finding, dict) or set(finding) != fields
                or (kinds and finding["kind"] not in kinds)
                or not isinstance(finding["finding"], str) or not finding["finding"].strip()
                or not file(finding["passage"])
                or (kinds and (not isinstance(finding["sources"], list)
                               or not all(file(source) or web(source) for source in finding["sources"])))):
            raise Unreadable("a finding lacks " + ("its kind, " if kinds else "")
                             + "its sentence, passage" + (" or file or web sources" if kinds else ""))
    return answer["findings"]


def call(text, tree, claude, session, timeout, record_dir, name, choice, *, investigation=False):
    """One `claude -p` turn; its findings."""
    schema, tools, kinds = ((INVESTIGATION_SCHEMA, WEB_TOOLS, None) if investigation
                            else (ANSWER_SCHEMA, TOOLS, KINDS))
    command = argv(claude, session, schema, tools, choice)
    # The tree may sit inside another repository; git stops at it.
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(Path(tree).resolve().parent)}
    if record_dir:
        (record_dir / f"{name}-prompt.txt").write_text(text, encoding="utf-8")
    try:
        result = subprocess.run(command, input=text, cwd=tree, env=env, capture_output=True, text=True,
                                timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise Failed(f"Claude gave no answer within {timeout:.0f}s") from None
    except OSError as exc:
        raise Failed(f"Claude could not start: {exc}") from None
    if record_dir:
        (record_dir / f"{name}-stdout.txt").write_text(result.stdout, encoding="utf-8")
        (record_dir / f"{name}-stderr.txt").write_text(result.stderr, encoding="utf-8")
    if result.returncode:
        raise Failed(f"Claude exited {result.returncode}: {result.stderr.strip()[-500:]}")
    try:
        data = json.loads(result.stdout)
    except ValueError:
        raise Unreadable("Claude printed no JSON result", answered=False) from None
    if isinstance(data, list):
        data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("type") == "result"), None)
    if not isinstance(data, dict):
        raise Unreadable("Claude printed no result object", answered=False)
    if data.get("is_error"):
        raise Failed("Claude returned an error result")
    if data.get("session_id") != session[1]:
        raise Failed("Claude did not confirm the requested session id")
    answer = data.get("structured_output")
    if not isinstance(answer, dict):
        try:
            answer = json.loads(data["result"])
        except (KeyError, TypeError, ValueError):
            raise Unreadable("Claude's result carries no JSON object") from None
    if record_dir:
        (record_dir / f"{name}-answer.json").write_text(json.dumps(answer, ensure_ascii=False, indent=1),
                                                       encoding="utf-8")
    return findings_of(answer, kinds)


def codex_check(tree, prompt, earlier, timeout, record_dir, *, choice, investigation, **_):
    cx = providers.cx
    access, schema, kinds = ((cx.WEB_ONLY, INVESTIGATION_SCHEMA, None) if investigation
                             else (cx.READ_ONLY_NETWORK, ANSWER_SCHEMA, KINDS))
    thread = None
    turns = [("first", prompt)]
    if earlier:
        turns.append(("reconsider", reconsider_prompt(earlier)))
    for name, text in turns:
        if record_dir:
            (record_dir / f"{name}-prompt.txt").write_text(text, encoding="utf-8")
        try:
            run = cx.run_exec(text, access=access, cwd=tree, schema=schema,
                              resume=thread, timeout=timeout, load_user_config=False,
                              scratch_dir=Path(tree).parent if investigation else None, choice=choice)
        except cx.CodexOpsError as exc:
            raise Failed(f"Codex {exc}. {exc.next}") from exc
        except OSError as exc:
            raise Failed(f"Codex could not start: {exc}") from exc
        if not run.thread_id or (thread and run.thread_id != thread):
            raise Failed("Codex did not confirm the bare-check thread")
        thread = run.thread_id
        if record_dir:
            if name == "first":
                (record_dir / "session.json").write_text(json.dumps({"id": thread}), encoding="utf-8")
            (record_dir / f"{name}-stdout.txt").write_text(run.stdout, encoding="utf-8")
            (record_dir / f"{name}-stderr.txt").write_text(run.stderr, encoding="utf-8")
            (record_dir / f"{name}-answer.json").write_text(
                json.dumps(run.payload, ensure_ascii=False, indent=1), encoding="utf-8")
        findings = findings_of(run.payload, kinds)
    return findings


def check(tree, target, authority, timeout, *, choice, files=(), earlier=(), record_dir=None, claude="claude"):
    """Implementation findings by the chosen provider, model and effort,
    reconsidered in the same session when given earlier findings."""
    return run_check(tree, first_prompt(target, authority, files), timeout, choice=choice, earlier=earlier,
                     record_dir=record_dir, claude=claude)


def check_investigation(work, prompt, timeout, *, choice):
    """Review the current Spec in one fresh turn."""
    return run_check(work, prompt, timeout, choice=choice, investigation=True)


def claude_check(tree, prompt, earlier, timeout, record_dir, *, choice, investigation, claude="claude"):
    session = str(uuid.uuid4())
    if record_dir:
        (record_dir / "session.json").write_text(json.dumps({"id": session}), encoding="utf-8")
    try:
        findings = call(prompt, tree, claude, ("--session-id", session),
                        timeout, record_dir, "first", choice, investigation=investigation)
        if earlier:
            findings = call(reconsider_prompt(earlier), tree, claude, ("--resume", session),
                            timeout, record_dir, "reconsider", choice)
        return findings
    finally:
        providers.forget_claude_session(session)


def run_check(tree, prompt, timeout, *, choice, earlier=(), record_dir=None, claude="claude",
              investigation=False):
    """One check by the provider the choice names, as its entry of the provider table runs it."""
    record_dir = Path(record_dir) if record_dir else None
    if record_dir:
        record_dir.mkdir(parents=True, exist_ok=True)
    runner = providers.PROVIDERS.get(choice.get("provider"), None)
    runner = runner.checks.get("bare") if runner else None
    if runner is None:
        raise Failed(f"The provider table holds no bare check for provider {choice.get('provider')!r}")
    return runner(tree, prompt, earlier, timeout, record_dir, choice=choice, investigation=investigation,
                  claude=claude)


providers.register_check("claude", "bare", claude_check)
providers.register_check("codex", "bare", codex_check)


def main(argv_=None):
    parser = argparse.ArgumentParser(prog="bare.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tree", required=True)
    parser.add_argument("--target-file", required=True)
    parser.add_argument("--authority-file", required=True)
    parser.add_argument("--read", nargs="*", default=[], help="files of the authority to read in the tree")
    parser.add_argument("--earlier-file", help="JSON list of {check, findings} groups")
    parser.add_argument("--timeout", type=float, default=1800)
    parser.add_argument("--record-dir")
    args = parser.parse_args(argv_)
    earlier = json.loads(Path(args.earlier_file).read_text(encoding="utf-8")) if args.earlier_file else []
    try:
        choice = providers.committed_choice("bare", ROOT)
        providers.require_offered("bare", choice)
        findings = check(args.tree, Path(args.target_file).read_text(encoding="utf-8"),
                         Path(args.authority_file).read_text(encoding="utf-8"), args.timeout,
                         choice=choice, files=args.read, earlier=earlier, record_dir=args.record_dir)
    except providers.ChoiceRefused as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (Failed, Unreadable) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"findings": findings}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
