#!/usr/bin/env python3
"""PostToolUse Edit|Write guard ── surface house-style violations on a visual file.

stdlib only, and it never blocks. Exit 2 is used because on PostToolUse that is
what puts the message in front of the model; the write has already happened, so
nothing is undone. Codex gets the same words another way (codex_patch.py). The severity is a warning by design: the false-positive rate
of these checks is unmeasured, and a guard promoted to blocking before that is
known is a guard the owner learns to route around.

Promote to blocking only with a decisions entry recording a week of clean runs.
"""
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
# Appended: this file's own name is also that of the module of design-guard it loads.
sys.path.append(str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(REPO / "harness" / "design-guard"))
import codex_patch  # noqa: E402


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        return 0
    return codex_patch.warn(payload, judge)


def judge(tool_input: dict) -> int:
    path = tool_input.get("file_path") or ""
    if not path:
        return 0

    try:
        source = pathlib.Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0

    try:
        from visual_guard import scan, load_suppressions, apply_suppressions
    except Exception:
        # A guard that cannot load must not pretend the file is clean, but it
        # also must not break the session. Say so and pass.
        print("visual_guard could not be loaded, so the house-style check did not run",
              file=sys.stderr)
        return 2

    try:
        found = scan(source, path)
        suppress_error = None
        try:
            kept, dropped = apply_suppressions(found, path, load_suppressions())
        except ValueError as exc:
            # Malformed suppress file: report every finding (right degradation)
            # and say so below. Must not stop a session mid-write.
            kept, dropped = found, []
            suppress_error = exc
        problems = [f"[{rule}] {message}" for rule, message in kept]
    except Exception as exc:
        print(f"visual_guard raised on {pathlib.Path(path).name}: "
              f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    # Name drops and degradation even when kept is empty. Never change exit
    # code for these lines, and never let a print failure stop the session.
    try:
        if suppress_error is not None:
            print(
                "suppression file could not be read, so nothing was suppressed: "
                f"{suppress_error}",
                file=sys.stderr,
            )
        if dropped:
            ids = ", ".join(sorted({rule for rule, _ in dropped}))
            print(f"suppressed {len(dropped)}: {ids}", file=sys.stderr)
    except Exception:
        pass

    if not problems:
        return 0

    print(f"house style: {len(problems)} violations in {pathlib.Path(path).name}",
          file=sys.stderr)
    for p in problems:
        print(f"  {p}", file=sys.stderr)
    print("Rule ids: harness/design-guard/house-rules.md", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
