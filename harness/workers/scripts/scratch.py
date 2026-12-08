#!/usr/bin/env python3
"""Remove the scratch herdr-ops runs leave behind, and keep their records.

Two ways a run's scratch goes (d-ah-20261013-205244):

- `lane --lane <name> --repo <repository>`: a run tied to a farm lane keeps
  its scratch until the lane closes. close_lane.py runs this when it closes the
  lane, landed or abandoned: every herdr worker tab still open in a run tied to
  the lane is closed, then that run's scratch is removed. spawn.py ties a run
  to a lane (`entry.lane`) and lists its ledger in the repository's git
  directory under `herdr-ops/lane-runs/<lane>.txt`, which is where this looks.
  An unanswered question no longer keeps a closed lane's run: it is named
  under `closed_with_lane`, and the run's records stay.
  A run whose recorded workspace herdr no longer has (`workspace_not_found`
  to `tab list --workspace`) has no open worker tab: its scratch is removed
  and it is not kept. Any other herdr failure keeps the run and names it.
  With `--check-only`, report working worker tabs without closing or removing anything.
- `sweep`: a run tied to no lane is removed SWEEP_AGE_S after its report was
  read, which is when cleanup.py stamped `cleaned_at` on its ledger: the
  delegating agent closes a run's tabs once it has read the reports.
  cleanup.py runs the sweep itself after closing a run under the runs root.
  The sweep also retries lane runs: a run tied only to lanes whose registry
  rows are closed, whose scratch close_lane.py kept (herdr unreachable, a live
  worker or an open question at close time), is cleaned once it is no longer
  live and has no open question: its idle worker tabs are closed, then its
  scratch is removed, with `lane`'s keep rules for records. Such runs are
  found under the runs root and in the lane indexes of each repository given
  (`--repo`; cleanup.py passes the repositories of the run it closed). A run tied to a lane still open, or to a
  lane the registry does not list, is never touched by the sweep.

Scratch is everything under the run directory that is not a record, plus each
path a worker declared, one per line, in `<report>.scratch`, when that path
lies inside a temporary directory (/tmp or the system's). Records are kept in
every case: the run directory's own files (ledger, events, trace, wait state,
answers, locks) and each attempt's report, status and trace files. A run with a live
worker is never touched by either way, nor is a run with an open question by
the sweep; anything this cannot read about a run counts as a reason to keep it.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common as C  # noqa: E402
import _run_state as R  # noqa: E402
import _worktree as W  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser  # noqa: E402

VERB = "scratch"
SWEEP_AGE_S = 7 * 24 * 3600
LANE_INDEX = Path("herdr-ops") / "lane-runs"
LIST_TIMEOUT_S = 15
CLOSE_TIMEOUT_S = 30


# ---------------------------------------------------------------- lane index


def lane_index(repo: str | Path, lane: str) -> Path:
    return W.common_dir(repo) / LANE_INDEX / f"{lane}.txt"


def record_lane_run(lane: dict, ledger_path: str) -> None:
    """List the ledger under its lane, once; spawn.py calls this before any tab exists."""
    index = lane_index(lane["repo"], lane["name"])
    ledger_path = os.path.abspath(ledger_path)
    listed = index.read_text(encoding="utf-8").splitlines() if index.is_file() else []
    if ledger_path not in listed:
        index.parent.mkdir(parents=True, exist_ok=True)
        with index.open("a", encoding="utf-8") as fh:
            fh.write(ledger_path + "\n")


def lane_ledgers(repo: Path, lane: str) -> list[str]:
    index = lane_index(repo, lane)
    if not index.is_file():
        return []
    return list(dict.fromkeys(line for line in index.read_text(encoding="utf-8").splitlines() if line.strip()))


def lanes_of(ledger: dict) -> list[dict]:
    return [e["lane"] for e in ledger.get("created", []) if isinstance(e.get("lane"), dict)]


# ---------------------------------------------------------------- what is kept


def records(ledger: dict) -> set[str]:
    kept = set()
    for entry in ledger.get("created", []):
        report = entry.get("report")
        if report:
            for path in (report, entry.get("status_file") or C.status_path(report), report + ".scratch", report + ".identity.json", report + ".ready.json", report + ".final.json", report + ".settled.json",
                         str(Path(report).parent / "trace.jsonl")):
                kept.add(os.path.realpath(path))
    return kept


def open_question(run_dir: Path, ledger: dict) -> str | None:
    """Why the run has a question nobody has answered, or None."""
    state, _ = R.snapshot(run_dir, ledger["run_id"], reconcile_answers=False)
    for entry in ledger.get("created", []):
        if not entry.get("report"):
            continue
        aid = R.attempt(entry)
        worker = state["workers"].setdefault(aid, {})
        status_file = entry.get("status_file") or C.status_path(entry["report"])
        # Read beyond the saved cursor even for a terminal/cleaned worker:
        # a report or a later activity line never answers a question. A
        # round worker's `blocked:` line is none (docs/specs/worker-alive.md
        # item 6).
        asking = ("needs-decision",) if entry.get("role") in ("writer", "reviewer") else C.WAKE_KINDS
        for position, line in R.status_lines(status_file, worker):
            if C.status_kind(line) in asking:
                key = R.status_key(position, line)
                state["open_questions"][f"{aid}:{key}"] = {"event_id": f"{aid}:status:{position}"}
    R.close_answered_questions(run_dir, state)
    return f"open question {sorted(state['open_questions'])[0]}" if state["open_questions"] else None


def temp_roots() -> set[str]:
    return {os.path.realpath(p) for p in ("/tmp", tempfile.gettempdir())}


def declared(ledger: dict) -> list[Path]:
    """Paths workers declared as scratch, each strictly inside a temporary directory."""
    roots = temp_roots()
    paths = []
    for entry in ledger.get("created", []):
        report = entry.get("report")
        if not report or not os.path.isfile(report + ".scratch"):
            continue
        with open(report + ".scratch", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                given = line.strip()
                if not given or not os.path.isabs(given):
                    continue
                given = os.path.normpath(given)
                # The parent is resolved, the name is not: a declared symlink
                # is removed itself, never what it points at.
                path = Path(os.path.realpath(os.path.dirname(given))) / os.path.basename(given)
                if any(str(path).startswith(root + os.sep) for root in roots):
                    paths.append(path)
    return paths


def remove(path: Path, removed: list[str], failed: list[str]) -> None:
    try:
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        else:
            return
        removed.append(str(path))
    except OSError as exc:
        failed.append(f"{path}: {exc}")


def remove_scratch(ledger_path: str, ledger: dict) -> dict:
    run_dir = Path(os.path.realpath(R.run_dir(ledger_path)))
    kept = records(ledger)
    removed: list[str] = []
    failed: list[str] = []

    def prune(directory: Path, top: bool) -> None:
        for child in sorted(directory.iterdir()):
            if top and child.is_file() and not child.is_symlink():
                continue  # the run's own records
            if str(child) in kept:
                continue
            if child.is_dir() and not child.is_symlink() and any(k.startswith(str(child) + os.sep) for k in kept):
                prune(child, False)
                continue
            remove(child, removed, failed)

    prune(run_dir, True)
    for path in declared(ledger):
        remove(path, removed, failed)
    return {"removed": removed, "failed": failed}


# ---------------------------------------------------------------- herdr tabs


class Tabs:
    """Open tabs and their worker status per workspace."""

    def __init__(self):
        self.live: dict[str | None, dict[str, dict]] = {}

    def of(self, workspace: str | None, fresh: bool = False) -> dict[str, dict]:
        if fresh or workspace not in self.live:
            argv = ["tab", "list"] + (["--workspace", workspace] if workspace else [])
            call = C.run_herdr(argv, LIST_TIMEOUT_S)
            if call["exit"] != 0 and C.error_code(call) == "workspace_not_found":
                # A closed workspace took its tabs with it, as cleanup.py counts it.
                self.live[workspace] = {}
                return self.live[workspace]
            if call["exit"] != 0:
                raise OSError(f"herdr tab list failed: code={C.error_code(call)}")
            tabs = (call["json"].get("result") or {}).get("tabs") or []
            self.live[workspace] = {str(t["tab_id"]): t for t in tabs}
        return self.live[workspace]


def run_tabs(ledger: dict) -> list[str]:
    return list(dict.fromkeys(str(e["tab_id"]) for e in ledger.get("created", []) if e.get("tab_id")))


def close_tabs(ledger: dict, tabs: Tabs) -> tuple[list[str], str | None]:
    """Close the run's open worker tabs; the tabs closed, and why the run is still live."""
    workspace = ledger.get("workspace")
    listed = tabs.of(workspace, fresh=True)
    open_tabs = [t for t in run_tabs(ledger) if t in listed]
    # Decide for the whole run before closing even an idle sibling's tab.
    for tab_id in open_tabs:
        status = listed[tab_id].get("agent_status")
        if status not in ("idle", "done"):
            return [], f"worker tab {tab_id} is {status or 'unknown'}"
    if os.environ.get("HERDR_TAB_ID") in open_tabs:
        return [], f"tab {os.environ['HERDR_TAB_ID']} is the caller's own"
    from cleanup import owned_tab
    for entry in ledger.get("created", []):
        if entry.get("tab_id") in open_tabs and not owned_tab(entry, listed[entry["tab_id"]]):
            return [], f"worker tab {entry['tab_id']} ownership unconfirmed"
    closed = []
    for tab_id in open_tabs:
        call = C.run_herdr(["tab", "close", tab_id], CLOSE_TIMEOUT_S)
        if call["exit"] == 0 and (call["json"].get("result") or {}).get("type") == "ok":
            closed.append(tab_id)
    if open_tabs:
        leftover = [t for t in open_tabs if t in tabs.of(workspace, fresh=True)]
        if leftover:
            return closed, f"worker tab(s) still open: {', '.join(leftover)}"
    return closed, None


# ---------------------------------------------------------------- the two ways


def finish(ledger_path: str, ledger: dict, result: dict) -> str | None:
    """Remove the run's scratch and stamp the ledger; a failure as a reason to report."""
    outcome = remove_scratch(ledger_path, ledger)
    result["removed"] = len(outcome["removed"])
    if outcome["failed"]:
        return "removal failed: " + "; ".join(outcome["failed"])
    with R.lock(R.run_dir(ledger_path) / "ledger.lock"):
        current = C.load_ledger(ledger_path) or ledger
        current.setdefault("cleaned_at", C.now_iso())
        current["scratch_removed_at"] = C.now_iso()
        C.write_ledger(ledger_path, current)
    return None


def settle(ledger_path: str, live, done: list[dict], kept: list[dict], questions: bool = True) -> None:
    """Keep the run for an open question or a live worker, else remove its scratch.

    `live(ledger, entry)` names a live worker, or None; anything unreadable is a
    reason to keep the run. A closing lane passes `questions=False`: nobody can
    answer its questions once it is closed, so they are named on the entry and no
    longer keep the scratch (f-ah-20261020-182048, f-ah-20261025-174022).
    """
    entry = {"run": str(R.run_dir(ledger_path))}
    try:
        ledger = C.load_ledger(ledger_path)
        question = open_question(R.run_dir(ledger_path), ledger)
        if question and not questions:
            entry["closed_with_lane"] = question
            question = None
        reason = question or live(ledger, entry)
        if reason is None:
            reason = finish(ledger_path, ledger, entry)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        reason = f"unreadable: {exc}"
    (kept if reason else done).append({**entry, **({"reason": reason} if reason else {})})


def closer(tabs: Tabs):
    """The liveness check of a closed lane's run: close its idle tabs, name any still live."""
    def close(ledger: dict, entry: dict) -> str | None:
        entry["closed"], reason = close_tabs(ledger, tabs)
        return reason
    return close


def close_lane_runs(repo: Path, lane: str, check_only: bool = False) -> dict:
    tabs = Tabs()
    cleaned: list[dict] = []
    kept: list[dict] = []
    close = closer(tabs)

    for ledger_path in lane_ledgers(repo, lane):
        try:
            ledger = C.load_ledger(ledger_path)
        except (OSError, ValueError) as exc:
            if check_only:
                kept.append({"run": str(R.run_dir(ledger_path)), "reason": f"unreadable: {exc}"})
                continue
            ledger = {}
        # A ledger gone, or listed for another repository's lane of that name,
        # is not this lane's; an unreadable one is kept and named by settle.
        if ledger is None or ledger and not any(
                t.get("name") == lane and t.get("repo") == str(repo) for t in lanes_of(ledger)):
            continue
        if check_only:
            # Do not settle the run: questions must not hide working tabs,
            # and neither an idle sibling nor its scratch may be removed.
            run = str(R.run_dir(ledger_path))
            try:
                listed = tabs.of(ledger.get("workspace"))
                kept.extend({"run": run, "reason": f"worker tab {tab_id} is working"}
                            for tab_id in run_tabs(ledger)
                            if listed.get(tab_id, {}).get("agent_status") == "working")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                kept.append({"run": run, "reason": f"unreadable: {exc}"})
            continue
        settle(ledger_path, close, cleaned, kept, questions=False)
    return {"lane": lane, "repo": str(repo), "cleaned": cleaned, "kept": kept}


def run_ledger(run_dir: Path) -> str | None:
    owner = R.read_json(run_dir / "run-owner.json")
    if isinstance(owner, dict) and owner.get("created_file"):
        return owner["created_file"]
    path = run_dir / "ledger.json"
    return str(path) if path.is_file() else None


def age_s(stamp: str, now: _dt.datetime) -> float:
    return (now - _dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))).total_seconds()


def lanes_closed(lanes: list[dict], registries: dict[str, list[dict]]) -> bool:
    """Whether every lane is listed in its repository's registry and closed there.

    A lane with any open row, or with no row, is not closed; a registry that
    cannot be read raises, so the run is kept and named.
    """
    for lane in lanes:
        repo = str(lane["repo"])
        if repo not in registries:
            if not W.is_farm(Path(repo)):
                raise ValueError(f"{repo}: no lane records at {W.FARM_REGISTRY}")
            registries[repo] = W.lane_rows(Path(repo))
        rows = [r for r in registries[repo] if r.get("lane") == lane["name"]]
        if not rows or not all(r.get("closed_at") for r in rows):
            return False
    return True


def indexed_ledgers(repos, kept: list[dict]) -> list[str]:
    """Every ledger listed in the lane indexes of these repositories; an unreadable index is named in `kept`."""
    found: list[str] = []
    for repo in dict.fromkeys(str(r) for r in repos):
        try:
            index = W.common_dir(repo) / LANE_INDEX
        except (W.WorktreeError, OSError) as exc:
            kept.append({"run": repo, "reason": f"unreadable: {exc}"})
            continue
        if index.is_dir():
            for path in sorted(index.glob("*.txt")):
                try:
                    found.extend(line for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
                except (OSError, ValueError) as exc:
                    kept.append({"run": str(path), "reason": f"unreadable: {exc}"})
    return found


def sweep(root: str | Path, now: _dt.datetime | None = None, repos=()) -> dict:
    now = now or _dt.datetime.now(_dt.timezone.utc)
    tabs = Tabs()
    swept: list[dict] = []
    kept: list[dict] = []
    registries: dict[str, list[dict]] = {}
    close = closer(tabs)

    def live(ledger: dict, entry: dict) -> str | None:
        found = [t for t in run_tabs(ledger) if t in tabs.of(ledger.get("workspace"))]
        return f"worker tab(s) still open: {', '.join(found)}" if found else None

    root = Path(root)
    candidates: list[tuple[Path, str | None, bool]] = []
    if root.is_dir():
        candidates += [(p, None, True) for p in sorted(root.iterdir()) if p.is_dir() and not p.is_symlink()]
    candidates += [(R.run_dir(path), path, False) for path in indexed_ledgers(repos, kept)]
    seen: set[str] = set()
    for run_dir, ledger_path, under_root in candidates:
        try:
            ledger_path = ledger_path or run_ledger(run_dir)
            if ledger_path is None or os.path.realpath(ledger_path) in seen:
                continue
            seen.add(os.path.realpath(ledger_path))
            ledger = C.load_ledger(ledger_path)
            if not R.is_ledger(ledger) or ledger.get("scratch_removed_at"):
                continue
            lanes = lanes_of(ledger)
            if lanes:
                # A closed lane's kept run is retried at any age; an open question still keeps it.
                if lanes_closed(lanes, registries):
                    settle(ledger_path, close, swept, kept)
                continue
            if under_root and ledger.get("cleaned_at") and age_s(ledger["cleaned_at"], now) >= SWEEP_AGE_S:
                settle(ledger_path, live, swept, kept)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            kept.append({"run": str(run_dir), "reason": f"unreadable: {exc}"})
    return {"swept": swept, "kept": kept}


def main(argv: list[str] | None = None) -> None:
    parser = OneLineParser(prog="scratch.py", description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    lane = sub.add_parser("lane", help="close a closed lane's runs: their worker tabs, then their scratch")
    lane.add_argument("--lane", required=True)
    lane.add_argument("--repo", required=True)
    lane.add_argument("--check-only", action="store_true",
                      help="report working worker tabs without closing tabs or removing scratch")
    sweep_cmd = sub.add_parser("sweep", help=(f"remove runs tied to no lane {SWEEP_AGE_S // 86400} days after "
                                              "cleanup, and retry closed lanes' kept runs"))
    sweep_cmd.add_argument("--repo", action="append", default=[],
                           help="also retry the closed lanes' runs listed in this repository's lane indexes")
    args = parser.parse_args(argv)
    if args.mode == "sweep":
        C.require_herdr_env()
        result = sweep(C.runs_root(), repos=args.repo)
    else:
        if args.check_only:
            # Even tab-list tracing must leave the inspected runs untouched.
            os.environ.pop("HERDR_OPS_TRACE", None)
            C.set_trace_path()
        try:
            repo = W.main_root(Path(args.repo).resolve())
        except W.WorktreeError as exc:
            C.emit_error(VERB, "git_failed", str(exc), exit_code=2)
        result = close_lane_runs(repo, args.lane, check_only=args.check_only)
        if args.check_only:
            # The bounded emitters can write overflow details and truncate
            # tab lists. This read-only check must return every working tab.
            print(json.dumps({"id": f"herdr-ops:{VERB}", "result": result}, ensure_ascii=False))
            raise SystemExit(1 if result["kept"] else 0)
    if args.mode == "lane" and result["kept"]:
        C.emit_error(VERB, "runs_kept", json.dumps(result["kept"], ensure_ascii=False), extra=result)
    C.emit_result(VERB, result)


if __name__ == "__main__":
    main()
