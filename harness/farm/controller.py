#!/usr/bin/env python3
"""Drive ready Spec rows to the owner's landing word, without a resident loop."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import todo_v3 as V
sys.path.insert(0, str(HERE.parents[1] / "skills/herdr-ops/scripts"))
import _common as H
import _reports as P
sys.path.insert(0, str(HERE.parents[1]))
from harness.supervisor.supervisor import caller_identity, row_origin, rpc, submit
sys.path.insert(0, str(HERE.parents[1] / "skills/leak-check/scripts"))

# integrate.py --check-only: the configured remote's main could not be fetched.
INTEGRATE_FETCH_FAILED = 8


class MainFetchFailed(RuntimeError):
    """The configured remote's main could not be fetched or read."""


def fetched_main(root: Path) -> str:
    """The main commit a send-back saves: the configured remote's, fetched now.

    Without `.agent-harness.json` there is no remote main, and the local main
    stays the target (docs/specs/main-sync.md item 6).
    """
    import repo_policy
    config = repo_policy.settings(root)
    if not config:
        return V.git(root, "rev-parse", V.main_ref(root)).stdout.decode().strip()
    remote, branch = config["remote"], config["main_branch"]
    tracking = f"refs/remotes/{remote}/{branch}"
    fetched = V.git(root, "fetch", "--no-tags", remote, f"+refs/heads/{branch}:{tracking}", check=False)
    if fetched.returncode:
        raise MainFetchFailed(f"git fetch {remote} {branch}: {fetched.stderr.decode(errors='replace').strip()}")
    read = V.git(root, "rev-parse", "--verify", tracking + "^{commit}", check=False)
    commit = read.stdout.decode().strip()
    if read.returncode or len(commit) != 40:
        raise MainFetchFailed(f"{tracking} cannot be read after the fetch")
    return commit


LANE = re.compile(r"[a-z0-9]+(?:[-.][a-z0-9]+)*\Z")
RUNTIME = Path("_dev/farm/controller")
# round.py refuses an infrastructure_hold retry while the outage is still open;
# the driver retries it on its own after this pause, like a died round.
INFRASTRUCTURE_PAUSE_S = 60
# Lane review (docs/specs/lane-review.md): every fifth cycle, a round that ran
# its outside check and handed the result on to be fixed (exit 10 or 11), the
# main session that admitted the row is asked to look at the lane's history.
# Fixed, with no option (Finished 1).
REVIEW_PERIOD = 5
REVIEW = "lane-review"
REVIEW_OWNER = "lane-review-owner"
REVIEWS = "reviews"  # per-lane judgments, under RUNTIME and outside any round directory
# Failure-group workers (docs/specs/failure-auto-resolve.md): one generated
# Spec and row per candidate same-failure group, at most this many at work.
FAILURE_SPEC = "docs/specs/failure-group-{}.md"
FAILURE_SPEC_RE = re.compile(r"docs/specs/failure-group-(f-[a-z][a-z0-9]*-\d{8}-\d{3,})(?:-\d+)?\.md\Z")
FAILURE_WORKERS = 2
# Finished 1: only agent-harness's own records, whose namespace is `f-ah-`.
FAILURE_NAMESPACE = "f-ah-"
# A listed record's id with the status it had when its worker Spec was
# written; an id a premise or source merely quotes is not listed.
FAILURE_LISTED_RE = re.compile(r"^[ \t]*- `(f-[a-z][a-z0-9]*-\d{8}-\d{3,})`(?: \((\w+)\))?", re.M)
# The owner's standing words under which the controller adopts every
# failure-group row (Finished 6); the row waits for the owner only at its merge.
FAILURE_ADOPTION = ("docs/specs/failure-auto-resolve.md Finished 6: A worker is an ordinary lane: "
                    "its row is admitted, its worktree opened and its rounds run without waiting "
                    "for the owner. 2026-11-09: 「2 mainではなくworkerの方が良い。controllerが失敗ごとに"
                    "workerを立てる。」「3 私が決めるのはPRのmergeだけ。」")
# Only the owner's checkout opens lanes and starts workers. A clone or a
# temporary copy made to rehearse admit or an Acceptance would otherwise open
# real lanes and real herdr workers (f-ah-20261021-162334, f-ah-20261025-181913).
HOME_ENV = "FARM_CONTROLLER_HOME"
ANY_CHECKOUT_ENV = "FARM_CONTROLLER_ANY_CHECKOUT"


def main_root(cwd: Path) -> Path:
    common = V.git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common.stdout.decode().strip()).parent


def log_stem(root: Path, command: str) -> str:
    """The log path up to the pid: `<command>-<UTC timestamp>-`."""
    directory = root / RUNTIME / "log"
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    return str(directory / f"{command}-{stamp}-")


def log_path(root: Path, command: str) -> Path:
    return Path(f"{log_stem(root, command)}{os.getpid()}.log")


def home_checkout() -> Path:
    return Path(os.environ.get(HOME_ENV) or Path.home() / "harness/agent-harness").expanduser().resolve()


def may_start(root: Path) -> bool:
    return os.environ.get(ANY_CHECKOUT_ENV) == "1" or Path(root).resolve() == home_checkout()


def not_home(root: Path) -> str:
    return (f"{root} is not the farm's checkout {home_checkout()}; no controller starts here"
            f" (set {ANY_CHECKOUT_ENV}=1 to start one anyway)")


def detach(root: Path, command: str = "run", *args: str):
    """Shared, non-waiting trigger; preserve the caller's environment."""
    path = root / "harness/farm/controller.py"
    if not path.is_file():  # Older repositories can still use the farm tools.
        return
    if not may_start(root):
        print(f"controller: {not_home(root)}", file=sys.stderr)
        return
    # The shell execs Python, so $$ is the child's pid: its output and its own
    # log share the one file Spec item 1 names.
    script = 'read -r supervisor_gate || exit 1; export FARM_CONTROLLER_LOG="$0$$.log"; exec "$@" >>"$FARM_CONTROLLER_LOG" 2>&1'
    child = subprocess.Popen(["/bin/sh", "-c", script, log_stem(root, command), sys.executable, str(path), command, *args],
                     cwd=root, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    try:
        # Registration precedes exec so the child's identity is known before
        # it acts. Only a lane start needs it (Spec item 3): an unregistered
        # pass still runs, and its lane starts are refused there.
        # A drive names its lane, so the Supervisor watches the lane through
        # it (docs/specs/supervisor-owns.md item 4).
        rpc(dict(op='controller_child', pid=child.pid, repository=str(root), command=command,
                 lane=args[0] if command == "drive" and args else None,
                 ticket=os.environ.get('FARM_CONTROLLER_REQUEST')))
    except (OSError, ValueError) as exc:
        print(f"controller: {command} runs unregistered: {exc}", file=sys.stderr)
    finally:
        try:
            child.stdin.write(b'released\n')
            child.stdin.close()
        except BrokenPipeError:  # The shell is already gone; nothing to release.
            pass


# The herdr workspace kept for lane worker tabs, apart from every owner
# session's (docs/specs/supervisor-owns.md item 2): its ID file and the lock
# of its check-and-create, beside farm-controller.requests in the git common
# directory, so the main checkout's `git status` never shows them.
LANE_WORKSPACE = "farm-lane-workspace"
LANE_WORKSPACE_LABEL = "farm lanes"


def herdr_json(*argv):
    """One herdr CLI call: (exit code, parsed answer). Its error can come on stderr."""
    result = subprocess.run([os.environ.get("HERDR_BIN_PATH", "herdr"), *argv],
                            capture_output=True, text=True, timeout=30)
    for stream in (result.stdout, result.stderr):
        try:
            data = json.loads(stream)
        except ValueError:
            continue
        if isinstance(data, dict):
            return result.returncode, data
    raise ValueError(f"herdr {' '.join(argv[:2])} exit {result.returncode}: unparseable answer {result.stderr[:300]!r}")


def workspace_exists(identity: str) -> bool:
    code, data = herdr_json("workspace", "get", identity)
    if code == 0 and not data.get("error"):
        return ((data.get("result") or {}).get("workspace") or {}).get("workspace_id") == identity
    if (data.get("error") or {}).get("code") == "workspace_not_found":
        return False
    raise ValueError(f"herdr workspace get {identity}: {data.get('error') or data}")


def lane_workspace(root: Path) -> str:
    """The recorded lane workspace, or a new one recorded when herdr no longer has it.

    The tab herdr makes with the workspace is left open, so the workspace
    does not close with the last lane tab."""
    common = Path(V.git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.decode().strip())
    path = common / LANE_WORKSPACE
    with lock(common / f"{LANE_WORKSPACE}.lock", blocking=True):
        recorded = path.read_text().strip() if path.is_file() else ""
        if recorded and workspace_exists(recorded):
            return recorded
        code, data = herdr_json("workspace", "create", "--cwd", str(root), "--label", LANE_WORKSPACE_LABEL,
                                "--no-focus")
        result = data.get("result") or {}
        identity = (result.get("workspace") or {}).get("workspace_id") or result.get("workspace_id")
        if code or data.get("error") or not identity:
            raise ValueError(f"herdr workspace create: {data.get('error') or data}")
        V.atomic_write(path, identity + "\n")
        logging.info("lane workspace %s created (recorded: %s)", identity, recorded or "none")
        return identity


def trigger(repo: Path):
    # The caller's own work is already done; a failed trigger must not undo its exit status.
    try:
        detach(main_root(repo))
    except (V.V3Error, OSError, ValueError) as exc:
        print(f"controller: run not triggered: {exc}", file=sys.stderr)


@contextmanager
def lock(path: Path, blocking=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def shared(value):
    """Keep machine home paths out of the committed input queue."""
    if isinstance(value, dict):
        return {k: shared(v) for k, v in value.items()}
    if isinstance(value, list):
        return [shared(v) for v in value]
    if isinstance(value, str):
        return value.replace(str(Path.home()) + "/", "~/")
    return value


def failure_group_spec(group: list[str], records: dict) -> str:
    """The generated Spec of one candidate same-failure group's worker."""
    first = next(i for i in group if records[i]["status"] == "recorded")

    def quoted(text):
        return " ".join(text.split())
    listing = "\n".join(
        f"  - `{i}` ({records[i]['status']}): " + quoted(records[i]["premise"])
        + "\n    Source: " + quoted(records[i]["source"]) for i in group)
    hook = f"harness/hooks/{first.replace('-', '_')}.py"
    return f"""# Resolve failure group {first}

## Scope

### The owner's words (verbatim)

- 2026-11-09, quoted in `docs/specs/failure-auto-resolve.md`: 「1 全部対象。ただし先に過去の失敗と同じものかをチェックする段階を通す。2 mainではなくworkerの方が良い。controllerが失敗ごとにworkerを立てる。」
- 2026-11-09, quoted there too: 「4 そのまとまりに入れて直し直す。statusはrecordedに戻す。私には報告だけ。」「4 まとまりで1つの確かめと試しで足りる。」

### Now

- `harness/farm/controller.py` started this lane for one candidate group
  that `skills/leak-check/scripts/collect.py groups` formed from the records'
  premise shape in the failure records under `docs/failures/records/` and
  the links under `docs/failures/links/`:

{listing}

- Where the work lands: a `stop` check is a hook declared in
  `harness/config/hooks.toml`; when no existing hook fits, the worker may
  create `{hook}` for it. A `fix` is made in the files the listed records
  name as their source, and its check beside the code it changes.

### Finished

1. The worker decides which listed records are the same failure. Each
   decision is one link appended with
   `python3 scripts/new_decision.py failure-link --subject <id> --object <id> --actor <lane>`;
   each link is one new file under `docs/failures/links/`;
   a listed record judged a different failure gets no link and is not
   changed here, and the report names it.
2. When a listed `enforced` record is the same failure and that failure
   reproduces, it joins the group: a new status record under
   `docs/failures/status/` sets it back to `recorded` without `prevented`, and the group is
   fixed again. The report and Execution notes name each such record as
   reopened; this is told to the owner, not asked.
3. In this order: check that the failure reproduces, analyse the cause, write
   the check, see it fail, fix, see it pass.
4. The group is resolved by one check and one trial: one record of the group
   carries `check` and `tried` (`stop` with its earlier commit, or `fix`), and
   `python3 scripts/try_failure.py <id>` run once makes every record of the
   group `enforced`. `python3 scripts/check_failure_records.py` passes. The
   cause and the fix are not written into any failure record.
5. A failure that does not reproduce and whose condition is not known stays
   `recorded`: the worker appends
   `blocked: [key=not-reproduced] <ids>: <what was tried>` to its status file,
   which escalates it to the owner. No network check or link to other
   metadata is added.

## Execution notes

""", first


def recorded_answer(stdout):
    """An unconfirmed delivery whose answer record exists still answers the question."""
    try:
        failure = json.loads(stdout).get("error") or {}
    except (ValueError, AttributeError):
        return False
    record = failure.get("answer_record")
    return failure.get("code") == "delivery_unconfirmed" and bool(record) and Path(record).expanduser().is_file()


def session_matches(item, unreachable=None):
    """Unassigned legacy records remain visible to every caller.

    A row whose origin cannot be checked because the Supervisor cannot be
    reached is not started; its id goes into `unreachable` so the pass
    reports the failure (Spec item 3).
    """
    if not item.get("session"):
        return True
    try:
        identity = rpc(dict(op='controller_identity', ticket=os.environ.get('FARM_CONTROLLER_REQUEST')))
    except OSError:
        if unreachable is not None:
            unreachable.append(item.get("id"))
        return False
    except ValueError:
        return False
    return row_origin(item) == identity['key']


@contextmanager
def request_environment(request):
    """Run a queued pass and its detached children as the triggering session."""
    previous = {name: os.environ.get(name) for name in request}
    try:
        for name, value in request.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def review_record_path(root: Path, lane: str) -> Path:
    """The lane's judgments; round.py and outside_check.py read the same file."""
    return root / RUNTIME / REVIEWS / f"{lane}.json"


def read_review_record(path: Path, lane: str) -> dict:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return dict(lane=lane, judgments=[], owner_questions=[])


class Controller:
    def __init__(self, root: Path):
        self.root = root
        self.directory = root / RUNTIME
        # Rows this pass sent to work (pass_once); failure_workers counts them.
        self.resumed = set()
        self.fetch_stops = set()  # lanes this process stopped on a failed fetch

    def registry(self):
        # The lane records of the main checkout, committed or not (item 5).
        return V.lane_records(self.root)

    def files(self):
        return [(p.stem, json.loads(p.read_text()))
                for p in sorted(self.directory.glob("*.json"))]

    def used_lanes(self):
        return {r["lane"] for r in self.registry()} | {
            lane for lane, state in self.files() if state["state"] != "closed"}

    def save(self, lane, state):
        # An ended row's lanes leave with its material; their state, the
        # `closed` saved for a closed lane included, is never written again
        # (docs/specs/work-placement.md item 3).
        if self.queue_row(state.get("row")).get("status") in V.TERMINAL:
            return
        V.atomic_write(self.directory / f"{lane}.json", json.dumps(state, indent=2) + "\n")

    def row_tree(self, identity, tree=None):
        """Where a row is read: `tree` when given (an adopted row before its
        lane opens), the branch lane's worktree until that lane lands, else
        the main checkout (docs/specs/branch-lanes.md item 5)."""
        return Path(tree) if tree else V.row_tree(self.root, identity)

    def queue_row(self, identity, tree=None):
        return next((r for r in V.record_rows(self.row_tree(identity, tree))
                     if r["id"] == identity), {}) if identity else {}

    def spec_blob(self, row):
        if not row:
            return ""
        tree = self.row_tree(row)
        path = self.queue_row(row).get("spec", "")
        result = V.git(tree, "rev-parse", f"HEAD:{path}", check=False)
        return result.stdout.decode().strip() if result.returncode == 0 else ""

    def escalate(self, row, lane, condition, decision, evidence, recipient="session"):
        rows = [row] if row else []
        blob = self.spec_blob(row)
        with V.queue_lock(self.root):
            source = self.queue_row(row)
            records = V.input_records(self.root)
            # Replacement questions have a lifetime limit, independent of the
            # Spec blob and of whether an earlier item was answered/withdrawn.
            if isinstance(evidence, dict) and "replacement_pair" in evidence:
                previous_item = next((i for i in records if i.get("type") == "ESCALATION"
                    and i.get("evidence", {}).get("replacement_pair") == evidence["replacement_pair"]
                    and i.get("evidence", {}).get("replacement_attempt") == evidence["replacement_attempt"]), None)
                if previous_item is not None:
                    return previous_item
            known = {i.get("id"): i for i in records}
            # Only an unresolved condition is reused; once its item is
            # answered or withdrawn, the same condition again is a new item.
            occurrence = 0
            while True:
                key = (["replacement", evidence["replacement_pair"], evidence["replacement_attempt"]]
                       if isinstance(evidence, dict) and "replacement_pair" in evidence else
                       [rows, lane, condition, blob] + ([occurrence] if occurrence else []))
                identity = hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:20]
                item = known.get(identity)
                if item is None or item.get("status") == "pending":
                    break
                occurrence += 1
            if item is None:
                item = dict(id=identity, type="ESCALATION", recipient=recipient, status="pending",
                            rows=rows, lane=lane, decision=shared(decision), evidence=shared(evidence),
                            created_at=datetime.now().astimezone().isoformat(),
                            origin_writer=True)  # never in the Supervisor's legacy set (item 6)
                if source.get("session"):
                    item["session"] = source["session"]
                    # Spec item 3: a new request carries its row's runtime too; a
                    # session-only row's runtime is Claude Code (row_origin).
                    if origin := row_origin(source):
                        item["runtime"] = origin.split(":", 1)[0]
                elif not row and os.environ.get('FARM_CONTROLLER_REQUEST'):
                    # A request with no row has no row origin to copy; its origin
                    # is the session whose ticket the Supervisor bound to this
                    # pass, never an inherited variable. Without a ticket bound to
                    # this pass the only identity left is the session running this
                    # later step, which need not be the requester, so none is
                    # taken (Spec item 3).
                    try:
                        caller = rpc(dict(op='controller_identity', ticket_only=True,
                                          ticket=os.environ['FARM_CONTROLLER_REQUEST']))['key']
                    except (OSError, ValueError, KeyError, TypeError):
                        caller = None
                    if caller and ":" in caller:
                        item["runtime"], item["session"] = caller.split(":", 1)
                # One new item file in the main checkout, committed nowhere
                # there: the lane's PR, or the session's records PR, carries it.
                # Its pending status follows from which records exist, so the
                # file does not hold it (item 2).
                V.write_input(self.root, V.records.INPUT_ITEMS,
                              {k: v for k, v in item.items() if k != "status"})
        return item

    def lane_name(self, row, used):
        stem = row["id"].rsplit("-", 1)[-1]
        number = 1
        while f"{stem}-{number}" in used:
            number += 1
        return f"{stem}-{number}"

    def plan(self, tree: Path):
        # Rows and their checks come from the invoking worktree, which is main
        # for the session; lane names still avoid every lane main knows.
        view = Controller(tree)
        view.directory = self.directory
        files = self.files()
        registry = self.registry()
        used = self.used_lanes() | view.used_lanes()
        start, escalate, unreachable = [], [], []
        for row in V.ready_rows(view.root):
            if not session_matches(row, unreachable):
                continue
            lane = self.lane_name(row, used)
            used.add(lane)
            start.append(dict(row=row["id"], lane=lane))
        return dict(start=start, escalate=escalate, supervisor_unreachable=unreachable,
                    lanes=[dict(lane=l, state=s["state"]) for l, s in files],
                    unmanaged=[r["lane"] for r in registry
                               if not r.get("closed_at") and r["lane"] not in dict(files)])

    def call(self, args, cwd=None, env=None):
        logging.info("exec %r in %s", args, cwd or self.root)
        result = subprocess.run(list(map(str, args)), cwd=cwd or self.root,
                                capture_output=True, text=True, env=env)
        logging.info("exit %s\n%s\n%s", result.returncode, result.stdout, result.stderr)
        return result

    def starting(self, lane, state):
        row = state["row"]
        # An adopted row's lane opens from its investigation's worktree, whose
        # branch holds the admission (docs/specs/branch-lanes.md item 4).
        tree = state.get("tree")
        try:
            entry = next((r for r in self.registry() if r["lane"] == lane), None)
            if entry and entry.get("closed_at"):
                state["state"] = "closed"
                self.save(lane, state)
                return
            source = self.queue_row(row, None if entry else tree)
            origin = row_origin(source)
            # A legacy row admitted before rows carried a session starts with
            # no origin, its lane listed with none (item 6); a row naming a
            # session that is not runtime-qualified is refused.
            if source.get("session") and not origin:
                raise ValueError("lane has no runtime-qualified origin")
            # Registered before the contract or worktree exists: a failed registry
            # transaction leaves no lane opened (item 3). Its status follows the
            # state file, so a refused open is read as closed.
            rpc(dict(op="work", record=dict(id="lane:" + lane, kind="lane", lane=lane, row=row,
                repository=str(self.root), origin=origin, status="starting",
                status_path=str(self.directory / f"{lane}.json"))))
            if entry is None:
                contract = f"contracts/{lane}.toml"
                # Written in the main checkout and left uncommitted there;
                # open_lane.py commits it on the lane branch (item 4).
                with V.queue_lock(self.root):
                    text = V.contract_for(Path(tree) if tree else self.root, row, lane)
                    V.atomic_write(self.root / contract, text)
                place = (["--worktree", tree, "--existing"] if tree
                         else ["--worktree", self.root.parent / f"lane-{lane}"])
                opened = self.call([sys.executable, self.root / "harness/farm/open_lane.py", lane,
                                    *place,
                                    "--contract", contract, "--repo", self.root, "--independent-of",
                                    *[r["lane"] for r in self.registry() if not r.get("closed_at")]])
                if opened.returncode:
                    # Close first: if the escalation cannot be written, a
                    # starting lane would rerun open_lane.py on every pass.
                    if not any(r["lane"] == lane for r in self.registry()):
                        (self.root / contract).unlink(missing_ok=True)
                    state["state"] = "closed"
                    self.save(lane, state)
                    self.escalate(row, lane, ["open-refused", opened.returncode],
                                  "open_lane.py refused the start", dict(exit_code=opened.returncode,
                                  stdout=opened.stdout, stderr=opened.stderr))
                    return
                entry = next(r for r in self.registry() if r["lane"] == lane)
            state.update(state="running", base=entry["base_commit"],
                         round_dir=str(self.root / "_dev/farm/rounds" / lane), offset=0, continued=False)
            self.save(lane, state)
            detach(self.root, "drive", lane)
        except (V.V3Error, OSError, ValueError) as exc:
            state["state"] = "closed"
            self.save(lane, state)
            self.escalate(row, lane, ["start-refused", str(exc)], str(exc), {"refusal": str(exc)})

    def resume_kind(self, state, item):
        kind = state.get("resume_kind")
        # Existing exhausted escalations were parked with no resume kind.
        evidence = item.get("evidence", {})
        if kind is None and evidence.get("exit_code") == 2 and evidence.get("stop_state") == "exhausted":
            return "exhausted"
        # A round.py refusal parked with no record carries its terminal stop
        # only inside the refusal envelope.
        refusal = evidence.get("refusal") or {}
        if (kind is None and evidence.get("exit_code") == 2
                and (refusal.get("error") or {}).get("stop_state") == "terminal"):
            return "terminal"
        # A landing preparation stop saved before it had a kind of its own.
        if kind is None and refusal.get("code") == "landing-preparation":
            return "landing"
        return kind

    def actionable(self, state):
        if state["state"] == "running":
            return True
        if state["state"] != "waiting":
            return False
        return any(i.get("id") == state.get("input") and i.get("status") == "answered"
                   for i in V.input_records(self.root))

    def idle(self, lane):
        # Released before the driver starts, so it cannot find its own lock
        # held and exit without its closing run.
        with lock(self.directory / f"{lane}.lock") as free:
            return free

    def resolved_since(self, spec, ids, by_id):
        """Whether any of ids is enforced now or was made enforced in a commit
        after spec was added, so a group set back to recorded is reopened."""
        if any(by_id.get(i, {}).get("status") == "enforced" for i in ids):
            return True
        added = V.git(self.root, "log", "-1", "--diff-filter=A", "--format=%H", "--", spec, check=False)
        start = added.stdout.decode().strip()
        if not ids or added.returncode or not start:
            return False
        added = V.git(self.root, "log", "--diff-filter=A", "--name-only", "--format=", f"{start}..HEAD", "--",
                      V.records.FAILURE_STATUS, check=False)
        for name in added.stdout.decode(errors="replace").split():
            try:
                record = V.records.read(self.root / name)
            except V.records.RecordError:
                continue
            if record.get("failure") in ids and record.get("status") == "enforced":
                return True
        return False

    def escalate_once(self, condition, decision, evidence):
        """A failure-worker refusal the owner has seen, answered or not, is not
        asked again on every later pass while it recurs unchanged."""
        if any(i.get("type") == "ESCALATION" and i.get("evidence") == shared(evidence)
               for i in V.input_records(self.root)):
            return False
        self.escalate("", "", condition, decision, evidence)
        return True

    def failure_workers(self):
        """Finished 5: one worker row per candidate same-failure group on
        every run, with at most FAILURE_WORKERS groups at work."""
        if not (self.root / V.records.FAILURE_RECORDS).is_dir():
            return
        import collect
        records, links = collect.hub_records(self.root)
        # Another repository's records are not handled (Finished 1).
        if not any(r["id"].startswith(FAILURE_NAMESPACE) for r in records):
            return
        by_id = {r["id"]: r for r in records}
        rows = V.record_rows(self.root)
        at_work, covered = set(), set()
        busy = 0
        for row in rows:
            if not FAILURE_SPEC_RE.fullmatch(row.get("spec") or ""):
                continue
            blob = V.git(self.root, "show", f"HEAD:{row['spec']}", check=False)
            # Only the generated listing names records; Execution notes may
            # name others the worker judged a different failure.
            listing = blob.stdout.decode().partition("\n## Execution notes")[0]
            listed = FAILURE_LISTED_RE.findall(listing) if blob.returncode == 0 else []
            named = {i for i, _ in listed}
            if row["status"] not in V.TERMINAL:
                if row.get("hold"):
                    # An earlier pass admitted it but its release failed.
                    V.release(self.root, row["id"])
                # A worker parked on the owner (its LANDING merge or an
                # escalation) is not being worked on, but its records stay
                # its own (Finished 5, 6, 9); pass_once keeps it parked while
                # two others are at work (slot_taken).
                # A parked worker this pass sent back to work takes a slot
                # before its driver reopens the row.
                busy += row["status"] == "open" or row["id"] in self.resumed
                at_work |= named
            elif not self.resolved_since(row["spec"], {i for i, was in listed if was != "enforced"}, by_id):
                # A finished worker that resolved nothing is not restarted;
                # one that resolved part of its group judged the rest a
                # different failure, which gets a worker of its own (Finished 1, 2, 5).
                # A member already enforced when the Spec was written is no
                # resolution of this worker's.
                covered |= named
        # A refused group whose question still waits on the owner is not tried again.
        asked = {i["evidence"]["group"] for i in V.input_records(self.root)
                 if i.get("type") == "ESCALATION" and i.get("status") == "pending"
                 and isinstance(i.get("evidence"), dict) and "group" in i["evidence"]}
        for group in collect.candidate_groups(records, links):
            if busy >= FAILURE_WORKERS:
                return
            targets = {i for i in group if by_id[i]["status"] == "recorded"}
            # One failure is never worked on by two fixes at once.
            if targets & (at_work | asked) or targets <= covered:
                continue
            text, first = failure_group_spec(group, by_id)
            path, n = FAILURE_SPEC.format(first), 1
            while (self.root / path).exists():
                n += 1
                path = FAILURE_SPEC.format(f"{first}-{n}")
            V.atomic_write(self.root / path, text)
            try:
                row = V.admit(self.root, path, owner_words=FAILURE_ADOPTION, actor="controller",
                              why=f"Resolve failure group {first}", hold=True)
            except (V.V3Error, OSError, ValueError) as exc:
                # A refused group must not keep the later groups from starting.
                (self.root / path).unlink(missing_ok=True)
                logging.exception("failure group %s not admitted", first)
                # A new question to the owner takes one of the two slots, so
                # one pass asks about at most two refused groups.
                busy += self.escalate_once(["failure-workers", first, str(exc)], str(exc),
                                           {"refusal": str(exc), "group": first})
                continue
            except BaseException:
                (self.root / path).unlink(missing_ok=True)
                raise
            V.release(self.root, row["id"])
            logging.info("failure group %s admitted as %s", first, row["id"])
            busy += 1
            at_work |= set(group)
            covered |= set(group)

    def slot_taken(self, identity):
        """Whether a failure worker parked off the two slots (its row not
        open) must stay parked because two other workers are at work
        (Finished 5)."""
        if not identity or not (self.root / V.records.ROWS).is_dir():
            return False
        rows = V.record_rows(self.root)
        row = next((r for r in rows if r["id"] == identity), {})
        if row.get("status") == "open" or not FAILURE_SPEC_RE.fullmatch(row.get("spec") or ""):
            return False
        # A worker this pass already sent back takes a slot before its driver
        # reopens the row.
        return sum((r["status"] == "open" or r["id"] in self.resumed)
                   and bool(FAILURE_SPEC_RE.fullmatch(r.get("spec") or ""))
                   for r in rows) >= FAILURE_WORKERS

    def follow_main(self):
        """Fast-forward local main to GitHub's main when it has advanced, and
        remove the lanes that brought their close records (item 6)."""
        import repo_policy
        config = repo_policy.settings(self.root)
        if not config:
            return
        import importlib.util
        source = Path(__file__).resolve().parent / "integrate.py"
        spec = importlib.util.spec_from_file_location("controller_integrate", source)
        integrate = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = integrate
        spec.loader.exec_module(integrate)
        try:
            problems = integrate.follow_remote(self.root, config)
        except (SystemExit, ValueError, OSError, subprocess.SubprocessError) as exc:
            problems = [str(exc)]
        for line in problems:
            logging.error("local main was not fast-forwarded to GitHub's main: %s", line)

    def adopted_row(self, adopted, unreachable):
        """The row `investigate.py adopt` admitted on its investigation's
        branch, when that branch holds it ready (docs/specs/branch-lanes.md
        item 4); main still holds it as an idea row."""
        if not adopted:
            return None
        tree = Path(adopted["worktree"])
        row = next((r for r in V.ready_rows(tree) if r["id"] == adopted["row"]), None)
        if row is None:
            logging.warning("adopted row %s is not ready in %s", adopted["row"], tree)
            return None
        return row if session_matches(row, unreachable) else None

    def pass_once(self, skip=(), adopted=None):
        self.follow_main()
        self.retry_leftovers()
        registry = {r["lane"]: r for r in self.registry()}
        unreachable = []
        self.resumed = set()
        for lane, state in self.files():
            if state["state"] == "closed":
                continue
            if lane in skip and state["state"] in ("running", "landing"):
                continue  # stopped on a failed fetch by the driver that started this run
            if registry.get(lane, {}).get("closed_at"):
                state["state"] = "closed"
                self.save(lane, state)
            elif state["state"] == "waiting" and self.slot_taken(state.get("row")):
                continue
            elif state["state"] == "starting":
                if session_matches(self.queue_row(state["row"], state.get("tree")), unreachable):
                    self.starting(lane, state)
            elif state["state"] == "landing":
                with lock(self.directory / f"{lane}.lock") as free:
                    # A merged worker is finished even while two others work;
                    # only sending it back to work waits for a slot.
                    sent_back = (free and not self.finished(lane) and not self.slot_taken(state.get("row"))
                                 and self.recheck(lane, state))
                if sent_back:
                    self.resumed.add(state["row"])
                    detach(self.root, "drive", lane)
            elif self.actionable(state) and self.idle(lane):
                self.resumed.add(state.get("row"))
                detach(self.root, "drive", lane)
        # New failure-group workers are paused until the records are sorted
        # by whether removing a mechanism removes the failure (d-ah-20261109-183525).
        seen = set()
        row = self.adopted_row(adopted, unreachable)
        if row is not None and not any(s.get("row") == row["id"] and s["state"] != "closed"
                                       for _, s in self.files()):
            seen.add(row["id"])
            lane = self.lane_name(row, self.used_lanes())
            state = dict(state="starting", row=row["id"], tree=str(Path(adopted["worktree"]).resolve()))
            self.save(lane, state)
            self.starting(lane, state)
        while True:
            row = next((r for r in V.ready_rows(self.root)
                        if r["id"] not in seen and session_matches(r, unreachable)), None)
            if row is None:
                break
            seen.add(row["id"])
            used = self.used_lanes()
            lane = self.lane_name(row, used)
            state = dict(state="starting", row=row["id"])
            self.save(lane, state)
            self.starting(lane, state)
        # Last, so a failing question or drop cannot stop lane handling; the
        # replaced row stays out of ready_rows until its question resolves.
        self.replacement_questions()
        if unreachable:
            raise ValueError("Supervisor unreachable; rows with an origin session not started: "
                             + ", ".join(sorted(set(map(str, unreachable)))))

    def retry_leftovers(self):
        """Try again what an ended row's removal kept, until nothing is left."""
        if not any((self.directory / "leftover").glob("*.json")):
            return
        import importlib.util
        source = Path(__file__).resolve().parent / "row_material.py"
        spec = importlib.util.spec_from_file_location("controller_row_material", source)
        material = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = material
        spec.loader.exec_module(material)
        material.retry(self.root)

    def replacement_questions(self):
        rows, specs = V.load(self.root)
        dropped = set()  # Rows this loop dropped; the snapshot still shows them open.
        for replacement in V.replacements(rows, specs):
            old, current = replacement["target"], replacement["current"]
            if (old["id"] in dropped or old["status"] not in {"open", "waiting_owner", "blocked"}
                    or current["id"] == old["id"] or current["status"] != "dropped"
                    or not session_matches(old)):
                continue
            items = V.replacement_inputs(V.input_records(self.root), replacement)
            action = V.replacement_answer(items)
            if action == "drop":
                V.drop(self.root, old["id"], items[-1]["answer"])
                dropped.add(old["id"])
                continue
            if action == "restore" or any(i.get("status") == "pending" for i in items) or len(items) >= 2:
                continue
            evidence = dict(replacement_pair=replacement["pair"], replacement_attempt=len(items) + 1,
                            replacing_row=current["id"], spec=current["spec"],
                            dropped_reason=current["reason"], owner_words=replacement["words"])
            if current is not replacement["source"]:
                evidence["original_replacing_row"] = replacement["source"]["id"]
            if items:
                evidence.update(first_item=items[0]["id"], first_answer=items[0].get("answer", ""))
            self.escalate(old["id"], "", ["replacement-ended", replacement["source"]["id"], len(items) + 1],
                          "Replacement ended unfinished. Answer drop to drop this row too, "
                          "or 戻す to return it to normal.", evidence, recipient="owner")

    def run(self, skip=(), adopted=None):
        common = Path(V.git(self.root, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.decode().strip())
        requests = common / "farm-controller.requests"
        # A shared flag loses the caller when a different session owns the
        # lock. Publish each request before trying the lock, and retain the
        # session and herdr context for the pass that eventually consumes it.
        # "skip" names lanes this pass leaves alone; every other key is environment.
        request = {name: os.environ.get(name) for name in ("CLAUDE_CODE_SESSION_ID", "HERDR_ENV")}
        if skip:
            request["skip"] = list(skip)
        if adopted:
            request["adopted"] = adopted
        try:
            request['FARM_CONTROLLER_REQUEST'] = rpc(dict(op='controller_request',
                ticket=os.environ.get('FARM_CONTROLLER_REQUEST')))['ticket']
        except (OSError, ValueError) as exc:
            # Without a ticket the pass has no caller identity; it still runs.
            logging.warning("controller request has no Supervisor ticket: %s", exc)
            request['FARM_CONTROLLER_REQUEST'] = None  # Never an inherited ticket.
        V.atomic_write(requests / f"{uuid.uuid4().hex}.json", json.dumps(request))
        failure = None
        while True:
            with lock(common / "farm-controller.lock") as free:
                if not free:
                    break
                for path in sorted(requests.glob("*.json")):
                    request = json.loads(path.read_text())
                    path.unlink()
                    skipped = request.pop("skip", [])
                    admitted = request.pop("adopted", None)
                    try:
                        with request_environment(request):
                            if os.environ.get("HERDR_ENV") != "1":
                                self.escalate("", "", "not-in-herdr", "HERDR_ENV=1 is missing",
                                              dict(code="not_in_herdr", recovery="run controller.py run from a herdr pane"))
                            else:
                                self.pass_once(skipped, admitted)
                    except Exception as exc:
                        # A failed pass must still serve other queued callers.
                        logging.exception("controller pass failed")
                        failure = exc
            if not any(requests.glob("*.json")):
                break
        if failure is not None:
            raise ValueError(f"controller pass failed: {failure}") from failure

    def history(self, state):
        records = []
        for path in Path(state["round_dir"]).glob("round-*.json"):
            if re.fullmatch(r"round-\d+\.json", path.name):
                record = json.loads(path.read_text())
                if not isinstance(record.get("round"), int) or path.name != f"round-{record['round']}.json":
                    raise ValueError(f"invalid round identity at {path}")
                records.append(record)
        return sorted(records, key=lambda r: r["round"])

    def waiting(self, lane, state, code, record, path, stdout):
        # A resume refusal can return the saved question in its error envelope
        # without rewriting the round record. It is still the same answer wait.
        if record is None and code == 12:
            refusal = stdout.get("error", stdout)
            candidate = refusal.get("round")
            if not candidate and refusal.get("code") == "needs_decision" and path and path.exists():
                candidate = json.loads(path.read_text())
            if (candidate and candidate.get("exit_code") == 12
                    and candidate.get("stop_state") == "needs_decision" and candidate.get("question")):
                record = candidate
        evidence = dict(exit_code=code, stop_state=record.get("stop_state") if record else None)
        if record:
            evidence["record"] = str(path)
        else:
            evidence["refusal"] = stdout
        recipient, resume_kind = "session", None
        question = record.get("question", {}) if record else {}
        if record and code == 12:
            text = question.get("line", record.get("error", {}).get("message", "needs_decision"))
            # Generated fallback keys are not an outside-owned request.
            match = re.search(r"\[key=([^\]]+)\]", text)
            recipient = "session" if match and match[1].startswith("outside-owned") else "owner"
            condition = ["question", question.get("question_key", ""), text]
            resume_kind = "blocked" if record.get("stop_state") == "blocked" else 12
        elif record and record.get("error", {}).get("code") == "reboot_recovery":
            text = record["error"]["message"]
            condition = ["reboot-recovery", record["round"]]
            resume_kind = "reboot"
        else:
            if record and code == 2 and record.get("stop_state") == "exhausted":
                resume_kind = "exhausted"
            refusal = stdout.get("error", stdout)
            text = (record.get("error", {}).get("message") or record.get("stop_state") or "round stopped") if record else refusal.get("message", "round refused without a matching record")
            condition = ["round-stop", record.get("stop_state"), record.get("error", {}).get("code")] if record else ["refusal", refusal.get("code", refusal)]
            # Only a recorded terminal round resumes; a startup refusal has
            # no round to follow and stays parked.
            if record and code == 2 and record.get("stop_state") == "terminal":
                resume_kind = "terminal"
            # A failed landing preparation follows a done round; its answer
            # prepares the landing again (f-ah-20261107-203132).
            if not record and refusal.get("code") == "landing-preparation":
                resume_kind = "landing"
        item = self.escalate(state["row"], lane, condition, text, evidence, recipient)
        state.update(state="waiting", input=item["id"], resume_kind=resume_kind)
        self.save(lane, state)

    def words(self, item):
        """The answer as given; the committed queue holds only its shared form."""
        path = self.directory / "answers" / f"{item['id']}.txt"
        try:
            words = path.read_text()
        except OSError:
            return item["answer"]
        return words if shared(words) == item["answer"] else item["answer"]

    def asked_before_reboot(self, record):
        ledger = json.loads(Path(record["paths"]["ledger"]).read_text())
        return any(P.predates_reboot(worker) for worker in ledger["created"]
                   if worker.get("attempt_id") == record["question"]["attempt_id"])

    def deliver(self, state, record, item):
        question = record["question"]
        ledger = Path(record["paths"]["ledger"])
        saved = json.loads(ledger.read_text())
        worker = next(e for e in saved["created"] if e["attempt_id"] == question["attempt_id"])
        args = [sys.executable, self.root / "skills/herdr-ops/scripts/deliver.py", "--target",
                worker["name"], "--created-file", ledger, "--attempt-id", question["attempt_id"],
                "--resolve-key", question["question_key"], "--text", self.words(item)]
        if item["recipient"] == "owner" or (self.directory / "answers" / f"{item['id']}.owner").exists():
            args.append("--owner-answer")
        return self.call(args)

    def fetch_stopped(self, lane, detail):
        # Only a stop and a log line: no escalation, no withdrawal, no commit,
        # and the lane keeps its state. drive()'s closing run skips this lane,
        # which it would find idle and drive again at once, and still serves
        # the other lanes and ready rows. A later retry is deliberately left open.
        self.fetch_stops.add(lane)
        logging.error("lane %s: GitHub's main could not be fetched; stopped without a verdict: %s",
                      lane, detail)

    def landing(self, lane, state, record, entry):
        # The round ran the row's acceptance at this head; it is not run again.
        result = self.call(["bash", self.root / "harness/farm/integrate.sh", lane,
                            "--repo", self.root, "--check-only"])
        if result.returncode == INTEGRATE_FETCH_FAILED:
            self.fetch_stopped(lane, f"{result.stdout} {result.stderr}")
            return
        passed = result.returncode in (0, 3)
        combine_failed = result.returncode == 5
        if passed:
            state.update(state="landing", head=record["judged_commit"])
            self.save(lane, state)
            return
        failure = f"Controller landing preparation failed (exit {result.returncode}): {result.stdout} {result.stderr}"
        if combine_failed:
            self.rejoin(lane, state, failure)
            return
        self.withdraw_landing(state, failure)
        self.waiting(lane, state, result.returncode, None, None,
                     dict(code="landing-preparation", message=shared(failure)))

    def withdraw_landing(self, state, failure):
        items = [i for i in V.input_records(self.root) if i.get("type") == "LANDING"
                 and i.get("status") == "pending" and state["row"] in i.get("rows", [])]
        for item in items:
            V.withdraw_input(self.root, item["id"], shared(failure))

    def rejoin(self, lane, state, failure):
        """Send the lane back to rejoin main; False when main cannot be fetched."""
        # Save a commit, never a moving branch name, for the next round: the
        # remote's main as fetched now, which the lane's landing is judged on.
        try:
            main = fetched_main(self.root)
        except MainFetchFailed as exc:
            self.fetch_stopped(lane, str(exc))
            return False
        self.withdraw_landing(state, failure)
        state.update(state="running", flags=["--rejoin-main", main])
        state.pop("input", None)
        state.pop("resume_kind", None)
        self.save(lane, state)
        return True

    def finished(self, lane):
        """Finish a landing lane whose PR the owner merged on GitHub; True once closed.

        Without a configured GitHub main, landing is the owner's own integrate.sh run.
        """
        import repo_policy
        if not repo_policy.settings(self.root):
            return False
        result = self.call(["bash", self.root / "harness/farm/integrate.sh", lane, "--repo", self.root])
        return result.returncode == 0

    def recheck(self, lane, state):
        """Recheck an idle landing lane; True means its driver must restart."""
        result = self.call(["bash", self.root / "harness/farm/integrate.sh", lane,
                            "--repo", self.root, "--check-only"])
        if result.returncode == INTEGRATE_FETCH_FAILED:
            self.fetch_stopped(lane, f"{result.stdout} {result.stderr}")
            return False
        if result.returncode != 5:
            return False
        return self.rejoin(lane, state, f"Landing no longer combines with main: {result.stdout} {result.stderr}")

    def round_dirs(self, lane):
        """Every round directory the lane has used: its first and each continuation."""
        rounds = self.root / "_dev/farm/rounds"
        found = [rounds / lane] if (rounds / lane).is_dir() else []
        continued = [p for p in rounds.glob(f"{lane}-c*")
                     if re.fullmatch(re.escape(lane) + r"-c\d+", p.name) and p.is_dir()]
        return [str(p) for p in found + sorted(continued, key=lambda p: int(p.name.rsplit("-c", 1)[1]))]

    def cycles(self, lane):
        """Rounds over every round directory that ended handing their outside check on (exit 10, 11)."""
        return sum(1 for directory in self.round_dirs(lane)
                   for record in self.history(dict(round_dir=directory))
                   if record.get("exit_code") in (10, 11))

    def review_due(self, lane, state):
        """Ask the row's main session for a lane review on every fifth cycle (Finished 1, 2)."""
        cycle = self.cycles(lane)
        if not cycle or cycle % REVIEW_PERIOD:
            return None
        # One item per fifth cycle, whatever became of it: a recovered driver
        # that sees the same count again does not ask a second time.
        for item in V.input_records(self.root):
            evidence = item.get("evidence") or {}
            if (item.get("type") == "ESCALATION" and item.get("lane") == lane
                    and isinstance(evidence, dict) and evidence.get("kind") == REVIEW
                    and evidence.get("cycle") == cycle):
                return item
        directories = self.round_dirs(lane)
        decision = (f"Lane review: lane {lane} has run {cycle} cycles (rounds that handed their outside check "
                    "on to be fixed). Read its round records in the directories listed and look for a loop: "
                    "whether the same point is being raised again; if so, which choice is right; whether the "
                    "point, or the implementation itself, is needed at all. Record your judgment with "
                    "`controller.py answer --id ID --text W`; it reaches every later worker of the lane. "
                    "If you cannot decide, escalate to the owner with "
                    "`controller.py answer --id ID --owner-question W`, which stops the lane before its next "
                    "round. The lane goes on meanwhile.")
        return self.escalate(state["row"], lane, [REVIEW, cycle], decision,
                             dict(kind=REVIEW, cycle=cycle, round_dirs=directories), recipient="session")

    def owner_stop(self, lane):
        """A pending owner escalation made from this lane's review, if any (Finished 5)."""
        return next((i for i in V.input_records(self.root)
                     if i.get("type") == "ESCALATION" and i.get("status") == "pending"
                     and i.get("lane") == lane and (i.get("evidence") or {}).get("kind") == REVIEW_OWNER), None)

    def record_judgment(self, lane, entry, key="judgments"):
        """Append to the lane's per-lane record; a later judgment never replaces an earlier one."""
        path = review_record_path(self.root, lane)
        with lock(path.with_suffix(".lock"), blocking=True):
            record = read_review_record(path, lane)
            record.setdefault(key, []).append(entry)
            V.atomic_write(path, json.dumps(record, ensure_ascii=False, indent=2) + "\n")

    def drive_loop(self, lane, state):
        entry = next(r for r in self.registry() if r["lane"] == lane)
        if entry.get("closed_at"):
            state["state"] = "closed"
            self.save(lane, state)
            return
        flags = state.get("flags", [])
        if state["state"] == "waiting":
            item = next((i for i in V.input_records(self.root) if i.get("id") == state.get("input")), None)
            kind = self.resume_kind(state, item) if item else None
            if not item or item.get("status") != "answered":
                return
            if kind == 12:
                record = self.history(state)[-1]
                stale = self.asked_before_reboot(record)
                if stale:
                    # Keep the answer for the recovered worker; recovery itself never delivers it.
                    state["held_answer"] = dict(input=item["id"], question_key=record["question"]["question_key"])
                result = None if stale else self.deliver(state, record, item)
                if result and result.returncode and not recorded_answer(result.stdout):
                    # The answered item is retained, so ask again on a new
                    # item that resumes the same question when answered.
                    refused = self.escalate(
                        state["row"], lane, ["answer-refused", record["question"]["question_key"], item["answer"]],
                        f"deliver.py refused the answer to: {item['decision']}",
                        dict(exit_code=result.returncode, answered=item["id"], stdout=result.stdout,
                             stderr=result.stderr), item["recipient"])
                    state.update(input=refused["id"], resume_kind=12)
                    self.save(lane, state)
                    return
                flags = ["--retry"] if stale else ["--resume"]
            elif kind == "reboot":
                flags = ["--retry"]  # identity recheck only; never deliver the acknowledgement
            elif kind == "blocked":
                # An acknowledgement only rechecks state. It never sends an
                # answer into an agent's permission prompt or resends its brief.
                flags = ["--resume"]
            elif kind == "exhausted":
                self.continue_lane(lane, state, self.history(state)[-1]["round"])
                flags = []
            elif kind == REVIEW_OWNER:
                # The owner answered the review's question: the round it held
                # back starts as it would have started, a terminal advance too.
                flags = state.get("flags", [])
                state["resume_kind"] = state.pop("held_resume_kind", None)
            elif kind == "terminal":
                # A stopped terminal round is followed by a plain next round.
                # A LANDING its cleanup stop left pending holds the row out of
                # open, where round.py refuses that round; the next round
                # judges and requests landing again.
                self.withdraw_landing(state, f"Terminal stop answered in {item['id']}; the next round judges again.")
                flags = []
            else:
                # Any other answered stop resumes with a plain pass.
                flags = []
            state.update(state="running", flags=flags)
            self.save(lane, state)
        if state["state"] != "running":
            return
        # Persisted through the invocation intent so a restarted driver also
        # advances instead of escalating the answered terminal outcome again.
        advance_terminal = state.get("resume_kind") == "terminal"
        while True:
            # An orphan round.py from a lost driver may still own the round;
            # wait for its outcome instead of exiting on round_busy.
            with lock(Path(state["round_dir"]) / "round.lock", blocking=True):
                pass
            history = self.history(state)
            last = history[-1] if history else None
            inflight = state.get("inflight")
            if last and "exit_code" not in last:
                # A lost resume invocation is a lost controller,
                # too. round.py normalizes it before applying its retry budget.
                flags = ["--retry"]
            recovered = (inflight and last and last["round"] == inflight["number"]
                         and isinstance(last.get("exit_code"), int)
                         and hashlib.sha256(json.dumps(last, sort_keys=True).encode()).hexdigest() != inflight["before"])
            # Recover a driver that disappeared after round.py persisted its outcome.
            if not recovered and not advance_terminal and not flags and last and last.get("stage") != "complete":
                if (last.get("stop_state") == "died" and last.get("retry_count", 0) == 0
                        or last.get("stop_state") == "infrastructure_hold"):
                    flags = ["--retry"]
                elif "exit_code" not in last:
                    # round.py normalizes a lost controller before honoring retry.
                    flags = ["--retry"]
                elif last.get("exit_code") in (2, 12):
                    if last.get("stop_state") == "exhausted" and not state["continued"]:
                        self.continue_lane(lane, state, last["round"])
                        continue
                    self.waiting(lane, state, last["exit_code"], last,
                                 Path(state["round_dir"]) / f"round-{last['round']}.json", {})
                    return
            if not recovered and not advance_terminal and not flags and last and last.get("exit_code") == 0:
                self.landing(lane, state, last, entry)
                if state["state"] == "running" and "--rejoin-main" in state.get("flags", []):
                    flags = state["flags"]  # sent back to rejoin main
                    continue
                return
            recovery = "--retry" in flags or "--resume" in flags
            if not recovered and not recovery:
                # Before each new round: an owner question from a lane review
                # holds the lane until answered; a round in flight, including
                # one resumed or retried, is never stopped.
                held = self.owner_stop(lane)
                if held is not None:
                    state.update(state="waiting", input=held["id"], held_resume_kind=state.get("resume_kind"),
                                 resume_kind=REVIEW_OWNER, flags=flags)
                    self.save(lane, state)
                    return
            number = inflight["number"] if recovered else ((last["round"] if recovery else last["round"] + 1) if last else 1)
            # Save the invocation before launching: restart must not accidentally allocate another round.
            if recovered:
                result = subprocess.CompletedProcess([], last["exit_code"], "", "")
                stdout = {}
            else:
                before = hashlib.sha256(json.dumps(last, sort_keys=True).encode()).hexdigest() if last and last["round"] == number else ""
                state.update(flags=flags, inflight=dict(number=number, before=before))
                self.save(lane, state)
                # Worker tabs open in the lane workspace, never the calling
                # owner session's: spawn.py reads HERDR_WORKSPACE_ID when no
                # --workspace is given (docs/specs/supervisor-owns.md item 2).
                workspace = lane_workspace(self.root)
                result = self.call([sys.executable, self.root / "skills/herdr-ops/scripts/round.py",
                                    "--lane", lane, "--worktree", str(Path(entry["worktree"]).expanduser()),
                                    "--branch", f"lane/{lane}", "--base", state["base"], "--row", state["row"],
                                    "--round-dir", state["round_dir"], "--round-offset", str(state["offset"]),
                                    "--judgments", review_record_path(self.root, lane), *flags],
                                   env=dict(os.environ, HERDR_WORKSPACE_ID=workspace))
                try:
                    stdout = json.loads(result.stdout.strip().splitlines()[-1])
                    pointer = stdout.get("detail_path") or stdout.get("result", {}).get("detail_path")
                    if pointer:
                        stdout = json.loads(Path(pointer).read_text())
                except (ValueError, IndexError):
                    stdout = dict(stdout=result.stdout, stderr=result.stderr)
            if stdout.get("error", {}).get("code") == "round_busy" or stdout.get("code") == "round_busy":
                return
            path = Path(state["round_dir"]) / f"round-{number}.json"
            try:
                record = json.loads(path.read_text())
                if record.get("round") != number or record.get("exit_code") != result.returncode:
                    record = None
                elif (not recovered and state.get("inflight", {}).get("before")
                      == hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()):
                    # A startup refusal on a retry can have the old exit code.
                    # The unchanged old record is not this invocation's outcome.
                    record = None
            except (OSError, ValueError):
                record = None
            flags = []
            state["flags"] = []
            state.pop("resume_kind", None)
            advance_terminal = False
            state.pop("inflight", None)
            refusal = stdout.get("error", stdout)
            if record is None:
                self.waiting(lane, state, result.returncode, None, path, stdout)
                if last and last.get("stop_state") == "terminal":
                    # The stopped terminal round is still the last record, so
                    # a refusal before the next one (a failed tab cleanup)
                    # resumes the same way once answered.
                    state["resume_kind"] = "terminal"
                    self.save(lane, state)
                return
            code = result.returncode
            held = state.pop("held_answer", None)
            if (held and code == 12 and record.get("question", {}).get("question_key") == held["question_key"]
                    and not self.asked_before_reboot(record)):
                # The asking worker was recovered: its answer takes the normal delivery path.
                state.update(state="waiting", input=held["input"], resume_kind=12)
                self.save(lane, state)
                return self.drive_loop(lane, state)
            if held and record.get("error", {}).get("code") == "reboot_recovery":
                state["held_answer"] = held  # recovery is still pending
            if code in (10, 11):
                self.save(lane, state)
                # The lane is not paused for the review (Finished 2).
                self.review_due(lane, state)
                continue
            if code == 2 and (record.get("stop_state") == "died" and record.get("retry_count", 0) == 0
                              or record.get("stop_state") == "infrastructure_hold"):
                if record.get("error", {}).get("code") == "reboot_recovery":
                    self.waiting(lane, state, code, record, path, stdout)
                    return
                if record["stop_state"] == "infrastructure_hold":
                    time.sleep(INFRASTRUCTURE_PAUSE_S)
                flags = ["--retry"]
                state["flags"] = flags
                self.save(lane, state)
                continue
            if code == 2 and record.get("stop_state") == "exhausted" and not state["continued"]:
                self.continue_lane(lane, state, number)
                continue
            if code == 0:
                self.landing(lane, state, record, entry)
                if state["state"] == "running" and "--rejoin-main" in state.get("flags", []):
                    flags = state["flags"]  # sent back to rejoin main
                    continue
                return
            self.waiting(lane, state, code, record, path, stdout)
            return

    def continue_lane(self, lane, state, spent):
        ledger = Path(state["round_dir"]) / f"round-{spent}" / "ledger.json"
        try:
            # The exhausted round is over; its screens are kept under screens/.
            self.call([sys.executable, self.root / "skills/herdr-ops/scripts/cleanup.py",
                       "--created-file", ledger, "--discard-unfinished"])
        except OSError as exc:
            logging.warning("lane %s exhausted round %s cleanup unavailable: %s", lane, spent, exc)
        current = re.fullmatch(re.escape(lane) + r"-c(\d+)", Path(state["round_dir"]).name)
        number = int(current[1]) + 1 if current else 1
        directory = self.root / "_dev/farm/rounds" / f"{lane}-c{number}"
        while directory.exists():
            number += 1
            directory = directory.with_name(f"{lane}-c{number}")
        state.update(state="running", continued=True, round_dir=str(directory),
                     offset=state["offset"] + spent, flags=[])
        state.pop("inflight", None)
        state.pop("input", None)
        state.pop("resume_kind", None)
        self.save(lane, state)

    def drive(self, lane):
        with lock(self.directory / f"{lane}.lock") as free:
            if not free:
                return
            state = json.loads((self.directory / f"{lane}.json").read_text())
            try:
                self.drive_loop(lane, state)
            except Exception as exc:
                logging.exception("driver stopped")
                # Park first: if this escalation cannot be committed either, a
                # running lane would be respawned by the closing run without end.
                # Dropping the input keeps an answered exhausted item from
                # resuming it again through the legacy fallback.
                state.update(state="waiting", resume_kind=None)
                state.pop("input", None)
                self.save(lane, state)
                self.waiting(lane, state, 2, None, None, dict(code="controller-driver", message=str(exc)))
            finally:
                detach(self.root, "run", *(["--skip", lane] if lane in self.fetch_stops else []))

    def answer_item(self, identity):
        item = next((i for i in V.input_records(self.root) if i.get("id") == identity), None)
        if not item or item.get("type") not in ("ESCALATION", "LANDING"):
            raise ValueError("answer requires an ESCALATION or LANDING item")
        if item.get("status") != "pending":
            # Each item is answered once (docs/specs/supervisor-owns.md item 3).
            raise ValueError(f"{item['type'].lower()} {identity} is already {item.get('status')}")
        if item["type"] == "ESCALATION":
            # Any session the Supervisor identifies answers any escalation,
            # an investigation's tab included (item 3).
            if item.get("session"):
                try:
                    caller_identity()
                except (OSError, ValueError) as exc:
                    raise ValueError(f"escalation {identity}: the Supervisor identifies no session for this caller: {exc}")
        elif not session_matches(item):
            raise ValueError(f"landing {identity} belongs to another session ({item['session']})")
        return item

    def answer(self, identity, words, owner=False, owner_question=None):
        item = self.answer_item(identity)
        if may_start(self.root):
            try:
                # Registered before the answer is recorded; detach below
                # registers the pass before this process ends, so the answer,
                # the pass and the driver follow one another with no gap
                # (docs/specs/supervisor-owns.md item 4). Elsewhere detach
                # starts no pass, so there is nothing to follow.
                rpc(dict(op="controller_self", repository=str(self.root), command="answer"))
            except (OSError, ValueError) as exc:
                logging.warning("controller answer runs unregistered: %s", exc)
        kind = (item.get("evidence") or {}).get("kind") if isinstance(item.get("evidence"), dict) else None
        if owner_question is not None and kind != REVIEW:
            raise ValueError("--owner-question answers only a lane review item")
        if owner_question is not None:
            words = owner_question
        lane = item.get("lane")
        path = self.directory / f"{lane}.json" if lane else None
        state = json.loads(path.read_text()) if path and path.exists() else None
        # Only this item can make it a question: its own exit-12 evidence, or
        # a re-asked answer that resumes one. A later escalation on the same
        # lane can still see the old question record.
        current = bool(state) and state["state"] == "waiting" and state.get("input") == identity
        evidence = item.get("evidence", {})
        if "replacement_pair" in evidence and not owner:
            # The pass acts on this answer itself (row-replacement Finished 7).
            raise ValueError("a replacement question takes only --owner-words")
        question = (evidence.get("exit_code") == 12
                    or current and state.get("resume_kind") == 12)
        question_wait = False
        if question and current:
            history = self.history(state)
            record = history[-1] if history else {}
            question_wait = (record.get("exit_code") == 12 and record.get("stop_state") == "needs_decision"
                             and bool(record.get("question")))
        # The owner's own words answer any question, marked as the owner's;
        # only the session's own text is held to a quotation.
        if item["recipient"] == "session" and question and not owner:
            entry = next((r for r in self.registry() if r["lane"] == lane), None)
            if entry is None:
                raise ValueError("the question's lane is not registered; cannot check its quotation base")
            H.bounded_answer(words, {"cwd": str(Path(entry["worktree"]).expanduser()),
                                     "quotation_base": entry["base_commit"]})
        # Delivered verbatim later: deliver.py accepts only exact quotations or owner words.
        V.atomic_write(self.directory / "answers" / f"{identity}.txt", words)
        if owner:
            V.atomic_write(self.directory / "answers" / f"{identity}.owner", "")
        V.resolve_input(self.root, identity, shared(words))
        if kind in (REVIEW, REVIEW_OWNER) and lane:
            self.review_answered(item, words, owner, owner_question is not None)
        if question_wait and state.get("resume_kind") is None:
            # Recover lanes parked by the older error-envelope path, too.
            state["resume_kind"] = 12
            self.save(lane, state)
        elif (current and state.get("resume_kind") is None
              and evidence.get("exit_code") == 2 and evidence.get("record")
              and evidence.get("stop_state") == "terminal"):
            # Terminal round stops saved before this route had a null kind.
            state["resume_kind"] = "terminal"
            self.save(lane, state)
        detach(self.root)

    def review_answered(self, item, words, owner, ask_owner):
        """Keep a review answer in the lane's record, or hold the lane for the owner (Finished 4, 5)."""
        lane, evidence = item["lane"], item["evidence"]
        when = datetime.now().astimezone().isoformat()
        cycle = evidence.get("cycle")
        if ask_owner:
            if any(e.get("item") == item["id"] for e in read_review_record(
                    review_record_path(self.root, lane), lane).get("owner_questions", [])):
                return
            question = self.escalate(item["rows"][0] if item.get("rows") else "", lane,
                                     [REVIEW_OWNER, cycle, item["id"]], words,
                                     dict(kind=REVIEW_OWNER, cycle=cycle, review=item["id"],
                                          round_dirs=evidence.get("round_dirs", [])), recipient="owner")
            self.record_judgment(lane, dict(item=item["id"], cycle=cycle, question=words,
                                            owner_item=question["id"], recorded_at=when), "owner_questions")
            return
        if any(e.get("item") == item["id"] for e in read_review_record(
                review_record_path(self.root, lane), lane).get("judgments", [])):
            return
        self.record_judgment(lane, dict(item=item["id"], cycle=cycle, by="owner" if owner else "session", judgment=words, recorded_at=when))

    def wait(self):
        # Each wait is a backup attempt in the same delivery ledger as hooks.
        # It neither consumes another session's notices nor confirms stdout.
        # A Supervisor down or refusing makes the backup unusable; that is
        # recorded as the hook records it (item 11) before the error escapes.
        def call(request):
            try:
                return request()
            except (OSError, ValueError) as error:
                try:
                    submit(dict(op="backup_unavailable", reason=f"controller wait: {error}"))
                except (OSError, ValueError):
                    pass
                raise
        call(caller_identity)  # Refuse before waiting when there is no live binding.
        while True:
            result = call(lambda: rpc(dict(op="backup", repository=str(self.root),
                                           event_id=uuid.uuid4().hex, fresh=True)))
            if result.get("unidentified"):
                raise ValueError(f"wait has no identified session: {result['unidentified']}")
            if result.get("text"):
                print(result["text"], flush=True)
                call(lambda: rpc(dict(op="printed", attempt=result["attempt"])))
                return
            time.sleep(1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plan", "wait"):
        sub.add_parser(name)
    run = sub.add_parser("run")
    run.add_argument("--skip", action="append", default=[], metavar="LANE",
                     help=argparse.SUPPRESS)
    # investigate.py adopt: the admitted row and the investigation's worktree
    # its lane opens from (docs/specs/branch-lanes.md item 4).
    run.add_argument("--adopted-row", help=argparse.SUPPRESS)
    run.add_argument("--adopted-worktree", help=argparse.SUPPRESS)
    sub.add_parser("drive").add_argument("lane")
    answer = sub.add_parser("answer")
    answer.add_argument("--id", required=True)
    words = answer.add_mutually_exclusive_group(required=True)
    words.add_argument("--text")
    words.add_argument("--owner-words", help="the owner's own words, verbatim; sent marked as the owner's")
    words.add_argument("--owner-question", help="a lane review's question for the owner; holds the lane until answered")
    args = parser.parse_args(argv)
    if args.command == "drive" and not LANE.fullmatch(args.lane):
        parser.error("invalid lane name")
    if args.command == "run" and not all(LANE.fullmatch(lane) for lane in args.skip):
        parser.error("invalid lane name")
    try:
        root = main_root(Path.cwd())
        if args.command in ("run", "drive") and not may_start(root):
            print(f"controller: {not_home(root)}", file=sys.stderr)
            return 2
        controller = Controller(root)
        if args.command == "plan":
            tree = Path(V.git(Path.cwd(), "rev-parse", "--show-toplevel").stdout.decode().strip())
            print(json.dumps(controller.plan(tree), ensure_ascii=False))
            return 0
        if args.command == "answer":
            # Reject a foreign item before even creating a command log.
            controller.answer_item(args.id)
        logging.basicConfig(filename=os.environ.pop("FARM_CONTROLLER_LOG", None) or log_path(root, args.command),
                            level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(message)s")
        if args.command == "answer":
            if args.owner_question is not None:
                controller.answer(args.id, None, owner_question=args.owner_question)
            else:
                controller.answer(args.id, args.owner_words if args.text is None else args.text,
                                  owner=args.text is None)
        elif args.command == "drive":
            controller.drive(args.lane)
        elif args.command == "run":
            adopted = (dict(row=args.adopted_row, worktree=args.adopted_worktree)
                       if args.adopted_row and args.adopted_worktree else None)
            controller.run(args.skip, adopted)
        else:
            getattr(controller, args.command)()
        return 0
    except (V.V3Error, OSError, ValueError, KeyError) as exc:
        logging.exception("controller failed")
        print(f"controller: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
