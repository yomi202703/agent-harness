#!/usr/bin/env python3
"""Run the existing round CLI, extending its generated task in memory only."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
from process_scope import adapter_scope
from spec_contract import Contract, sha256, task_contract
from process_scope import RunError

LOOP_RULES = """Loop rules:
- Fix the invariant at every sibling site in the changed area, not only the cited line.
- Reviewer: report each defect class once, anchored at one site with all sibling sites;
  label follow-ons of earlier fixes as introduced, left behind, or moved.
- Revert a fix that introduced extra defects to the minimal fix instead of repairing on top.
"""

PREREQUISITE_PROTOCOL = ("If the unit derives a prerequisite that needs its own row, append a line to the "
    "worker report: grill-prerequisite: followed by one JSON object with claim, evidence, "
    "affected_scope (relative paths), and proposed_action. The controller independently reviews "
    "derivability and alone adds the row and dependency. For the fixing reviewer, these request "
    "lines accompany the bounded review; they are extracted separately from its headers and findings. "
    "Never edit the queue.\n")


def load_tool(path, name):
    sys.path.insert(0, str(Path(path).parent))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def extend_prompt(text, history, reason=""):
    changes = [item["approach_change"] for item in history if isinstance(item, dict) and item.get("approach_change")]
    return (text + "\n" + LOOP_RULES + PREREQUISITE_PROTOCOL
            + "\nController findings (all earlier rounds):\n" + json.dumps(history, ensure_ascii=False)
            + "\nRow reason and owner answers:\n" + reason + "\n"
            + ("\nThe controller's approach changes (new reviewer briefs):\n" + "\n".join(changes) + "\n"
               if changes else ""))


def install_contract(tool, snapshot, reference):
    """Replace the old build-from-unit instruction, preserving round machinery.

    The controller already linted these bytes against the checkout. Do not
    reread the source spec here or silently regenerate a different contract.
    Both separately spawned roles receive the same generated task file.
    """
    data = Path(snapshot).read_bytes()
    if sha256(data) != reference["sha256"]:
        raise RunError("controller spec snapshot SHA-256 mismatch")
    contract = Contract(reference, data, json.loads(data))
    tool.assignment = lambda args: task_contract(contract, args.row, snapshot)


def main():
    active_record = None
    tool = load_tool(os.environ["GRILL_ROUND_TOOL"], "grill_existing_round")
    if "GRILL_SPEC_SNAPSHOT" in os.environ:
        install_contract(tool, os.environ["GRILL_SPEC_SNAPSHOT"], json.loads(os.environ["GRILL_SPEC_REF"]))
    original = tool.task_text
    def task(args, previous, record):
        history_path = Path(os.environ["GRILL_HISTORY"])
        return extend_prompt(original(args, previous, record), json.loads(history_path.read_text()), os.environ.get("GRILL_REASON", ""))
    tool.task_text = task
    drive = tool.drive
    def collect(args, directory):
        record = drive(args, directory)
        prerequisites = []
        for role in ("writer", "reviewer"):
            report = record.get(role, {}).get("report")
            if report and Path(report).is_file():
                for line in Path(report).read_text().splitlines():
                    if line.startswith("grill-prerequisite: "):
                        prerequisites.append(json.loads(line.split(": ", 1)[1]))
        if prerequisites:
            record["prerequisites"] = prerequisites
            if hasattr(tool, "R") and record.get("paths", {}).get("record"):
                tool.R.atomic_json(record["paths"]["record"], record)
        return record
    tool.drive = collect
    # New directories have no local history. Keep the existing review validator's
    # R:I identifiers usable across controller rounds without copying old records.
    if hasattr(tool, "prior_findings"):
        original_prior = tool.prior_findings
        def prior(previous):
            earlier = json.loads(Path(os.environ["GRILL_HISTORY"]).read_text())
            # Acceptance output and owner questions are prompt evidence, not
            # location-bearing review_summary entries.
            reviews = []
            for item in earlier:
                if item.get("kind") == "question":
                    continue
                located = [f for f in item["findings"] if isinstance(f, dict) and "finding" in f]
                if located:
                    reviews.append(dict(round=item["round"], findings=located))
            return original_prior(reviews + previous)
        tool.prior_findings = prior

    if hasattr(tool, "run") and "GRILL_OWNED_LEDGER" in os.environ:
        original_run = tool.run
        def owned_run(args, previous, record, save, resume=False):
            nonlocal active_record
            active_record = record
            # The owning ledger precedes the subprocess. Keep it outside
            # round-* directories: round.py refuses such a directory unless
            # it has already allocated its matching round record.
            directory = Path(record["paths"]["directory"])
            record["pin"] = tool.call("pin_check.py")
            save()
            directory.mkdir(exist_ok=True)
            registry = directory / "prior-findings.json"
            tool.R.atomic_json(registry, tool.prior_findings(previous))
            record["paths"].update(ledger=os.environ["GRILL_OWNED_LEDGER"],
                                   task=str(directory / "task.txt"), prior_findings=str(registry))
            return original_run(args, previous, record, save, resume=resume)
        tool.run = owned_run

    with adapter_scope(float(os.environ.get("GRILL_ROUND_SECONDS", 3600))) as scope:
        def phase(name, deadline):
            scope.deadline = deadline
            if "GRILL_PHASE_PATH" in os.environ:
                path = Path(os.environ["GRILL_PHASE_PATH"])
                temporary = path.with_suffix(".tmp")
                temporary.write_text(json.dumps(dict(phase=name + ":" + str(time.monotonic_ns()), deadline=deadline)))
                temporary.replace(path)
        role_deadline = None
        if hasattr(tool, "call"):
            original_call = tool.call
            def call(script, *args):
                nonlocal role_deadline
                if script == "review_summary.py" and "--report" in args:
                    # The controller protocol is outside the bounded review.
                    # Keep the original worker report whole for extraction and
                    # give the validator only its headers and findings.
                    args = list(args)
                    index = args.index("--report") + 1
                    report = Path(args[index])
                    lines = report.read_bytes().splitlines(keepends=True)
                    review = [line for line in lines if not line.startswith(b"grill-prerequisite: ")]
                    if review != lines:
                        filtered = report.with_name(report.name + ".review")
                        filtered.write_bytes(b"".join(review))
                        args[index] = filtered
                if script == "spawn.py":
                    role_deadline = time.time() + float(os.environ["GRILL_ROUND_SECONDS"])
                    phase("spawn", role_deadline)
                # A fresh round still delivers the controller's prior registry.
                if script == "deliver.py" and "--reviewer" in args and "--prior-findings" not in args:
                    directory = Path(sys.argv[sys.argv.index("--round-dir") + 1])
                    args = (*args, "--prior-findings", directory / "round-1/prior-findings.json")
                if (script == "deliver.py" and "--reviewer" in args
                        and "GRILL_SPEC_SNAPSHOT" in os.environ):
                    record = active_record or {}
                    report = record.get("writer", {}).get("report")
                    # A writer works loop round 1 only (d-ah-20261013-124703);
                    # a later round's reviewer has no writer report to assess.
                    if not report and "writer" in record.get("roles", ["writer"]):
                        raise RunError("spec reviewer requires the writer verification report")
                    args = list(args)
                    index = args.index("--task-file") + 1
                    source = Path(args[index])
                    reviewer_task = source.with_name("reviewer-task.txt")
                    reviewer_task.write_text(source.read_text() + ("\nWriter verification evidence (read and assess "
                        "independently; assertions alone are not evidence):\n" + str(report) + "\n" if report else ""))
                    args[index] = reviewer_task
                return original_call(script, *args)
            tool.call = call
        if hasattr(tool, "wait"):
            original_wait = tool.wait
            def wait(entry, ledger, cutoff=0, checkpoint=lambda seq: None, deadline=None):
                nonlocal role_deadline
                deadline = role_deadline or deadline
                phase("worker", deadline)
                try:
                    return original_wait(entry, ledger, cutoff, checkpoint, deadline)
                finally:
                    role_deadline = None
                    phase("control", time.time() + float(os.environ["GRILL_ROUND_SECONDS"]))
            tool.wait = wait
        tool.main()


if __name__ == "__main__":
    main()
