#!/usr/bin/env python3
"""Thin CLI over the three accepted blind-sweep primitives. No logic of its own.

Every subcommand parses arguments, loads JSON files, and calls exactly one
primitive; every refusal comes from the primitives, not from here. This exists
so a rika-chan run and its read-only researcher lanes can exchange evidence as
files, and so the whole lifecycle is drivable from a shell. It deliberately
holds no state machine: the quarantined monolithic helper is not reconstructed.

    init       ROOT RUN_ID TARGET          create the run and freeze the snapshot
    inventory  ROOT RUN_ID                 print the frozen file inventory
    catalog    ROOT RUN_ID entries.json plan.json
    report     ROOT RUN_ID LANE report.json     (claimed_files/catalog_hash/findings/
                                                 stale_assessments/failed_files)
    coverage   ROOT RUN_ID                 print the four-way disclosure
    synthesize ROOT RUN_ID classes.json
    zero-check ROOT RUN_ID CLASS_ID check.json  (query/scanned/remaining)
    vacuous-check ROOT RUN_ID
    close      ROOT RUN_ID resolutions.json
    status     ROOT RUN_ID                 local class statuses (never the global verdict)
    recheck    ROOT RUN_ID prior_paths.json
    finalize   ROOT RUN_ID                 the only producer of the global verdict
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import class_closure  # noqa: E402
import observation_dag  # noqa: E402
from evidence_state import RunState  # noqa: E402


def _j(path: str):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _out(obj) -> int:
    print(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, extra in [
        ("init", ["target"]), ("inventory", []), ("catalog", ["entries", "plan"]),
        ("report", ["lane", "report"]), ("coverage", []), ("synthesize", ["classes"]),
        ("zero-check", ["class_id", "check"]), ("vacuous-check", []),
        ("close", ["resolutions"]), ("status", []), ("recheck", ["prior_paths"]),
        ("finalize", []),
    ]:
        p = sub.add_parser(name)
        p.add_argument("root")
        p.add_argument("run_id")
        for a in extra:
            p.add_argument(a)
    a = ap.parse_args()

    if a.cmd == "init":
        run = RunState.create(Path(a.root), a.run_id, Path(a.target))
        try:
            return _out({"run_id": a.run_id,
                         "manifest_hash": run.manifest()["manifest_hash"],
                         "files": len(observation_dag.inventory_files(run))})
        finally:
            run.release()

    with RunState.open(Path(a.root), a.run_id) as run:
        if a.cmd == "inventory":
            return _out(observation_dag.inventory_files(run))
        if a.cmd == "catalog":
            h = observation_dag.record_catalog(run, _j(a.entries), _j(a.plan))
            return _out({"catalog_hash": h})
        if a.cmd == "report":
            r = _j(a.report)
            observation_dag.record_report(
                run, a.lane, r["claimed_files"], r["catalog_hash"],
                r.get("findings", []), r["stale_assessments"],
                r.get("failed_files"))
            return _out({"recorded": a.lane})
        if a.cmd == "coverage":
            return _out(observation_dag.coverage(run))
        if a.cmd == "synthesize":
            observation_dag.record_synthesis(run, _j(a.classes))
            return _out({"recorded": "synthesis"})
        if a.cmd == "zero-check":
            c = _j(a.check)
            class_closure.record_zero_check(
                run, a.class_id, c["query"], c["scanned"], c.get("remaining", []))
            return _out({"recorded": f"zero_check:{a.class_id}"})
        if a.cmd == "vacuous-check":
            class_closure.record_vacuous_zero_check(run)
            return _out({"recorded": "zero_check:vacuous"})
        if a.cmd == "close":
            class_closure.record_closure(run, _j(a.resolutions))
            return _out({"recorded": "closure"})
        if a.cmd == "status":
            return _out(class_closure.class_status(run))
        if a.cmd == "recheck":
            return _out(class_closure.assert_prior_dismissals_covered(run, _j(a.prior_paths)))
        if a.cmd == "finalize":
            return _out(run.finalize())
    return 2


if __name__ == "__main__":
    sys.exit(main())
