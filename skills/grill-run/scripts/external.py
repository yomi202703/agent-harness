#!/usr/bin/env python3
"""Subprocess boundary for outside seats and independent derivability review.

Clients are loaded from this checkout; argv, pins and output judgement stay theirs.
No external call is made by importing this module.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from round_adapter import load_tool
from process_scope import adapter_scope, invoke

FINDING_FIELDS = ("claim", "evidence", "affected_scope", "proposed_action")
# d-ah-20261010-130955: a same_theme_as mark carries one label; only
# left_behind is a recurrence that makes the row wait for the owner.
LABELS = ("left_behind", "introduced", "moved")
LABEL_RULE = ("a same_theme_as mark needs exactly one label: left_behind = the earlier finding's defect "
              "is still there; introduced = a new defect the fix created; moved = the earlier defect "
              "now at another site")


def outside_prompt(request):
    return ("Review the following admitted unit and change description. Use web search and read-only "
            "web APIs if useful. You have no repository tree. Return one JSON object with a findings "
            "array, each with claim, evidence, affected_scope (relative paths), proposed_action, "
            "and optional same_theme_as (an earlier row id) with label; " + LABEL_RULE + ". "
            "No finding means an empty array.\n\n"
            "UNIT:\n" + request["unit_text"] + "\n\nCHANGE DESCRIPTION:\n" + request["change_description"]
            + "\n\nROWS AND ACCEPTANCE:\n" + json.dumps(request.get("rows", []), ensure_ascii=False))


def schema():
    finding = {"type": "object", "properties": {
        "claim": {"type": "string"}, "evidence": {"type": "string"},
        "affected_scope": {"type": "array", "items": {"type": "string"}},
        "proposed_action": {"type": "string"}, "same_theme_as": {"type": ["string", "null"]},
        "label": {"type": ["string", "null"], "enum": [*LABELS, None]}},
        "required": list(FINDING_FIELDS)}
    return {"type": "object", "properties": {"findings": {"type": "array", "items": finding}},
            "required": ["findings"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("naked-agent", "chatgpt-app", "derive"))
    parser.add_argument("--tools-root", required=True, type=Path)
    args = parser.parse_args(argv)
    request = json.load(sys.stdin)
    root = args.tools_root
    timeout = request["deadline"]
    if args.mode == "naked-agent":
        client = load_tool(root / "skills/grok-ops/scripts/client.py", "grill_grok_client")
        with tempfile.TemporaryDirectory(prefix="grill-naked-") as empty:
            result = client.run_single(outside_prompt(request), cwd=empty,
                tools=("web_search", "web_fetch"), deny=("Read", "Grep", "Glob", "Bash", "Write", "Edit"),
                schema=schema(), timeout=timeout).payload
    elif args.mode == "chatgpt-app":
        client = load_tool(root / "skills/chatgpt-app/scripts/client.py", "grill_chatgpt_client")
        # Send, then fetch by the one id the send issued; the send waits for
        # the reply, so the fetch gets whatever time the deadline has left.
        end = time.monotonic() + timeout
        with tempfile.TemporaryDirectory(prefix="grill-chatgpt-") as empty:
            proc = invoke(client.send_command(outside_prompt(request), Path(empty) / "meta.json", timeout),
                          timeout=timeout)
            if proc.returncode:
                raise RuntimeError(client.exit_hole(proc.returncode, proc.stderr))
            conversation = client.conversation_id(proc.stdout)
            if not conversation:
                raise ValueError("chatgpt-app send printed no conversation id")
            proc = invoke(client.fetch_command(conversation), timeout=max(end - time.monotonic(), 1))
            if proc.returncode:
                raise RuntimeError(client.exit_hole(proc.returncode, proc.stderr))
            result = client.parse_reply(client.latest_reply(client.read_fetch(proc.stdout)))
            if not isinstance(result, dict) or not isinstance(result.get("findings"), list):
                raise ValueError("chatgpt-app returned no findings array")
    else:
        client = load_tool(root / "skills/codex-ops/scripts/client.py", "grill_codex_client")
        verdict_schema = {"type": "object", "properties": {
            "derived": {"type": "boolean"}, "body": {"type": "string"}, "question": {"type": "string"},
            "owned_paths": {"type": "array", "items": {"type": "string"}},
            "acceptance": {"type": ["string", "null"]}, "same_theme_as": {"type": ["string", "null"]},
            "label": {"type": ["string", "null"], "enum": [*LABELS, None]}},
            "required": ["derived", "body", "question", "owned_paths", "acceptance", "same_theme_as", "label"]}
        authority = ("Decide whether the hash-verified spec in task_contract derives the proposed fix. "
                     "That spec is the sole source of task-specific build obligations; unit and row text "
                     "add none. Verify the supplied exact bytes and SHA-256 before assessment. "
                     "Assess prerequisites and repairs against its requirements, constraints, acceptance, "
                     "freedom and scope. Implementation and verification details derivable from the spec "
                     "are delegated; an undelegated correctness criterion requires an owner question. "
                     if "task_contract" in request else
                     "Decide whether the admitted unit derives the proposed fix. ")
        prompt = ("You are an independent derivability reviewer, not the finding's seat. "
                  + authority + "If yes, give a TODO body "
                  "and owned_paths with optional acceptance. Otherwise ask the owner a precise question. "
                  "Compare against earlier rows: same_theme_as names the earlier row this finding follows "
                  "on from, not merely the same area, or null; " + LABEL_RULE + "; label is null "
                  "without a mark.\n" + json.dumps(request, ensure_ascii=False))
        result = client.run_exec(prompt, access=client.READ_ONLY, cwd=request["repo"],
                                 schema=verdict_schema, timeout=timeout).payload
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        with adapter_scope():
            raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2)
