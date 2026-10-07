#!/usr/bin/env python3
"""Run the existing round CLI, extending its generated task in memory only."""
import importlib.util
import json
import os
from pathlib import Path
import sys

LOOP_RULES = """Loop rules:
- Fix the invariant at every sibling site in the changed area, not only the cited line.
- Reviewer: report each defect class once, anchored at one site with all sibling sites;
  label follow-ons of earlier fixes as introduced, left behind, or moved.
- Revert a fix that introduced extra defects to the minimal fix instead of repairing on top.
"""

PREREQUISITE_PROTOCOL = ("If the unit derives a prerequisite that needs its own row, append a line to the "
    "writer report: grill-prerequisite: followed by one JSON object with claim, evidence, "
    "affected_scope (relative paths), and proposed_action. The controller independently reviews "
    "derivability and alone adds the row and dependency. Never edit the queue.\n")


def load_tool(path, name):
    sys.path.insert(0, str(Path(path).parent))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def extend_prompt(text, history):
    return text + "\n" + LOOP_RULES + PREREQUISITE_PROTOCOL + "\nController findings (all earlier rounds):\n" + json.dumps(history, ensure_ascii=False) + "\n"


def main():
    tool = load_tool(os.environ["GRILL_ROUND_TOOL"], "grill_existing_round")
    original = tool.task_text
    def task(args, previous, record):
        history_path = Path(os.environ["GRILL_HISTORY"])
        return extend_prompt(original(args, previous, record), json.loads(history_path.read_text()))
    tool.task_text = task
    drive = tool.drive
    def collect(args, directory):
        record = drive(args, directory)
        report = record.get("writer", {}).get("report")
        prerequisites = []
        if report and Path(report).is_file():
            for line in Path(report).read_text().splitlines():
                if line.startswith("grill-prerequisite: "):
                    prerequisites.append(json.loads(line.split(": ", 1)[1]))
        if prerequisites:
            record["prerequisites"] = prerequisites
        return record
    tool.drive = collect
    tool.main()


if __name__ == "__main__":
    main()
