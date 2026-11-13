#!/usr/bin/env python3
"""Run a round's outside check on one judged commit.

Required: --worktree --base --commit --row --round --out-dir.
Odd loop rounds use bare Opus; even loop rounds use a shell-less Codex.
Both verify the Spec and find bugs, with no earlier context. Opus reads a
tracked-tree snapshot through Read and Glob and has WebSearch and WebFetch;
GitHub WebFetch domains and every other tool, including Bash, are refused.
Codex has native live web search/fetch and receives repository material in
messages, never through a shell. It runs in an empty directory inside its
conversation directory, whose empty .git marker stops AGENTS.md discovery.

Codex's first message holds the row, authority, named documents and a diff
with 20 lines of context. Its need rally supplies whole files or glob matches
(names only) from the judged commit, resuming the same thread each turn.
First messages pack to FIRST_MESSAGE_TARGET_BYTES. The conversation budget
counts UTF-8 prompt and answer bytes; whole material exceeding it splits into
fresh conversations that repeat shared context. Every split must finish;
identical final findings combine once. Repeated material requests stop the
check. A file that cannot fit whole with shared context, leaving NOTICE_RESERVE_BYTES,
is answered unavailable in the conversation that asked, with its UTF-8 byte size
and the budget, rather than sent or truncated. Changed
files follow the same rule for their text and own diff; own diffs that fit alone
but not together move whole out of the shared diff into packed material. Each
conversation gets the whole --timeout-ms.

Opus gets the row, authority, named documents and a short-context diff over
stdin, reads the rest itself, and resumes with identical tool limits. Its
snapshot has no .git; settings, MCP servers, instruction discovery, slash
commands and delegation are disabled.

Any command_execution item in a Codex turn fails closed as outside_incomplete.
Client errors and unfinished answers are outside_incomplete; unreadable JSON
or invalid answer shapes are outside_unreadable. These machinery errors stop
the loop and never mean no findings. needs_of and findings_of validate every
answer. Prompts, answers, requests and session ids are saved.
--judgments names the controller's per-lane lane-review record; its judgments
close the shared header for Opus and Codex alike (docs/specs/lane-review.md).

Test seams: HERDR_OPS_CLAUDE_BIN selects the claude binary; run_process is
Opus's process boundary and codex_client.run_exec is Codex's shared client.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import uuid

import _common as C
import _run_state as R
import _worker_failure as F
import codex_client as cx

VERB = "outside_check"
DEFAULT_TIMEOUT_MS = 30 * 60 * 1000
# Sized for Codex, not ChatGPT's paste: gpt-6.1-sol holds about 475000 tokens
# (codex-manual.md), and 1 MB of text stays near half of that (owner, 2026-10-27).
CONVERSATION_BUDGET_BYTES = 1_000_000
# A first message packs to half the budget, leaving the rest of the
# conversation for its answers and further material.
FIRST_MESSAGE_TARGET_BYTES = CONVERSATION_BUDGET_BYTES // 2
# Material leaves this much of the budget for the asking conversation's
# unavailable notices, which are answered there and never moved to a split.
NOTICE_RESERVE_BYTES = 16_384
OPUS_TOOLS = "WebSearch,WebFetch,Read,Glob"
# Read and Glob are allowed by default inside the working directory only;
# dontAsk refuses every path outside it (measured 2026-10-24).
OPUS_ALLOWED = ("WebSearch", "WebFetch")
OPUS_DIFF_CONTEXT = 3
# A directory gaining more files than this in one change holds generated
# records; the material names it with a count instead of its files.
BULK_ADDED_FILES = 20
# GitHub fetch domains remain withheld; other web fetches are allowed.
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


class Unreadable(Exception):
    def __init__(self, message, answered=True):
        # A missing result envelope means no answer arrived, so an outage may hold it.
        self.answered = answered
        super().__init__(message)


def client_for(loop_round):
    """The loop round alone fixes the client, except that Opus runs every
    round while Codex is paused (_common.CODEX_PAUSE)."""
    return "opus" if loop_round % 2 == 1 or C.CODEX_PAUSE.exists() else "codex"


def run_process(argv, *, stdin=None, timeout, cwd=None, env=None):
    """The one process boundary: (exit code, stdout, stderr)."""
    proc = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout,
                          cwd=cwd, env=env, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def git(worktree, *args):
    proc = subprocess.run(["git", "-C", str(worktree), *args], capture_output=True, check=False)
    if proc.returncode:
        raise Incomplete(f"git {args[0]} failed: {proc.stderr.decode('utf-8', 'replace').strip()[:200]}")
    # A diff may carry text that is not UTF-8; replace it rather than stop the check.
    return proc.stdout.decode("utf-8", "replace")


def show(worktree, commit, path):
    proc = subprocess.run(["git", "-C", str(worktree), "show", f"{commit}:{path}"],
                          capture_output=True, check=False)
    if proc.returncode:
        return None
    try:
        return proc.stdout.decode("utf-8")
    except UnicodeDecodeError:
        return None


def rows_at(worktree, commit, identity):
    """The row's latest state record at commit, as a one-item list, or []."""
    # A commit with no rows has no row to find, as a missing queue had none.
    proc = subprocess.run(["git", "-C", str(worktree), "ls-tree", "-z", f"{commit}:docs/rows"],
                          capture_output=True, check=False)
    if proc.returncode:
        return []
    # In id order, the record's name: the newest record by the clock wins.
    listed = sorted((e for e in proc.stdout.decode("utf-8", "replace").split("\0") if e),
                    key=lambda e: e.split("\t", 1)[1])
    oids = [e.split("\t", 1)[0].split()[2] for e in listed]
    proc = subprocess.run(["git", "-C", str(worktree), "cat-file", "--batch"],
                          input="".join(f"{o}\n" for o in oids).encode(), capture_output=True, check=False)
    data, offset, latest = proc.stdout, 0, None
    for _ in oids:
        end = data.index(b"\n", offset)
        size = int(data[offset:end].split()[2])
        blob = data[end + 1:end + 1 + size]
        offset = end + 2 + size
        try:
            record = json.loads(blob.decode("utf-8"))
        except ValueError:
            continue
        if isinstance(record, dict) and record.get("id") == identity:
            latest = {k: v for k, v in record.items() if k != "note"}
    return [latest] if latest else []


def material_sections(worktree, base, commit, row, unit, reads=False, extra=()):
    """Collect initial context; keep document boundaries for whole-file packing.

    A checker that reads the tree itself (`reads`) gets the row, authority,
    changed names and a short-context diff only; documents are named, not sent.
    `extra` sections close the shared header and count in every fit check.
    """
    matches = rows_at(worktree, commit, row)
    # An idea row has spec null; its authority is then the decision unit.
    authority_path = (matches[0]["spec"] if len(matches) == 1 and matches[0].get("spec")
                      else f"docs/decisions/units/{unit}.md")
    decision = show(worktree, commit, authority_path)
    if len(matches) != 1 or decision is None:
        raise Incomplete("the row or its implementation authority is not readable at the judged commit")
    context = OPUS_DIFF_CONTEXT if reads else 20
    # -z keeps non-ASCII paths unquoted whatever core.quotePath says.
    changed = [p for p in git(worktree, "diff", "-z", "--name-only", "--no-renames", f"{base}..{commit}").split("\0") if p]
    deleted = {p for p in git(worktree, "diff", "-z", "--name-only", "--no-renames", "--diff-filter=D",
                              f"{base}..{commit}").split("\0") if p}
    added = [p for p in git(worktree, "diff", "-z", "--name-only", "--no-renames", "--diff-filter=A",
                            f"{base}..{commit}").split("\0") if p]
    directories = {}
    for path in added:
        directories.setdefault(os.path.dirname(path), []).append(path)
    bulk = {directory: sorted(paths) for directory, paths in directories.items() if len(paths) > BULK_ADDED_FILES}
    generated = {path for paths in bulk.values() for path in paths}
    judged = [path for path in changed if path not in generated]
    parts = ["ROW:\n" + json.dumps(matches[0], ensure_ascii=False, indent=1),
             f"AUTHORITY ({authority_path}):\n" + decision]
    if reads:
        parts.append("CHANGED FILES (read their full text at the judged commit in your working directory):\n"
                     + "\n".join(judged))
    # Classify files before collecting a diff: an added large file would
    # otherwise be embedded whole in the shared header of every conversation.
    # A rewrite's diff carries old and new text, so it can outgrow the file.
    diff_args = ("diff", "--irreversible-delete", f"--unified={context}", f"{base}..{commit}", "--")
    # A changed file that is not UTF-8 text still has a diff that must fit;
    # only that diff is checked, and its notice gives the file's stored size.
    changed_text = {path: (body, git(worktree, *diff_args, f":(top,literal){path}"))
                    for path in judged if path not in deleted
                    for body in [show(worktree, commit, path)]}
    # omitted: left out of the shared diff; listed: text too large to send
    # whole, while its own diff still fits and stays in the shared diff.
    omitted, listed = {}, {}
    # Every header section counts in each fit check below, the deleted names too.
    tail = (["DELETED FILES (names only; judge the state after the change):\n" + "\n".join(sorted(deleted))]
            if deleted else []) + list(extra)
    if bulk:
        tail.insert(0, "ADDED IN BULK (generated records; their text and diff are not sent; "
                    + ("read any of them in your working directory" if reads else "request any of them by path")
                    + "):\n" + "\n".join(f"{directory}/: {len(paths)} files, {paths[0]} to {paths[-1]}"
                                          for directory, paths in sorted(bulk.items())))

    def stored(path):
        body = changed_text[path][0]
        return body if body is not None else int(git(worktree, "cat-file", "-s", f"{commit}:{path}"))

    def own_section(path):
        return f"DIFF {base}..{commit} FOR {path} (whole; moved out of the shared diff):\n{changed_text[path][1]}"

    def notices():
        # An unavailable authority stands in parts[1]; list it once.
        return [section for section in {**listed, **omitted}.values() if section != parts[1]]

    def omit(entries):
        omitted.update(entries)
        # A changed authority listed as oversized stands in parts[1] instead of its text.
        if authority_path in omitted:
            parts[1] = omitted[authority_path]

    def omit_authority():
        omit({authority_path: oversized_notice(authority_path, decision)})

    # The referenced-document names close an Opus header, so the fit checks
    # run again without the authority when those names cannot fit beside it.
    fixed = len(parts)
    while True:
        while True:
            if (not parts[1].startswith("UNAVAILABLE ")
                    and not file_fits("\n\n".join([parts[0], *parts[2:], *notices(), *tail]), parts[1], reads=reads)):
                omit_authority()
            shared = "\n\n".join(parts + notices() + tail)
            newly_omitted = {path: oversized_notice(path, stored(path)) for path in changed_text
                             if path not in omitted and not file_fits(shared, own_section(path), reads=reads)}
            # A changed authority's text already stands in parts[1], checked above.
            newly_listed = {path: oversized_notice(path, body) for path, (body, _) in changed_text.items()
                            if path not in omitted and path not in listed and path != authority_path
                            and body is not None
                            and not file_fits(shared, f"CHANGED FILE {path}:\n{body}", reads=reads)}
            if not newly_omitted and not newly_listed:
                break
            listed.update(newly_listed)
            omit(newly_omitted)
        # The combined diff repeats in every conversation; files that each fit
        # alone may not fit together. Move the largest own diffs, whole, out of
        # the shared diff into packed material until the rest fits beside them.
        # A moved diff that still cannot fit beside the final header is oversized.
        moved = []
        while True:
            diff = git(worktree, *diff_args, ".",
                       *(f":(top,literal,exclude){path}" for path in [*omitted, *moved, *sorted(generated)]))
            sections = [f"DIFF {base}..{commit}:\n" + diff, *notices()]
            if moved and reads:
                sections.append("DIFFS NOT IN THE SHARED DIFF (they do not fit together; read these changed files "
                                "in your working directory):\n" + "\n".join(moved))
            header = "\n\n".join(parts + sections + tail)
            unfit = [path for path in moved if not reads and not file_fits(header, own_section(path))]
            if file_fits(header, "", reads=reads) and not unfit:
                break
            remaining = [path for path in changed_text if path not in omitted and path not in moved]
            if remaining:
                moved.append(max(remaining, key=lambda path: len(changed_text[path][1].encode("utf-8"))))
            elif unfit:
                omit({path: oversized_notice(path, stored(path)) for path in unfit})
                moved = [path for path in moved if path not in unfit]
            elif not parts[1].startswith("UNAVAILABLE "):
                # Nothing is left to move: the authority cannot fit beside the
                # header and is listed instead of overflowing every conversation.
                omit_authority()
            else:
                break
        parts += sections + tail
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
        authority_text = "" if authority_path in omitted else decision
        candidates = [f"docs/decisions/units/{identity}.md"
                      for identity in re.findall(r"\bd-ah-\d{8}-[\w-]+", authority_text)]
        for path in candidates:
            if path != authority_path and path not in documents:
                body = show(worktree, commit, path)
                if body is not None:
                    documents[path] = body
        references = authority_text + "\n" + "\n".join(body for body in documents.values()
                                                      if file_fits("\n\n".join(parts), body, reads=reads))
        for path in re.findall(r"[\w./-]+\.md\b", references):
            if path == authority_path or path in documents:
                continue
            body = show(worktree, commit, path)
            if body is not None:
                documents[path] = body
        listing = ("DOCUMENTS THE AUTHORITY NAMES (read them in your working directory):\n"
                   + "\n".join(documents)) if reads and documents else None
        if listing and not file_fits("\n\n".join(parts), listing, reads=reads):
            if not parts[1].startswith("UNAVAILABLE "):
                omit_authority()
                del parts[fixed:]
                continue
            # Names only: the reader finds the documents in its own tree.
            listing = None
        break
    if reads:
        if listing:
            parts.append(listing)
        return "\n\n".join(parts), [], {"changed": changed, "related": [],
                                          "omitted": list({**listed, **omitted}),
                                          "initial_paths": [authority_path]}
    header = "\n\n".join(parts)
    files = []
    for path, body in documents.items():
        section = f"DOCUMENT {path} (full text at {commit}):\n{body}"
        if path in omitted or not file_fits(header, section):
            section = oversized_notice(path, body)
            omitted[path] = section
        files.append(section)
    # After the documents, so initial_paths still pairs with them in order.
    files.extend(own_section(path) for path in moved)
    return "\n\n".join(parts), files, {"changed": changed, "related": [],
                                         "omitted": list({**listed, **omitted}),
                                         "initial_paths": [authority_path, *documents]}


def judgment_sections(path):
    """The lane review's judgments close the shared header (docs/specs/lane-review.md Finished 4)."""
    judgments = R.lane_judgments(path)
    return (R.judgments_text(judgments).rstrip("\n"),) if judgments else ()


def material(worktree, base, commit, row, unit):
    """The collected material, as one text, and its summary."""
    header, files, summary = material_sections(worktree, base, commit, row, unit)
    return "\n\n".join([header, *files]), summary


READS_NOTE = ("Your working directory is the complete tracked tree at the judged commit. Read and Glob "
              "work only inside it: read the changed files, their callers and callees, and any Spec, "
              "decision or document you need. Files listed as UNAVAILABLE are too large to send whole "
              "and were not sent; read only the parts of them you need. Leave need empty.")


def prompt(text, reads=False):
    return ("You are an outside check of one commit on a lane. Use the material in this conversation and only "
            "read; you cannot change anything. Perform both spec verification and bug finding against "
            "the row and authority (the Spec for v3, including Scope, Non-goals and acceptance even for "
            "edits under docs/specs/**). Check all four directions: "
            "spec to code: the required behaviour is implemented; "
            "code to spec: no behaviour was added that the Spec or an existing contract does not lead to; "
            "code to existing behaviour: nothing working was broken, including unchanged callers and callees; "
            "code to generality: no exception handling, special case or fine-grained branch was added that "
            "the Spec does not ask for, where one general rule would do. "
            "Do not report a missing handler for a rare case the Spec does not name. "
            "Do not reject internal implementation code merely because the Spec does not name it. "
            "Each finding must cite the relevant Spec passage (or legacy authority) and code path/line, "
            "explaining the defect; include those citations in the finding sentence. "
            + (READS_NOTE + " Web search and web fetch are also available.\n" if reads else
               "There is no repository access and no shell. Native live web search and web fetch "
               "are available.\n")
            + "Answer with exactly one JSON object and nothing else: "
            '{"complete": true or false, "findings": [{"severity": "blocking" or "minor", "path": "<repo path>", '
            '"line": <line >= 1>, "finding": "<one sentence>"}], "need": [] or ["<repo path>", ...]}. '
            "Request further material in need using exact repository-relative file paths or glob patterns "
            "(containing *, ? or [; no line ranges or prose). Glob responses contain matching tracked "
            "names only. For definitions, callers or design passages, name the containing "
            "files; their full text at the judged commit will be supplied when it fits with shared "
            "context in the conversation budget. A file too large to send whole is answered UNAVAILABLE "
            "with its byte size and budget; do not request it again. Set complete false while "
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
    """Close a split part without changing any file's text."""
    return f"END OF PART {index} OF {count}."


MATERIAL_END = "END OF MATERIAL."


def file_fits(header, section, *, reads=False):
    """Can one whole file fit with context, split framing and the notice reserve?"""
    text = "\n\n".join([part_note(999, 999), header, section, part_end(999, 999)])
    return (len(prompt(text, reads=reads).encode("utf-8")) + NOTICE_RESERVE_BYTES
            <= CONVERSATION_BUDGET_BYTES)


def oversized_notice(path, body):
    """Name a file too large to send; body is its text, or its byte size when not UTF-8."""
    size = body if isinstance(body, int) else len(body.encode("utf-8"))
    return (f"UNAVAILABLE {path}: {size} bytes; conversation budget "
            f"{CONVERSATION_BUDGET_BYTES} bytes; too large to send whole with shared context; "
            "do not request it again.")


def material_parts(header, files, target=None):
    """Pack whole files in collection order, repeating the shared header.

    A material whose whole prompt fits is sent as one message, byte for byte,
    closed by an end line that preserves the last file's text.
    Sections may exceed the packing target but files unable to fit within the
    conversation budget must first be replaced by unavailable notices.
    """
    target = target if target is not None else FIRST_MESSAGE_TARGET_BYTES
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
    # With settings off, the owner's effortLevel does not reach this call, so
    # it names its effort: xhigh, above the lane's workers (owner, 2026-11-13).
    return [binary, "-p", "--safe-mode", "--output-format", "json", "--json-schema", json.dumps(SCHEMA, separators=(",", ":")),
            "--model", "opus", "--effort", "xhigh", "--tools", OPUS_TOOLS, "--allowedTools", *OPUS_ALLOWED,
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


def reject_shell(run):
    """A command item, including a failed/started one, invalidates this check."""
    if run is not None:
        for event in cx.iter_events(run.stdout):
            item = event.get("item")
            if isinstance(item, dict) and item.get("type") == "command_execution":
                raise Incomplete("Codex used a forbidden command_execution item: "
                                 + json.dumps(item, ensure_ascii=False))


def ask_codex(text, timeout, out_dir, session):
    tree = Path(session["directory"]) / "codex-work"
    tree.mkdir(exist_ok=True)
    # The conversation directory sits inside the lane's repository, and Codex
    # loads every AGENTS.md from the nearest .git down to its cwd; an empty
    # marker there stops that walk (measured on 0.164.0, 2026-10-26).
    (tree.parent / ".git").mkdir(exist_ok=True)
    run = None
    try:
        run = cx.run_exec(prompt(text), access=cx.WEB_NO_SHELL, cwd=tree,
                          schema=SCHEMA, resume=session.get("id"), timeout=timeout)
    except cx.CodexOpsError as exc:
        run = exc.run
        reject_shell(run)
        if exc.kind == "payload" and exc.message.startswith("answer is not JSON:"):
            raise Unreadable(f"Codex {exc.kind}: {exc.message}") from None
        raise Incomplete(f"Codex {exc.kind}: {exc.message}") from None
    except OSError as exc:
        raise Incomplete(f"Codex could not start: {exc}") from None
    finally:
        if run is not None:
            (Path(out_dir) / "stdout.txt").write_text(run.stdout, encoding="utf-8")
            (Path(out_dir) / "stderr.txt").write_text(run.stderr, encoding="utf-8")
    reject_shell(run)
    if not run.thread_id or (session.get("id") and run.thread_id != session["id"]):
        raise Incomplete("Codex did not confirm the same thread id")
    session["id"] = run.thread_id
    (Path(out_dir) / "session.json").write_text(json.dumps(session), encoding="utf-8")
    return json.dumps(run.payload, ensure_ascii=False), run.payload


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


def requested_sections(worktree, commit, requests, sent, *, context="", reads=False):
    """Resolve exact paths or glob patterns against the judged tree, never the working copy.

    `sent` is what this conversation itself already received. A path that is
    not tracked text at the commit, or cannot fit whole beside shared context,
    is answered as unavailable, and that answer
    counts as sent, so asking again is a repeat. Glob answers contain names
    only and count as unavailable for split progression. Each entry is
    (path or pattern, section, whether it is a tracked text file).
    """
    pairs = []
    # -z keeps non-ASCII paths unquoted whatever core.quotePath says.
    tracked = set(git(worktree, "ls-tree", "-r", "-z", "--name-only", commit).split("\0")) - {""}
    for request in requests:
        pattern = any(char in request for char in "*?[")
        path = request if pattern else Path(request).as_posix()
        if path in sent:
            raise Incomplete(f"repeated request for material already sent: {path}", {"answered": True})
        if path in (p for p, _, _ in pairs):
            continue
        if pattern:
            matches = sorted(name for name in tracked if fnmatch.fnmatchcase(name, path))
            body = "\n".join(matches) if matches else "No tracked paths match."
            pairs.append((path, f"GLOB {path} (names only at {commit}):\n{body}", False))
            continue
        inside = not Path(path).is_absolute() and ".." not in Path(path).parts and path in tracked
        body = show(worktree, commit, path) if inside else None
        section = (f"REQUESTED FILE {path} (full text at {commit}):\n{body}" if body is not None else
                   f"UNAVAILABLE {path}: not a tracked UTF-8 text file at {commit}; do not request it again.")
        available = body is not None
        if available and not file_fits(context, section, reads=reads):
            section, available = oversized_notice(path, body), False
        pairs.append((path, section, available))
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
    # Opus reads the tree itself: its initial material is one conversation;
    # requested files keep the budget and split like Codex's.
    parts = (["\n\n".join([header, *files, MATERIAL_END])] if client == "opus"
             else material_parts(header, files))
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
            deferred = []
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
                               else ask_codex(text, timeout, turn_dir, session))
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
                if not requests and not deferred:
                    rows = findings_of(answer)
                    record.update(complete=True, findings=rows)
                    for row_text, item in zip(rows, answer["findings"]):
                        if row_text not in findings:
                            findings.append(row_text)
                            combined.append(item)
                    save()
                    break
                moved = lineage | sent
                split_context = (context + "\n\nPREVIOUS PROVISIONAL ANSWERS (verify these findings):\n"
                                 + json.dumps(previous_answers, ensure_ascii=False)
                                 + "\nThis conversation continues that check. Earlier conversations received "
                                 + ", ".join(sorted(moved)) + "; this one holds only the text below, so "
                                 "request one of those only when this check needs its text.")
                pairs = requested_sections(args.worktree, args.commit,
                                           [pair[0] for pair in deferred] + requests, sent,
                                           context=split_context, reads=client == "opus")
                deferred = []
                paths, sections = [p for p, _, _ in pairs], [section for _, section, _ in pairs]
                turn["resolved_paths"] = paths
                unavailable = {path: section for path, section, available in pairs
                               if not available and section.startswith("UNAVAILABLE ")}
                # Keep the end marker separate from the last file's text.
                followup = ("FURTHER MATERIAL (same judged commit):\n\n" + "\n\n".join(sections)
                            + "\n\nEND OF FURTHER MATERIAL.")
                # The answer is not known yet; reserve this conversation's
                # largest answer so far for it.
                answer_bytes = max(t["response_bytes"] for t in record["turns"])
                reads = client == "opus"
                if (record["bytes"] + len(prompt(followup, reads=reads).encode()) + answer_bytes
                        + NOTICE_RESERVE_BYTES <= CONVERSATION_BUDGET_BYTES):
                    text = followup
                    supplied_paths = paths
                    if unavailable:
                        turn["answered_unavailable"] = unavailable
                    save()
                    continue
                # Unavailable answers belong to the asking conversation even
                # when its remaining budget forces other files into a split;
                # NOTICE_RESERVE_BYTES keeps room for them. Defer those files
                # until the notice has been answered. Notices that cannot fit
                # in what remains (a long batch, or earlier notice turns that
                # spent the reserve) travel with the split instead of
                # overflowing the conversation.
                notice = ("FURTHER MATERIAL (same judged commit):\n\n" + "\n\n".join(unavailable.values())
                          + "\n\nOther requested material, if any, follows separately.\n\nEND OF FURTHER MATERIAL.")
                if (unavailable and record["bytes"] + len(prompt(notice, reads=reads).encode()) + answer_bytes
                        <= CONVERSATION_BUDGET_BYTES):
                    deferred = [pair for pair in pairs if pair[0] not in unavailable]
                    text = notice
                    supplied_paths = list(unavailable)
                    turn["answered_unavailable"] = unavailable
                    save()
                    continue
                # The budget changes the conversation, never the lane or the
                # material. As on main, repeat the shared context and pack
                # whole files. Indivisible sections may exceed the target.
                # A path new to the lineage, tracked or answered unavailable,
                # is progress; a moved one counts only if its text can be served again.
                again = {path for path, _, available in pairs if available} & moved
                if not set(paths) - moved and not again - resent:
                    raise Incomplete("repeated request for material already sent in this check, over the "
                                     "conversation budget: " + ", ".join(paths))
                pieces = material_parts(split_context, sections)
                record["split"] = {"reason": "conversation_budget", "parts": len(pieces), "paths": paths,
                                   "complete": False}
                if unavailable:
                    record["split"]["answered_unavailable"] = unavailable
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
    parser.add_argument("--judgments", default="", help="the controller's per-lane lane-review record")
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
                                                   reads=client == "opus", extra=judgment_sections(args.judgments))
        text = "\n\n".join([header, *files])
        (out_dir / "material.md").write_text(text, encoding="utf-8")
        result.update(summary, material=str(out_dir / "material.md"), material_bytes=len(text.encode()))
        rally(client, args, header, files, summary, out_dir, result)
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
