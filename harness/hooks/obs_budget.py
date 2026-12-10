#!/usr/bin/env python3
"""Exits 0 on every call; the observation budget it was is gone (docs/specs/tool-approval.md item 1).

No template lists it. `~/.claude/settings.json` still calls this file by its
path until an install rewrites the settings, and a session already running may
go on calling it after that; a missing script would make every Bash and Read
call exit 2, which Claude Code treats as a refusal. Remove this file once no
settings and no running session name it.
"""
raise SystemExit(0)
