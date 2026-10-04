<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## Recipe: writer follow-up

For a writer, add `--write` to `spawn.py` (and `--worktree <lane>` in a farm repository); its result carries `writer.{worktree, branch, base_commit, linked, skipped, main_dirty}`, and `cleanup.py`'s result carries `writers[].{branch, worktree, commits, uncommitted}`. Afterwards:

```bash
python3 $S/worktrees.py list  --repo "$REPO"
python3 $S/worktrees.py close --repo "$REPO" --branch deleg/w1-<stamp>   # once the owner merged it
```

