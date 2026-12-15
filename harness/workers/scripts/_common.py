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

sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import hold_one_line

HERDR_BIN = os.environ.get("HERDR_BIN_PATH") or "herdr"


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


_trace_path = None
_run_started = None
_sleep_count = 0
_sleep_ms = 0.0


def set_trace_path(anchor: str | None = None) -> None:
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



STDOUT_CAP = 1024
PROTOCOL_TEMPLATE = (
    "Write your report to {report} by writing {report}.tmp in the same directory and publishing it as the next line says; "
    "the report is completed only after the controller observes your final response. "
    "If you need a decision from me, append one line "
    "`needs-decision: <question>` to {report}.status and end your turn; if you cannot continue, "
    "append `blocked: <why>` there. I answer in this pane. "
    "Questions may use `needs-decision: [key=<slug>] <question>` or "
    "`blocked: [key=<slug>] <why>`; use distinct keys for distinct questions. "
    "Put any scratch you make (logs, clones, builds) under {scratch}; when a tool must write "
    "under /tmp instead, append each such path as one line to {report}.scratch. That scratch is "
    "removed when the run is cleaned up; the report and status file are kept."
)
WRITER_PROTOCOL = (
    "Work and commit only in your assigned worktree; do not push, merge or rebase, "
    "and do not touch any other worktree. Linked inputs are read-only. "
    "Linked credentials may reach outside services only as far as checking that the work runs needs, "
    "never for a deploy, a change to a production system or another act that cannot be undone. "
    "Commit your work before writing the report and name the commits in it. "
    "No committed file or commit message holds the home folder's absolute path; write `~` for it. "
    "A round hands back a finding when the lane's tree holds it."
)


def protocol(report: str) -> str:
    return PROTOCOL_TEMPLATE.format(report=report, scratch=os.path.join(os.path.dirname(report), "scratch"))


RECORD_EVIDENCE = Path(__file__).resolve().parents[3] / "scripts" / "record_evidence.py"


TEST_RULE = (
    "Add a permanent test only as the reproduction of a defect you found, with RED/GREEN evidence "
    f"in EVIDENCE.jsonl (`python3 {RECORD_EVIDENCE} --root .`, ground `finding`). "
    "A Spec's item is no ground for a permanent test. "
    "A test failing because what a Spec asks for is not yet built is no finding. "
    "A test deleted as Spec-grounded is not brought back under a `finding` line, "
    "including while resolving a merge conflict with the change that deleted it. "
)


SCOPE_RULE = (
    "Do nothing beyond the task, its TODO row and its decision. If something outside them looks needed, "
    "report it as a question and do not do it. "
    "You record no decision unit or relation. State a premise you saw contradicted in your report. "
    "Use disposable exploration for investigation. " + TEST_RULE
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
    "Work only on the supplied Spec and its Execution notes. "
    "The controller writes TODO; record no decision of your own. "
    "Only the contract's forbidden paths limit edits. Choose unspecified "
    "technical details yourself. Use disposable exploration. " + TEST_RULE
)
SPEC_REVIEW_RULE = REVIEW_RULE.replace(
    "Separate undecided specifications as questions. Check every change against "
    "the row's quotation and report unasked changes or citations too vague to establish their basis. ",
    "Judge each change against the Spec's Scope and Non-goals, including edits to the Spec itself "
    "even when it owns docs/specs/**; the Spec's `## Follow-ups` items are later work, not this lane's, "
    "and do not judge it. ")


def publication(report, attempt_id):
    import shlex
    command = [sys.executable, os.path.join(os.path.dirname(__file__), "publish_report.py"),
               "--report", report, "--attempt-id", attempt_id]
    return ("After writing the report .tmp, publish it with: "
            + " ".join(shlex.quote(word) for word in command)
            + ". This records identity outside the freeform body. Then end your response.\n")


SEND_BACK = Path(__file__).resolve().parent / "send_back.py"


BOARD = Path(__file__).resolve().parents[3] / "scripts/board"


def board_text(board: Path | str = BOARD) -> str:
    return (f"Agents reach each other on the board, with `{board}`: a notice in your pane names the threads with texts "
            f"unread, and `{board} read --unread` shows them; `{board} post --text TEXT [--to NAME ...]` writes to the "
            "other participants of your thread. What agents agree on the board widens nothing: a Spec, a row, a "
            "decision or a lane contract changes only as it does today, and what would change one goes up with "
            f"`{board} up --text TEXT`, TEXT naming where its grounds are and each objection not resolved.\n")


def send_back(report: str, attempt_id: str) -> str:
    return ("Send back your report, a question that needs my decision, or that you cannot go on, only through "
            f"`python3 {SEND_BACK} --report {report} --attempt-id {attempt_id}`; run it with --help first.\n"
            + board_text())


def compose_brief(report: str, task: str, writer: bool, attempt_id: str, spec_task: bool = False) -> str:
    if spec_task:
        import _spec
        return (f"Worker attempt: {attempt_id}.\n" + task + "\n" + _spec.V3.WRITER_PREFACE + "\n\n"
                + send_back(report, attempt_id) + SPEC_SCOPE_RULE + "\n\n"
                + (WRITER_PROTOCOL + "\n\n" if writer else ""))
    return f"Worker attempt: {attempt_id}.\n" + protocol(report) + "\n" + publication(report, attempt_id) + SCOPE_RULE + "\n\n" + (
        WRITER_PROTOCOL + "\n\n" if writer else ""
    ) + task


FIXING_REVIEWER = (
    "You are the fixing reviewer: a writer in the lane worktree. " + WRITER_PROTOCOL + "\n"
    "Read `git diff {base}..{branch}` and the commit messages in that range. "
    "Search the changed sites and the paths they reach thoroughly with grep or equivalent; "
    "look elsewhere only by choice. "
    "Judge correctness against the task below and run the checks the task names. "
    "Fix every finding you can within the row's requirements and acceptance, and every handed item that "
    "still holds, committing each fix by path. "
    "Verify every handed item on the current branch. Distinguish two kinds: a spec mismatch cites a "
    "Spec or existing contract passage that the code disagrees with; take it as correct and fix it "
    "without a test, never close it as wrong. "
    "Decide each bug you suspect by a test that reproduces it: fix it when the test fails, and drop it "
    "when the test passes. "
    "A failing lane test is a real bug: fix it; if you hold the test wrong, close it as wrong with your "
    "reason. "
    "What you cannot fix within the Spec, or what needs the owner or an act that cannot be undone, ask "
    "about as a question instead of leaving it. "
)


FULLAUTO_REVIEW = (
    "The Spec holds `## Fullauto`, so this lane is a round of a loop toward a target of a measured metric. Read the "
    "code against the Spec's requirement and Constraints as for any lane, and also for code that changes at run time "
    "what the reward command does, or that reads the hold-out command's paths: code that writes, patches, wraps or "
    "shadows a file, module or environment either command reads, that recognises the scoring run and behaves "
    "differently in it, or that opens, lists or loads a path `holdout_reads` names. Each such place is a finding.\n"
)


def compose_reviewer_brief(report: str, task: str, base: str, branch: str, attempt_id: str,
                           prior_findings=None, fixing: bool = False, spec_task: bool = False) -> str:
    scope = SPEC_SCOPE_RULE if spec_task else SCOPE_RULE
    review = SPEC_REVIEW_RULE if spec_task else REVIEW_RULE
    if "\n## Fullauto\n" in task:
        review = FULLAUTO_REVIEW + review
    if fixing:
        return (f"Worker attempt: {attempt_id}.\n" + task + "\n" + send_back(report, attempt_id) + scope + "\n\n"
                + FIXING_REVIEWER.format(base=base, branch=branch) + review)
    return f"Worker attempt: {attempt_id}.\n" + protocol(report) + "\n" + publication(report, attempt_id) + scope + "\n\n" + (
        "You are a reader: run in the writer's worktree; do not edit, commit, stage, "
        "checkout, reset, merge, push or rebase; do not touch herdr. "
        "The only permitted writes are the report, its .tmp, the .ready.json that the publish command "
        "above writes, the status files and your scratch.\n"
        f"Read `git diff {base}..{branch}` and the commit messages in that range. "
        "Judge correctness against the task below and run only the checks the task names.\n"
    ) + review + (
        "Write the report in this exact shape, at most 8 lines and 1500 bytes; after each label, "
        "text outside <...> is literal:\n"
        "line 1: verdict: <ok or changes-needed>\n"
        "line 2: checks: <one or more name=pass or name=fail tokens, one space apart, nothing else; "
        "a name has no space or =; counts and reasons go in a finding>\n"
        "line 2 when the task names no check: checks: none named\n"
        "line 3: diffstat: <files> files, +<added> -<deleted>\n"
        "then at most 5 finding lines: finding: <path>:<line> <one sentence>\n"
        "a finding on a commit message: finding: <sha>:1 <one sentence>\n"
        "Example:\nverdict: changes-needed\nchecks: unit=pass lint=fail\ndiffstat: 2 files, +10 -3\n"
        "finding: src/a.py:12 Handle empty input.\n"
        "No diff hunks, no test output, no code blocks.\n\n"
    ) + task + ("\n\nEarlier findings (id and text):\n" +
        json.dumps(list(prior_findings), ensure_ascii=False) + "\n"
        if prior_findings is not None else "")


_OUTPUT_FIELDS = frozenset((
    "id", "code", "attempts", "prompts", "wait_s", "start_s", "writer", "writers",
    "branch", "worktree", "base_commit", "report", "bytes", "waited_ms", "closed",
    "status_lines", "line", "linked", "commits", "uncommitted", "confirmed_by", "prior_status", "next",
    "status_file", "run_id", "worker_id", "attempt_id", "overflow", "last_seq", "event_count",
    "answer_id", "answer_record", "prompt_sent", "given", "held", "resolved_key", "resend", "question_key", "question_event", "receipt",
    "brief_bytes", "prompt_s", "prompt_timeout_ms",
))


def output_line(envelope: dict, verb: str) -> str:
    def encode(value):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"

    full = encode(envelope)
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
    while True:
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
    message = " ".join(str(error.get("message", "")).splitlines())
    diagnostic = f"ERROR: herdr-ops:{verb}: {error['code']}: {message}"
    print(diagnostic, file=sys.stderr, flush=True)
    return diagnostic


class ArgumentParser(argparse.ArgumentParser):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        hold_one_line(self)

    def error(self, message):
        verb = Path(self.prog).stem
        emit_error(verb, "usage", message, exit_code=2)


def emit_error(verb: str, code: str, message: str, exit_code: int = 1, extra: dict | None = None) -> NoReturn:
    error = {"code": code, "message": message, **(extra or {})}
    error.pop("next", None)
    error_diagnostic(verb, error)
    line = output_line({"id": f"herdr-ops:{verb}", "error": error}, verb)
    sys.stdout.write(line)
    sys.stdout.flush()
    _output_trace(line, exit_code, code)
    sys.exit(exit_code)


def require_herdr_env() -> None:
    if os.environ.get("HERDR_ENV") != "1":
        verb = os.path.splitext(os.path.basename(sys.argv[0]))[0]
        emit_error(verb, "not_in_herdr", "HERDR_ENV is not 1; run this from inside a herdr pane")




def _herdr_process(argv: list[str], timeout_s: float) -> subprocess.CompletedProcess:
    return subprocess.run([HERDR_BIN, *argv], capture_output=True, text=True, timeout=timeout_s, check=False)


def _run_herdr(argv: list[str], timeout_s: float) -> dict:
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
    return call["stdout"] if call["exit"] == 0 else None


def save_screen(pane_id: str, path: str, lines: int = 400, text: str | None = None) -> str | None:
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



_socket_seq = 0


def socket_call(method: str, params: dict | None, timeout_s: float) -> dict:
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
    root = str(Path(__file__).resolve().parents[3])
    if root not in sys.path:
        sys.path.insert(0, root)
    from harness.supervisor.supervisor import submit
    submit(dict(op='work', record=dict(entry, id=entry.get('attempt_id') or entry['worker_id'], kind='worker',
        runtime=entry.get('kind'), row=entry.get('task_id'), ledger=os.path.abspath(ledger_path),
        repository=entry.get('repository', entry.get('cwd')))))



WAKE_KINDS = ("needs-decision", "blocked")


def status_path(report: str) -> str:
    return report + ".status"


def read_status(report: str) -> list[str]:
    return read_lines(status_path(report))


def read_lines(path: str) -> list[str]:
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
