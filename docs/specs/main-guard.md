# Agent sessions' git is limited to listed commands in configured repositories

## Scope

1. `harness/git-guard/git`, an executable Python script, stands in front of
   git, so that an agent does not commit to, pull into or otherwise write
   main by a git command item 2 does not list for where it types it, as a
   main session typed `git pull --ff-only` on main (f-ah-20261201-142104).
   `scripts/harnessctl.py install` places it as the symlink
   `~/.local/bin/git`, a new entry of `entries()`; removing that symlink
   puts the real git back for every caller. It uses the standard library
   only, runs under Python 3.9 and later, and is started with `-I`, so that
   the caller's Python settings do not reach it. It judges a call when both
   hold:
   - the call's environment holds the mark `AGENT_HARNESS_GIT_GUARD` with a
     non-empty value (item 3);
   - the call runs in a configured repository: one whose main worktree holds
     `.agent-harness.json` at its top, as agent-harness, MSprimary and TDF
     do. The script asks the real git which repository the call is in, with
     the call's working directory, environment and global options (`-C`,
     `--git-dir` and the rest). A call git finds no repository for is not
     judged.

   A judged call is in the main worktree when the git directory it uses is
   the repository's common one, and in a linked worktree otherwise. It runs
   only when item 2 lists its subcommand for that worktree; every other
   subcommand is refused, aliases and external commands among them (owner, 2026-12-03: 「許可制にしたら？　そもそもgit
   コマンド自体で扱えるコマンドを明記する。mainではこれ、他ではこれ見たいな。」).
   A call that is not refused is replaced (`exec`) by the real git, the
   first `git` on `PATH` that is not a copy of this script, with the same
   arguments and standard streams, with the same environment save the
   variables Python's own start adds, as `LC_CTYPE` in the C locale (owner,
   2026-12-03: 「差を受け入れる」), and with the `SIGPIPE` and `SIGXFSZ`
   handling Python changes set back to the default. With no real git on
   `PATH`, the script says so and exits 127.

   A refused call runs no git and exits non-zero. It says on standard error
   which subcommand was refused, whether the main worktree's list or the
   linked worktrees' list applied, and what that list holds; in the main
   worktree it also quotes 「私が結局避けたいのはmainが直接commitすることなん
   ですよね。」 (owner, 2026-11-16) and names the scripts that commit and land
   records, as the message of `harness/hooks/main_commit_guard.py` does
   today.
2. The lists go by the subcommand's name. Its options and arguments are not
   looked at, save for the five subcommands below that are listed in their
   reading forms only (owner, 2026-12-03: 「OK.　大幅に仕様を削ってください」).

   In the main worktree:
   - reading: `status`, `log`, `shortlog`, `show`, `diff`, `diff-tree`,
     `diff-index`, `diff-files`, `range-diff`, `grep`, `blame`, `describe`,
     `ls-files`, `ls-tree`, `ls-remote`, `cat-file`, `rev-parse`, `rev-list`,
     `name-rev`, `merge-base`, `cherry`, `for-each-ref`, `show-ref`,
     `show-branch`, `check-ignore`, `check-attr`, `check-ref-format`,
     `count-objects`, `fsck`, `var`, `verify-commit`, `verify-tag`,
     `archive`, `patch-id`, `interpret-trailers`, `help`, `version`, and a
     call with no subcommand, as `git --version`;
   - writing objects only: `hash-object`, `write-tree`, `commit-tree`,
     `merge-tree`;
   - `fetch`, `worktree`, `branch`, `tag`, `clone`, `init`;
   - in their reading forms only: `config` (`get`, `list`, `--get` and the
     other `--get-` options, `--list`, `-l`, or one name and no value, each
     with no other options than those that choose what is read and how it
     is printed), `remote` (nothing or `-v` after it, `show`, `get-url`), `stash`
     (`list`, `show`), `reflog` (nothing or an option after it, `show`,
     `list`, `exists`) and `symbolic-ref` (one name and no target, with no
     other options than `-q`, `--quiet`, `--short`, `--recurse` and
     `--no-recurse`).

   In a linked worktree, all of the above and:
   - `add`, `rm`, `mv`, `commit`, `restore`, `reset`, `clean`, `apply`,
     `am`, `format-patch`, `read-tree`, `update-index`;
   - `checkout`, `switch`, `merge`, `rebase`, `cherry-pick`, `revert`,
     `bisect`;
   - `pull`, `push`;
   - `stash`, `remote` and `config` in every form.
3. The mark `AGENT_HARNESS_GIT_GUARD=1` is in the environment of the commands
   Claude Code and Codex sessions run. `scripts/harnessctl.py install` places
   it from one declaration, an entry in the `[env]` table of
   `harness/config/settings.toml`: in the `env` table of
   `~/.claude/settings.json`, and, that entry alone, in the
   `[shell_environment_policy.set]` table of `~/.codex/config.toml`, whose
   other keys stay as they are. When the install cannot place the mark there
   so that it reaches Codex's commands, because the table is written in
   another TOML form or the policy's include patterns leave the mark out, it
   fails before it changes anything and says so. The comment in
   `settings.toml` that calls `CLAUDE_AUTOCOMPACT_PCT_OVERRIDE` the one entry,
   and the paragraph of `README.md` on how the install treats Claude
   `settings.json` and the Codex configuration, are rewritten to match.
4. The harness's own scripts that run git item 2 does not list where they
   run it, as the landing scripts do, remove the mark from their environment
   as they start, before they run any git, so that they and what they start
   work as they do today:
   `harness/farm/integrate.py`, `harness/farm/follow.py`,
   `harness/farm/row_material.py`, `harness/farm/close_lane.py`,
   `harness/farm/open_lane.py`, `scripts/land_records.py`,
   `scripts/todo_v3.py`, `scripts/new_decision.py`, `scripts/records.py`,
   `scripts/open_pr.py`, `scripts/setup_repo.py`, `scripts/harnessctl.py`,
   `scripts/open_session.py` and `scripts/repo_policy.py`. The other scripts
   of the harness run only listed git in configured repositories (read
   2026-12-03 on main, 49bd40fc8) and keep the mark. `tests/conftest.py`
   removes it for every test.
5. When the script fails through a fault of its own before it has judged a
   call, it says so in one line on standard error, with the fault, and runs
   the real git. Nothing else records the fault (owner, 2026-12-03:
   「外す」).
6. The `main-commit-guard` hook, which this work replaces, is no longer
   registered: its entry and comment are removed from
   `harness/config/hooks.toml`, so the landing's install takes it out of
   `~/.claude/settings.json`. The file `harness/hooks/main_commit_guard.py`
   stays (Follow-ups). No Markdown file outside `docs/specs/` and `_dev/`
   describes the hook.

## Preconditions

- `~/.local/bin` comes before the real git on the `PATH` of this machine's
  Claude Code and Codex commands and of the Supervisor (read 2026-12-02).
- The farm-rebuild work (row t-ah-20261124-171211) has landed on main (PR
  #568).

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.

## Non-goals

- The guard is against an agent's mistaken git, not against a way around it
  (owner, 2026-12-01: 「事故防止だけ」): a call with the mark taken off, the
  real git called by its path, and git that a listed command, a setting or a
  program git starts runs inside itself are not judged.
- The forms of a listed subcommand that change main are not refused. From a
  linked worktree, git itself refuses `branch -f main`, `checkout main`,
  `push . lane:main` and `fetch . lane:main` while the main worktree has
  `main` checked out, but not `branch -m main <name>` or `fetch -u .
  lane:main` (git 2.50.1, 2026-12-03). No list of such forms is kept (owner,
  2026-12-03: 「ちょっと細かすぎるな。」).
- The mark is not given to what the owner types in a terminal no agent
  session started, to the git the ChatGPT desktop app runs for its own
  screens, or to a Codex session started before the install or a session
  with its settings elsewhere.
- Git the owner types inside an agent session is not told apart from git the
  agent typed (owner, 2026-12-01: 「拒否でよい」).
- A feature of Claude Code or Codex whose own marked git is not listed does
  not work in a configured repository, and is not given an exception.
- Worktrees opened before this work lands are not updated by it: until one
  takes in main, its own scripts and tests keep the mark and can be refused
  (owner, 2026-12-03: 「一時的な失敗を受け入れる」).
- No git hook is installed, and no Claude Code hook replaces
  `main_commit_guard.py`, since it would not cover Codex (owner, 2026-12-01:
  「claude hookは汎用性が低いので避けたい。」). The Supervisor is not changed:
  the landing scripts are not moved into it.

## Follow-ups

- In MSprimary, make `scripts/ci_docker.py` remove the mark as it starts, so
  that the `checkout --detach` in its temporary clone runs from an agent
  session (owner, 2026-12-02: 「Follow-up で直す」).
- After this work lands, confirm that the install placed `~/.local/bin/git`
  and the mark in `~/.claude/settings.json` and `~/.codex/config.toml`, and
  that, in the main worktree of a scratch repository holding
  `.agent-harness.json`, a new Claude Code session and a new Codex session
  can each run `git status` and are each refused `git reset --soft HEAD`.
- Once `~/.claude/settings.json` no longer names
  `harness/hooks/main_commit_guard.py`, delete that file. Deleted earlier, it
  would block every Bash call of the running sessions that still run it
  (f-ah-20261112-211115).

## Execution notes

Lane 142633-1, round 1 (2026-12-03).

- Item 4's reading that no other script runs unlisted git did not hold
  (f-ah-20261203-195811): `harness/workers/scripts/round.py` runs
  `integrate.publish_ready` in its own process, which pushes or writes the PR
  ref from the main worktree. `publish_ready` therefore removes the mark too.
- The leak check asks which git `PATH` selects. `leak_scan.py` and its
  `tests/no_writes.py` now look past the guard; without that the test's shell
  shim and the guard handed a call to each other without end
  (f-ah-20261203-195812). The guard keeps item 1's definition of the real git,
  so a wrapper on `PATH` that execs the guard by its path still loops.
- `shell_environment_policy` (codex-cli 0.173.0, `codex sandbox`): `set`
  reaches commands even with `inherit` `none`; `include_only` filters after
  `set`, with `*` and `?`, ignoring case. The install checks the latter.
- Measured with git 2.50.1: `git config a.b --global` writes the value
  `--global`, so it is not a reading form.
- Overhead on this machine: about 37 ms a call through the guard against 13 ms
  for `/usr/bin/git`; a call not on the main worktree's list adds about 20 ms.
- A linked worktree of a `--separate-git-dir` repository is not recognised as
  configured.
- Not measurable before landing: the install on the real home and the new
  sessions of the Follow-ups. Measured instead: the install into a scratch
  HOME, and the change to a copy in memory of the real Codex configuration,
  which adds one line.
