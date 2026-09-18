#!/usr/bin/env python3
"""PostToolUse Edit|Write guard ── surface a stale Codex render at the write.

`harness/generated/AGENTS.md` is a tracked generated file: `render_harness.py`
embeds `harness/global/CLAUDE.md` into it verbatim. Editing the global file and
not re-rendering leaves the two surfaces disagreeing, with the Codex side
quoting text the Claude side no longer says.

Why a hook. The check already exists as `render_harness.py --check`, and the
failure is that nobody runs it: `harnessctl audit` reports the symlink as an
ok-link and never compares content, so the surface that looks authoritative is
silent about exactly this. The write is the moment the divergence is created and
the only moment it is reliably noticed.

stdlib only, and it never blocks. Exit 2 is what puts the message in front of
the model on PostToolUse; the write has already happened, so nothing is undone.
"""
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
RENDER = REPO / "scripts" / "render_harness.py"
WATCHED = REPO / "harness" / "global"


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0

    raw = (payload.get("tool_input") or {}).get("file_path") or ""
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
        # A guard that cannot run must not report the tree as in sync.
        print(f"render check did not run, so the Codex surface is unverified: {exc}",
              file=sys.stderr)
        return 2

    if p.returncode == 0:
        return 0

    rel = written.relative_to(REPO) if written.is_relative_to(REPO) else written
    print(f"codex render: {rel} changed and harness/generated/ no longer matches it. "
          f"Run `python3 scripts/render_harness.py` and commit the result with this "
          f"edit; the generated file is tracked, and `harnessctl audit` reads the "
          f"symlink rather than the content, so it will not report this.",
          file=sys.stderr)
    for line in (p.stdout or p.stderr or "").splitlines()[:8]:
        print(f"  {line}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
