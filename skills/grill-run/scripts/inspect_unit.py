#!/usr/bin/env python3
"""Derive exactly one grill-run unit state; never persist a unit status."""
from __future__ import annotations

from dataclasses import dataclass
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]  # the harness checkout, as run.py finds it


def _check_todo():
    """scripts/check_todo.py of this checkout, whose lane rule judges `lane:`
    entries (d-ah-20261011-135836); imported by path, never copied."""
    if "check_todo" not in sys.modules:
        spec = importlib.util.spec_from_file_location("check_todo", ROOT / "scripts/check_todo.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules["check_todo"] = module
        spec.loader.exec_module(module)
    return sys.modules["check_todo"]


class _Lanes:
    """check_todo's lane rule, built only once a lane entry is met: a queue
    without lane entries runs no git. `lanes` is anything with unmet(name);
    without one, the repository holding `directory` is judged."""

    def __init__(self, lanes=None, directory=None):
        self.lanes = lanes
        self.directory = directory

    def name(self, entry):
        return _check_todo().lane_name(entry) if entry.startswith("lane:") else None

    def met(self, entry):
        if self.lanes is None:
            self.lanes = _check_todo().Lanes(Path.cwd() if self.directory is None else self.directory)
        return self.lanes.unmet(self.name(entry)) is None


def _queue_directory(frame):
    """The directory of the queue the caller read its rows from. run.py's
    Runner.inspect passes no lanes, and its `self.queue` names the --repo
    worktree's queue, not this checkout's; a caller holding no queue is
    judged in the current directory, run.py's --repo default."""
    queue = getattr(frame.f_locals.get("self"), "queue", None)
    return Path(queue).parent if isinstance(queue, (str, Path)) else None


EXITS = {"BUSY": 20, "WAITING_OWNER": 21, "BLOCKED": 22,
         "READY_TO_LAND": 0, "RUNNABLE": 23, "NEEDS_SEATS": 24}
SEATS = ("subject", "verifier", "contract", "composition", "naked-agent", "chatgpt-app")


@dataclass(frozen=True)
class Inspection:
    state: str
    row: str | None = None
    reason: str = ""
    questions: tuple = ()
    blocked: tuple = ()

    @property
    def exit_code(self):
        return EXITS[self.state]

    def as_dict(self):
        return dict(state=self.state, row=self.row, reason=self.reason,
                    questions=list(self.questions), blocked=list(self.blocked), exit_code=self.exit_code)


def structural_problems(rows):
    by_id = {r["id"]: r for r in rows}
    problems = {}
    lanes = _Lanes()
    def visit(key, trail):
        if key in trail:
            return "dependency cycle: " + " -> ".join((*trail, key))
        if key not in by_id:
            return "unknown dependency: " + key
        for dep in by_id[key].get("depends_on", []):
            if lanes.name(dep) is not None:
                continue  # a lane waits until it is met; it is never structural
            problem = visit(dep, (*trail, key))
            if problem:
                return problem
        return None
    for row in rows:
        if row["status"] == "open":
            problem = visit(row["id"], ())
            if problem:
                problems[row["id"]] = problem
    return problems


def ranked_operable(rows, unit, live_rows=(), lanes=None):
    by_id = {r["id"]: r for r in rows}
    lanes = lanes if isinstance(lanes, _Lanes) else _Lanes(lanes)
    def met(dep):
        if lanes.name(dep) is not None:
            return lanes.met(dep)
        return by_id.get(dep, {}).get("status") == "done"
    ranks = {r["id"]: r["p"] for r in rows}
    # Fixed point propagates priority through transitive prerequisites, even a cycle.
    changed = True
    while changed:
        changed = False
        for row in rows:
            if row["status"] == "done":
                continue
            for dep in row.get("depends_on", []):
                if dep in ranks and ranks[dep] > ranks[row["id"]]:
                    ranks[dep] = ranks[row["id"]]
                    changed = True
    return sorted((r for r in rows if r.get("decision") == unit and r["status"] == "open"
                   and r["id"] not in live_rows and all(met(d) for d in r.get("depends_on", []))),
                  key=lambda r: (ranks[r["id"]], r["id"]))


def inspect_unit(rows, unit, *, busy=False, live_rows=(), first_pass=0,
                 final_head=None, head=None, sweep_active=False, seats_stopped=False,
                 no_seats=False, acceptance_ok=False, merge_ok=False, lanes=None):
    """Table 5, in order. Readiness inputs must be fresh checks on this head.
    `lanes` judges `lane:<name>` entries (check_todo.Lanes or alike); without
    it they are judged in the repository holding the caller's queue."""
    if lanes is None:
        lanes = _Lanes(directory=_queue_directory(sys._getframe(1)))
    selected = [r for r in rows if r.get("decision") == unit]
    questions = tuple((r["id"], r.get("reason", "")) for r in selected if r["status"] == "waiting_owner")
    problems = structural_problems(rows)
    blocked = tuple((r["id"], r.get("reason") or problems.get(r["id"], ""))
                    for r in selected if r["status"] == "blocked" or r["id"] in problems)
    def result(state, row=None, reason=""):
        return Inspection(state, row, reason, questions, blocked)
    if busy:
        return result("BUSY")
    operable = ranked_operable(rows, unit, live_rows, lanes)
    if operable:
        return result("RUNNABLE", operable[0]["id"])
    all_done = bool(selected) and all(r["status"] == "done" for r in selected)
    due = first_pass < len(SEATS) or (all_done and (sweep_active or final_head != head))
    if selected and not blocked and due and not seats_stopped and not no_seats:
        return result("NEEDS_SEATS")
    if questions:
        return result("WAITING_OWNER")
    if blocked or any(r["status"] == "open" for r in selected):
        return result("BLOCKED", reason="open dependencies cannot move" if not blocked else "structural block")
    if all_done and (no_seats or final_head == head) and acceptance_ok and merge_ok:
        return result("READY_TO_LAND")
    return result("BLOCKED", reason="inspect_unit gap: readiness conditions are not satisfied")


if __name__ == "__main__":
    from run import main
    raise SystemExit(main(inspect_only=True))
