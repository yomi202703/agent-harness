# A main session makes no commit itself

## Scope

A main session does not commit by typing `git commit` itself. The hook that
refuses it holds in every repository on this machine. In a repository
configured by `.agent-harness.json`, the records a main session used to
commit by hand are committed and landed by the scripts that write or carry
them: `scripts/new_decision.py` for a decision or failure record it writes,
and `scripts/records.py carry` for the records left in the main checkout.
In a repository without `.agent-harness.json`, a main session commits
nothing.

Finished:

1. A new PreToolUse hook, `harness/hooks/main_commit_guard.py`, runs on every
   Claude Bash call and refuses the call (exit 2) when both of these hold:
   - the directory the session started in, which Claude Code passes to the
     hook as the environment variable `CLAUDE_PROJECT_DIR`, is inside the
     main worktree of a git repository, the worktree whose git directory is
     the repository's common directory. That session is a main session.
     A session started in a linked worktree, such as a lane's or an
     investigation's, is not one. `CLAUDE_PROJECT_DIR` stays where the
     session started after Claude runs `cd` or enters a worktree, while the
     payload's `cwd` follows Claude, so the hook does not read `cwd` for
     this: a main session that moved into another worktree, or typed
     `cd ../other-worktree && git commit`, is refused.
   - a command in the Bash command line is `git`, after any leading
     variable assignments, and its subcommand is `commit`. The subcommand is
     the first word after git's global options (`-C PATH`, `-c NAME=VALUE`,
     `--no-pager`, `-P`, `--git-dir=…`, `--work-tree=…`), so
     `git -C ../other-worktree commit` is refused too.
2. The refusal states that a main session does not commit itself and that a
   commit is made by a script, citing the owner's words
   「私が結局避けたいのはmainが直接commitすることなんですよね。」 (2026-11-16).
3. A skill's script, such as `investigate.py start`, `investigate.py adopt`
   or `todo_v3.py`, runs git inside Python. Its command line does not run
   `git commit`, so the hook passes it.
4. `harness/config/hooks.toml` registers the hook as `main-commit-guard` for
   Claude `PreToolUse` with matcher `Bash` and no codex event, as
   `spec-guard` is registered. `scripts/render_harness.py` installs it into
   `~/.claude/settings.json`, so it applies to every repository.
5. `scripts/new_decision.py` commits and lands the record it writes, as
   `todo_v3.py idea` does for an idea row. In a repository configured by
   `.agent-harness.json`, when `unit`, `relation` or `failure` runs in a
   checkout whose HEAD is main or detached, it writes the record in a
   worktree of its own at that HEAD (`record_checkout` of
   `scripts/todo_v3.py`), commits it on a new branch of its own there and
   lands it with `scripts/land_records.py`, which merges it without the
   owner's merge, one PR per record. The checkout's HEAD stays where it
   was. `land_records.py` fast-forwards the main checkout to the merged
   main, so the record is then at its path there: `new_decision.py` prints
   that path in the checkout it ran in, followed for a failure by
   ` id <record id>` as today, and then the landing result as
   `todo_v3.py idea` prints it. Run anywhere else, such
   as a lane's or an investigation's worktree on its own branch, it writes
   the record and commits nothing, as before.
6. `scripts/records.py carry` commits and lands the records it carries. Run
   in the main checkout of a repository configured by
   `.agent-harness.json`, it copies the files `carry_plan` names today
   (the stored records under `_dev/farm/records/` that GitHub's main does
   not hold, except the input records of no lane and the records of a lane
   still open, such as a `todo_v3.py drop` state record and the records of
   a lane closed without a merge) into a worktree of its own at the main
   checkout's HEAD, commits them on a new branch of its own there and lands
   them with `scripts/land_records.py`, printing the landing result. The old
   form, `carry --worktree PATH`, which copied them into a session's
   worktree for the session to commit, is removed.
7. `RECORD_PREFIXES` of `scripts/land_records.py` also holds
   `docs/failures/`, `docs/lanes/`, `docs/human-input/` and `contracts/`, so
   a branch carrying only the records of items 5 and 6 lands without the
   owner's merge. The owner decided these landings without the owner's
   merge: 「あー。完全自動でも悪くはないのかな？自動mergeするにしておけば私の手も煩わないし」
   (2026-11-16), and chose that `carry` commits and lands the records it
   carries the same way (2026-11-16). This replaces, for these records, the
   earlier ruling that records of no lane wait on the session's branch for
   one batched PR the owner merges (`docs/specs/local-main-pr-only.md`
   item 7).
8. `harness/global/reference/governance-failures.md` describes a failure
   record as left uncommitted for the session to commit: that the tool
   "commits nothing", and that a failure filed in a session reaches main
   "through the session's own PR". It is rewritten to item 5 in the same
   work. The docstrings of `scripts/new_decision.py` ("Nothing is
   committed.") and `scripts/records.py` (`carry --worktree PATH`) are
   rewritten to items 5 and 6 the same way.

Relevant files: `harness/hooks/main_commit_guard.py` (new),
`harness/config/hooks.toml`, `scripts/new_decision.py`,
`scripts/records.py`, `scripts/todo_v3.py`, `scripts/land_records.py`,
`harness/global/reference/governance-failures.md`.

## Follow-ups

- Make the Supervisor registry mark which session is a repository's main
  session, so that a check can tell a main session from another session
  started inside a main checkout, such as an explainer worker under
  `_dev/explainer/`, which `main_commit_guard.py` judging by
  `CLAUDE_PROJECT_DIR` counts as a main session.

## Non-goals

- It does not stop any git subcommand other than `commit`, such as
  `worktree`, `checkout`, `switch`, `branch`, `push` or `merge`.
- It does not stop `gh` or any command other than `git`.
- It does not stop Write, Edit or any file change of a main session.
- It does not stop a session working in a linked worktree, such as a lane
  worker or an investigate agent.
- It does not stop git run inside a script or interpreter, or a git command
  the owner types in their own terminal.
- It does not register on codex.
- It does not rewrite an admitted Spec under `docs/specs/`, such as
  `docs/specs/local-main-pr-only.md` or `docs/specs/controller-no-main.md`,
  that describes a session committing records on a branch of its own.
