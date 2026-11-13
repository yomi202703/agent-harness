# Relative paths instead of HOMEPATH refusals

## Scope

At commit time, the leak-check gate rewrites absolute paths under the
committing machine's own home into relative paths and lets the commit
through, instead of refusing it. The gate is `skills/leak-check/hooks/pre-commit`
running `skills/leak-check/leak_scan.sh --staged`, which runs
`skills/leak-check/leak_scan.py`.

- The hook does the rewriting. The scanner stays write-free as
  `docs/specs/leak-scan-no-writes.json` requires; its output tells the hook
  whether every hard hit is a HOMEPATH hit on the own home, without printing
  the user name.
- The committing machine's own home is the value `os.path.expanduser('~')`
  gives at commit time, the value `.leak-allowhome` already compares against.
  No home directory or user name is written into the scanner, its hooks or its
  tests as a literal.
- The rewrite happens only when every hard hit of the staged scan is a
  HOMEPATH hit on that own home. When the staged scan also has a SECRET, EMAIL,
  DENY or SUBMODULE hit, or a HOMEPATH hit on any other home, the commit is
  refused as it is today and nothing is rewritten. `.leak-allowhome` keeps its
  current meaning.
- A path below the root of the checkout being committed (the directory
  `git rev-parse --show-toplevel` prints) becomes the path from that root, for
  example `skills/leak-check/leak_scan.py`. The root itself becomes `~/`
  followed by its path from the own home. A path into another checkout of the
  same repository, such as the main checkout seen from a linked worktree, is
  not below that root and becomes `~/` followed by the rest of the path, as
  any other path under the own home does. A path that is exactly the own home
  becomes `~`.
- After the commit, the commit, the index and the working-tree file all hold
  the rewritten content, both for a plain `git commit` and for a pathspec
  commit (`git commit --only -- PATHS`, the form `commit_paths` in
  `scripts/todo_v3.py` uses). The commit proceeds in the same `git commit`,
  with no rerun by the writer.
- In a pathspec commit the pre-commit hook sees only git's temporary index, so
  its edits reach the commit but not the index kept for the next commit.
  Create `skills/leak-check/hooks/post-commit`, which stages the rewritten
  working-tree files after such a commit so the index matches them.
  `skills/leak-check/leak_scan.sh install --copy` and `doctor` handle it with
  `pre-commit` and `pre-push`.
- That post-commit runs wherever the leak-check pre-commit runs today. Create
  `scripts/git-hooks/post-commit` and `scripts/git-hooks-global/post-commit`,
  which reach it through `scripts/repo_policy.py` the way their `pre-commit`
  reaches `skills/leak-check/hooks/pre-commit`; `post-commit` joins `HOOKS` in
  `scripts/repo_policy.py`, and `scripts/global_hooks.py install` copies it
  with the other global hooks.
- The gate prints each rewritten `file:line`, with the user name masked as the
  HOMEPATH fingerprint masks it today.
- A rerun of the staged scan after the rewrite reports no HOMEPATH hit on the
  rewritten lines.
- Every staged file is rewritten wherever the HOMEPATH hit falls, whatever its
  kind (prose, records, code or configuration).
  A staged file is rewritten as a whole, as the staged scan reads it as a
  whole, so an own-home path it already held at HEAD is rewritten in that
  commit too.
- The same holds for commits made by scripts, such as the Spec commit that
  `scripts/todo_v3.py admit` makes during `scripts/investigate.py adopt`.
- `scripts/todo_v3.py admit` applies the same rewrite to the Spec before it
  computes the SHA-256 its decision unit records, so that SHA-256 is the
  SHA-256 of the Spec as committed and `scripts/check_superseded_citations.py`
  still recognises the admitted Spec as pinned.
- Only the commit-time gate and that step of admit rewrite. Manual scans (`leak_scan.sh` with no
  argument, `--tracked`, or named files) keep reporting HOMEPATH and change
  nothing.
- `skills/leak-check/hooks/pre-push` keeps refusing a pushed commit that holds
  the own home path, as it does today.
- Text that tells the writer to relativise by hand is updated for the commit
  case: the `[HOMEPATH]` header `絶対ホームパス ── ~ / $HOME へ相対化` in
  `skills/leak-check/leak_scan.py`, the refusal hint in
  `skills/leak-check/hooks/pre-commit`, and the HOMEPATH line in the header of
  `skills/leak-check/leak_scan.sh`.

## Non-goals

Committed history is not rewritten; a file no new commit stages keeps the
paths it holds.

## Owned paths
