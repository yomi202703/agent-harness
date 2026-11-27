#!/usr/bin/env python3
"""Run one bare check in a fresh Claude or Codex session.

    python3 bare.py --tree DIR --target-file FILE --authority-file FILE
                    [--read PATH ...] [--earlier-file FILE] [--timeout S] [--record-dir DIR]
                    [--runtime claude|codex]

For implementation verification, the caller prepares a read-only copy of the
repository the target changes and hands a statement of the target, the
authority (text and the tree's files to read), a timeout and any earlier
findings, as groups `[{"check": LABEL, "findings": [...]}]`.

The first prompt is the "Checking" part of skills/barecheck/reference/check.md
followed by the target and authority, sent to a new session. With earlier
findings, that session is resumed once with the
"Reconsidering" part followed by those findings, verbatim and grouped by
check; the second answer is the check's answer. Each call gets the whole
timeout; a timeout of None runs each call until it ends (the outside check
passes None, docs/specs/escalation.md item 10).

An investigation review sends the "Investigation review" part followed by
the Spec writing rules and the current Spec, in one fresh turn with web
tools and an answer form that identifies open design choices.

An investigation's ledger review sends the "Ledger review" part followed by
the current Spec, in one fresh turn in a working directory that holds only a
read-only copy of the repository's `docs/decisions/` (docs/specs/constrained-by.md).
Its answer form accepts only `decision-conflict` findings, whose sources are
files under `docs/decisions/units/` or `docs/decisions/relations/`. It has no
web tool. On Claude it reads with Read, Glob and Grep under `--restricted`. On
Codex it runs `exec_argv(access=ISOLATED)` under a profile whose only readable
and writable root is the working directory, with network off, web search
disabled and the shell kept, under a HOME and a CODEX_HOME of its own that sit
beside the working directory and hold only a link to the owner's login.

Claude runs Opus at high effort with settings, MCP servers, instruction
discovery and slash commands off. The investigation review uses WebSearch and
WebFetch, as does implementation verification, which also uses Read and Glob.
The session's transcript under ~/.claude/projects is removed when the check
ends. On Codex, implementation verification and the investigation review use
the shared read-only client with live web search; the investigation review
also isolates the Codex home and disables the shell and local image reads.

A call that does not complete raises Failed. An answer that does not match
its review's answer form raises Unreadable. The CLI prints the findings as JSON.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid

CHECK = Path(__file__).resolve().parents[1] / "reference/check.md"
WEB_TOOLS = ["WebSearch", "WebFetch"]
TOOLS = ["Read", "Glob", *WEB_TOOLS]
KINDS = ["contradiction", "unworkable", "design-gap", "over-built"]
INVESTIGATION_KINDS = ["contradiction", "unworkable", "spec-rule", "open-design-choice"]
LEDGER_KINDS = ["decision-conflict"]
LEDGER_TOOLS = ["Read", "Glob", "Grep"]
LEDGER_PROFILE = "bare_ledger_review"
WEB_URL = r"^https?://[^/\s]+"
LEDGER_PATH = r"^docs/decisions/(units|relations)/"


def file_source(path, pattern=None):
    return {"type": "object", "additionalProperties": False, "required": ["path", "line", "text"],
            "properties": {"path": {"type": "string", "description": path,
                                    **({"pattern": pattern} if pattern else {})},
                           "line": {"type": "integer", "minimum": 1, "description": "one-based line"},
                           "text": {"type": "string", "description": "the literal text at that line"}}}


def web_source(page):
    return {"type": "object", "additionalProperties": False, "required": ["url", "quote"],
            "properties": {"url": {"type": "string", "pattern": WEB_URL,
                                   "description": f"the {page} page's http or https URL"},
                           "quote": {"type": "string", "description": "the text relied on"}}}


def answer_schema(kinds, file, web, subject, passage, sources=None):
    return {"type": "object", "additionalProperties": False, "required": ["findings"], "properties": {
        "findings": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["kind", "finding", "passage", "sources"],
            "properties": {
                "kind": {"type": "string", "enum": kinds},
                "finding": {"type": "string", "description": f"one sentence stating the {subject}"},
                "passage": {**file, "description": passage},
                "sources": {"type": "array", "items": sources or {"anyOf": [file, web]},
                            "description": "every source the finding rests on"}}}}}}


ANSWER_SCHEMA = answer_schema(KINDS, file_source("path relative to the tree to check"),
                              web_source("official"), "defect",
                              "where the defect is in the tree to check or, for "
                              "something missing, the place it belongs")
INVESTIGATION_PASSAGE = "where the finding applies or, for something missing, the place it belongs"
INVESTIGATION_SCHEMA = answer_schema(INVESTIGATION_KINDS,
                                     file_source("the Spec's supplied path"),
                                     web_source("source"), "finding", INVESTIGATION_PASSAGE)
# The ledger review's answer form takes the investigation review's passage
# (docs/specs/constrained-by.md, the fifth set of probes).
LEDGER_SCHEMA = answer_schema(
    LEDGER_KINDS, file_source("the Spec's supplied path"), None, "decision conflict",
    INVESTIGATION_PASSAGE,
    sources=file_source("path relative to the working directory, under docs/decisions/units/ "
                        "or docs/decisions/relations/", LEDGER_PATH))


class Failed(Exception):
    """A call that did not complete: no process, a timeout, an exit or an error result."""


class Unreadable(Exception):
    """A call that completed with no answer in the answer form."""

    def __init__(self, message, answered=True):
        # Without a result envelope no answer arrived, so an outage may hold it.
        self.answered = answered
        super().__init__(message)


def parts():
    """Implementation checking, reconsideration, investigation review and ledger review text."""
    text = CHECK.read_text(encoding="utf-8")
    checking = text.split("\n## Checking\n", 1)[1]
    checking, rest = checking.split("\n## Reconsidering\n", 1)
    reconsidering, rest = rest.split("\n## Investigation review\n", 1)
    investigation, ledger = rest.split("\n## Ledger review\n", 1)
    return tuple(part.strip() + "\n" for part in (checking, reconsidering, investigation, ledger))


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


def ledger_prompt(spec, content):
    """The ledger review text and the complete current Spec."""
    return parts()[3] + f"\n# The current Spec at {spec}\n\n" + content


def reconsider_prompt(earlier):
    """The reconsider message, then each earlier check's findings verbatim."""
    text = parts()[1]
    for group in earlier:
        text += f"\n## {group['check']}\n\n"
        text += "".join((finding if isinstance(finding, str) else json.dumps(finding, ensure_ascii=False)) + "\n"
                        for finding in group["findings"]) or "No findings.\n"
    return text


def argv(claude, session, schema, tools, restricted=False):
    # Settings are off, so the owner's effortLevel does not reach this call;
    # it names its effort (owner, 2026-11-13). --safe-mode keeps CLAUDE.md,
    # skills, plugins, hooks and MCP servers from loading
    # (https://code.claude.com/docs/en/cli-reference).
    return [claude, "-p", "--safe-mode", "--output-format", "json",
            "--json-schema", json.dumps(schema, separators=(",", ":")),
            "--model", "opus", "--effort", "high", "--tools", ",".join(tools), "--allowedTools", *tools,
            "--permission-mode", "dontAsk", "--setting-sources", "", "--strict-mcp-config",
            "--disable-slash-commands", *(["--restricted"] if restricted else []), *session]


def findings_of(answer, kinds, *, ledger=False):
    """The answer's findings, or Unreadable when it is not the answer form.
    A ledger answer's sources are all file sources under the ledger."""
    def file(source):
        return (isinstance(source, dict) and set(source) == {"path", "line", "text"}
                and isinstance(source["path"], str) and isinstance(source["text"], str)
                and type(source["line"]) is int and source["line"] > 0)

    def web(source):
        return (isinstance(source, dict) and set(source) == {"url", "quote"}
                and isinstance(source["url"], str) and isinstance(source["quote"], str)
                and re.match(WEB_URL, source["url"]) is not None)
    if not isinstance(answer, dict) or set(answer) != {"findings"} or not isinstance(answer["findings"], list):
        raise Unreadable("the answer must hold only a findings list")
    for finding in answer["findings"]:
        if (not isinstance(finding, dict) or set(finding) != {"kind", "finding", "passage", "sources"}
                or finding["kind"] not in kinds
                or not isinstance(finding["finding"], str) or not finding["finding"].strip()
                or not file(finding["passage"]) or not isinstance(finding["sources"], list)
                or not all((file(source) and re.match(LEDGER_PATH, source["path"]) is not None) if ledger
                           else (file(source) or web(source)) for source in finding["sources"])):
            raise Unreadable("a finding lacks its kind, sentence, passage or file or web sources")
    return answer["findings"]


def call(text, tree, claude, session, timeout, record_dir, name, *, investigation=False, ledger=False):
    """One `claude -p` turn; its findings."""
    schema, tools, kinds = (LEDGER_SCHEMA, LEDGER_TOOLS, LEDGER_KINDS) if ledger else (
        (INVESTIGATION_SCHEMA, WEB_TOOLS, INVESTIGATION_KINDS) if investigation
        else (ANSWER_SCHEMA, TOOLS, KINDS))
    command = argv(claude, session, schema, tools, restricted=ledger)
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
    return findings_of(answer, kinds, ledger=ledger)


def forget(session_id):
    """Remove the transcript the session left under ~/.claude/projects."""
    projects = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    for transcript in projects.glob(f"*/{session_id}.jsonl"):
        transcript.unlink(missing_ok=True)
        shutil.rmtree(transcript.with_suffix(""), ignore_errors=True)
        try:
            transcript.parent.rmdir()
        except OSError:
            pass


def codex_check(tree, prompt, earlier, timeout, record_dir, *, investigation):
    workers = Path(__file__).resolve().parents[3] / "harness/workers/scripts"
    sys.path.insert(0, str(workers))
    try:
        import codex_client as cx
    finally:
        sys.path.pop(0)
    access, schema, kinds = ((cx.WEB_ONLY, INVESTIGATION_SCHEMA, INVESTIGATION_KINDS) if investigation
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
                              resume=thread, timeout=timeout, load_user_config=False, review=True,
                              scratch_dir=Path(tree).parent if investigation else None)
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


def codex_ledger(work, prompt, timeout):
    """The ledger review on Codex: an isolated run whose only readable and
    writable root is `work`, with its HOME and CODEX_HOME beside it."""
    workers = Path(__file__).resolve().parents[3] / "harness/workers/scripts"
    sys.path.insert(0, str(workers))
    try:
        import codex_client as cx
    finally:
        sys.path.pop(0)
    work = Path(work).resolve()
    root = work.parent
    owner_auth = cx.codex_home() / "auth.json"
    try:
        env = cx._prompt_environment(root, owner_auth, os.environ)
        chome = Path(env["CODEX_HOME"])
        try:
            cx.isolated_profile(LEDGER_PROFILE, home=chome, writable=[work])
            schema_path = root / "schema.json"
            schema_path.write_text(json.dumps(cx.strict_schema(LEDGER_SCHEMA)), encoding="utf-8")
            answer = root / "answer.out"
            command = cx.exec_argv(prompt, access=cx.ISOLATED, cwd=work, schema_path=schema_path,
                                   last_message_path=answer, home=chome, profile=LEDGER_PROFILE,
                                   prompt_stdin=True, review=True)
            # The shell stays so the review can read the copy; web search does not.
            command[-1:-1] = ["-c", 'web_search="disabled"']
            try:
                code, out, err = cx._subprocess_runner(command, cwd=str(work), env=env, timeout=timeout,
                                                       input=prompt.encode("utf-8"))
            except subprocess.TimeoutExpired as exc:
                raise cx.CodexOpsError("timeout", f"no exit after {timeout}s") from exc
            run = cx._judged(code, out, err, answer, True, "codex")
        finally:
            cx._keep_refreshed_login(chome / "auth.json", owner_auth)
    except cx.CodexOpsError as exc:
        raise Failed(f"Codex {exc}. {exc.next}") from exc
    except OSError as exc:
        raise Failed(f"Codex could not start: {exc}") from exc
    return findings_of(run.payload, LEDGER_KINDS, ledger=True)


def check(tree, target, authority, timeout, *, files=(), earlier=(), record_dir=None, claude="claude",
          runtime="claude"):
    """Implementation findings, reconsidered in the same session when given earlier findings."""
    return run_check(tree, first_prompt(target, authority, files), timeout, earlier=earlier,
                     record_dir=record_dir, claude=claude, runtime=runtime)


def check_investigation(work, prompt, timeout, *, runtime):
    """Review the current Spec in one fresh turn."""
    return run_check(work, prompt, timeout, runtime=runtime, investigation=True)


def check_ledger(work, prompt, timeout, *, runtime):
    """Review the current Spec against the copy of the ledger in `work`, in one fresh turn."""
    if runtime == "codex":
        return codex_ledger(work, prompt, timeout)
    if runtime != "claude":
        raise Failed(f"Unsupported bare-check runtime: {runtime!r}")
    session = str(uuid.uuid4())
    try:
        return call(prompt, work, "claude", ("--session-id", session), timeout, None, "first", ledger=True)
    finally:
        forget(session)


def run_check(tree, prompt, timeout, *, earlier=(), record_dir=None, claude="claude",
              runtime="claude", investigation=False):
    record_dir = Path(record_dir) if record_dir else None
    if record_dir:
        record_dir.mkdir(parents=True, exist_ok=True)
    if runtime == "codex":
        return codex_check(tree, prompt, earlier, timeout, record_dir, investigation=investigation)
    if runtime != "claude":
        raise Failed(f"Unsupported bare-check runtime: {runtime!r}")
    session = str(uuid.uuid4())
    if record_dir:
        (record_dir / "session.json").write_text(json.dumps({"id": session}), encoding="utf-8")
    try:
        findings = call(prompt, tree, claude, ("--session-id", session),
                        timeout, record_dir, "first", investigation=investigation)
        if earlier:
            findings = call(reconsider_prompt(earlier), tree, claude, ("--resume", session),
                            timeout, record_dir, "reconsider")
        return findings
    finally:
        forget(session)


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
    parser.add_argument("--runtime", choices=("claude", "codex"), default="claude")
    args = parser.parse_args(argv_)
    earlier = json.loads(Path(args.earlier_file).read_text(encoding="utf-8")) if args.earlier_file else []
    try:
        findings = check(args.tree, Path(args.target_file).read_text(encoding="utf-8"),
                         Path(args.authority_file).read_text(encoding="utf-8"), args.timeout,
                         files=args.read, earlier=earlier, record_dir=args.record_dir, runtime=args.runtime)
    except (Failed, Unreadable) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"findings": findings}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
