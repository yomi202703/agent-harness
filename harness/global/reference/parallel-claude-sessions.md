# Parallel sessions on ~/.claude

Conditional detail from the global working preferences. Read this when editing files under `~/.claude` (a live, shared working tree more than one session may edit at once).

Do not worktree it: the runtime reads the fixed path, so a worktree is never live. Coordinate in place instead.

- Commit small and often; pull/rebase before push. Small, separable commits let a collision be patch-staged around rather than merged.
- Before editing a shared file, read `git status` and recent `git log`. If another session's uncommitted change sits in a file you must touch, stage only your own hunks (leave theirs) and commit; do not bundle their WIP.
- The index is shared too, so staging is not a private step. Anything you stage is committed by whichever session commits next, under that session's message. Measured 2026-07-30: a TODO redistribution was staged as its own hunks, and the other session's very next commit swept it in, its message saying the file had been left uncommitted because another session was editing it. Either commit in the same breath as staging, or keep the staging private (below).
- To keep it private, build your own index: `GIT_INDEX_FILE=<tmp> git read-tree HEAD`, apply only your hunks with `git apply --cached`, then commit with the same variable set. For a whole file whose working-tree copy is entirely yours, `git commit -- <path>` is simpler and ignores the index outright. After a private-index commit, refresh the shared index for every path you touched (`git reset HEAD -- <paths>`): it still points at the old HEAD, so your new files read as staged deletions and your edits as staged reverts, and the next session's commit would undo them.
- Prefer working in a different area (skill or dir) than a session you can see is active.
