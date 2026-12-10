"""What a guard that warns after a write reads, from either vendor. stdlib only.

Claude Code hands such a guard the one file of its Write or Edit. Codex hands
it a call `apply_patch` whose `tool_input.command` is the patch: its
`*** Add File:` and `*** Update File:` lines name the files and its `+` lines
are the lines written (docs/specs/tool-approval.md item 6). Codex is given the
warning as `hookSpecificOutput.additionalContext` with exit 0: exit 2 or
`decision: block` would put it in place of the patch's own result, as if the
write had failed.
"""
import contextlib
import io
import json
import os

from spec_guard import patch_files


def written(payload: dict) -> list[tuple[str, str]]:
    """(path, the lines written to it) of each file an `apply_patch` adds or
    updates, under the name it has afterwards."""
    patch = (payload.get("tool_input") or {}).get("command")
    if not isinstance(patch, str):
        return []
    cwd = payload.get("cwd")
    if not isinstance(cwd, str):
        cwd = os.getcwd()
    found = []
    for marker, path, moved, lines in patch_files(patch):
        if not path or marker == "*** Delete File: ":
            continue
        target = moved or path
        full = os.path.normpath(target if os.path.isabs(target) else os.path.join(cwd, target))
        found.append((full, "".join(line[1:] + "\n" for line in lines if line.startswith("+"))))
    return found


def warn(payload: dict, judge) -> int:
    """`judge(tool_input)` judges one written file: it prints a warning to
    standard error and returns 2, or returns 0."""
    if payload.get("tool_name") != "apply_patch":
        return judge(payload.get("tool_input") or {})
    warnings = []
    for path, text in written(payload):
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            status = judge({"file_path": path, "new_string": text})
        if status == 2:
            warnings.append(said.getvalue().rstrip("\n"))
    if warnings:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": "\n".join(warnings)}}))
    return 0
