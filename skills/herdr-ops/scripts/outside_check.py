#!/usr/bin/env python3
"""Run a round's read-only outside check on one commit (d-ah-20261010-161500, superseded by d-ah-20261013-124703, d-ah-20261013-210432, d-ah-20261019-215321 R2).

Required: --worktree --base --commit --row --round --out-dir.
V3 rows supply their Spec; --unit is needed only for legacy/v2 rows.
The client is fixed by the loop round: odd rounds a bare Opus, even rounds
ChatGPT (round 1 Opus, round 2 ChatGPT, then alternating). Neither has
earlier context. The first message holds the row, implementation authority,
referenced documents and diff with surrounding context. Answers name further
repository paths in `need`; their complete text comes from the judged commit,
in the same conversation. Opus resumes its session with identical read-only
limits; ChatGPT replies to its issued conversation id. Findings become final
only after an answer has complete=true and need=[]. A request for a path the
same conversation received stops as incomplete, as does an over-budget request
whose every tracked file the conversations it continues received and a split
already served again. Every prompt, answer, request and session id is saved.
Each conversation, like each part on main, has the whole --timeout-ms.

The conversation budget counts UTF-8 prompt and response bytes. A first
message packs to half of its 100,000 bytes, leaving room for answers and
further material; past that, material starts separate conversations, each repeating the shared row,
authority and diff; requested files are packed whole, without truncation, as
on main (d-ah-20261019-215321). Indivisible header/file sections may exceed the
packing target. Every split must finish; identical final findings combine once.

The bare agent runs `claude -p` in a snapshot of the judged commit's tracked
tree (`git archive`, no .git) with Read and Glob, which reach only that
directory, and WebSearch and WebFetch limited to the arXiv API; no other tool,
no subagent, no settings, MCP servers, CLAUDE.md discovery or slash commands;
GitHub is withheld until a check enforces its limit on every request. Opus is
sent only the row, authority, changed file names and a 3-line-context diff, in
one conversation; it reads every other file itself. Opus receives its complete
prompt over stdin.
ChatGPT is the chatgpt-app client as configured: the send, then the fetch by
its issued id; no model is set. The transport preflight measures the returned
command's argv and its inherited environment, independently of material size.
The shared client carries the prompt in a file. An argv-prompt client fails
closed at the OS limit with byte counts; a prompt-file client passes the same
preflight for oversized material. Its argv and environment remain subject to
OS limits; material is never truncated.

The answer must be the JSON object of SCHEMA with `complete` true. A client
that fails, times out or answers `complete` false without further requests is
`outside_incomplete`; an answer that cannot be parsed into that shape is `outside_unreadable`.
Both are machinery errors that stop the loop and are never read as no
findings (R6). Findings come back in review_summary's finding shape.

Test seams: HERDR_OPS_CLAUDE_BIN names the claude binary and
HERDR_OPS_CHATGPT_ASK the ask.py the client runs; run_process is the one
process boundary.
"""
from __future__ import annotations

import argparse
import errno
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import uuid

import _common as C
import _worker_failure as F

VERB = "outside_check"
SCRIPTS = Path(__file__).resolve().parent
CHATGPT_CLIENT = SCRIPTS.parents[1] / "chatgpt-app/scripts/client.py"
DEFAULT_TIMEOUT_MS = 30 * 60 * 1000
CONVERSATION_BUDGET_BYTES = 100_000
# A first message packs to half the budget, leaving the rest of the
# conversation for its answers and further material.
FIRST_MESSAGE_TARGET_BYTES = CONVERSATION_BUDGET_BYTES // 2
# A prompt target for the app's insertion/check stage, independent of
# argv/CDP transport limits. The owner chose 450,000 bytes (d-ah-20261019-170502):
# every recorded send of 595,459 characters or more got no saved conversation
# id, and every settled one was at most 463,793 characters.
# Count the review instructions too. An indivisible header plus file may
# exceed this target: send it alone rather than drop or cut any material.
CHATGPT_PROMPT_TARGET_BYTES = 450_000
OPUS_TOOLS = "WebSearch,WebFetch,Read,Glob"
# Read and Glob are allowed by default inside the working directory only;
# dontAsk refuses every path outside it (measured 2026-10-24).
OPUS_ALLOWED = ("WebSearch", "WebFetch(domain:export.arxiv.org)")
OPUS_DIFF_CONTEXT = 3
# GitHub is withheld outright; every other fetch is refused by dontAsk.
OPUS_DISALLOWED = ("Agent", "Task", "Bash", "Edit", "Write", "MultiEdit", "NotebookEdit",
                   "Grep", "Skill", "TodoWrite", "WebFetch(domain:github.com)",
                   "WebFetch(domain:api.github.com)", "WebFetch(domain:raw.githubusercontent.com)",
                   "WebFetch(domain:gist.github.com)")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["complete", "findings", "need"],
          "properties": {"complete": {"type": "boolean"},
                         "need": {"type": "array", "items": {"type": "string"}},
                         "findings": {"type": "array", "items": {
              "type": "object", "additionalProperties": False,
              "required": ["severity", "path", "line", "finding"],
              "properties": {"severity": {"enum": ["blocking", "minor"]}, "path": {"type": "string"},
                             "line": {"type": "integer", "minimum": 1}, "finding": {"type": "string"}}}}}}


class Incomplete(Exception):
    def __init__(self, message, details=None):
        self.details = details if details is not None else getattr(self, "details", {})
        super().__init__(message)


CHATGPT_TRANSPORT_NEXT = ("The chatgpt-app prompt-file route is required when the prompt is in argv. "
                          "Keep this check incomplete without spending a round. "
                          "If --prompt-file is already in use, inspect the argv and inherited environment "
                          "byte counts and reduce oversized options or environment entries before retrying.")


class TransportLimit(Incomplete):
    """The returned argv or inherited environment exceeds OS capacity; never cap material."""

    def __init__(self, text, message, command):
        limit = os.sysconf("SC_ARG_MAX")
        argv_bytes = sum(len(os.fsencode(arg)) + 1 for arg in command)
        environment_bytes = sum(len(os.fsencode(key)) + len(os.fsencode(value)) + 2
                                for key, value in os.environ.items())
        self.details = {"transport": "chatgpt-argv", "material_bytes": len(text.encode()),
                        "prompt_bytes": len(message.encode()), "argv_bytes": argv_bytes,
                        "environment_bytes": environment_bytes, "argv_limit_bytes": limit,
                        "next": CHATGPT_TRANSPORT_NEXT}
        super().__init__(f"chatgpt-app argv transport limit: material {len(text.encode())} bytes, "
                         f"prompt {len(message.encode())} bytes; argv {argv_bytes} bytes + "
                         f"environment {environment_bytes} bytes; OS SC_ARG_MAX {limit} bytes. "
                         "The returned command and inherited environment cannot be delivered within OS transport limits.")


class Unreadable(Exception):
    def __init__(self, message, answered=True):
        # A missing result envelope means no answer arrived, so an outage may hold it.
        self.answered = answered
        super().__init__(message)


def client_for(loop_round):
    """R2's fixed order: round 1 bare Opus, round 2 ChatGPT, then alternating.

    HERDR_OPS_OUTSIDE=opus holds every round on bare Opus while the ChatGPT
    send is broken (d-ah-20261016-165641); any other value is refused.
    """
    forced = os.environ.get("HERDR_OPS_OUTSIDE")
    if (Path.home() / ".local/state/chatgpt-app/off").exists():
        return "opus"  # the owner's temporary stop of ChatGPT in every session
    if forced is not None:
        if forced != "opus":
            raise Incomplete(f"HERDR_OPS_OUTSIDE must be opus, not {forced!r}")
        return "opus"
    return "opus" if loop_round % 2 == 1 else "chatgpt"


def run_process(argv, *, stdin=None, timeout, cwd=None, env=None):
    """The one process boundary: (exit code, stdout, stderr)."""
    proc = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout,
                          cwd=cwd, env=env, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def git(worktree, *args):
    proc = subprocess.run(["git", "-C", str(worktree), *args], capture_output=True, text=True, check=False)
    if proc.returncode:
        raise Incomplete(f"git {args[0]} failed: {proc.stderr.strip()[:200]}")
    return proc.stdout


def show(worktree, commit, path):
    proc = subprocess.run(["git", "-C", str(worktree), "show", f"{commit}:{path}"],
                          capture_output=True, check=False)
    if proc.returncode:
        return None
    try:
        return proc.stdout.decode("utf-8")
    except UnicodeDecodeError:
        return None


def material_sections(worktree, base, commit, row, unit, reads=False):
    """Collect initial context; keep document boundaries for whole-file packing.

    A checker that reads the tree itself (`reads`) gets the row, authority,
    changed names and a short-context diff only; documents are named, not sent.
    """
    queue = show(worktree, commit, "docs/TODO.jsonl") or ""
    rows = [json.loads(line) for line in queue.splitlines() if line.strip()]
    matches = [r for r in rows if isinstance(r, dict) and r.get("id") == row]
    authority_path = (matches[0]["spec"] if len(matches) == 1 and "spec" in matches[0]
                      else f"docs/decisions/units/{unit}.md")
    decision = show(worktree, commit, authority_path)
    if len(matches) != 1 or decision is None:
        raise Incomplete("the row or its implementation authority is not readable at the judged commit")
    context = OPUS_DIFF_CONTEXT if reads else 20
    diff = git(worktree, "diff", "--irreversible-delete", f"--unified={context}", f"{base}..{commit}")
    changed = [p for p in git(worktree, "diff", "--name-only", "--no-renames", f"{base}..{commit}").splitlines() if p]
    deleted = set(git(worktree, "diff", "--name-only", "--no-renames", "--diff-filter=D", f"{base}..{commit}").splitlines())
    parts = ["ROW:\n" + json.dumps(matches[0], ensure_ascii=False, indent=1),
             f"AUTHORITY ({authority_path}):\n" + decision]
    if reads:
        parts.append("CHANGED FILES (read their full text at the judged commit in your working directory):\n"
                     + "\n".join(changed))
    parts.append(f"DIFF {base}..{commit}:\n" + diff)
    if deleted:
        parts.append("DELETED FILES (names only; judge the state after the change):\n"
                     + "\n".join(sorted(deleted)))
    # Include the decision when a legacy authority or explicit unit names it,
    # and documents explicitly referenced by that authority. Full source files
    # and callers are collected only when the checker asks for them.
    documents = {}
    unit_path = f"docs/decisions/units/{unit}.md" if unit else None
    if unit_path and unit_path != authority_path:
        # A Spec row ignores --unit; an unreadable unit is simply not sent
        # (a v2 row's unit is its authority, checked above).
        body = show(worktree, commit, unit_path)
        if body is not None:
            documents[unit_path] = body
    # A Spec may name its decisions by id rather than Markdown path. Load
    # those first so their amended documents are part of the first message.
    candidates = [f"docs/decisions/units/{identity}.md"
                  for identity in re.findall(r"\bd-ah-\d{8}-[\w-]+", decision)]
    for path in candidates:
        if path != authority_path and path not in documents:
            body = show(worktree, commit, path)
            if body is not None:
                documents[path] = body
    references = decision + "\n" + "\n".join(documents.values())
    for path in re.findall(r"[\w./-]+\.md\b", references):
        if path == authority_path or path in documents:
            continue
        body = show(worktree, commit, path)
        if body is not None:
            documents[path] = body
    if reads:
        if documents:
            parts.append("DOCUMENTS THE AUTHORITY NAMES (read them in your working directory):\n"
                         + "\n".join(documents))
        return "\n\n".join(parts), [], {"changed": changed, "related": [], "omitted": [],
                                          "initial_paths": [authority_path]}
    files = [f"DOCUMENT {path} (full text at {commit}):\n{body}" for path, body in documents.items()]
    return "\n\n".join(parts), files, {"changed": changed, "related": [], "omitted": [],
                                         "initial_paths": [authority_path, *documents]}


def material(worktree, base, commit, row, unit):
    """The collected material, as one text, and its summary."""
    header, files, summary = material_sections(worktree, base, commit, row, unit)
    return "\n\n".join([header, *files]), summary


READS_NOTE = ("Your working directory is the complete tracked tree at the judged commit. Read and Glob "
              "work only inside it: read the changed files, their callers and callees, and any Spec, "
              "decision or document you need. Leave need empty.")


def prompt(text, reads=False):
    return ("You are an outside check of one commit on a lane. Use the material in this conversation and only "
            "read; you cannot change anything. Perform both spec verification and bug finding against "
            "the row and authority (the Spec for v3, including Scope, Non-goals and acceptance even for "
            "edits under docs/specs/**). Check all three directions: "
            "spec to code: the required behaviour is implemented; "
            "code to spec: no behaviour was added that the Spec or an existing contract does not lead to; "
            "code to existing behaviour: nothing working was broken, including unchanged callers and callees. "
            "Do not reject internal implementation code merely because the Spec does not name it. "
            "Each finding must cite the relevant Spec passage (or legacy authority) and code path/line, "
            "explaining the defect; include those citations in the finding sentence. "
            + (READS_NOTE + " Web search and the arXiv API are also available.\n" if reads else
               "Web search and the arXiv API are available; no repository access.\n")
            + "Answer with exactly one JSON object and nothing else: "
            '{"complete": true or false, "findings": [{"severity": "blocking" or "minor", "path": "<repo path>", '
            '"line": <line >= 1>, "finding": "<one sentence>"}], "need": [] or ["<repo path>", ...]}. '
            "Request further material in need using exact repository-relative file paths (no glob, "
            "line ranges or prose). For definitions, callers or design passages, name the containing "
            "files; their full text at the judged commit will be supplied. Set complete false while "
            "need is nonempty. Findings are provisional until need is empty. Never request a file "
            "already supplied in full. Set complete true only after reading all supplied material "
            "and needing nothing more; no finding is an empty array.\n\n"
            + text)


def part_note(index, count):
    """Tell one conversation of a split material what the others hold."""
    return (f"PART {index} OF {count}: this material was split by size across {count} separate "
            "conversations. Each holds the same row, authority and diff; documents and requested "
            "files are divided between them, so a file absent here was sent to another part. "
            "Do not report material as missing because it is in another part; request it only "
            "when this part cannot be judged without it. "
            + ("Judge the diff on its own here." if index == 1 else
               "Part 1 judges the diff on its own; report a defect only when a file in this part shows it."))


def part_end(index, count):
    """Close a split part so the app's trim never reaches a file's own text."""
    return f"END OF PART {index} OF {count}."


MATERIAL_END = "END OF MATERIAL."


def chatgpt_parts(header, files, target=None):
    """Pack whole files in collection order, repeating the shared header.

    A material whose whole prompt fits is sent as one message, byte for byte,
    closed by an end line so the app's trim never reaches the last file's text.
    Oversized indivisible sections still go whole, alone; the client's failure
    remains an incomplete check.
    """
    target = target if target is not None else min(FIRST_MESSAGE_TARGET_BYTES, CHATGPT_PROMPT_TARGET_BYTES)
    whole = "\n\n".join([header, *files, MATERIAL_END])
    if len(prompt(whole).encode("utf-8")) <= target:
        return [whole]
    frame_bytes = 4 + len(part_note(2, 999).encode("utf-8")) + len(part_end(999, 999).encode("utf-8"))
    header_bytes = len(prompt(header).encode("utf-8")) + frame_bytes
    groups, current = [], []
    size = header_bytes
    for section in files:
        section_bytes = 2 + len(section.encode("utf-8"))
        if current and size + section_bytes > target:
            groups.append(current)
            current, size = [], header_bytes
        current.append(section)
        size += section_bytes
    groups.append(current)
    count = len(groups)
    return ["\n\n".join([part_note(index, count), header, *group, part_end(index, count)])
            for index, group in enumerate(groups, 1)]


def opus_argv(binary):
    # --setting-sources controls settings, not ~/.claude/CLAUDE.md. Safe mode
    # disables instruction discovery while keeping normal authentication.
    # https://code.claude.com/docs/en/cli-reference (--safe-mode)
    return [binary, "-p", "--safe-mode", "--output-format", "json", "--json-schema", json.dumps(SCHEMA, separators=(",", ":")),
            "--model", "opus", "--tools", OPUS_TOOLS, "--allowedTools", *OPUS_ALLOWED,
            "--disallowedTools", *OPUS_DISALLOWED, "--permission-mode", "dontAsk",
            "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands"]


def snapshot(worktree, commit, tree):
    """Extract the judged commit's tracked files, without .git, into tree."""
    partial = tree.with_name(tree.name + ".partial")
    partial.mkdir(parents=True, exist_ok=True)
    archive = subprocess.run(["git", "-C", str(worktree), "archive", "--format=tar", commit],
                             capture_output=True, check=False)
    if archive.returncode:
        raise Incomplete(f"git archive failed: {archive.stderr.decode(errors='replace').strip()[:200]}")
    unpack = subprocess.run(["tar", "-x", "-C", str(partial)], input=archive.stdout,
                            capture_output=True, check=False)
    if unpack.returncode:
        raise Incomplete(f"tar could not extract the judged tree: {unpack.stderr.decode(errors='replace').strip()[:200]}")
    partial.rename(tree)


def ask_opus(text, timeout, out_dir, session):
    binary = os.environ.get("HERDR_OPS_CLAUDE_BIN") or "claude"
    command = opus_argv(binary)
    if session.get("id"):
        command += ["--resume", session["id"]]
    else:
        session["id"] = str(uuid.uuid4())
        command += ["--session-id", session["id"]]
    # A stable directory and persistent session are necessary for resume.
    # Every invocation repeats the same tool, settings and permission limits.
    tree = Path(session["directory"]) / "opus-work"
    if not tree.exists():
        snapshot(*session["source"], tree)
    (Path(out_dir) / "session.json").write_text(json.dumps(session), encoding="utf-8")
    # The snapshot sits inside the lane's repository; stop git from finding it.
    env = {**os.environ, "GIT_CEILING_DIRECTORIES": str(tree.parent)}
    try:
        code, out, err = run_process(command, stdin=prompt(text, reads=True), timeout=timeout, cwd=tree, env=env)
    except subprocess.TimeoutExpired:
        raise Incomplete(f"bare Opus gave no answer within {timeout:.0f}s") from None
    except OSError as exc:
        raise Incomplete(f"bare Opus could not start: {exc}") from None
    (Path(out_dir) / "stdout.txt").write_text(out, encoding="utf-8")
    (Path(out_dir) / "stderr.txt").write_text(err, encoding="utf-8")
    if code:
        raise Incomplete(f"bare Opus exited {code}: {err.strip()[-300:]}")
    try:
        data = json.loads(out)
    except ValueError:
        raise Unreadable("bare Opus printed no JSON result", answered=False) from None
    if isinstance(data, list):
        data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("type") == "result"), None)
    if not isinstance(data, dict):
        raise Unreadable("bare Opus printed no result object", answered=False)
    if data.get("is_error"):
        raise Incomplete("bare Opus reported an error")
    if data.get("session_id") != session["id"]:
        raise Incomplete("bare Opus did not confirm the requested session id")
    # The answer is the result, not the envelope stdout.txt keeps; the
    # conversation budget counts only the answer's bytes.
    if isinstance(data.get("structured_output"), dict):
        return json.dumps(data["structured_output"], ensure_ascii=False), data["structured_output"]
    try:
        return data["result"], json.loads(data.get("result"))
    except (KeyError, TypeError, ValueError):
        raise Unreadable("bare Opus result carries no JSON object") from None


def load_chatgpt():
    spec = importlib.util.spec_from_file_location("herdr_ops_chatgpt_client", CHATGPT_CLIENT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# chatgpt-app's exit for an issued id whose answer was not yet proven settled
# (scripts/outcomes.py): fetch that id later and never resend.
CHATGPT_ISSUED_UNSETTLED = 11
CHATGPT_FETCH_PAUSE_S = 60
# Most seconds of the send's subprocess kept past ask.py's own --timeout: its clock
# starts after the interpreter does and keeps a FINISH_S tail for its attempt
# record, so it must report its own expiry (and any id it printed) first.
CHATGPT_SEND_GRACE_S = 60


def ask_chatgpt(text, timeout, out_dir, session):
    client = load_chatgpt()
    deadline = time.monotonic() + timeout
    ask = os.environ.get("HERDR_OPS_CHATGPT_ASK") or None
    message = prompt(text)
    # A short deadline still sends, keeping half of it as the grace.
    send_timeout = timeout - min(CHATGPT_SEND_GRACE_S, timeout / 2)
    if send_timeout < 1:
        raise Incomplete(f"chatgpt-app gave no answer within {timeout:.0f}s")
    try:
        meta = Path(out_dir) / "chatgpt-meta.json"
        command = (client.reply_command(session["id"], message, meta, send_timeout, ask=ask)
                   if session.get("id") else client.send_command(message, meta, send_timeout, ask=ask))
    except OSError as exc:
        # A prompt-file client prepares the file before returning argv. A
        # refused write is a machinery error just like a refused process start.
        raise Incomplete(f"chatgpt-app could not prepare its send: {exc}") from None
    transport = TransportLimit(text, message, command)
    counts = transport.details
    # Use the OS's own aggregate limit, not a chosen material cap. The kernel
    # also accounts for pointer/alignment overhead and may have a smaller
    # per-argument limit; E2BIG below catches those cases without truncating.
    if counts["argv_limit_bytes"] > 0 and counts["argv_bytes"] + counts["environment_bytes"] > counts["argv_limit_bytes"]:
        raise transport
    try:
        # Every subprocess spends only what is left of the check's deadline;
        # ask.py's own --timeout ends its grace before it.
        code, out, err = run_process(command, timeout=timeout)
        (Path(out_dir) / "send-stdout.txt").write_text(out, encoding="utf-8")
        (Path(out_dir) / "send-stderr.txt").write_text(err, encoding="utf-8")
        conversation = client.conversation_id(out)
        if session.get("id") and conversation and conversation != session["id"]:
            raise Incomplete("chatgpt-app reply changed the conversation id")
        if conversation:
            session["id"] = conversation
            (Path(out_dir) / "session.json").write_text(json.dumps(session), encoding="utf-8")
        if code and not (code == CHATGPT_ISSUED_UNSETTLED and conversation):
            raise Incomplete("chatgpt-app send: " + client.exit_hole(code, err))
        if not conversation:
            raise Incomplete("chatgpt-app send printed no conversation id")
        # An issued answer may still be streaming or the read may be rate
        # limited; fetch the same id until the check's own deadline. A
        # continued conversation already holds earlier answers, so only an
        # answer to this turn's message counts.
        session["sends"] = session.get("sends", 0) + 1
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise subprocess.TimeoutExpired("chatgpt-app fetch", timeout)
            code, out, err = run_process(client.fetch_command(conversation, ask=ask), timeout=left)
            turns = (client.read_fetch(out) or {}).get("turns") or [] if not code else []
            answered = (len(turns) == session["sends"] and isinstance(turns[-1], dict)
                        and (turns[-1].get("assistant") or "").strip())
            if answered or time.monotonic() + CHATGPT_FETCH_PAUSE_S >= deadline:
                break
            time.sleep(CHATGPT_FETCH_PAUSE_S)
    except subprocess.TimeoutExpired:
        raise Incomplete(f"chatgpt-app gave no answer within {timeout:.0f}s") from None
    except OSError as exc:
        if exc.errno == errno.E2BIG:
            raise transport from None
        raise Incomplete(f"chatgpt-app could not start: {exc}") from None
    (Path(out_dir) / "fetch-stdout.txt").write_text(out, encoding="utf-8")
    (Path(out_dir) / "fetch-stderr.txt").write_text(err, encoding="utf-8")
    if code:
        raise Incomplete("chatgpt-app fetch: " + client.exit_hole(code, err))
    if not answered:
        raise Incomplete(f"chatgpt-app conversation has no answer to message {session['sends']}")
    reply = turns[-1]["assistant"]
    return reply, client.parse_reply(reply)


def findings_of(answer):
    """review_summary-shaped findings from a readable, complete answer."""
    if not isinstance(answer, dict) or type(answer.get("complete")) is not bool \
            or not isinstance(answer.get("findings"), list):
        raise Unreadable("the answer is not an object with complete and findings")
    rows = []
    for item in answer["findings"]:
        if (not isinstance(item, dict) or item.get("severity") not in ("blocking", "minor")
                or not isinstance(item.get("path"), str) or not re.fullmatch(r"\S+", item["path"])
                or type(item.get("line")) is not int or item["line"] < 1
                or not isinstance(item.get("finding"), str) or not item["finding"].strip()):
            raise Unreadable("a finding lacks severity, path, line or text")
        sentence = " ".join(item["finding"].split())
        rows.append(f"- [{item['severity']}] {item['path']}:{item['line']} {sentence}")
    if not answer["complete"] or answer.get("need"):
        # A settled answer is the model's own outcome, never an infrastructure hold.
        raise Incomplete("the outside check answered that it did not complete", {"answered": True})
    return rows


def needs_of(answer):
    """Validate every turn, including provisional answers, before collecting."""
    if (not isinstance(answer, dict) or not isinstance(answer.get("need"), list)
            or any(not isinstance(path, str) or not path.strip() for path in answer["need"])):
        raise Unreadable("the answer lacks need, an array of nonempty repository paths")
    # Reuse the finding validator without treating provisional findings as final.
    findings_of({**answer, "complete": True, "need": []})
    if type(answer.get("complete")) is not bool:
        raise Unreadable("the answer lacks a boolean complete")
    return answer["need"]


def requested_sections(worktree, commit, requests, sent):
    """Resolve exact paths only against the judged tree, never the working copy.

    `sent` is what this conversation itself already received. A path that is
    not tracked text at the commit is answered as unavailable, and that answer
    counts as sent, so asking again is a repeat. Each entry is
    (path, section, whether it is a tracked text file).
    """
    pairs = []
    # -z keeps non-ASCII paths unquoted whatever core.quotePath says.
    tracked = set(git(worktree, "ls-tree", "-r", "-z", "--name-only", commit).split("\0"))
    for request in requests:
        path = Path(request).as_posix()
        if path in sent:
            raise Incomplete(f"repeated request for material already sent: {path}", {"answered": True})
        if path in (p for p, _, _ in pairs):
            continue
        inside = not Path(path).is_absolute() and ".." not in Path(path).parts and path in tracked
        body = show(worktree, commit, path) if inside else None
        pairs.append((path, f"REQUESTED FILE {path} (full text at {commit}):\n{body}" if body is not None
                      else f"UNAVAILABLE {path}: not a tracked UTF-8 text file at {commit}; do not request it again.",
                      body is not None))
    return pairs


def rally(client, args, header, files, summary, out_dir, result):
    """Complete every conversation and every split before finalizing findings."""
    initial = list(zip(summary["initial_paths"][1:], files))
    # Each conversation: (context, first text, parent, paths it receives,
    # paths its lineage moved, lineage paths a split already served again).
    # Only a path this conversation received is a repeat; one its lineage
    # moved is served again, since this conversation lacks its text. A split
    # needs a path new to the lineage (an unavailable one is answered and
    # joins it too) or a tracked one it has not yet served again; both sets
    # only grow, so no split repeats its parent's request.
    # Opus reads the tree itself: one conversation, never split.
    parts = (["\n\n".join([header, *files, MATERIAL_END])] if client == "opus"
             else chatgpt_parts(header, files))
    pending = [(header, part, None, [summary["initial_paths"][0],
                *(path for path, section in initial if section in part)], set(), set())
               for part in parts]
    combined, findings, sessions = [], [], []
    journal = {"commit": args.commit, "budget_bytes": CONVERSATION_BUDGET_BYTES,
               "conversations": []}
    journal_path = out_dir / "rally.json"
    result["rally"] = str(journal_path)
    result["parts"] = journal["conversations"]

    def save():
        journal_path.write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")

    try:
        while pending:
            context, text, parent, supplied_paths, lineage, resent = pending.pop(0)
            sent = set()
            # As on main, every part gets the whole --timeout-ms; the turns of
            # one conversation spend what is left of it.
            deadline = time.monotonic() + args.timeout_ms / 1000
            directory = out_dir / f"part-{len(journal['conversations']) + 1:03d}"
            directory.mkdir(exist_ok=True)
            session = {"directory": str(directory.resolve())}
            sessions.append(session)
            if client == "opus":
                session["source"] = [str(args.worktree), args.commit]
            record = {"directory": str(directory), "parent": parent, "complete": False,
                      "bytes": 0, "turns": []}
            journal["conversations"].append(record)
            previous_answers = []
            while True:
                turn_dir = directory / f"turn-{len(record['turns']) + 1:03d}"
                turn_dir.mkdir(exist_ok=True)
                material_path = turn_dir / "material.md"
                material_path.write_text(text, encoding="utf-8")
                sent_prompt = prompt(text, reads=client == "opus")
                (turn_dir / "prompt.txt").write_text(sent_prompt, encoding="utf-8")
                turn = {"material": str(material_path), "prompt_bytes": len(sent_prompt.encode()),
                        "supplied_paths": supplied_paths}
                record["turns"].append(turn)
                record["bytes"] += turn["prompt_bytes"]
                save()
                timeout = deadline - time.monotonic()
                if timeout <= 0:
                    raise Incomplete(f"an outside conversation gave no final answer within {args.timeout_ms / 1000:.0f}s")
                raw, answer = (ask_opus(text, timeout, turn_dir, session) if client == "opus"
                               else ask_chatgpt(text, timeout, turn_dir, session))
                sent.update(supplied_paths)
                answer_path = turn_dir / "answer.txt"
                answer_path.write_text(raw, encoding="utf-8")
                turn.update(answer=str(answer_path), response_bytes=len(raw.encode()))
                record.update(session_id=session.get("id"), bytes=record["bytes"] + turn["response_bytes"])
                save()
                requests = needs_of(answer)
                turn["need"] = requests
                previous_answers.append(answer)
                save()
                if not requests:
                    rows = findings_of(answer)
                    record.update(complete=True, findings=rows)
                    for row_text, item in zip(rows, answer["findings"]):
                        if row_text not in findings:
                            findings.append(row_text)
                            combined.append(item)
                    save()
                    break
                pairs = requested_sections(args.worktree, args.commit, requests, sent)
                paths, sections = [p for p, _, _ in pairs], [section for _, section, _ in pairs]
                turn["resolved_paths"] = paths
                # The end line keeps the app's trim off the last file's text.
                followup = ("FURTHER MATERIAL (same judged commit):\n\n" + "\n\n".join(sections)
                            + "\n\nEND OF FURTHER MATERIAL.")
                # The answer is not known yet; reserve this conversation's
                # largest answer so far for it.
                answer_bytes = max(t["response_bytes"] for t in record["turns"])
                if (client == "opus" or record["bytes"] + len(prompt(followup).encode()) + answer_bytes
                        <= CONVERSATION_BUDGET_BYTES):
                    text = followup
                    supplied_paths = paths
                    save()
                    continue
                # The budget changes the conversation, never the lane or the
                # material. As on main, repeat the shared context and pack
                # whole files. Indivisible sections may exceed the target.
                moved = lineage | sent
                # A path new to the lineage, tracked or answered unavailable,
                # is progress; a moved one counts only if its text can be served again.
                again = {path for path, _, available in pairs if available} & moved
                if not set(paths) - moved and not again - resent:
                    raise Incomplete("repeated request for material already sent in this check, over the "
                                     "conversation budget: " + ", ".join(paths))
                split_context = (context + "\n\nPREVIOUS PROVISIONAL ANSWERS (verify these findings):\n"
                                 + json.dumps(previous_answers, ensure_ascii=False)
                                 + "\nThis conversation continues that check. Earlier conversations received "
                                 + ", ".join(sorted(moved)) + "; this one holds only the text below, so "
                                 "request one of those only when this check needs its text.")
                pieces = chatgpt_parts(split_context, sections)
                record["split"] = {"reason": "conversation_budget", "parts": len(pieces), "paths": paths,
                                   "complete": False}
                for piece in pieces:
                    # The shared context repeats the authority in every part.
                    received = [summary["initial_paths"][0],
                                *(path for path, section, _ in pairs if section in piece)]
                    pending.append((split_context, piece, str(directory), received, moved | set(paths),
                                    resent | again))
                save()
                break
        # A split conversation's own last answer still asked for material;
        # its parts answered that and all completed with no further request.
        for record in journal["conversations"]:
            if "split" in record:
                record["split"]["complete"] = True
        final = {"complete": True, "findings": combined, "need": []}
        (out_dir / "answer.txt").write_text(json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
        result["findings"] = findings
        result["answer"] = str(out_dir / "answer.txt")
    except (Incomplete, Unreadable) as exc:
        journal["error"] = str(exc)
        raise
    finally:
        save()
        if client == "opus":
            for session in sessions:
                forget_opus_session(session.get("id"))


def forget_opus_session(session_id):
    """Remove the transcript a finished Opus conversation left under ~/.claude/projects.

    Resume needs it only within one rally; nothing removed it afterwards, so every
    check kept the full material there (f-ah-20261020-160431).
    """
    if not session_id:
        return
    projects = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    for transcript in projects.glob(f"*/{session_id}.jsonl"):
        transcript.unlink(missing_ok=True)
        shutil.rmtree(transcript.with_suffix(""), ignore_errors=True)
        try:
            transcript.parent.rmdir()
        except OSError:
            pass


def main(argv=None):
    parser = C.ArgumentParser(prog="outside_check.py", description=__doc__,
                              formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag in ("worktree", "base", "commit", "row", "out-dir"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--unit", default="", help="legacy/v2 only")
    parser.add_argument("--round", type=int, required=True, help="the loop round; it fixes the client")
    parser.add_argument("--timeout-ms", type=int, default=DEFAULT_TIMEOUT_MS)
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    C.set_trace_path(str(out_dir / "outside.json"))
    C.begin()
    client = client_for(args.round)
    result = {"client": client, "commit": args.commit, "complete": False}
    extra = {"failure_event": F.TRANSIENT_FAILURE, "client": client, "commit": args.commit}
    try:
        header, files, summary = material_sections(args.worktree, args.base, args.commit, args.row, args.unit,
                                                   reads=client == "opus")
        text = "\n\n".join([header, *files])
        (out_dir / "material.md").write_text(text, encoding="utf-8")
        result.update(summary, material=str(out_dir / "material.md"), material_bytes=len(text.encode()))
        rally(client, args, header, files, summary, out_dir, result)
    except TransportLimit as exc:
        C.emit_error(VERB, "outside_incomplete", str(exc), exit_code=2,
                     extra={**extra, **result, **exc.details})
    except Incomplete as exc:
        C.emit_error(VERB, "outside_incomplete", str(exc), exit_code=2, extra={**extra, **result, **exc.details})
    except Unreadable as exc:
        C.emit_error(VERB, "outside_unreadable", str(exc), exit_code=2,
                     extra={**extra, **result, "answered": exc.answered})
    result["complete"] = True
    path = out_dir / "outside.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    C.emit_result(VERB, result)


if __name__ == "__main__":
    main()
