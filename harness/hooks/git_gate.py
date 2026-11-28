#!/usr/bin/env python3
"""Exits 0 on every call; the git gate it was is gone (docs/specs/git-hooks.md item 4).

This was the PreToolUse Bash gate that refused a commit or push where the
leak-check git hooks were not installed. No git hook remains in this tree, so
it has nothing to assert. `~/.claude/settings.json` still calls this file by
its path until an install rewrites the settings from `harness/config/hooks.toml`,
which no longer lists it; a missing script would make every Bash call exit 2,
which Claude Code treats as a refusal. Remove this file once the settings no
longer name it.
"""
raise SystemExit(0)
