---
name: fix-pr
description: Make a small agent-harness fix without a lane, on its own branch, landed through a PR the owner merges.
---

# fix-pr

| Caller choice | Selection |
| --- | --- |
| When to use | A small agent-harness fix the owner asked for that needs no Spec or lane: `python3 ~/.claude/skills/fix-pr/scripts/fix_pr.py start NAME --owner-words WORDS --transcript PATH`, WORDS being the owner's verbatim words asking for the fix, which it records as an idea row; commit the fix in the printed worktree, then `publish --title T --body B` there. |
| Owner authority | The owner merges the PR and runs `clean NAME` afterwards, which marks the idea row done by that PR; never merge, push main or delete refs yourself. |
