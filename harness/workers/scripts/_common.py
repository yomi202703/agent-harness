"""Shared plumbing for the harness/workers scripts (formerly herdr-ops).

Every CLI script prints exactly one JSON object on stdout in herdr's own shape:
`{"id": "herdr-ops:<verb>", "result": {...}}` on exit 0, or
`{"id": "herdr-ops:<verb>", "error": {"code": ..., "message": ...}}`
on failure. Errors also print an ERROR line on stderr. Exit 2 is usage.
Validated review summaries retain all fields within 4096 bytes; other output
is capped at 1024 bytes with overflow saved to a detail file. The orchestrator
reads what to do from the envelope and not from a table in a reference file
(sweep of 2026-10-05). Nothing here talks to a pane the caller did not name.
"""
from __future__ import annotations

import _worker_failure as F

import atexit
import argparse
from contextlib import contextmanager
import time
import datetime as _dt
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import uuid
from typing import NoReturn

HERDR_BIN = os.environ.get("HERDR_BIN_PATH") or "herdr"


def quotation_sources(worktree, base):
    """Read tracked blobs at the pinned base, never the working tree or a symlink target.

    Quotations are not restricted to the handed row. Batch blob reads avoid a
    process per tracked path, and preserve newlines and JSON escaping exactly as committed.
    The queue also supplies its rows' decoded strings, so JSON escaping does not
    prevent quoting a row's prose verbatim. One read per worktree and commit.
    """
    if not worktree or not isinstance(base, str) or not base:
        raise ValueError("quotations require the worktree and its pinned base commit")

    def git(*args, data=None):
        proc = subprocess.run(["git", "-C", str(worktree), *args], input=data, capture_output=True)
        if proc.returncode:
            raise ValueError("cannot read quotation sources at the pinned base commit")
        return proc.stdout

    commit = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}").strip().decode("ascii")
    key = (str(Path(worktree).resolve()), commit)
    if key not in _quotation_cache:
        _quotation_cache[key] = _read_tree(git, commit)
    return _quotation_cache[key]


_quotation_cache = {}


def _read_tree(git, commit):
    paths = []
    for record in git("ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
        if record:
            metadata, path = record.split(b"\t", 1)
            _, kind, oid = metadata.split()
            if kind == b"blob":
                paths.append((path.decode("utf-8", errors="surrogateescape"), oid))
    oids = list(dict.fromkeys(oid for _, oid in paths))
    blobs = git("cat-file", "--batch", data=b"".join(oid + b"\n" for oid in oids))
    passages, offset = {}, 0
    for oid in oids:
        end = blobs.index(b"\n", offset)
        actual, kind, size = blobs[offset:end].split()
        if actual != oid or kind != b"blob":
            raise ValueError("cannot read a tracked quotation blob")
        offset = end + 1
        passages[oid] = [blobs[offset:offset + int(size)].decode("utf-8", errors="surrogateescape")]
        offset += int(size) + 1
    sources = {path: passages[oid] for path, oid in paths}

    def strings(value):
        if isinstance(value, str):
            return [value]
        if isinstance(value, dict):
            return [s for v in value.values() for s in strings(v)]
        if isinstance(value, list):
            return [s for v in value for s in strings(v)]
        return []

    # A row's state record is JSON: its strings are quotable as decoded.
    for path, passage in list(sources.items()):
        if path.startswith("docs/rows/") and path.endswith(".json"):
            try:
                sources[path] = passage + strings(json.loads(passage[0]))
            except ValueError:
                pass
    return sources


def require_quotation(text, sources, file=None):
    """No normalization, paraphrase, ellipsis substitution or caller prose."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("a quotation must be a non-empty string")
    candidates = sources.items() if file is None else [(file, sources.get(file, []))]
    for name, passages in candidates:
        if any(text in passage for passage in passages):
            return name
    raise ValueError("the quotation does not appear verbatim in a file tracked at the lane's base commit")


# Store the attribution in the exact durable answer text, so replay and the
# next generated brief preserve it without relying on delivery receipts.
OWNER_WORDS = "Owner's own words:\n"


def bounded_answer(text, entry, owner=False):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("an answer must be non-empty")
    if owner:
        return OWNER_WORDS + text
    base = entry.get("quotation_base") or (entry.get("writer") or {}).get("base_commit")
    require_quotation(text, quotation_sources(entry.get("cwd"), base))
    return text


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


# Trace writes are best-effort and never share stdout with the CLI envelope.
_trace_path = None
_run_started = None
_sleep_count = 0
_sleep_ms = 0.0


def set_trace_path(anchor: str | None = None) -> None:
    """Set the fallback from a --created-file or --report, once per script."""
    global _trace_path
    override = os.environ.get("HERDR_OPS_TRACE")
    _trace_path = override if override is not None else (
        os.path.join(os.path.dirname(os.path.abspath(anchor)), "trace.jsonl") if anchor else None
    )


def trace(event: str, **fields) -> None:
    path = os.environ.get("HERDR_OPS_TRACE", _trace_path)
    if path is None:
        return
    record = {"t": now_iso(), "mono": time.monotonic(), "pid": os.getpid(),
              "script": os.path.splitext(os.path.basename(sys.argv[0]))[0],
              "event": event, **fields}
    try:
        if path:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
    except OSError:
        pass


def begin() -> None:
    global _run_started
    _run_started = time.monotonic()
    trace("begin")


@contextmanager
def stage(event: str, **fields):
    started = time.monotonic()
    try:
        yield
    finally:
        trace(event, duration_ms=(time.monotonic() - started) * 1000, **fields)


def sleep(seconds: float) -> None:
    global _sleep_count, _sleep_ms
    started = time.monotonic()
    try:
        time.sleep(seconds)
    finally:
        _sleep_count += 1
        _sleep_ms += (time.monotonic() - started) * 1000


def _sleep_summary() -> None:
    if _sleep_count:
        trace("sleep", count=_sleep_count, duration_ms=_sleep_ms)


atexit.register(_sleep_summary)


def _output_trace(line: str, exit_code: int, code: str | None = None) -> None:
    trace("emit_error" if code is not None else "emit_result",
          stdout_bytes=len(line.encode(sys.stdout.encoding or "utf-8", sys.stdout.errors or "strict")),
          ok=code is None, error_code=code, exit=exit_code)
    if _run_started is not None:
        trace("end", duration_ms=(time.monotonic() - _run_started) * 1000, exit=exit_code)


# ---------------------------------------------------------------- output

STDOUT_CAP = 1024
PROTOCOL_TEMPLATE = (
    "Write your report to {report} by writing {report}.tmp in the same directory and publishing it as the next line says; "
    "the report is completed only after the controller observes your final response. "
    "If you need a decision from me, append one line "
    "`needs-decision: <question>` to {report}.status and end your turn; if you cannot continue, "
    "append `blocked: <why>` there. I answer in this pane. "
    "Questions may use `needs-decision: [key=<slug>] <question>` or "
    "`blocked: [key=<slug>] <why>`; use distinct keys for distinct questions. "
    "Before ending a turn with a job still running, append "
    "`paused: <job> until <condition>`; append activity when you resume. "
    "Put any scratch you make (logs, clones, builds) under {scratch}; when a tool must write "
    "under /tmp instead, append each such path as one line to {report}.scratch. That scratch is "
    "removed when the run is cleaned up; the report and status file are kept."
)
WRITER_PROTOCOL = (
    "Work and commit only in your assigned worktree; do not push, merge or rebase, "
    "and do not touch any other worktree. Linked inputs are read-only. "
    "Commit your work before writing the report and name the commits in it."
)


def protocol(report: str) -> str:
    # Scratch under the run directory is what scratch.py removes (d-ah-20261013-205244).
    return PROTOCOL_TEMPLATE.format(report=report, scratch=os.path.join(os.path.dirname(report), "scratch"))


SCOPE_RULE = (
    "Do nothing beyond the task, its TODO row and its decision. If something outside them looks needed, "
    "report it as a question and do not do it. "
    "Use disposable exploration for investigation; add a permanent test only as a guard tied to an "
    "owner-approved guarantee or an accepted real defect, with RED/GREEN evidence in EVIDENCE.jsonl. "
)
REVIEW_RULE = (
    "Identify concrete defects only: give a reachable trigger and execution path, expected behavior "
    "with its authoritative source, actual behavior, and evidence connecting the code to the defect. "
    "Missing tests, coverage, untested combinations, hypothetical states and requests for regression "
    "tests are not findings. Do not require new tests or new acceptance as a fix condition, including "
    "under the wording insufficient evidence. An existing approved guard or acceptance "
    "violation may be reported with its contract. Group manifestations of one root cause; zero findings "
    "is a valid outcome. "
    "Separate undecided specifications as questions. Check every change against "
    "the row's quotation and report unasked changes or citations too vague to establish their basis. "
    "Ask also whether the change adds waste: an old version or a .md description the change replaced "
    "but left, a reader of an older record format, a parameter, flag or environment variable no caller "
    "passes, code nothing reaches, a defence of a case no record shows happening, a check or test that "
    "checks nothing, or work written twice. The concrete-defect rule above applies to defects; waste is "
    "a finding of its own kind, shown by the tree (what reaches the code, what passes the parameter, "
    "which record shows the case, what the duplicate repeats) rather than by a trigger or a failing test.\n"
)
SPEC_SCOPE_RULE = (
    "Work only on the supplied Spec and its Execution notes. The controller writes TODO and decisions. "
    "Only the contract's forbidden paths limit edits. Choose unspecified "
    "technical details yourself. Use disposable exploration; add a permanent test only as a guard "
    "tied to an owner-approved guarantee or an accepted real defect, with RED/GREEN evidence in "
    "EVIDENCE.jsonl. "
)
SPEC_REVIEW_RULE = REVIEW_RULE.replace(
    "Separate undecided specifications as questions. Check every change against "
    "the row's quotation and report unasked changes or citations too vague to establish their basis. ",
    "Judge each change against the Spec's Scope and Non-goals, including edits to the Spec itself "
    "even when it owns docs/specs/**. Decide unspecified technical details without Owner questions. ")


def publication(report, attempt_id):
    import shlex
    command = [sys.executable, os.path.join(os.path.dirname(__file__), "publish_report.py"),
               "--report", report, "--attempt-id", attempt_id]
    return ("After writing the report .tmp, publish it with: "
            + " ".join(shlex.quote(word) for word in command)
            + ". This records identity outside the freeform body. Then end your response.\n")


def compose_brief(report: str, task: str, writer: bool, attempt_id: str, spec_task: bool = False) -> str:
    return f"Worker attempt: {attempt_id}.\n" + protocol(report) + "\n" + publication(report, attempt_id) + (SPEC_SCOPE_RULE if spec_task else SCOPE_RULE) + "\n\n" + (
        WRITER_PROTOCOL + "\n\n" if writer else ""
    ) + task


# d-ah-20261010-161500 R1/R3 as amended by d-ah-20261013-124703: the round's
# reviewer is a writer in the lane worktree that fixes what it finds and
# reports only what it left unfixed; the read-only reviewer stays for callers
# outside the round.
FIXING_REVIEWER = (
    "You are the fixing reviewer: a writer in the lane worktree. " + WRITER_PROTOCOL + " "
    "Do not touch herdr.\n"
    "Read `git diff {base}..{branch}` and the commit messages in that range. "
    "Search the changed sites and the paths they reach thoroughly with grep or equivalent; "
    "look elsewhere only by choice. "
    "Judge correctness against the task below and run the checks the task names, the reproducing tests "
    "you write below, and every kept test. "
    "Fix every finding you can within the row's requirements and acceptance, and every handed item that "
    "still holds, committing each fix by path. "
    "Verify every handed item on the current branch. Distinguish two kinds: a spec mismatch cites a "
    "Spec or existing contract passage (a decision unit, SKILL.md or reference file) that the code "
    "disagrees with; take it as correct and fix it without a test, never close it as wrong. "
    "A bug claims a failure: a crash, wrong result, or lost or corrupted state. Decide it by writing "
    "a test reproducing the claimed failure and running it, not by reasoning. If the test fails, "
    "the bug is real: fix it and rerun until it passes. If the test passes, close the handed item "
    "as wrong with the test and result as the reason. There is no exception for bugs hard to test. "
    "Apply the same method to your own search: fix a suspected bug only after its reproducing test "
    "fails; neither fix nor report a suspected bug whose test passes. "
    "Write these tests under _dev/explore/ in the lane worktree, which git ignores. Do not keep a "
    "test whose run showed the finding wrong. A test that failed before the fix caught a real defect: "
    "keep it under _dev/explore/kept-tests/ as a test_*.py file until the lane closes. "
    "Do not delete or weaken a kept test. Before your verdict, when that directory holds a test, "
    "run `python3 -m pytest -q -p no:cacheprovider _dev/explore/kept-tests`. "
    "A failing kept test is a finding to fix: fix it and rerun until every kept test passes, or "
    "report it as a finding when its fix is outside the row's requirements. "
    "At lane close, a kept test reaches main only as a regression guard that caught a real defect, "
    "with valid RED before the fix and GREEN after, its line in EVIDENCE.jsonl in the skill's tests, "
    "and only outside the contract's forbidden paths; commit that tracked guard on the lane branch. "
    "Any other kept test goes with the worktree when the lane closes and the worktree is removed. "
    "Waste the rule below names is neither a spec mismatch nor a bug: remove it within the row's "
    "requirements without a reproducing test, as you fix any other finding. "
    "Close handed items as fixed, already resolved, wrong or out of scope using the shapes below. "
    "Report as a finding only what you left "
    "unfixed, with the reason in its sentence: a fix outside the row's requirements or acceptance, "
    "or one that needs the owner or an irreversible act. "
    "Refactor only within scope when needed and verify the final code.\n"
)


DEADCODE = Path(__file__).resolve().parents[3] / "skills/deadcode/scripts/deadcode.py"


def branch_candidates(worktree: str, base: str, branch: str, scratch: str) -> list[dict]:
    """The deadcode candidates a scan reports on `branch` and not on `base`.

    Both commits are scanned in detached worktrees under `scratch`; a branch
    candidate that deadcode.py's rescan_matches pairs with a base candidate
    (same path, symbol and unit, the line allowed to shift) is left out.
    """
    import importlib.util
    import tempfile
    spec = importlib.util.spec_from_file_location("herdr_deadcode", DEADCODE)
    deadcode = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(deadcode)
    found = {}
    os.makedirs(scratch, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="deadcode-", dir=scratch) as directory:
        for name, revision in (("base", base), ("branch", branch)):
            tree = Path(directory) / name
            subprocess.run(["git", "-C", worktree, "worktree", "add", "--detach", "--quiet", str(tree), revision],
                           check=True, capture_output=True)
            try:
                found[name] = deadcode.scan(tree.resolve())["findings"]
            finally:
                subprocess.run(["git", "-C", worktree, "worktree", "remove", "--force", str(tree)],
                               capture_output=True)
    paired = set(deadcode.rescan_matches(found["base"], found["branch"]).values())
    return [f for f in found["branch"] if f["id"] not in paired]


def candidates_text(candidates) -> str:
    lines = [f"- {f['path']}:{f['line'] or '-'} {f['symbol'] or '-'} ({f['unit']}; {','.join(f['detectors'])}; "
             f"{f['confidence']['level']}): {f['evidence'].splitlines()[0] if f['evidence'] else ''}"
             for f in candidates]
    return ("Deadcode candidates the branch adds over its base (skills/deadcode/scripts/deadcode.py scan of "
            "both commits); judge whether each is real or a false positive:\n"
            + ("\n".join(lines) if lines else "none") + "\n")


def compose_reviewer_brief(report: str, task: str, base: str, branch: str, attempt_id: str,
                           prior_findings=None, fixing: bool = False, spec_task: bool = False,
                           candidates=()) -> str:
    return f"Worker attempt: {attempt_id}.\n" + protocol(report) + "\n" + publication(report, attempt_id) + (SPEC_SCOPE_RULE if spec_task else SCOPE_RULE) + "\n\n" + (
        FIXING_REVIEWER.format(base=base, branch=branch) if fixing else
        "You are a reader: run in the writer's worktree; do not edit, commit, stage, "
        "checkout, reset, merge, push or rebase; do not touch herdr. "
        "The only permitted writes are the report, its .tmp, the .ready.json that the publish command "
        "above writes, the status files and your scratch.\n"
        f"Read `git diff {base}..{branch}` and the commit messages in that range. "
        "Judge correctness against the task below and run only the checks the task names.\n"
    ) + (SPEC_REVIEW_RULE if spec_task else REVIEW_RULE) + (
        ("Write the report in this shape, at most 1500 bytes; after each label, " if fixing else
         "Write the report in this exact shape, at most 8 lines and 1500 bytes; after each label, ") +
        "text outside <...> is literal:\n"
        "line 1: verdict: <ok, changes-needed or blocking>\n"
        "line 2: checks: <one or more name=pass or name=fail tokens, one space apart, nothing else; "
        "a name has no space or =; counts and reasons go in a finding>\n"
        "line 2 when the task names no check: checks: none named\n"
        "line 3: diffstat: <files> files, +<added> -<deleted>\n"
        "then at most 5 finding lines: - [<blocking or minor>] <path>:<line> <one sentence>\n"
        "a finding on a commit message: - [<blocking or minor>] <sha>:1 <one sentence>\n"
        "Example:\nverdict: changes-needed\nchecks: unit=pass lint=fail\ndiffstat: 2 files, +10 -3\n"
        "- [minor] src/a.py:12 Handle empty input.\n"
        "No diff hunks, no test output, no code blocks.\n\n"
    ) + (
        "For each handed item you close, add `closed: <id> <disposition>: <one-line reason>`, "
        "using its earlier id and a disposition of fixed, already resolved or out of scope. "
        "For a wrong bug finding use `closed: R:I wrong: test <path> passed: <one-line reason>`, "
        "where <path> starts with `_dev/explore/`. "
        "Closure lines are separate from findings and count toward the 1500-byte bound.\n"
        if fixing else ""
    ) + candidates_text(candidates) + "\n" + task + ("\n\nEarlier findings (id and text):\n" +
        json.dumps(list(prior_findings), ensure_ascii=False) + "\n"
        if prior_findings is not None else "")


# Prefer the fields consumed by smoke_live and the documented recipe. If even
# these exceed the physical cap, deterministic pruning leaves the full record
# in detail_path. No bounded line can preserve arbitrarily many scalar fields.
_OUTPUT_FIELDS = frozenset((
    "id", "code", "attempts", "prompts", "wait_s", "start_s", "writer", "writers",
    "branch", "worktree", "base_commit", "report", "bytes", "waited_ms", "closed",
    "status_lines", "line", "linked", "commits", "uncommitted", "confirmed_by", "prior_status", "next",
    "status_file", "run_id", "worker_id", "attempt_id", "overflow", "last_seq", "event_count",
    "answer_id", "answer_record", "prompt_sent", "resolved_key", "resend", "question_key", "question_event", "receipt",
    "brief_bytes", "prompt_s", "prompt_timeout_ms",
))


def output_line(envelope: dict, verb: str) -> str:
    """One bounded JSON line; overflow is losslessly saved beside the trace."""
    def encode(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"

    full = encode(envelope)
    # A validated review is already bounded to 1500 bytes; preserve all findings.
    cap = 4096 if verb == "review_summary" else STDOUT_CAP
    if len(full.encode("utf-8")) <= cap:
        return full
    trace_path = os.environ.get("HERDR_OPS_TRACE", _trace_path)
    directory = os.path.dirname(os.path.abspath(trace_path)) if trace_path else runs_root()
    detail = os.path.join(directory, f"detail-{verb}-{os.getpid()}.json")
    detail_error = None
    try:
        os.makedirs(directory, exist_ok=True)
        with open(detail, "w", encoding="utf-8") as fh:
            fh.write(full)
    except OSError as exc:
        detail = None
        detail_error = str(exc)[:100]


    def reduce(value, key=""):
        if isinstance(value, str):
            return value if key == "detail_path" or len(value) <= 200 else value[:197] + "..."
        if isinstance(value, dict):
            if key not in ("", "result", "error", "writer") and len(encode(value).encode()) > 200:
                return {"count": len(value)}
            return {k: reduce(v, k) for k, v in value.items()}
        if isinstance(value, list):
            if key == "writers":
                return [reduce(v, "writer") for v in value]
            if len(encode(value).encode()) > 200:
                return {"count": len(value)}
            return [reduce(v) for v in value]
        return value

    reduced = reduce(envelope)
    reduced["detail_path"] = detail
    if detail_error is not None:
        reduced["detail_error"] = detail_error
    reduced["bytes_suppressed"] = 0
    if verb == "measure":
        reduced["truncated"] = True
    # Prune largest low-priority fields first, with stable path tie-breaking.
    while True:
        # Iterate to a fixed point because the counter itself affects line size.
        for _ in range(5):
            reduced["bytes_suppressed"] = len(full.encode()) - len(encode(reduced).encode())
        line = encode(reduced)
        if len(line.encode()) <= STDOUT_CAP:
            return line
        candidates = []

        def visit(value, path=()):
            if isinstance(value, dict):
                for k, v in value.items():
                    if k in ("id", "code", "detail_path", "detail_error", "bytes_suppressed", "truncated"):
                        continue
                    if k not in ("result", "error"):
                        candidates.append((k in _OUTPUT_FIELDS, -len(encode(v).encode()), path + (k,), value, k))
                    visit(v, path + (k,))
            elif isinstance(value, list):
                for i, v in enumerate(value):
                    visit(v, path + (str(i),))

        visit(reduced)
        if not candidates:
            raise ValueError("detail path and envelope identity exceed stdout cap")
        _, _, _, parent, key = min(candidates, key=lambda x: x[:3])
        del parent[key]


def emit_result(verb: str, obj: dict) -> NoReturn:
    line = output_line({"id": f"herdr-ops:{verb}", "result": obj}, verb)
    sys.stdout.write(line)
    sys.stdout.flush()
    _output_trace(line, 0)
    sys.exit(0)


def error_diagnostic(verb: str, error: dict) -> str:
    """Keep machine stdout intact and put the error on one stderr line.

    Worker messages and exceptions can contain newlines; they must not forge
    additional diagnostics. Return the same text for hook permission reasons.
    """
    message = " ".join(str(error.get("message", "")).splitlines())
    diagnostic = f"ERROR: herdr-ops:{verb}: {error['code']}: {message}"
    print(diagnostic, file=sys.stderr, flush=True)
    return diagnostic


class ArgumentParser(argparse.ArgumentParser):
    """Usage errors share the JSON and ERROR failure contract."""

    def error(self, message):
        verb = Path(self.prog).stem
        emit_error(verb, "usage", message, exit_code=2)


def emit_error(verb: str, code: str, message: str, exit_code: int = 1, extra: dict | None = None) -> NoReturn:
    error = {"code": code, "message": message, **(extra or {})}
    error.pop("next", None)  # a record written before errors lost next
    error_diagnostic(verb, error)
    line = output_line({"id": f"herdr-ops:{verb}", "error": error}, verb)
    sys.stdout.write(line)
    sys.stdout.flush()
    _output_trace(line, exit_code, code)
    sys.exit(exit_code)


def require_herdr_env() -> None:
    """Stop unless this process runs inside a herdr pane (HERDR_ENV=1).

    The verb in the error envelope is the calling script's basename.
    """
    if os.environ.get("HERDR_ENV") != "1":
        verb = os.path.splitext(os.path.basename(sys.argv[0]))[0]
        emit_error(verb, "not_in_herdr", "HERDR_ENV is not 1; run this from inside a herdr pane")


# ---------------------------------------------------------------- herdr CLI


def _herdr_process(argv: list[str], timeout_s: float) -> subprocess.CompletedProcess:
    """The herdr CLI as a process. Tests of logic replace this one function."""
    return subprocess.run([HERDR_BIN, *argv], capture_output=True, text=True, timeout=timeout_s, check=False)


def _run_herdr(argv: list[str], timeout_s: float) -> dict:
    """Run the herdr CLI and parse one JSON object from stdout, else stderr.

    Returns {"exit", "json", "stdout", "stderr"}. `json` is always a dict:
    a parse failure on both streams becomes {"error": {"code": "unparseable"}}
    and a subprocess timeout becomes {"error": {"code": "timeout"}} with exit None.
    stdout is read whole; it is never piped through a pager or `head`.
    """
    try:
        proc = _herdr_process(argv, timeout_s)
    except subprocess.TimeoutExpired:
        return {
            "exit": None,
            "json": {"error": {"code": "timeout", "message": f"herdr {' '.join(argv)} exceeded {timeout_s}s"}},
            "stdout": "",
            "stderr": "",
        }
    except FileNotFoundError as exc:
        return {
            "exit": None,
            "json": {"error": {"code": "herdr_missing", "message": str(exc)}},
            "stdout": "",
            "stderr": "",
        }
    parsed = None
    for stream in (proc.stdout, proc.stderr):
        text = (stream or "").strip()
        if not text:
            continue
        try:
            candidate = json.loads(text)
        except ValueError:
            continue
        if isinstance(candidate, dict):
            parsed = candidate
            break
    if parsed is None:
        parsed = {"error": {"code": "unparseable", "message": ((proc.stdout or "") + (proc.stderr or ""))[:500]}}
    return {"exit": proc.returncode, "json": parsed, "stdout": proc.stdout, "stderr": proc.stderr}


class HerdrCallError(OSError):
    """A herdr transport/launch failure, distinct from local run files."""
    failure_event = F.TRANSIENT_FAILURE


def run_herdr(argv: list[str], timeout_s: float) -> dict:
    started = time.monotonic()
    try:
        call = _run_herdr(argv, timeout_s)
    except OSError as exc:
        trace("herdr", verb=" ".join(argv[:2]), duration_ms=(time.monotonic() - started) * 1000,
              exit=None, error_code="oserror")
        raise HerdrCallError(f"herdr {' '.join(argv[:2])} failed: {exc}") from exc
    trace("herdr", verb=" ".join(argv[:2]), duration_ms=(time.monotonic() - started) * 1000,
          exit=call["exit"], error_code=error_code(call))
    call["failure_event"] = F.normalize(call)
    return call


def read_screen(pane_id: str, lines: int = 400) -> str | None:
    try:
        call = run_herdr(["pane", "read", pane_id, "--source", "recent-unwrapped", "--lines", str(lines)], 15)
    except HerdrCallError:
        return None
    return ((call["json"].get("result") or {}).get("read") or {}).get("text") if call["exit"] == 0 else None


def save_screen(pane_id: str, path: str, lines: int = 400, text: str | None = None) -> str | None:
    """Keep a worker's last screen on disk; a stop with no report or status
    line otherwise leaves no cause once its tab closes (f-ah-20261021-194815)."""
    if text is None:
        text = read_screen(pane_id, lines)
    if text is None:
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = f"{path}.tmp"
    with open(temporary, "w", encoding="utf-8") as stream:
        stream.write(text)
    os.replace(temporary, path)
    return path


def error_code(call: dict) -> str | None:
    err = call["json"].get("error")
    if isinstance(err, dict):
        return str(err.get("code"))
    return None


# ---------------------------------------------------------------- socket

_socket_seq = 0


def socket_call(method: str, params: dict | None, timeout_s: float) -> dict:
    """One request on the herdr Unix socket. `params` is always sent, `{}` at least."""
    global _socket_seq
    _socket_seq += 1
    path = os.environ.get("HERDR_SOCKET_PATH")
    if not path:
        raise OSError("HERDR_SOCKET_PATH is not set")
    payload = {"id": f"herdr-ops:{_socket_seq}", "method": method, "params": params if params is not None else {}}
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout_s)
        sock.connect(path)
        sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf += chunk
    line = buf.decode("utf-8").strip()
    return json.loads(line) if line else {}


# ---------------------------------------------------------------- run ledger
#
# Runs live under one known root so a delegating agent that restarted or was
# compacted can find the workers it left running (pending.py). A run directory
# anywhere else still works; pending.py just cannot find it without
# `--created-file`. `cleaned_at` is set by cleanup.py and ends a run's listing.


def runs_root() -> str:
    env = os.environ.get("HERDR_OPS_RUNS_ROOT")
    if env:
        return os.path.abspath(env)
    return os.path.join(os.path.expanduser("~"), ".local", "state", "herdr-ops", "runs")


def new_ledger(workspace: str | None) -> dict:
    return {
        "run_id": uuid.uuid4().hex[:8],
        "started_at": now_iso(),
        "orchestrator_pane": os.environ.get("HERDR_PANE_ID"),
        "orchestrator_tab": os.environ.get("HERDR_TAB_ID"),
        "workspace": workspace,
        "created": [],
    }


def load_ledger(path: str) -> dict | None:
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _write_ledger(path: str, ledger: dict) -> None:
    """tmp-then-rename in the same directory, so a reader never sees a torn file."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    tmp = os.path.join(directory, f".{os.path.basename(path)}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(ledger, fh, indent=1)
        fh.write("\n")
    os.replace(tmp, path)


def write_ledger(path: str, ledger: dict) -> None:
    with stage("ledger_write"):
        _write_ledger(path, ledger)


def register_worker(ledger_path: str, entry: dict) -> None:
    """Send the Supervisor a worker's whole ledger entry (op: work).

    The Supervisor reads no ledger: spawn.py sends the entry when it starts the
    worker, and a tool that later writes a fact the Supervisor uses (its herdr
    session id, or the pane a reboot restored it in) sends the entry again
    (docs/specs/supervisor-stall.md item 9). Fail-open: an unavailable
    Supervisor keeps it in its durable inbox."""
    root = str(Path(__file__).resolve().parents[3])
    if root not in sys.path:
        sys.path.insert(0, root)
    from harness.supervisor.supervisor import submit
    submit(dict(op='work', record=dict(entry, id=entry.get('attempt_id') or entry['worker_id'], kind='worker',
        runtime=entry.get('kind'), row=entry.get('task_id'), ledger=os.path.abspath(ledger_path),
        repository=entry.get('repository', entry.get('cwd')))))


# ---------------------------------------------------------------- worker status file
#
# A worker appends one `<kind>: <text>` line per event to `<report>.status`,
# beside the report. Two kinds are the delegating agent's turn and end a wait:
# `needs-decision` (the worker asked and ended its turn) and `blocked` (it
# cannot continue). The single-worker diagnostic counts lines and treats pause
# as record only. wait_any instead persists byte cursors, keys and an open set,
# surfaces all new status lines, and uses pause to suppress stall suspicion.

WAKE_KINDS = ("needs-decision", "blocked")


def status_path(report: str) -> str:
    return report + ".status"


def read_status(report: str) -> list[str]:
    path = status_path(report)
    if not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return [line.rstrip("\n") for line in fh if line.strip()]


def status_kind(line: str) -> str:
    return line.split(":", 1)[0].strip().lower()


def first_wake(lines: list[str], start: int) -> tuple[int, str] | None:
    for index in range(start, len(lines)):
        if status_kind(lines[index]) in WAKE_KINDS:
            return index, lines[index]
    return None


def ledger_entry(ledger: dict, name: str) -> dict | None:
    for entry in ledger.get("created", []):
        if entry.get("name") == name:
            return entry
    return None


# While this file exists in the harness checkout, every worker and outside
# check runs on Claude: the Codex plan is out of usage (f-ah-20261107-225425).
CODEX_PAUSE = Path(__file__).resolve().parents[3] / "_dev/farm/codex-paused"


def family(kind):
    """The worker kind to start: codex becomes claude while Codex is paused."""
    return "claude" if kind == "codex" and CODEX_PAUSE.exists() else kind
