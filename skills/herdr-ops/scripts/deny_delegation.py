#!/usr/bin/env python3
"""PreToolUse hook: refuse in-process delegation while herdr-ops is in use.

Declared in SKILL.md's frontmatter, so Claude Code turns it on when the skill
is invoked and leaves it on for the rest of that session; a session that never
invokes herdr-ops never loads it. The matcher names the tools (`Agent`, its
older name `Task`, and `Workflow`); this script refuses whatever it is handed
and says where the work goes instead. Work a subagent does is invisible to the
owner and dies with the session, which is what herdr workers exist to avoid
(firstmate's subagent guard, incident of 2026-07-22).
"""
import json
import sys

import _common as C

try:
    tool = json.load(sys.stdin).get("tool_name", "this tool")
except (ValueError, AttributeError):
    tool = "this tool"
reason = (f"{tool} is refused while herdr-ops is in use: delegate through herdr-ops "
          "(spawn.py, deliver.py, wait_report.py) so the work runs in a pane the owner can see "
          "and that outlives this session.")
sys.stdout.write(C.output_line(
    {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                            "permissionDecisionReason": reason}}, "deny_delegation"))
