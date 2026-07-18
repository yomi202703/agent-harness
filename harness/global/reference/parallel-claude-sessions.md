# Parallel sessions on ~/.claude

Conditional detail pulled out of the global CLAUDE.md core. Read this when editing files under `~/.claude` (a live, shared working tree more than one session may edit at once).

Do not worktree it: the runtime reads the fixed path, so a worktree is never live. Coordinate in place instead.

- Commit small and often; pull/rebase before push. Small, separable commits let a collision be patch-staged around rather than merged.
- Before editing a shared file, read `git status` and recent `git log`. If another session's uncommitted change sits in a file you must touch, stage only your own hunks (leave theirs) and commit; do not bundle their WIP.
- Prefer working in a different area (skill or dir) than a session you can see is active.
