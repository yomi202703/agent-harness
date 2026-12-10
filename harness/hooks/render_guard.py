#!/usr/bin/env python3
import json
import pathlib
import subprocess
import sys

sys.path.append(str(pathlib.Path(__file__).resolve().parent))
import codex_patch

REPO = pathlib.Path(__file__).resolve().parents[2]
RENDER = REPO / "scripts" / "render_harness.py"
WATCHED = REPO / "harness" / "global"


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    return codex_patch.warn(payload, judge)


def judge(tool_input: dict) -> int:
    raw = tool_input.get("file_path") or ""
    if not raw:
        return 0
    try:
        written = pathlib.Path(raw).resolve()
    except OSError:
        return 0

    if not written.is_relative_to(WATCHED):
        return 0
    if not RENDER.is_file():
        return 0

    try:
        p = subprocess.run([sys.executable, str(RENDER), "--check"], cwd=REPO,
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"render check did not run, so the Codex surface is unverified: {exc}",
              file=sys.stderr)
        return 2

    if p.returncode == 0:
        return 0

    rel = written.relative_to(REPO) if written.is_relative_to(REPO) else written
    print(f"codex render: {rel} changed and harness/generated/ no longer matches it, so run "
          f"`python3 scripts/render_harness.py` and commit the result with this edit", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
