#!/usr/bin/env python3
"""Validate a sweep worker's return against the typed contract.

Why this exists (harvested from langchain-ai/open_deep_research @9fe9713):
that donor compiles its researcher subgraph with an explicit output schema
(`output=ResearcherOutputState`, state.py:92-96), so a worker's raw transcript is
dropped by the RUNTIME ── a disobedient worker cannot leak it upward. This loop
had the same invariant written as prose in reference/night-run.md ("at most 50
lines, never return raw content upward"), i.e. enforced by the worker's
obedience. An invariant a worker can violate by ignoring an instruction is not
enforced; the same donor shows what that costs (its compression prompt repeats
"do not summarize" four separate times because the model kept doing it anyway).

So the contract moves from instruction to artifact: the worker WRITES a report
file, and this validates it. A malformed report is REJECTED with a typed reason,
never truncated or partially accepted ── the same donor launders a failed unit
into evidence by returning the literal string "Error synthesizing research
report: Maximum retries exceeded" as findings (deep_researcher.py:583), which is
exactly the confusion to avoid: a failed worker must not look like a thin one.

Contract:
    {"surface": "papers|hf|github|web",
     "cycle": <int>,
     "changed": [{"node": "<vault-relative path, no .md>", "line": "<one line>"}],
     "open_questions": ["<one line>", ...],
     "unavailable": [{"query": "<q>", "reason": "<why>"}]}

Checks (each is the prose rule made mechanical):
  - entry count caps           <- "at most 50 lines"
  - per-line char cap          <- "ONE line each" (blocks raw content smuggled
                                   into a field that is nominally one line)
  - total payload cap          <- "never return raw content upward"
  - every changed node EXISTS  <- the report is checkable against the vault,
                                  not merely self-consistent

Usage: worker_report.py --vault PATH --report FILE
Exit 0 = accepted, 1 = rejected (reasons on stdout as JSON).
"""
import os, sys, json, argparse

MAX_ENTRIES = 50          # reference/night-run.md worker contract
MAX_LINE_CHARS = 300      # a "one line" summary; anything longer is raw content
MAX_TOTAL_CHARS = 20000   # hard ceiling on what may cross the boundary at all
SURFACES = ("papers", "hf", "github", "web")


def validate(vault, report):
    """Return (ok: bool, reasons: list[str]). Reject, never repair."""
    r = []
    if not isinstance(report, dict):
        return False, ["report is not a JSON object"]

    surface = report.get("surface")
    if surface not in SURFACES:
        r.append(f"surface must be one of {SURFACES}, got {surface!r}")
    if not isinstance(report.get("cycle"), int):
        r.append("cycle must be an integer")

    changed = report.get("changed", [])
    questions = report.get("open_questions", [])
    unavailable = report.get("unavailable", [])
    for name, val in (("changed", changed), ("open_questions", questions),
                      ("unavailable", unavailable)):
        if not isinstance(val, list):
            r.append(f"{name} must be a list")
            return False, r

    total = len(changed) + len(questions) + len(unavailable)
    if total > MAX_ENTRIES:
        r.append(f"{total} entries exceeds the {MAX_ENTRIES}-entry contract")

    # Unknown top-level keys are a rejection, not a warning: a worker inventing a
    # field is how raw content re-enters through a side door.
    extra = set(report) - {"surface", "cycle", "changed", "open_questions", "unavailable"}
    if extra:
        r.append(f"unknown fields not in the contract: {sorted(extra)}")

    for i, c in enumerate(changed):
        if not isinstance(c, dict) or "node" not in c or "line" not in c:
            r.append(f"changed[{i}] must be {{node, line}}")
            continue
        line = str(c["line"])
        if len(line) > MAX_LINE_CHARS:
            r.append(f"changed[{i}].line is {len(line)} chars (cap {MAX_LINE_CHARS}) "
                     f"── that is raw content, not a one-line summary")
        if "\n" in line:
            r.append(f"changed[{i}].line contains a newline; it must be ONE line")
        # checkable against the vault: a claimed change must name a real node
        node = str(c["node"]).strip()
        if not any(os.path.isfile(os.path.join(vault, node + ext)) for ext in (".md", "")):
            r.append(f"changed[{i}].node {node!r} does not exist in the vault")

    for i, q in enumerate(questions):
        if not isinstance(q, str) or len(q) > MAX_LINE_CHARS or "\n" in q:
            r.append(f"open_questions[{i}] must be a single line under {MAX_LINE_CHARS} chars")

    for i, u in enumerate(unavailable):
        if not isinstance(u, dict) or "query" not in u or "reason" not in u:
            r.append(f"unavailable[{i}] must be {{query, reason}}")

    size = len(json.dumps(report, ensure_ascii=False))
    if size > MAX_TOTAL_CHARS:
        r.append(f"report is {size} chars (cap {MAX_TOTAL_CHARS}) ── raw content "
                 f"belongs in the vault raw/ layer, referenced, never returned upward")

    return (not r), r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--report", required=True)
    a = ap.parse_args()
    try:
        report = json.load(open(a.report, encoding="utf-8"))
    except (ValueError, OSError) as e:
        print(json.dumps({"accepted": False, "reasons": [f"unreadable report: {e}"]},
                         ensure_ascii=False, indent=2))
        return 1
    ok, reasons = validate(a.vault, report)
    print(json.dumps({"accepted": ok, "reasons": reasons, "report": a.report},
                     ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
