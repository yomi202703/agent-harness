#!/usr/bin/env python3
"""Derive exactly one grill-run unit state; never persist a unit status."""
from __future__ import annotations

from dataclasses import dataclass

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
    def visit(key, trail):
        if key in trail:
            return "dependency cycle: " + " -> ".join((*trail, key))
        if key not in by_id:
            return "unknown dependency: " + key
        for dep in by_id[key].get("depends_on", []):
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


def ranked_operable(rows, unit, live_rows=()):
    by_id = {r["id"]: r for r in rows}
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
                   and r["id"] not in live_rows and all(
                       by_id.get(d, {}).get("status") == "done" for d in r.get("depends_on", []))),
                  key=lambda r: (ranks[r["id"]], r["id"]))


def inspect_unit(rows, unit, *, busy=False, live_rows=(), first_pass=0,
                 final_head=None, head=None, sweep_active=False, seats_stopped=False,
                 no_seats=False, acceptance_ok=False, merge_ok=False):
    """Table 5, in order. Readiness inputs must be fresh checks on this head."""
    selected = [r for r in rows if r.get("decision") == unit]
    questions = tuple((r["id"], r.get("reason", "")) for r in selected if r["status"] == "waiting_owner")
    problems = structural_problems(rows)
    blocked = tuple((r["id"], r.get("reason") or problems.get(r["id"], ""))
                    for r in selected if r["status"] == "blocked" or r["id"] in problems)
    def result(state, row=None, reason=""):
        return Inspection(state, row, reason, questions, blocked)
    if busy:
        return result("BUSY")
    operable = ranked_operable(rows, unit, live_rows)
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
