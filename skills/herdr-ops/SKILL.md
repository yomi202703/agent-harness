---
name: herdr-ops
description: Delegate work to herdr CLI agents with report-based completion and isolated writer worktrees; use inside `HERDR_ENV=1`.
hooks:
  PreToolUse:
    - matcher: "Agent|Task|Workflow"
      hooks:
        - type: command
          command: python3 "$HOME/.claude/skills/herdr-ops/scripts/deny_delegation.py"
    - matcher: "Bash"
      hooks:
        - type: command
          command: python3 "$HOME/.claude/skills/herdr-ops/scripts/deny_herdr_commands.py"
---

# herdr-ops

| Caller choice | Selection |
| --- | --- |
| When to use | Visible, resumable delegation for repository inspection, implementation, retries and tests. |
| Worker family | Claude is the default; its model is optional and effort is refused. Codex uses codex-ops' model and effort pin and updates before starting. Other kinds take explicit argv after `--`. |
| Owner authority | Reserve Spec changes, undelegated acts, landing on main and irreversible acts for the owner. |
