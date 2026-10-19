#!/usr/bin/env python3
"""Run a round's read-only outside check on one commit (d-ah-20261010-161500 R2).

Required: --worktree --base --commit --row --round --out-dir.
V3 rows supply their Spec; --unit is needed only for legacy/v2 rows.
The client is fixed by the loop round: odd rounds a bare Opus, even rounds
ChatGPT (round 1 Opus, round 2 ChatGPT, then alternating). Neither has
earlier context. Both get the same collected material: the row, the decision
unit, the diff base..commit, the full text at the commit of every changed
file, and the tracked files that call into or are called by them (Python
imports both ways and literal mentions of a changed file's name in code).
Only the state after the change is shown: the diff omits the text of a deleted
file, a deleted file is listed by name, and a deleted file seeds only the
files that still call it (d-ah-20261016-164935). Every collected related file is
included in full; no size cap drops material.
ChatGPT material is packed at file boundaries into separate conversations,
each repeating the row, authority and diff under a note naming the part and
closed by an end line so the app's trim cannot reach a file. All
parts must answer completely; their findings are combined, identical ones once. The packing target never cuts a file or header.

The bare agent runs `claude -p` in an empty directory with WebSearch and
WebFetch limited to the arXiv API, no other tool, no subagent, no settings,
MCP servers, CLAUDE.md discovery or slash commands; GitHub is withheld until a check enforces its
limit on every request. Opus receives its complete prompt over stdin.
ChatGPT is the chatgpt-app client as configured: the send, then the fetch by
its issued id; no model is set. The transport preflight measures the returned
command's argv and its inherited environment, independently of material size.
The shared client carries the prompt in a file. An argv-prompt client fails
closed at the OS limit with byte counts; a prompt-file client passes the same
preflight for oversized material. Its argv and environment remain subject to
OS limits; material is never truncated.

The answer must be the JSON object of SCHEMA with `complete` true. A client
that fails, times out or answers `complete` false is `outside_incomplete`;
an answer that cannot be parsed into that shape is `outside_unreadable`.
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
import subprocess
import tempfile
import time

import _common as C
import _worker_failure as F

VERB = "outside_check"
SCRIPTS = Path(__file__).resolve().parent
CHATGPT_CLIENT = SCRIPTS.parents[1] / "chatgpt-app/scripts/client.py"
CODE_SUFFIXES = (".py", ".sh", ".js", ".ts", ".mjs", ".toml")
# Names every tree repeats; a mention of one is not a call.
GENERIC_NAMES = {"README.md", "SKILL.md", "AGENTS.md", "CLAUDE.md", "__init__.py", "conftest.py",
                 "TODO.jsonl", "run.py", "main.py", "client.py"}
DEFAULT_TIMEOUT_MS = 30 * 60 * 1000
# A prompt target for the app's insertion/check stage, independent of
# argv/CDP transport limits. The owner chose 450,000 bytes (d-ah-20261019-170502):
# every recorded send of 595,459 characters or more got no saved conversation
# id, and every settled one was at most 463,793 characters.
# Count the review instructions too. An indivisible header plus file may
# exceed this target: send it alone rather than drop or cut any material.
CHATGPT_PROMPT_TARGET_BYTES = 450_000
OPUS_TOOLS = "WebSearch,WebFetch"
OPUS_ALLOWED = ("WebSearch", "WebFetch(domain:export.arxiv.org)")
# GitHub is withheld outright; every other fetch is refused by dontAsk.
OPUS_DISALLOWED = ("Agent", "Task", "Bash", "Read", "Edit", "Write", "MultiEdit", "NotebookEdit",
                   "Glob", "Grep", "Skill", "TodoWrite", "WebFetch(domain:github.com)",
                   "WebFetch(domain:api.github.com)", "WebFetch(domain:raw.githubusercontent.com)",
                   "WebFetch(domain:gist.github.com)")
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["complete", "findings"],
          "properties": {"complete": {"type": "boolean"}, "findings": {"type": "array", "items": {
              "type": "object", "additionalProperties": False,
              "required": ["severity", "path", "line", "finding"],
              "properties": {"severity": {"enum": ["blocking", "minor"]}, "path": {"type": "string"},
                             "line": {"type": "integer", "minimum": 1}, "finding": {"type": "string"}}}}}}


class Incomplete(Exception):
    pass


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
    pass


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


def run_process(argv, *, stdin=None, timeout, cwd=None):
    """The one process boundary: (exit code, stdout, stderr)."""
    proc = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout,
                          cwd=cwd, check=False)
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


def imports(text):
    names = set()
    for match in re.finditer(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w., ]+))", text, re.M):
        for module in (match[1] or match[2] or "").split(","):
            module = module.strip().split(" ")[0]
            if module:
                names.add(module.split(".")[-1])
                names.add(module.split(".")[0])
    return names



def qualified_mention(path, text):
    """Qualified literal paths remain evidence even for generic client.py names."""
    parts = Path(path).parts
    return any(re.search(r"(?<![\w./-])" + re.escape("/".join(parts[index:])) + r"(?![\w./-])", text)
               for index in range(len(parts) - 1))


def related_files(worktree, commit, changed, base=None, deleted=()):
    """Tracked files calling into or called by the changed files, nearest first.

    A deleted file seeds only its callers: they still exist and may now break,
    while what it called is no part of the state after the change.
    """
    tracked = [p for p in git(worktree, "ls-tree", "-r", "--name-only", commit).splitlines() if p]
    texts = {}
    for path in tracked:
        if path.endswith(CODE_SUFFIXES):
            text = show(worktree, commit, path)
            if text is not None:
                texts[path] = text
    stems = {}
    for path in tracked:
        if path.endswith(".py"):
            stems.setdefault(Path(path).stem, []).append(path)
    related = []
    for path in changed:
        name, stem = Path(path).name, Path(path).stem
        text = texts.get(path) or show(worktree, commit, path)
        if text is None and base:
            text = show(worktree, base, path)
        text = text or ""
        called = [] if path in deleted else [p for module in sorted(imports(text)) for p in stems.get(module, [])]
        called += [] if path in deleted else [p for p in tracked if p.endswith(CODE_SUFFIXES) and (
            qualified_mention(p, text) or (Path(p).name not in GENERIC_NAMES and Path(p).name != name
                and re.search(r"(?<![\w.-])" + re.escape(Path(p).name) + r"(?![\w-])", text)))]
        callers = []
        for other, body in texts.items():
            if path.endswith(".py") and stem in imports(body):
                callers.append(other)
            elif qualified_mention(path, body) or (name not in GENERIC_NAMES
                    and re.search(r"(?<![\w.-])" + re.escape(name) + r"(?![\w-])", body)):
                callers.append(other)
        for other in sorted(set(called + callers), key=lambda p: (Path(p).parent != Path(path).parent, p)):
            if other not in changed and other not in related:
                related.append(other)
    return related, texts


def material_sections(worktree, base, commit, row, unit):
    """The shared row/authority/diff header, whole file sections and summary.

    Keep boundaries from collection; source text can itself contain section
    headings, so a rendered material must never be split by matching them.
    """
    queue = show(worktree, commit, "docs/TODO.jsonl") or ""
    rows = [json.loads(line) for line in queue.splitlines() if line.strip()]
    matches = [r for r in rows if isinstance(r, dict) and r.get("id") == row]
    authority_path = (matches[0]["spec"] if len(matches) == 1 and "spec" in matches[0]
                      else f"docs/decisions/units/{unit}.md")
    decision = show(worktree, commit, authority_path)
    if len(matches) != 1 or decision is None:
        raise Incomplete("the row or its implementation authority is not readable at the judged commit")
    diff = git(worktree, "diff", "--irreversible-delete", f"{base}..{commit}")
    changed = [p for p in git(worktree, "diff", "--name-only", "--no-renames", f"{base}..{commit}").splitlines() if p]
    deleted = set(git(worktree, "diff", "--name-only", "--no-renames", "--diff-filter=D", f"{base}..{commit}").splitlines())
    related, texts = related_files(worktree, commit, changed, base, deleted)
    parts = ["ROW:\n" + json.dumps(matches[0], ensure_ascii=False, indent=1),
             f"AUTHORITY ({authority_path}):\n" + decision, f"DIFF {base}..{commit}:\n" + diff]
    if deleted:
        parts.append("DELETED FILES (names only; the state after the change is what is judged):\n"
                     + "\n".join(sorted(deleted)))
    header = "\n\n".join(parts)
    files = []
    for path in changed:
        if path in deleted:
            continue
        text = show(worktree, commit, path)
        if text is None:
            raise Incomplete(f"changed file {path} cannot be delivered as full text")
        files.append(f"CHANGED FILE {path} (full text at {commit}):\n" + text)
    for path in related:
        text = texts.get(path) or show(worktree, commit, path)
        if text is None:
            raise Incomplete(f"related file {path} is not readable at the judged commit")
        files.append(f"RELATED FILE {path} (calls into or is called by a changed file):\n" + text)
    return header, files, {"changed": changed, "related": related, "omitted": []}


def material(worktree, base, commit, row, unit):
    """The collected material, as one text, and its summary."""
    header, files, summary = material_sections(worktree, base, commit, row, unit)
    return "\n\n".join([header, *files]), summary


def prompt(text):
    return ("You are an outside check of one commit on a lane. You have no earlier context and you only "
            "read; you cannot change anything. Perform both spec verification and bug finding against "
            "the row and authority (the Spec for v3, including Scope, Non-goals and acceptance even for "
            "edits under docs/specs/**). Check all three directions: "
            "spec to code: the required behaviour is implemented; "
            "code to spec: no behaviour was added that the Spec or an existing contract does not lead to; "
            "code to existing behaviour: nothing working was broken, including unchanged callers and callees. "
            "Do not reject internal implementation code merely because the Spec does not name it. "
            "Each finding must cite the relevant Spec passage (or legacy authority) and code path/line, "
            "explaining the defect; include those citations in the finding sentence. "
            "Web search and the arXiv API are available; no repository access.\n"
            "Answer with exactly one JSON object and nothing else: "
            '{"complete": true, "findings": [{"severity": "blocking" or "minor", "path": "<repo path>", '
            '"line": <line >= 1>, "finding": "<one sentence>"}]}. '
            "Set complete to true only when you read all the material; no finding is an empty array.\n\n"
            + text)


def part_note(index, count):
    """Tell one conversation of a split material what the others hold."""
    return (f"PART {index} OF {count}: this material was split by size across {count} separate "
            "conversations. Each holds the same row, authority and diff; the changed and related "
            "files are divided between them, so a file absent here was sent to another part. "
            "Do not report material as missing or unverifiable because it is not in this part. "
            + ("Judge the diff on its own here." if index == 1 else
               "Part 1 judges the diff on its own; report a defect only when a file in this part shows it."))


def part_end(index, count):
    """Close a split part so the app's trim never reaches a file's own text."""
    return f"END OF PART {index} OF {count}."


def chatgpt_parts(header, files):
    """Pack whole files in collection order, repeating the shared header.

    A material whose whole prompt fits is sent unchanged, byte for byte.
    Oversized indivisible sections still go whole, alone; the client's failure
    remains an incomplete check.
    """
    whole = "\n\n".join([header, *files])
    if len(prompt(whole).encode("utf-8")) <= CHATGPT_PROMPT_TARGET_BYTES:
        return [whole]
    frame_bytes = 4 + len(part_note(2, 999).encode("utf-8")) + len(part_end(999, 999).encode("utf-8"))
    header_bytes = len(prompt(header).encode("utf-8")) + frame_bytes
    groups, current = [], []
    size = header_bytes
    for section in files:
        section_bytes = 2 + len(section.encode("utf-8"))
        if current and size + section_bytes > CHATGPT_PROMPT_TARGET_BYTES:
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
            "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
            "--no-session-persistence"]


def ask_opus(text, timeout):
    binary = os.environ.get("HERDR_OPS_CLAUDE_BIN") or "claude"
    with tempfile.TemporaryDirectory(prefix="ho-outside-") as empty:
        try:
            code, out, err = run_process(opus_argv(binary), stdin=prompt(text), timeout=timeout, cwd=empty)
        except subprocess.TimeoutExpired:
            raise Incomplete(f"bare Opus gave no answer within {timeout:.0f}s") from None
        except OSError as exc:
            raise Incomplete(f"bare Opus could not start: {exc}") from None
    if code:
        raise Incomplete(f"bare Opus exited {code}: {err.strip()[-300:]}")
    try:
        data = json.loads(out)
    except ValueError:
        raise Unreadable("bare Opus printed no JSON result") from None
    if isinstance(data, list):
        data = next((d for d in reversed(data) if isinstance(d, dict) and d.get("type") == "result"), None)
    if not isinstance(data, dict):
        raise Unreadable("bare Opus printed no result object")
    if data.get("is_error"):
        raise Incomplete("bare Opus reported an error")
    if isinstance(data.get("structured_output"), dict):
        return out, data["structured_output"]
    try:
        return out, json.loads(data.get("result"))
    except (TypeError, ValueError):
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


def ask_chatgpt(text, timeout, out_dir):
    client = load_chatgpt()
    deadline = time.monotonic() + timeout
    ask = os.environ.get("HERDR_OPS_CHATGPT_ASK") or None
    message = prompt(text)
    try:
        command = client.send_command(message, Path(out_dir) / "chatgpt-meta.json", timeout, ask=ask)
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
        code, out, err = run_process(command, timeout=timeout + 60)
        conversation = client.conversation_id(out)
        if code and not (code == CHATGPT_ISSUED_UNSETTLED and conversation):
            raise Incomplete("chatgpt-app send: " + client.exit_hole(code, err))
        if not conversation:
            raise Incomplete("chatgpt-app send printed no conversation id")
        # An issued answer may still be streaming or the read may be rate
        # limited; fetch the same id until the check's own deadline.
        while True:
            code, out, err = run_process(client.fetch_command(conversation, ask=ask), timeout=360)
            if not code or time.monotonic() + CHATGPT_FETCH_PAUSE_S >= deadline:
                break
            time.sleep(CHATGPT_FETCH_PAUSE_S)
    except subprocess.TimeoutExpired:
        raise Incomplete(f"chatgpt-app gave no answer within {timeout:.0f}s") from None
    except OSError as exc:
        if exc.errno == errno.E2BIG:
            raise transport from None
        raise Incomplete(f"chatgpt-app could not start: {exc}") from None
    if code:
        raise Incomplete("chatgpt-app fetch: " + client.exit_hole(code, err))
    reply = client.latest_reply(client.read_fetch(out))
    if not reply.strip():
        raise Incomplete("chatgpt-app conversation has no reply")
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
    if not answer["complete"]:
        raise Incomplete("the outside check answered that it did not complete")
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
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
        header, files, summary = material_sections(args.worktree, args.base, args.commit, args.row, args.unit)
        text = "\n\n".join([header, *files])
        (out_dir / "material.md").write_text(text, encoding="utf-8")
        result.update(summary, material=str(out_dir / "material.md"), material_bytes=len(text.encode()))
        timeout = args.timeout_ms / 1000
        parts = chatgpt_parts(header, files) if client == "chatgpt" else [text]
        if len(parts) == 1:
            raw, answer = ask_opus(text, timeout) if client == "opus" else ask_chatgpt(text, timeout, out_dir)
            (out_dir / "answer.txt").write_text(raw, encoding="utf-8")
            result["findings"] = findings_of(answer)
        else:
            result["parts"] = []
            combined, findings = [], []
            for index, part in enumerate(parts, 1):
                part_dir = out_dir / f"part-{index:03d}"
                part_dir.mkdir(parents=True, exist_ok=True)
                part_path = part_dir / "material.md"
                part_path.write_text(part, encoding="utf-8")
                record = {"part": index, "complete": False, "material": str(part_path),
                          "material_bytes": len(part.encode("utf-8"))}
                result["parts"].append(record)
                raw, answer = ask_chatgpt(part, timeout, part_dir)
                answer_path = part_dir / "answer.txt"
                answer_path.write_text(raw, encoding="utf-8")
                record["answer"] = str(answer_path)
                rows = findings_of(answer)
                record.update(complete=True, findings=rows)
                # Every part repeats the diff; one defect named alike by
                # several parts is one open item.
                for row_text, item in zip(rows, answer["findings"]):
                    if row_text not in findings:
                        findings.append(row_text)
                        combined.append(item)
            (out_dir / "answer.txt").write_text(
                json.dumps({"complete": True, "findings": combined}, ensure_ascii=False, indent=1),
                encoding="utf-8")
            result["findings"] = findings
        result["answer"] = str(out_dir / "answer.txt")
    except TransportLimit as exc:
        C.emit_error(VERB, "outside_incomplete", str(exc), exit_code=2,
                     extra={**extra, **result, **exc.details})
    except Incomplete as exc:
        C.emit_error(VERB, "outside_incomplete", str(exc), exit_code=2, extra={**extra, **result})
    except Unreadable as exc:
        C.emit_error(VERB, "outside_unreadable", str(exc), exit_code=2, extra={**extra, **result})
    result["complete"] = True
    path = out_dir / "outside.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    C.emit_result(VERB, result)


if __name__ == "__main__":
    main()
