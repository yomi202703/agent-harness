# setup_repo.py --all runs setup on every local repository

## Scope

### The owner's words (verbatim)

Row t-ah-20261110-153957 (2026-11-10), said while the team-repo Spec was
being investigated, when told its lane would run setup in every local
repository:

「このlaneがsetup走らせるの？いや走らせなくていいよ.これはmainに報告しようか。setupを走らせるコマンドを作りたいって。 --allか--指定か.みたいな感じかな.todoにideaとして残してと伝えよう」

2026-11-12, choosing among offered options: the command is added to
`setup_repo.py`; `--all` covers every git repository under `~/Projects` and
`~/harness`, worktrees excluded; it only adds files and commits nothing; and
「続けて check も出す」 (after setup, check each repository's shape and show
what remains). Then, on a form naming several repositories:

「じゃあrootsだけなくしましょう」

On a refused repository's setup being reported and the run going on, and on
the check also following a single `--root`:

「2OK.原因調査のworkflowとかはまあ適当でいいや。ここは構造にする必要はない。」 「OK」

### Now (snapshot at `5aa0088d5`)

- `scripts/setup_repo.py --root PATH` brings one git repository root, or one
  empty directory, into the global shape. It takes its entries from
  `REQUIRED` in `scripts/check_repo_shape.py`, never overwrites an existing
  file, prepends the common ignore block to a `.gitignore` that does not
  start with it, and stages and commits nothing. It takes exactly one
  `--root`; it refuses a path that is not a repository's root, an entry that
  is a symlink, and an entry of the wrong kind, and exits 2 with
  `repo-setup: <reason>`. On success it prints `repo-setup: <root>: ready`.
- `scripts/check_repo_shape.py` takes `--root PATH` or `--roots PATH...`,
  checks each tree and reports every violation by path.
- The team-repo Spec (`docs/specs/team-repo.md`, Round 2 item 6) names the
  local repositories as every git repository under `~/Projects` and
  `~/harness`, worktrees excluded. On 2026-11-12, searching without going
  inside a directory that holds `.git`, there are 9:
  `~/Projects/{ivy,TDF,MSprimary,lab_akatsuki_pipeline,vault}`,
  `~/Projects/sonylife/{demo,mcp_v2}` and `~/harness/{agent-harness,xlsx-jsf}`.
  Of these, agent-harness and TDF pass `check_repo_shape.py`; the other 7
  fail it, and ivy and MSprimary also fail on `docs/` paths setup does not
  add or remove. Going inside them would also match dozens of scratch clones
  under `_dev/explore/` of agent-harness and of lane worktrees.

### Finished behaviour

1. `scripts/setup_repo.py` takes exactly one of two forms:
   - `--root PATH`: one tree, the same tree it names today. This is the form that brings a new empty
     directory into shape, since `--all` finds only directories that already
     hold `.git`.
   - `--all`: every git repository under `~/Projects` and `~/harness`, at any
     depth, worktrees excluded. A git repository here is a directory holding
     a `.git` directory; a worktree holds a `.git` file and is not one. The
     search does not go inside a directory holding `.git` of either kind, so
     clones nested inside a repository or a worktree are not set up.
   Both forms together, or neither, is refused with exit 2. There is no form
   that names several trees; a subset is set up by running `--root` once per
   tree.
2. Each tree is set up exactly as `--root` sets up one tree today: entries are
   added, nothing existing is overwritten, and nothing is staged or committed,
   whether or not the repository already holds uncommitted changes. The added
   files stay uncommitted in each repository for a person or an agent there to
   commit.
3. In both forms, after setup the same run checks each tree it set up with
   `scripts/check_repo_shape.py`'s rules and prints that tree's remaining
   violations under its path, so a violation setup does not repair (for
   example an unnamed file under `docs/`) is visible in the same output.
4. The trees are handled one after another. A tree whose setup is refused is
   reported with `repo-setup: <reason>` and the run goes on to the next tree.
   A tree whose setup succeeds prints `repo-setup: <root>: ready` as today,
   which means only that setup succeeded; its remaining shape violations, if
   any, follow in `scripts/check_repo_shape.py`'s wording. The run exits 2
   when any setup was refused, otherwise 1 when any tree has a remaining shape
   violation, otherwise 0. This changes `--root`'s exit status: a tree whose
   setup succeeds but keeps a violation, such as ivy or MSprimary today,
   exits 1 where it exits 0 now.

## Non-goals

- Committing, branching or pushing in any repository.
- Repairing a shape violation that setup does not already repair.

## Owned paths

- `.gitignore`
- `docs/failures/collected.jsonl`
- `docs/failures/failures.jsonl`
- `docs/human-input.jsonl`
- `docs/specs/acceptance-rules.md`
- `docs/specs/acceptance-scope-gate.md`
- `docs/specs/admit-dropped-paths.md`
- `docs/specs/admit-placeholder-id.md`
- `docs/specs/agent-supervisor.md`
- `docs/specs/agent-supervisor2.md`
- `docs/specs/agent-whoami.md`
- `docs/specs/away-mode.md`
- `docs/specs/branch-lanes.md`
- `docs/specs/check-skill.md`
- `docs/specs/commit-auto.md`
- `docs/specs/continue-outcome.md`
- `docs/specs/controller-no-main.md`
- `docs/specs/controller-placeholder-and-answers.md`
- `docs/specs/controller.md`
- `docs/specs/cross-platform-mac-linux.md`
- `docs/specs/direct-fix.md`
- `docs/specs/failure-auto-resolve.md`
- `docs/specs/failures-json.md`
- `docs/specs/farm-other-repo.md`
- `docs/specs/farm-session-rows.md`
- `docs/specs/followup-todo.md`
- `docs/specs/hand-steps.md`
- `docs/specs/herdr-ops-reviewer-tests.md`
- `docs/specs/idea-merge.md`
- `docs/specs/inv-ask-owner.md`
- `docs/specs/inv-outside-codex4.md`
- `docs/specs/inv-pr-landing6.md`
- `docs/specs/investigate-one-role.md`
- `docs/specs/investigate-session.md`
- `docs/specs/investigate-tool.md`
- `docs/specs/lane-owned-not-forbidden.md`
- `docs/specs/lane-review.md`
- `docs/specs/local-main-pr-only.md`
- `docs/specs/main-sync.md`
- `docs/specs/multiple-main-sessions.md`
- `docs/specs/overlap-lanes.md`
- `docs/specs/owned-paths-derived.md`
- `docs/specs/readmit-open-lane.md`
- `docs/specs/retire-tabby-cmux-grok.md`
- `docs/specs/retired-skill-live-names.md`
- `docs/specs/review-recheck.md`
- `docs/specs/row-replacement.md`
- `docs/specs/skill-commands.md`
- `docs/specs/spec-bare-check.md`
- `docs/specs/status-view.md`
- `docs/specs/t-ah-20261015-132553.md`
- `docs/specs/team-repo.md`
- `docs/specs/todo-drop.md`
- `docs/specs/todo-order.md`
- `docs/specs/todo-v3.md`
- `docs/specs/tool-simplify.md`
- `docs/specs/work-placement.md`
- `harness/farm/integrate.py`
- `harness/generated/AGENTS.md`
- `harness/global/CLAUDE.md`
- `harness/global/reference/governance-failures.md`
- `harness/hooks/git_gate.py`
- `scripts/check.py`
- `scripts/check_repo_shape.py`
- `scripts/setup_repo.py`
- `skills/herdr-ops/scripts/smoke_live.py`
- `skills/leak-check/hooks/pre-commit`
- `skills/leak-check/leak_scan.py`
- `skills/leak-check/leak_scan.sh`
- `skills/leak-check/reference/gitignore-allowlist.md`
- `skills/leak-check/reference/operating-notes.md`
- `skills/leak-check/scripts/tests/test_collect.py`
- `skills/leak-check/tests/test_guards.py`
- `tests/DELETED.jsonl`
- `tests/test_pr_landing.py`

