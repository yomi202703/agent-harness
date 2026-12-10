import contextlib
import io
import json
import os

from spec_guard import patch_files


def written(payload: dict) -> list[tuple[str, str]]:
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
