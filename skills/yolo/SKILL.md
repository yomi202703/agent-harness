---
name: yolo
description: >-
  Permission mode: run an agreed goal or approved plan straight to completion without pausing to confirm. main implements directly (no delegation duty), stops only for irreversible actions or holes in the plan, and ends with an end-to-end check plus a faithful report. Fires on "yolo", 「雑に進めて」,「いい感じに最後まで」,「確認なしで走って」, or any ask to keep going without check-ins. Not for goals that still need design decisions (grill those first), and not parallel delegation (that is orchestrate).
---

# yolo

"yolo" is a permission word: the agreed goal or plan may be run to the end without asking.

- Run straight through. Do not stop between steps to ask "continue?" or to re-confirm the plan.
- Implement in main. Delegation is allowed when parallel breadth genuinely helps, never required; do not spawn workers for sequential work.
- Reversible means git-revertable: committed, or mechanically undoable within your own changes. Reversible choices are yours; decide and keep moving.
- Stop only for: an action git cannot undo (outward sends, history deletion, exposing private data), or a hole in the plan, i.e. a decision the plan does not cover. Return a hole as options plus a visible condition for choosing, not as "what should I do?".
- The "exposing private data" stop is a floor, not a discretionary judgment, and you may not waive it under yolo. It is backed mechanically: `~/.claude/settings.local.json` carries a `permissions.deny` list (`.env`, `.ssh/**`, `id_*`, `*credentials*`, `*secrets*`, …) that the Read tool cannot open regardless of any allow rule. That floor covers the Read/Glob path only ── a raw `Bash(cat ~/.ssh/id_rsa)` is not gated by it (the harness has no runtime command evaluator), so reading a secret's contents into the transcript, by any tool, remains a hard stop you enforce yourself.
- Finish with an end-to-end check: drive the changed behavior itself (the /verify skill where it applies), not only tests or typecheck.
- Report faithfully: what ran, what passed, what failed with its output. A failed check is reported as failed, never smoothed over.
